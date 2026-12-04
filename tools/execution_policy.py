"""Bounded execution policy; no provider-side hard token limit is assumed."""
import hashlib, subprocess, fnmatch, stat
from pathlib import Path
BUDGETS={'routine':(8000,2000,300,80000),'engineering':(20000,6000,720,200000),'critical':(40000,12000,1200,400000)}
def budget(task):return BUDGETS[task.get('routing','engineering')]
def exhausted(task,usage):
    inp,out,_,total=budget(task)
    return usage.get('input_tokens',0)>=total or max(0,usage.get('input_tokens',0)-usage.get('cached_input_tokens',0))>=inp or usage.get('output_tokens',0)>=out

MAX_WINDOWS=8
MAX_TOTAL_ATTEMPTS=16

def window_usage(entry):
    start=entry.get('budget_window_attempt_start',entry.get('policy_attempt_start',0))
    usage={};charged=0
    for attempt in entry.get('attempts',[])[start:]:
        if attempt.get('acceptance')=='waiting-for-usage':continue
        charged+=1
        for key,value in (attempt.get('usage') or {}).items():
            if type(value) is int and value>=0:usage[key]=usage.get(key,0)+value
    return usage,charged

def cumulative_exhausted(task,entry):
    attempts=[a for a in entry.get('attempts',[])[entry.get('policy_attempt_start',0):] if a.get('acceptance')!='waiting-for-usage']
    usage=entry.get('policy_usage',{});inp,out,_,total=budget(task)
    return (len(attempts)>=MAX_TOTAL_ATTEMPTS or usage.get('input_tokens',0)>=total*MAX_WINDOWS
            or max(0,usage.get('input_tokens',0)-usage.get('cached_input_tokens',0))>=inp*MAX_WINDOWS
            or usage.get('output_tokens',0)>=out*MAX_WINDOWS)

def task_exhausted(task,entry):
    usage,charged=window_usage(entry)
    return cumulative_exhausted(task,entry) or charged>=2 or exhausted(task,usage)

def recover_window(task,entry):
    if cumulative_exhausted(task,entry) or len(entry.get('budget_windows',[]))>=MAX_WINDOWS-1:return False
    entry.setdefault('budget_windows',[]).append({'attempt_start':entry.get('budget_window_attempt_start',entry.get('policy_attempt_start',0)),'attempt_end':len(entry.get('attempts',[])),'usage':window_usage(entry)[0]})
    entry['budget_window_attempt_start']=len(entry.get('attempts',[]));entry['state']='in_progress';entry.pop('blocker',None)
    return True

def migrate(state):
    if state.get('execution_policy_version')==2:return
    for key,entry in state.get('tasks',{}).items():
        entry['policy_attempt_start']=len(entry.get('attempts',[]));entry.pop('session_id',None);entry.pop('session_route',None)
        if key in ('shared-studio-sdk','native-workspace','scenario-runtime-semantics','complete-product-acceptance'):
            entry['previous_acceptance_state']=entry.get('state');entry['state']='pending';entry['blocker']='Native acceptance revalidation required'
        entry['incomplete_batches']=0;entry['consecutive_failures']=0;entry['timeouts']=0
    state['execution_policy_version']=2

def snapshot(root,cache=None):
    root=Path(root);raw=subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],cwd=root)
    result={};updated={}
    for name in set(raw.decode('utf-8','surrogateescape').split('\0'))- {''}:
        p=root/name
        try:info=p.lstat()
        except FileNotFoundError:
            result[name]='missing'
            continue
        signature=(info.st_dev,info.st_ino,info.st_mode,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        previous=cache.get(name) if cache is not None else None
        if previous and previous[0]==signature:fingerprint=previous[1]
        elif stat.S_ISLNK(info.st_mode):fingerprint='symlink:'+str(p.readlink())
        elif stat.S_ISREG(info.st_mode):
            with p.open('rb') as f:fingerprint=hashlib.sha256(f.read()).hexdigest()
        else:fingerprint='missing'
        result[name]=fingerprint
        updated[name]=(signature,fingerprint)
    if cache is not None:
        cache.clear()
        cache.update(updated)
    return result

def violations(task,before,after):
    allowed=[*task.get('allowed_paths',[]),'.development/HANDOFF.md']
    protected=('tools/dev_*','tools/execution_policy.py','tools/model_routing.py','tools/development-*','tools/native_release_gates.py','tools/native_visual_check.py','design/reference/*','AGENTS.md','docs/PARANODE_*','Develop-ParanodE.ps1')
    return sorted(p for p in before.keys()|after.keys() if before.get(p)!=after.get(p) and (any(fnmatch.fnmatchcase(p,x) for x in protected) or (p.startswith('tests/') and p in before) or not any(fnmatch.fnmatchcase(p,x) for x in allowed)))

def instructions(task,entry):
    return '\nBudget (uncached input, output, seconds, total input): '+str(budget(task))+'\nAllowed paths: '+str(task.get('allowed_paths',[]))+'\nDo not modify existing acceptance tests. Previous blocker: '+str(entry.get('blocker',''))[:500]+'\nResume only the unfinished next action; do not reread unchanged files or redo passing implementation/checks. Last report: '+str(entry.get('last_report',{}))[:1800]+'\nPrevious summary: '+str(entry.get('summary',''))[:800]



def token_breakdown(usage):
    if not usage:return None
    total=usage.get('input_tokens',0);cached=usage.get('cached_input_tokens',0)
    return {'cached_input_tokens':cached,'uncached_input_tokens':max(0,total-cached),
            'output_tokens':usage.get('output_tokens',0),'reasoning_output_tokens':usage.get('reasoning_output_tokens',0)}
