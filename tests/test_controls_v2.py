import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import server
from engine.project import new_project, validate, firmware, simulate_project, ADC_PINS

class ExpandedControlsTests(unittest.TestCase):
    def project(self):
        p=new_project();p['modules']=['switch-spst','rocker-spdt','pec11r-4215f-s0024','joystick-dual10k','tactile-button','led']
        p['rules']=[{'source':'pec11r-4215f-s0024.delta','op':'gte','threshold':1,'target':'led','value':1,'holdMs':0}]
        return p
    def test_controls_use_existing_allocation_channels_and_guards(self):
        p=self.project();checks=validate(p);self.assertEqual(checks['errors'],[]);self.assertFalse(checks['deployable'])
        p['confirmations']=[item['key'] for item in checks['confirmations']];self.assertTrue(validate(p)['deployable'])
        pins=[w['gpio'] for w in checks['connections'] if w.get('module')=='joystick-dual10k' and w.get('mode')=='adc']
        self.assertEqual(len(set(pins)),2);self.assertTrue(set(pins)<=set(ADC_PINS[p['board']]))
        source=firmware(p)['source'];self.assertNotIn('#include "../../button-events.inc"',source)
        self.assertIn('read_triple_press',source)
        trace=simulate_project(p,400,[{'at':0,'sensor':'pec11r-4215f-s0024.delta','value':2},{'at':201,'sensor':'pec11r-4215f-s0024.delta','value':0}])['trace']
        self.assertEqual(trace[1]['outputs']['led'],1);self.assertIsNone(trace[-1]['outputs']['led'])
        p['hardwareSettings']={'joystick-dual10k':{'xCentre':1,'xMin':10}}
        self.assertTrue(any('must be below' in e for e in validate(p)['errors']))
    def reset(self, same_boot=False, ack=True, identity=True):
        p=new_project('proximity-led');generated=firmware(p);state=f"READY {generated['topology']} {generated['revision']}"
        job={'id':'reset-test','state':'running','stage':'validate','log':[]};port={'path':'TEST','serial':None,'expected_device':'a'*12};boots=0
        def exchange(entry,attempts,command,expected,device_id=None):
            nonlocal boots
            if command=='HELLO':return state,'TEST'
            if command=='WHO':return 'DEVICE '+('a'*12 if identity else 'b'*12),'TEST'
            if command=='BOOT':
                boots+=1
                return ('BOOT 12345678' if boots==1 or same_boot else 'BOOT 87654321'),'TEST'
            if command.startswith('RESET '):return ('RESET-ACK '+command.split()[-1] if ack else None),'TEST'
            self.fail('Unexpected command '+command)
        with tempfile.TemporaryDirectory() as directory,patch.object(server,'DATA',Path(directory)),patch.object(server,'job',job),patch.object(server,'stop_monitor'),patch.object(server,'persist_last_job'),patch.object(server,'exchange',side_effect=exchange),patch.object(server,'run_platformio') as compiler:
            server.run_job('reset',p,port,job['id']);compiler.assert_not_called()
            with server.database() as db:inventory=server.devices.inventory(db)
        return job,inventory
    def test_reset_verifies_changed_boot_identity_revision_and_records_attempt(self):
        job,inventory=self.reset();self.assertEqual(job['state'],'complete');self.assertIn('boot token changed',job['log'][-1])
        self.assertEqual(inventory['devices'][0]['attempts'][0]['state'],'verified')
    def test_reset_refuses_unchanged_boot_missing_ack_or_wrong_identity(self):
        for args in [{'same_boot':True},{'ack':False},{'identity':False}]:
            with self.subTest(args=args):self.assertEqual(self.reset(**args)[0]['state'],'failed')
    def test_reset_requires_explicit_confirmation_and_valid_device_identity(self):
        p=new_project('proximity-led');p['confirmations']=[g['key'] for g in validate(p)['confirmations']]
        with patch.object(server,'selected_port',return_value={'path':'TEST','serial':None}):
            for extra in [{},{'confirmed':True,'device_id':None},{'confirmed':False,'device_id':'a'*12}]:
                with self.assertRaisesRegex(ValueError,'Confirm the device identity'):
                    server.start_job({'project':p,'action':'reset','port':'TEST',**extra})
