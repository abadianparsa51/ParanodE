import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from engine import storage,project_core
from engine.project import new_project
class NativeIPCTests(unittest.TestCase):
 def test_actual_process_without_http_preserves_revisions(self):
  with tempfile.TemporaryDirectory() as folder:
   with storage.database(Path(folder)) as db:project_core.ProjectRepository(db).commit('native-project',0,project_core.from_legacy(new_project()),{},'NativeAcceptance')
   requests=[{'id':1,'method':'snapshot','params':{'project_id':'native-project'}},{'id':2,'method':'command','params':{'project_id':'native-project','request':{'expected_revision':1,'command':'RenameProject','arguments':{'name':'Native PEE'}}}},{'id':3,'method':'command','params':{'project_id':'native-project','request':{'expected_revision':1,'command':'RenameProject','arguments':{'name':'Stale'}}}},{'id':4,'method':'firmware','params':{'project_id':'native-project','expected_revision':2}}]
   run=subprocess.run([sys.executable,'-m','engine.native_ipc','--data',folder],input='\n'.join(json.dumps(r) for r in requests)+'\n',capture_output=True,text=True,timeout=30)
   self.assertEqual(run.returncode,0,run.stderr);responses=[json.loads(line) for line in run.stdout.splitlines()]
   self.assertEqual(responses[0]['result']['revision'],1);self.assertEqual(responses[1]['result']['model']['metadata']['name'],'Native PEE');self.assertEqual(responses[2]['error']['code'],'conflict');self.assertEqual(responses[3]['result']['revision'],2);self.assertIn('void setup()',responses[3]['result']['evidence']['source'])
 def test_simulation_provenance_conflict_and_invalid_input(self):
  with tempfile.TemporaryDirectory() as folder:
   with storage.database(Path(folder)) as db:project_core.ProjectRepository(db).commit('scenario-native',0,project_core.from_legacy(new_project('proximity-led')),{},'NativeScenarioAcceptance')
   base={'project_id':'scenario-native','expected_revision':1,'duration':1000,'inputs':[{'at':0,'sensor':'hc-sr04','value':20}]}
   requests=[{'id':1,'method':'simulate','params':base},{'id':2,'method':'simulate','params':{**base,'expected_revision':0}},{'id':3,'method':'simulate','params':{**base,'inputs':[{'at':0,'sensor':'hc-sr04','value':-1}]}}]
   run=subprocess.run([sys.executable,'-m','engine.native_ipc','--data',folder],input='\n'.join(json.dumps(r) for r in requests)+'\n',capture_output=True,text=True,timeout=30)
   self.assertEqual(run.returncode,0,run.stderr);responses=[json.loads(line) for line in run.stdout.splitlines()]
   result=responses[0]['result'];self.assertEqual(result['revision'],1);self.assertEqual(result['kind'],'simulation');self.assertTrue(any(row['outputs'].get('led')==1 for row in result['evidence']['trace']))
   self.assertEqual(responses[1]['error']['code'],'conflict');self.assertEqual(responses[2]['error']['code'],'invalid_request')
 def test_oversize_fails_closed(self):
  with tempfile.TemporaryDirectory() as folder:
   run=subprocess.run([sys.executable,'-m','engine.native_ipc','--data',folder],input='x'*100001,capture_output=True,text=True,timeout=10)
   self.assertEqual(run.returncode,2);self.assertEqual(json.loads(run.stdout)['error']['code'],'message_too_large')
if __name__=='__main__':unittest.main()
