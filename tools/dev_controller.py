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
from tools import model_routing,native_release_gates,execution_policy as policy

STATE_DIR=ROOT/'.work/development'
MANIFEST=ROOT/'tools/development-tasks.json'
STOP=STATE_DIR/'stop'
IGNORED={'.git','.work','.venv','node_modules','.angular','dist','__pycache__'}


def read(path,default=None):
    path=Path(path)
    if not path.exists():return default
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError as error:raise ValueError(f'Invalid JSON in {path}: {error}') from error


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


def record_alive(record):
    return bool(record and record.get('identity') and process_identity(record['pid'])==record['identity'])


def terminate_recorded(record):
    if not record_alive(record):return True
    pid=record['pid']
    print(f'[RECOVERY] Terminating recorded orphan PID={pid}',flush=True)
    if os.name=='nt':
        subprocess.run(['taskkill','/PID',str(pid),'/T','/F'],timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else:
        import signal
        os.kill(pid,signal.SIGTERM)
    deadline=time.monotonic()+15
    while record_alive(record) and time.monotonic()<deadline:time.sleep(.2)
    return not record_alive(record)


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
    target=STATE_DIR/'source-index.json';indexed={}
    try:previous=read(target,{'files':{}})['files']
    except (ValueError,KeyError,TypeError):previous={}
    if not isinstance(previous,dict):previous={}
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
    env.setdefault('QT_QPA_PLATFORM','offscreen')
    env.setdefault('QT_QUICK_BACKEND','software')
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
      'Physical acceptance stays NOT_VERIFIED without actual hardware.\n\n'+json.dumps(task,ensure_ascii=False)+'\n\nRequired sections:\n'+ 'Read only relevant numbered sections from the stored Master Directive; do not load the full document.')


def run_agent(task,state,folder):
    report=folder/'result.json';events=folder/'events.jsonl';session=None  # bounded fresh context; continuity is on disk
    command=cli_command()
    inventory=model_routing.discover(command,ROOT)
    write(STATE_DIR/'model-inventory.json',inventory)
    entry=state['tasks'].setdefault(task['id'],{})
    route=model_routing.select(task,entry,inventory)
    if session and entry.get('session_route') and (entry['session_route']['model'] != route['model'] or entry['session_route'].get('account_fingerprint') != route['account_fingerprint']):
        session=None;entry.pop('session_id',None)
    entry['session_route']=route
    prompt=prompt_for(task)+policy.instructions(task,entry)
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
    try:process.stdin.write(prompt);process.stdin.close()
    except (OSError,ValueError):
        stop_process(process,identity);raise
    limit=None;failure=None;started=time.monotonic();ended=False;usage={};heartbeat=0;timed_out=False
    with events.open('a',encoding='utf-8') as output:
        while not ended:
            elapsed=time.monotonic()-started
            if STOP.exists() or elapsed>policy.budget(task)[2]:
                timed_out=not STOP.exists()
                stop_process(process,identity)
                break
            if elapsed>=heartbeat:
                print(f'[WORKER] {task["id"]} PID={process.pid} elapsed={int(elapsed)}s',flush=True)
                heartbeat=elapsed+15
                save(state)
            try:line=incoming.get(timeout=.5)
            except queue.Empty:continue
            if line is None:ended=True;continue
            output.write(line);output.flush()
            try:event=json.loads(line)
            except ValueError:continue
            if not isinstance(event,dict):continue
            if event.get('type')=='thread.started' and isinstance(event.get('thread_id'),str):
                state['tasks'].setdefault(task['id'],{})['session_id']=event['thread_id'];save(state)
            for key,value in usage_event(event).items():
                state.setdefault('usage',{})[key]=state.get('usage',{}).get(key,0)+value
                usage[key]=usage.get(key,0)+value
            limit=limit_event(event) or limit
            if limit:
                stop_process(process,identity);break
            if event.get('type') in ('error','turn.failed'):
                problem=event.get('error',event)
                failure=problem.get('message') if isinstance(problem,dict) else str(problem)
    try:code=process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        stop_process(process,identity);code=process.wait(timeout=10)
    state['active']=None;save(state)
    try:checkpoint=read(report)
    except (ValueError,OSError):checkpoint=None
    if not isinstance(checkpoint,dict):checkpoint=None
    if timed_out:failure='Worker execution timeout'
    return {'routing':route,'usage':usage or None,'exit_code':code,'report':checkpoint,'limit':limit,'failure':failure if code or timed_out else None,'timed_out':timed_out,'elapsed_seconds':time.monotonic()-started}


