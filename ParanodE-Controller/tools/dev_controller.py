"""Small, single-writer development loop. No product server or external service."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.storage import atomic_write,file_lock
from tools import model_routing,native_release_gates

STATE_DIR=ROOT/'.work/development'
MANIFEST=ROOT/'tools/development-tasks.json'
STOP=STATE_DIR/'stop'
IGNORED={'.git','.work','.venv','node_modules','.angular','dist','__pycache__'}


def read(path,default=None):
    return json.loads(Path(path).read_text(encoding='utf-8-sig')) if Path(path).exists() else default


def write(path,value):
    atomic_write(Path(path),(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))


def now():return datetime.now(timezone.utc).isoformat()


def process_identity(pid):
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.OpenProcess(0x1000,False,pid)
        if not handle:return None
        try:
            code=wintypes.DWORD()
            if not kernel.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value!=259:return None
            creation,exit_time,kernel_time,user_time=(wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle,ctypes.byref(creation),ctypes.byref(exit_time),ctypes.byref(kernel_time),ctypes.byref(user_time)):return None
            return str((creation.dwHighDateTime<<32)|creation.dwLowDateTime)
        finally:kernel.CloseHandle(handle)
    try:
        os.kill(pid,0)
        proc=Path('/proc')/str(pid)/'stat'
        return proc.read_text().split(') ',1)[1].split()[19] if proc.exists() else 'alive'
    except (OSError,ValueError):return None


def select_task(tasks,states):
    for task in tasks:
        if states.get(task['id'],{}).get('state','pending') in ('pending','in_progress','running') and all(states.get(dep,{}).get('state')=='verified' for dep in task.get('depends',[])):
            return task
    return None


def usage_event(event):
    if event.get('type')=='turn.completed' and isinstance(event.get('usage'),dict):
        return {key:value for key,value in event['usage'].items() if type(value) is int and value>=0}
    return {}


def limit_event(event):
    if event.get('type') not in ('error','turn.failed'):return None
    error=event.get('error',event)
    text=error.get('message','') if isinstance(error,dict) else str(error)
    if not re.search(r'usage[_ -]?limit|rate[_ -]?limit|quota exceeded|out of credits|insufficient[_ ]credits|too many requests|\b429\b',text,re.I):return None
    seconds=error.get('retry_after_seconds') if isinstance(error,dict) else None
    if not isinstance(seconds,(int,float)):
        match=re.search(r'retry after (\d+)\s*(?:s|seconds)',text,re.I)
        seconds=int(match[1]) if match else None
    return {'message':text[:1000],'retry_after_seconds':max(10,float(seconds)) if seconds is not None else None}


def cli_command():
    configured=os.environ.get('PARANODE_CODEX')
    if configured:
        path=Path(configured)
        if not path.is_absolute() or not path.is_file():raise RuntimeError('PARANODE_CODEX must identify an installed absolute executable or codex.js path.')
        return [shutil.which('node') or 'node',str(path)] if path.suffix=='.js' else [str(path)]
    executable=shutil.which('codex.exe')
    if executable:return [executable]
    shim=shutil.which('codex.cmd') or shutil.which('codex')
    if not shim:raise RuntimeError('Codex CLI is unavailable; install/configure the approved CLI before autonomous execution.')
    if os.name=='nt':
        package=Path(shim).parent/'node_modules/@openai/codex'
        matches=list(package.glob('node_modules/@openai/codex-win*/vendor/*/bin/codex.exe'))
        if len(matches)==1:return [str(matches[0])]
        wrapper=package/'bin/codex.js'
        if wrapper.is_file():return [shutil.which('node') or 'node',str(wrapper)]
        raise RuntimeError('Cannot safely resolve the native CLI behind the Windows batch shim.')
    return [shim]


def build_index():
    target=STATE_DIR/'source-index.json';previous=read(target,{'files':{}})['files'];indexed={}
    roots=[(ROOT,''),(ROOT.parent/'ParanodE-UI-UX','../ParanodE-UI-UX/')]
    for base,prefix in roots:
        if not base.is_dir():continue
        for folder,directories,files in os.walk(base):
            directories[:]=[name for name in directories if name not in IGNORED]
            for name in files:
                path=Path(folder)/name
                if path.is_symlink() or path.suffix.lower() not in ('.py','.ts','.js','.cjs','.html','.css','.json','.md','.sh','.ps1','.inc','.cpp','.h','.toml','.yml','.yaml'):continue
                key=prefix+path.relative_to(base).as_posix();stat=path.stat();old=previous.get(key,{})
                if old.get('mtime_ns')==stat.st_mtime_ns and old.get('bytes')==stat.st_size:indexed[key]=old;continue
                data=path.read_bytes();text=data.decode('utf-8-sig',errors='replace')
                indexed[key]={'bytes':len(data),'mtime_ns':stat.st_mtime_ns,'sha256':hashlib.sha256(data).hexdigest(),'lines':len(text.splitlines()),
                              'symbols':re.findall(r'^(?:export )?(?:class|def|function)\s+(\w+)',text,re.M)[:50]}
    write(target,{'updated':now(),'files':indexed});return indexed


def initialize():
    STATE_DIR.mkdir(parents=True,exist_ok=True)
    state_file=STATE_DIR/'state.json'
    if not state_file.exists():
        stamp=time.strftime('%Y%m%dT%H%M%S');index=build_index()
        with ZipFile(STATE_DIR/('baseline-'+stamp+'.zip'),'x',ZIP_DEFLATED) as archive:
            for relative,item in index.items():
                path=(ROOT/relative).resolve()
                if path.is_file():archive.write(path,relative.replace('../ParanodE-UI-UX/','new-workspace/'))
            archive.writestr('source-index.json',json.dumps(index,sort_keys=True))
        import sqlite3
        database=ROOT/'.work/projects.sqlite'
        if database.exists():
            with sqlite3.connect(database) as source,sqlite3.connect(STATE_DIR/('baseline-'+stamp+'.sqlite')) as target:source.backup(target)
        write(state_file,{'schema':1,'created':now(),'state':'initialized','tasks':{},'usage':{},'attempts':0,'active':None,'next_action':'recover-baseline'})
    else:build_index()
    return read(state_file)


def environment():
    env=dict(os.environ)
    config=read(STATE_DIR/'host.json',{})
    for key in ('PARANODE_NGSPICE','PAOS_PLAYWRIGHT','PAOS_BROWSER','PARANODE_KICAD','KICAD_CONFIG_HOME','KICAD_DOCUMENTS_HOME','KICAD_STOCK_DATA_HOME'):
        if key in config:env[key]=config[key]
    return env


def run_check(check,folder,env,on_process=None):
    arguments=[str(ROOT/'.venv/Scripts/python.exe' if os.name=='nt' else ROOT/'.venv/bin/python') if item=='{python}' else item for item in check['command']]
    if os.name=='nt' and arguments[0]=='npm':
        # Invoke npm's JS entry directly, never a batch command containing the workspace '&'.
        node=Path(shutil.which('node') or '')
        script=node.parent/'node_modules/npm/bin/npm-cli.js'
        if not script.is_file():raise RuntimeError('Cannot resolve npm CLI without a Windows batch shell.')
        arguments=[str(node),str(script),*arguments[1:]]
    log=folder/(check['id']+'.log');started=time.monotonic()
    with log.open('wb') as output:
        try:
            process=subprocess.Popen(arguments,cwd=ROOT,env=env,stdout=output,stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if on_process:on_process(process.pid,process_identity(process.pid),str(log))
            while process.poll() is None:
                if STOP.exists() or time.monotonic()-started>check.get('timeout_seconds',300):
                    stop_process(process,process_identity(process.pid));return {'id':check['id'],'state':'cancelled' if STOP.exists() else 'timeout','log':str(log),'elapsed_seconds':time.monotonic()-started}
                time.sleep(.2)
            code=process.returncode
        except OSError as error:
            return {'id':check['id'],'state':'blocked','reason':str(error),'log':str(log),'elapsed_seconds':time.monotonic()-started}
    content=log.read_text(encoding='utf-8',errors='replace')
    unverified='unittest' in arguments and (not re.search(r'Ran [1-9]\d* tests?',content) or bool(re.search(r'OK \(skipped=\d+\)',content)))
    return {'id':check['id'],'state':('not_verified' if unverified else 'passed') if code==0 else 'failed','exit_code':code,'log':str(log),
            'sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'elapsed_seconds':time.monotonic()-started}


def stop_process(process,identity):
    if process.poll() is not None or identity is None or process_identity(process.pid)!=identity:return
    if os.name=='nt':subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    else:process.terminate()
    try:process.wait(timeout=10)
    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)


def context_for(task):
    sections=task.get('sections',[]);master=(ROOT/'docs/PARANODE_MASTER_DIRECTIVE.md').read_text(encoding='utf-8')
    pieces=re.split(r'(?m)^## (\d+)\. ',master);selected=[]
    for position in range(1,len(pieces),2):
        if int(pieces[position]) in sections:selected.append('## '+pieces[position]+'. '+pieces[position+1])
    return '\n'.join(selected)[:24000]


def prompt_for(task):
    return ('Implement the current approved ParanodE OS batch directly. Current execution policy: docs/PARANODE_UNIFIED_EXECUTION.md. Full scope remains in docs/PARANODE_MASTER_DIRECTIVE.md and docs/PARANODE_AUTONOMOUS_DIRECTIVE.md. '
      'Do not launch another controller, modify its task acceptance checks to make them pass, bypass permissions/limits, fabricate results or rewrite working engines. '
      'Mandatory design/architecture: docs/NATIVE_ARCHITECTURE_AUDIT.md and design/reference are authoritative. Final desktop must be Qt/QML with no browser/HTTP dependency; web checks are migration evidence only. Use existing PEE/UPM and Studio contracts. Preserve data/electrical/deployment guards. Read only the listed context and relevant source. '
      'Run focused tests. Persist a concrete checkpoint in MASTER_IMPLEMENTATION_CHECKLIST.md and IMPLEMENTATION_STATUS.md before finishing. '
      'Return only the requested JSON result; implemented means this bounded batch meets its acceptance, not that the whole product is finished. '
      'Physical acceptance stays NOT_VERIFIED without actual hardware.\n\n'+json.dumps(task,ensure_ascii=False)+'\n\nRequired sections:\n'+context_for(task))


def run_agent(task,state,folder):
    report=folder/'result.json';events=folder/'events.jsonl';session=state['tasks'].get(task['id'],{}).get('session_id')
    command=cli_command()
    inventory=model_routing.discover(command,ROOT)
    write(STATE_DIR/'model-inventory.json',inventory)
    entry=state['tasks'].setdefault(task['id'],{})
    route=model_routing.select(task,entry,inventory)
    arguments=model_routing.agent_arguments(command,session,route,ROOT/'tools/development-result.schema.json',report)
    env=environment();env['PARANODE_CONTROLLER_CHILD']='1'
    process=subprocess.Popen(arguments,cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                             text=True,encoding='utf-8',errors='replace',bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    identity=process_identity(process.pid);state['active']={'task_id':task['id'],'pid':process.pid,'identity':identity,'events':str(events),'report':str(report),'routing':route,'started':now()};save(state)
    incoming=queue.Queue()
    def drain():
        for line in process.stdout:incoming.put(line)
        incoming.put(None)
    threading.Thread(target=drain,daemon=True).start()
    process.stdin.write(prompt_for(task));process.stdin.close();limit=None;failure=None;started=time.monotonic();ended=False;usage={}
    with events.open('a',encoding='utf-8') as output:
        while not ended:
            if STOP.exists() or time.monotonic()-started>1800:stop_process(process,identity)
            try:line=incoming.get(timeout=.5)
            except queue.Empty:continue
            if line is None:ended=True;continue
            output.write(line);output.flush()
            try:event=json.loads(line)
            except ValueError:continue
            if event.get('type')=='thread.started' and isinstance(event.get('thread_id'),str):
                state['tasks'].setdefault(task['id'],{})['session_id']=event['thread_id'];save(state)
            for key,value in usage_event(event).items():
                state['usage'][key]=state['usage'].get(key,0)+value
                usage[key]=usage.get(key,0)+value
            limit=limit_event(event) or limit
            if event.get('type') in ('error','turn.failed'):
                problem=event.get('error',event)
                failure=problem.get('message') if isinstance(problem,dict) else str(problem)
    code=process.wait();process.stdout.close();state['active']=None;save(state)
    try:checkpoint=read(report)
    except (ValueError,OSError):checkpoint=None
    return {'routing':route,'usage':usage or None,'exit_code':code,'report':checkpoint,'limit':limit if code else None,'failure':failure if code else None,'elapsed_seconds':time.monotonic()-started}


def save(state):
    state['updated']=now();write(STATE_DIR/'state.json',state)


def wait_until(deadline):
    while time.time()<deadline:
        if STOP.exists():return False
        time.sleep(min(1,max(.01,deadline-time.time())))
    return True


def run(max_batches=None):
    if os.environ.get('PARANODE_CONTROLLER_CHILD'):raise RuntimeError('An agent child must not start another development controller.')
    STATE_DIR.mkdir(parents=True,exist_ok=True)
    with file_lock(STATE_DIR/'controller.lock','A development controller is already running.'):
        STOP.unlink(missing_ok=True)
        state=initialize();tasks=read(MANIFEST)['tasks'];batches=0
        active=state.get('active')
        if active and active.get('identity') and process_identity(active['pid'])==active['identity']:
            state['state']='recovering-live-child';save(state)
            recovery_started = time.monotonic()
            heartbeat = 0

            while process_identity(active['pid']) == active['identity']:
                if STOP.exists():
                    state['state'] = 'stopped-with-live-child'
                    save(state)
                    return

                elapsed = time.monotonic() - recovery_started

                if elapsed >= 1800:
                    state['state'] = 'blocked-recovery-timeout'
                    state['recovery_error'] = 'Previous worker still alive after 1800 seconds.'
                    save(state)
                    print('[RECOVERY] Timeout: existing worker requires inspection.', flush=True)
                    return

                if elapsed >= heartbeat:
                    print(
                        f"[RECOVERY] Worker PID={active['pid']} "
                        f"elapsed={int(elapsed)}s / 1800s",
                        flush=True
                    )
                    heartbeat = elapsed + 15

                time.sleep(1)
        if active:
            state['tasks'].setdefault(active['task_id'],{})['state']='in_progress';state['active']=None
        if state.get('state')=='waiting-for-usage' and not wait_until(state.get('retry_at_epoch',0)):return
        while not STOP.exists() and (max_batches is None or batches<max_batches):
            task=select_task(tasks,state['tasks'])
            if not task:
                state['state']='blocked' if any(state['tasks'].get(t['id'],{}).get('state')!='verified' for t in tasks) else 'acceptance-gates-passed'
                state['native_release_gates']=native_release_gates.evaluate(ROOT)
                if state['state']=='acceptance-gates-passed' and any(v!='VERIFIED' for v in state['native_release_gates'].values()):state['state']='blocked-native-release-gates'
                save(state);return
            entry=state['tasks'].setdefault(task['id'],{});entry['state']='running';state['next_action']=task['id'];state['state']='running';state['attempts']+=1
            folder=STATE_DIR/'runs'/f"{state['attempts']:05d}-{task['id']}";folder.mkdir(parents=True,exist_ok=True);save(state)
            if task.get('mode')=='checks':result={'exit_code':0,'report':{'state':'implemented','summary':'Existing implementation acceptance checks.'}}
            else:
                try:result=run_agent(task,state,folder)
                except RuntimeError as error:
                    entry['state']='in_progress';entry['blocker']=str(error);state['state']='blocked-model-discovery';save(state);return
                attempt={'run':str(folder),'routing':result['routing'],'usage':result['usage'],'elapsed_seconds':result['elapsed_seconds'],'retry':len(entry.get('attempts',[])),'exit_code':result['exit_code'],'acceptance':'not-run'}
                entry.setdefault('attempts',[]).append(attempt)
                entry['agent_elapsed_seconds']=entry.get('agent_elapsed_seconds',0)+result['elapsed_seconds']
                for key,value in (result['usage'] or {}).items():entry.setdefault('usage',{})[key]=entry.get('usage',{}).get(key,0)+value
                write(folder/'attempt.json',attempt);save(state)
            if STOP.exists():entry['state']='in_progress';state['state']='stopped';save(state);return
            if result.get('limit'):
                attempt['acceptance']='waiting-for-usage';write(folder/'attempt.json',attempt)
                entry['state']='in_progress';entry['limit_responses']=entry.get('limit_responses',0)+1
                delay=result['limit']['retry_after_seconds'] or min(3600,300*2**min(4,entry['limit_responses']-1))
                state['state']='waiting-for-usage';state['retry_at_epoch']=time.time()+delay;entry['blocker']=result['limit']['message'];save(state)
                if not wait_until(state['retry_at_epoch']):return
                continue
            if result.get('failure') and re.search(r'workspace routing discovery failed|unauthorized|authentication|invalid.*api.*key',result['failure'],re.I):
                attempt['acceptance']='blocked-provider';write(folder/'attempt.json',attempt)
                entry['state']='in_progress';entry['blocker']=result['failure'];state['state']='blocked-provider';save(state);return
            if result['exit_code'] and model_routing.unsupported(result.get('failure')):
                entry.setdefault('unsupported_models',[]).append(result['routing']['model'])
                entry['state']='in_progress';attempt['acceptance']='unsupported-model';write(folder/'attempt.json',attempt);save(state);batches+=1;continue
            report=result.get('report') or {};entry['summary']=report.get('summary','CLI did not return the required checkpoint.');entry['last_report']=report
            if result['exit_code'] or report.get('state') not in ('implemented','in_progress'):
                if task.get('mode')!='checks':
                    attempt['acceptance']='execution-failed';write(folder/'attempt.json',attempt)
                entry['state']='blocked';entry['blocker']=report.get('blockers') or 'CLI failed; inspect this run events.jsonl for authentication, permission or execution details.'
                save(state);batches+=1;continue
            def track_check(pid,identity,log):
                state['active']={'task_id':task['id'],'kind':'check','pid':pid,'identity':identity,'log':log,'started':now()};save(state)
            checks=[]
            for check in task.get('checks',[]):
                checks.append(run_check(check,folder,environment(),track_check))
                state['active']=None;save(state)
            if task.get('mode')!='checks':
                attempt['acceptance']={'implementation':report.get('state'),'checks':checks};write(folder/'attempt.json',attempt)
            entry['check_elapsed_seconds']=entry.get('check_elapsed_seconds',0)+sum(check.get('elapsed_seconds',0) for check in checks)
            entry['checks']=checks;write(folder/'evidence.json',{'task':task['id'],'agent':result,'checks':checks,'captured':now()})
            passed=bool(checks) and all(check['state']=='passed' for check in checks)
            entry['state']='verified' if report.get('state')=='implemented' and passed else 'in_progress'
            if not passed and task.get('mode')!='checks':model_routing.escalate(entry,result['routing'])
            entry['consecutive_failures']=0 if passed else entry.get('consecutive_failures',0)+1
            if entry['consecutive_failures']>=3:entry['state']='blocked';entry['blocker']='Acceptance failed on three attempts; inspect evidence and resolve before retry.'
            save(state);build_index();batches+=1
        state['state']='stopped' if STOP.exists() else 'batch-limit';save(state)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','status','run','stop']);parser.add_argument('--max-batches',type=int)
    args=parser.parse_args();STATE_DIR.mkdir(parents=True,exist_ok=True)
    if args.action=='stop':STOP.write_text(now());print('Stop requested.');return
    if args.action=='status':
        state=read(STATE_DIR/'state.json',{});print(json.dumps({key:state.get(key) for key in ('state','next_action','attempts','usage','retry_at_epoch','active')},indent=2));return
    if args.action=='init':
        with file_lock(STATE_DIR/'controller.lock','A development controller is running.'):state=initialize()
        print(json.dumps({'state':state['state'],'tasks':len(read(MANIFEST)['tasks']),'source_index':str(STATE_DIR/'source-index.json')}));return
    run(args.max_batches)

if __name__=='__main__':
    try:main()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
        import traceback;traceback.print_exc();sys.exit(1)
