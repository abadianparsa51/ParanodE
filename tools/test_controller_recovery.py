"""Offline unit tests; run from repository root with python -m unittest discover -s tools -p test_controller_recovery.py."""
import unittest,tempfile,json,sys,os
from pathlib import Path
from unittest.mock import patch
from tools import dev_controller as c,model_routing as m

class RecoveryTests(unittest.TestCase):
    def test_invalid_json_has_path(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';p.touch()
            with self.assertRaisesRegex(ValueError,'state.json'):c.read(p)
    def test_missing_json_default(self):
        with tempfile.TemporaryDirectory() as d:self.assertEqual(c.read(Path(d)/'missing',{}),{})
    def test_credit_event(self):
        self.assertIsNotNone(c.limit_event({'type':'error','message':'Your workspace is out of credits. Add credits to continue.'}))
    def test_identity_mismatch_no_kill(self):
        with patch.object(c,'process_identity',return_value='new'),patch.object(c.subprocess,'run') as kill:
            self.assertTrue(c.terminate_recorded({'pid':12,'identity':'old'}));kill.assert_not_called()
    def test_stop_wait(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'stop';p.touch()
            with patch.object(c,'STOP',p):self.assertFalse(c.wait_until(c.time.time()+60))
    def test_affinity(self):
        inv={'models':{'gpt-6.2-sol':['medium'],'gpt-6.2-astra':['high']},'source':'test','account_fingerprint':'a'}
        prior={'model':'gpt-6.2-astra','reasoning_effort':'high','level':2,'tier':'engineering','source':'test','account_fingerprint':'a'}
        self.assertEqual(m.select({'routing':'engineering'},{'session_id':'x','session_route':prior},inv),prior)
    def test_no_fake_acceptance(self):
        self.assertIsNone(c.select_task([{'id':'b','depends':['a']}],{'a':{'state':'in_progress'}}))
    def test_model_escalation(self):
        entry={};self.assertTrue(m.escalate(entry,{'level':0}));self.assertEqual(entry['routing_level'],1)

if __name__=='__main__':unittest.main()