def save(state):
    state['updated']=now();write(STATE_DIR/'state.json',state)


def wait_until(deadline):
    while time.time()<deadline:
        if STOP.exists():return False
        time.sleep(min(1,max(.01,deadline-time.time())))
    return True


def completed_checkpoint(entry):
    """Recover implemented work, never repeat AI merely to obtain acceptance."""
    for attempt in reversed(entry.get('attempts',[])):
        folder=Path(attempt.get('run',''))
        if not folder.is_dir():continue
        try:
            result=read(folder/'agent-result.json')
            if not result:
                report=read(folder/'result.json')
                result={**attempt,'report':report,'exit_code':attempt.get('exit_code',1)}
        except (ValueError,OSError):result=None
        if not result or not result.get('report'):
            events=folder/'events.jsonl'
            if events.is_file():
                for line in reversed(events.read_text(encoding='utf-8',errors='replace').splitlines()):
                    try:
                        event=json.loads(line);item=event.get('item',{})
                        report=json.loads(item.get('text','')) if item.get('type')=='agent_message' else None
                        if isinstance(report,dict) and report.get('state')=='implemented':
                            result={**attempt,'report':report,'exit_code':0,'recovery_source':str(events),'original_exit_code':attempt.get('exit_code')};break
                    except (ValueError,TypeError):continue
        if not result:continue
        if result.get('exit_code')==0 and isinstance(result.get('report'),dict) and result['report'].get('state')=='implemented':return result
        break
    return None


