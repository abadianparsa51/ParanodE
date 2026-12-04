"""Bounded native stdio IPC boundary over the existing PEE/UPM; no HTTP runtime."""
import argparse,json,subprocess,sys
from pathlib import Path
from dataclasses import asdict
from . import storage,pee,project_core,ide
from .metrics import resources
from .native_jobs import NativeJobs
from .native_instruments import capabilities as tool_capabilities
from .hdl_adapters import capabilities as hdl_capabilities
from .project import BOARDS,CATALOG,MODULES,validate,reconnect,firmware,simulate_project
MAX_MESSAGE=100_000

def with_scenario_channels(snapshot):
    model = snapshot['model']
    installed = {part['profile'] for part in model['hardware'].get('components', [])
                 if part['profile'] in MODULES}
    ids, profiles = resources(installed, MODULES, model['display'])
    channels = {
        group: [{'id': key, 'name': profiles[key]['name'], field: profiles[key][field]}
                for key in ids if profiles[key].get(field)]
        for group, field in [('sensors', 'metric'), ('actuators', 'action')]
    }
    return {**snapshot, 'scenario_channels': channels}

class NativeSession:
 def __init__(self,data):
  self.data=Path(data)
  self.jobs=NativeJobs(self.data)
 def dispatch(self,request):
  if not isinstance(request,dict) or set(request)!={'id','method','params'} or not isinstance(request['params'],dict):raise ValueError('IPC requires id, method and params.')
  method,args=request['method'],request['params']
  if method=='boardCatalog' and not args:
   return [{key:board[key] for key in ('id','name','chip','description','flash','pins')}
           for board in CATALOG['boards']]
  with storage.database(self.data) as db:
   engine=pee.EngineeringEngine(db,validate,reconnect,BOARDS,MODULES)
   if method=='circuitComponentCatalog' and not args:
    return {'primitives':[profile for profile in engine.registry.values() if profile['electrical_model']=='ideal-primitive'],
            'pins':{identity:list(profile['pins']) for identity,profile in engine.registry.items()}}
   if method=='createProject' and set(args)=={'name'}:
    db.execute('BEGIN IMMEDIATE')
    return with_scenario_channels(engine.create_project(args['name']))
   if method in ('packageCatalog','packageImport','packageChange','packagePermission','packageExecute'):
    from . import package_manager
    return package_manager.native(self.data,engine,method,args)
   if method in ('toolCapabilities','jobStatus') and set(args)=={'project_id'}:
    snapshot=engine.projects.get(args['project_id'])
    if method=='toolCapabilities':return tool_capabilities(snapshot.model['hardware']['board'])
    return self.jobs.status(snapshot.id)
   if method=='hdlCapabilities' and not args:
    return hdl_capabilities()
   if method in ('jobCancel','jobResult') and set(args)=={'project_id','id'}:
    snapshot=engine.projects.get(args['project_id'])
    if not isinstance(args['id'],str):raise ValueError('Choose a job or result identifier.')
    if method=='jobCancel':return self.jobs.request_cancel(snapshot.id,args['id'])
    result=engine.result(snapshot.id,args['id'])
    draft_revision=result['evidence'].get('source_revision')
    if draft_revision is not None and ide.snapshot(db,snapshot.id)['revision']!=draft_revision:
     result['stale']=True
    return result
   if method=='jobStart' and set(args)=={'project_id','expected_revision','operation','arguments'}:
    snapshot=engine.projects.get(args['project_id'])
    if type(args['expected_revision']) is not int or snapshot.revision!=args['expected_revision']:
     raise project_core.Conflict('Project revision changed; reload before engineering execution.')
    return self.jobs.start(engine,snapshot,args['operation'],args['arguments'])
   if method=='projects':
    if args:raise ValueError('projects accepts no parameters.')
    return [with_scenario_channels(engine.snapshot(row[0])) for row in db.execute('SELECT id FROM engineering_projects ORDER BY id')]
   if method=='capabilities' and not args:
    return {'sensors':[{'id':key,'name':module['name'],'metric':module['metric']} for key,module in MODULES.items() if module.get('metric')],
            'actuators':[{'id':key,'name':module['name'],'action':module['action']} for key,module in MODULES.items() if module.get('action')]}
   if method=='simulate' and set(args)=={'project_id','expected_revision','duration','inputs'}:
    db.execute('BEGIN IMMEDIATE')
    snapshot=engine.projects.get(args['project_id'])
    if type(args['expected_revision']) is not int or snapshot.revision!=args['expected_revision']:raise project_core.Conflict('Project revision changed; reload before simulation.')
    evidence=simulate_project(engine.projection(snapshot),args['duration'],args['inputs'])
    return engine.record_result(snapshot.id,snapshot.revision,snapshot.semantic_hash,'simulation',evidence)
   if method=='snapshot' and set(args)=={'project_id'}:return with_scenario_channels(engine.snapshot(args['project_id']))
   if method=='tool' and set(args)=={'project_id','expected_revision','operation','arguments'}:
    snapshot=engine.projects.get(args['project_id'])
    if type(args['expected_revision']) is not int or snapshot.revision!=args['expected_revision']:
     raise project_core.Conflict('Project revision changed; reload before engineering execution.')
    if not isinstance(args['operation'],str) or not isinstance(args['arguments'],dict):
     raise ValueError('Engineering tools require an operation and typed arguments.')
    kind,evidence=engine.tool_evidence(snapshot,args['operation'],args['arguments'])
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    return engine.record_result(snapshot.id,snapshot.revision,snapshot.semantic_hash,kind,evidence)
   if method=='command' and set(args)=={'project_id','request'}:
    db.execute('BEGIN IMMEDIATE');return with_scenario_channels(engine.command(args['project_id'],args['request']))
   if method=='events' and set(args)=={'project_id','after'}:
    if type(args['after']) is not int or args['after']<0:raise ValueError('Invalid event cursor.')
    return engine.projects.events(args['project_id'],args['after'])
   if method in ('validate','firmware','circuit') and set(args)=={'project_id','expected_revision'}:
    snapshot=engine.projects.get(args['project_id'])
    if type(args['expected_revision']) is not int or snapshot.revision!=args['expected_revision']:raise project_core.Conflict('Project revision changed; reload before engineering execution.')
    if method=='circuit':
     kind,evidence=engine.tool_evidence(snapshot,'circuit',{})
     return engine.record_result(snapshot.id,snapshot.revision,snapshot.semantic_hash,kind,evidence)
    project=engine.projection(snapshot)
    evidence=validate(project) if method=='validate' else firmware(project)
    return engine.record_result(snapshot.id,snapshot.revision,snapshot.semantic_hash,'validation' if method=='validate' else 'firmware',evidence)
   raise ValueError('Unknown native method or invalid parameters.')
 def handle(self,request):
  identifier=request.get('id') if isinstance(request,dict) else None
  try:return {'id':identifier,'result':self.dispatch(request)}
  except (ValueError,FileNotFoundError) as error:return {'id':identifier,'error':{'code':'conflict' if isinstance(error,project_core.Conflict) else 'invalid_request','message':str(error)}}
  except (RuntimeError,OSError,subprocess.SubprocessError) as error:return {'id':identifier,'error':{'code':'engineering_failed','message':str(error)}}
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--data',required=True,type=Path);args=parser.parse_args();session=NativeSession(args.data)
 while True:
  line=sys.stdin.buffer.readline(MAX_MESSAGE+1)
  if not line:
   session.jobs.shutdown()
   return
  if len(line)>MAX_MESSAGE:
   print(json.dumps({'id':None,'error':{'code':'message_too_large','message':'Native IPC message exceeds 100000 bytes.'}}),flush=True);raise SystemExit(2)
  try:response=session.handle(json.loads(line))
  except (ValueError,UnicodeError):response={'id':None,'error':{'code':'invalid_json','message':'Malformed IPC JSON.'}}
  print(json.dumps(response,ensure_ascii=True,allow_nan=False),flush=True)
if __name__=='__main__':main()