def run(max_batches=None):
    if os.environ.get('PARANODE_CONTROLLER_CHILD'):raise RuntimeError('An agent child must not start another development controller.')
    STATE_DIR.mkdir(parents=True,exist_ok=True)
    with file_lock(STATE_DIR/'controller.lock','A development controller is already running.'):
        if STOP.exists():return
        state=initialize();state['controller']={'pid':os.getpid(),'identity':process_identity(os.getpid())};save(state);tasks=read(MANIFEST)['tasks'];batches=0
        active=state.get('active')
        if active and active.get('identity') and process_identity(active['pid'])==active['identity']:
            state['state']='recovering-live-child';save(state)
            # The single-writer lock is held; this is a leftover child, not a second controller.
            if STOP.exists():return
            if not terminate_recorded(active):
                state['state']='blocked-recovery-timeout';save(state);return
        if active:
            recovered=state['tasks'].setdefault(active['task_id'],{})
            recovered['state']='in_progress'
            if active.get('routing'):recovered.setdefault('session_route',active['routing'])
            state['active']=None;save(state)
        policy.migrate(state)
        for task in tasks:
            entry=state['tasks'].get(task['id'],{})
            if entry.get('state')=='blocked' and 'budget exhausted' in entry.get('blocker','').lower():entry['state']='budget_wait'
        save(state)
        if state.get('retry_at_epoch',0)>time.time() and not wait_until(state.get('retry_at_epoch',0)):
            state['state']='stopped';save(state);return
        while not STOP.exists() and (max_batches is None or batches<max_batches):
            task=select_task(tasks,state['tasks'])
            if not task:
                recovered_budget=False
                for candidate in tasks:
                    entry=state['tasks'].get(candidate['id'],{})
                    if entry.get('state')=='budget_wait':
                        if policy.recover_window(candidate,entry):recovered_budget=True
                        else:entry['state']='blocked';entry['blocker']='Cumulative execution safety ceiling reached'
                if recovered_budget:save(state);continue
                state['state']='blocked' if any(state['tasks'].get(t['id'],{}).get('state')!='verified' for t in tasks) else 'acceptance-gates-passed'
                state['native_release_gates']=native_release_gates.evaluate(ROOT)
                if state['state']=='acceptance-gates-passed' and any(v!='VERIFIED' for v in state['native_release_gates'].values()):state['state']='blocked-native-release-gates'
                save(state);return
            state.pop('retry_at_epoch',None)
            entry=state['tasks'].setdefault(task['id'],{});entry['state']='running';state['next_action']=task['id'];state['state']='running';state['attempts']+=1
            folder=STATE_DIR/'runs'/f"{state['attempts']:05d}-{task['id']}";folder.mkdir(parents=True,exist_ok=True);save(state)
            recovered=completed_checkpoint(entry) if task.get('mode')!='checks' else None
            if task.get('mode')!='checks' and not recovered and policy.task_exhausted(task,entry):
                entry['state']='budget_wait';entry['blocker']='Execution budget exhausted';save(state);continue
            before=policy.snapshot(ROOT) if task.get('mode')!='checks' else {}
            if recovered:result=recovered;attempt=entry['attempts'][-1]
            elif task.get('mode')=='checks':result={'exit_code':0,'report':{'state':'implemented','summary':'Existing implementation acceptance checks.'}}
            else:
                try:result=run_agent(task,state,folder)
                except RuntimeError as error:
                    entry['state']='in_progress';entry['blocker']=str(error);state['state']='blocked-model-discovery';save(state);return
                attempt={'run':str(folder),'routing':result['routing'],'usage':result['usage'],'elapsed_seconds':result['elapsed_seconds'],'retry':len(entry.get('attempts',[])),'exit_code':result['exit_code'],'acceptance':'not-run'}
                entry.setdefault('attempts',[]).append(attempt)
                entry['agent_elapsed_seconds']=entry.get('agent_elapsed_seconds',0)+result['elapsed_seconds']
                for key,value in (result['usage'] or {}).items():entry.setdefault('usage',{})[key]=entry.get('usage',{}).get(key,0)+value
                for key,value in (result['usage'] or {}).items():entry.setdefault('policy_usage',{})[key]=entry.get('policy_usage',{}).get(key,0)+value
                entry['last_report']=result.get('report');write(folder/'agent-result.json',result)
                write(folder/'attempt.json',attempt);save(state)
                violations=policy.violations(task,before,policy.snapshot(ROOT))
                if violations:
                    entry['state']='blocked';entry['blocker']='Scope violation';entry['scope_violations']=violations;save(state);return
            if STOP.exists():entry['state']='in_progress';state['state']='stopped';save(state);return
            if result.get('limit'):
                attempt['acceptance']='waiting-for-usage';write(folder/'attempt.json',attempt)
                entry['state']='in_progress';entry['limit_responses']=entry.get('limit_responses',0)+1
                delay=result['limit']['retry_after_seconds'] or min(3600,300*2**min(4,entry['limit_responses']-1))
                if re.search(r'out of credits|insufficient[_ ]credits',result['limit']['message'],re.I):delay=max(3600,delay)
                print(f'[PROVIDER] Waiting {int(delay)}s: {result["limit"]["message"]}',flush=True)
                state['state']='waiting-for-usage';state['retry_at_epoch']=time.time()+delay;entry['blocker']=result['limit']['message'];save(state)
                if not wait_until(state['retry_at_epoch']):
                    state['state']='stopped';save(state);return
                continue
            if result.get('failure') and re.search(r'workspace routing discovery failed|unauthorized|authentication|invalid.*api.*key',result['failure'],re.I):
                attempt['acceptance']='blocked-provider';write(folder/'attempt.json',attempt)
                entry['state']='in_progress';entry['blocker']=result['failure'];state['state']='blocked-provider';save(state);return
            if result['exit_code'] and model_routing.unsupported(result.get('failure')):
                entry.setdefault('unsupported_models',[]).append(result['routing']['model']);entry.pop('session_id',None);entry.pop('session_route',None)
                entry['state']='in_progress';attempt['acceptance']='unsupported-model';write(folder/'attempt.json',attempt);save(state);batches+=1;continue
            if task.get('mode')!='checks':
                entry['last_report']=result.get('report')
                exceeded=policy.exhausted(task,result.get('usage') or {}) or policy.exhausted(task,policy.window_usage(entry)[0])
                entry['budget_exceeded']=bool(entry.get('budget_exceeded') or exceeded)
                entry['token_breakdown']=policy.token_breakdown(entry.get('policy_usage'))
                attempt['budget_exceeded']=exceeded;attempt['token_breakdown']=policy.token_breakdown(result.get('usage'))
                write(folder/'agent-result.json',result);write(folder/'attempt.json',attempt);save(state)
                if exceeded and (result.get('report') or {}).get('state')!='implemented':
                    entry['state']='budget_wait';entry['blocker']='Execution budget exhausted; implementation checkpoint preserved';save(state);batches+=1;continue
            if result.get('timed_out'):
                entry['timeouts']=entry.get('timeouts',0)+1
                entry['state']='in_progress' if entry['timeouts']<2 else 'blocked'
                entry['blocker']='Worker execution timeout';save(state);batches+=1;continue
            report=result.get('report') or {};entry['summary']=report.get('summary','CLI did not return the required checkpoint.');entry['last_report']=report
            if result['exit_code'] or report.get('state') not in ('implemented','in_progress'):
                if task.get('mode')!='checks':
                    attempt['acceptance']='execution-failed';write(folder/'attempt.json',attempt)
                entry['state']='blocked';entry['blocker']=report.get('blockers') or 'CLI failed; inspect this run events.jsonl for authentication, permission or execution details.'
                save(state);batches+=1;continue
            def track_check(pid,identity,log):
                state['active']={'task_id':task['id'],'kind':'check','pid':pid,'identity':identity,'log':log,'started':now()};save(state)
            checks=[]
            if any(c['id']=='native-visual' for c in task.get('checks',[])):
                (ROOT/'.work/native-qt/scenario-studio.png').unlink(missing_ok=True)
            for check in task.get('checks',[]):
                checks.append(run_check(check,folder,environment(),track_check))
                state['active']=None;save(state)
            if task.get('mode')!='checks':
                attempt['acceptance']={'implementation':report.get('state'),'checks':checks};write(folder/'attempt.json',attempt)
            entry['check_elapsed_seconds']=entry.get('check_elapsed_seconds',0)+sum(check.get('elapsed_seconds',0) for check in checks)
            entry['checks']=checks;write(folder/'evidence.json',{'task':task['id'],'agent':result,'checks':checks,'captured':now()})
            passed=bool(checks) and all(check['state']=='passed' for check in checks)
            entry['state']='verified' if report.get('state')=='implemented' and passed else 'in_progress'
            # No automatic reasoning escalation on ordinary acceptance failures.
            entry['consecutive_failures']=0 if passed else entry.get('consecutive_failures',0)+1
            entry['incomplete_batches']=entry.get('incomplete_batches',0)+1 if entry['state']=='in_progress' else 0
            if entry['incomplete_batches']>=2:entry['state']='budget_wait';entry['blocker']='Execution budget exhausted: two incomplete batches; checkpoint preserved'
            if entry['consecutive_failures']>=2:entry['state']='blocked';entry['blocker']='Acceptance failed on two attempts; inspect evidence and resolve before retry.'
            save(state);build_index();batches+=1
        state['state']='stopped' if STOP.exists() else 'batch-limit';save(state)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','status','run','stop']);parser.add_argument('--max-batches',type=int)
    args=parser.parse_args();STATE_DIR.mkdir(parents=True,exist_ok=True)
    if args.action=='stop':
        STOP.write_text(now());print('Stop requested; waiting for owned processes.',flush=True)
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            current=read(STATE_DIR/'state.json',{})
            if not any(record_alive(current.get(key)) for key in ('controller','supervisor','active')):return
            time.sleep(.2)
        raise RuntimeError('Stop requested but processes have not exited within 60 seconds; no duplicate restart allowed.')
    if args.action=='status':
        state=read(STATE_DIR/'state.json',{});out={key:state.get(key) for key in ('state','next_action','attempts','usage','retry_at_epoch','active','updated','controller')}
        out['task_status']={k:{'state':v.get('state'),'blocker':v.get('blocker'),'usage':v.get('usage')} for k,v in state.get('tasks',{}).items()}
        out['controller_alive']=record_alive(state.get('controller'));out['worker_alive']=record_alive(state.get('active'))
        active=state.get('active') or {};log=active.get('events') or active.get('log')
        if log and Path(log).is_file():out['last_log_update']=datetime.fromtimestamp(Path(log).stat().st_mtime,timezone.utc).isoformat()
        print(json.dumps(out,indent=2));return
    if args.action=='init':
        with file_lock(STATE_DIR/'controller.lock','A development controller is running.'):state=initialize()
        print(json.dumps({'state':state['state'],'tasks':len(read(MANIFEST)['tasks']),'source_index':str(STATE_DIR/'source-index.json')}));return
    if os.environ.get('PARANODE_SUPERVISED')!='1':
        with file_lock(STATE_DIR/'supervisor.lock','Supervisor already running'):
            if record_alive(read(STATE_DIR/'state.json',{}).get('controller')):raise RuntimeError('Existing controller is running')
            STOP.unlink(missing_ok=True);run(args.max_batches)
    else:run(args.max_batches)

if __name__=='__main__':
    try:main()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
        import traceback;traceback.print_exc();sys.exit(1)
