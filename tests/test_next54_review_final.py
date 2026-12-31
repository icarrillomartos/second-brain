"""Independent acceptance-gate probes; synthetic reports are never release evidence."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from second_brain.api import Brain
from second_brain.release_evidence import DECISIONS, check_next54, runtime_fingerprint, valid_soak_duration
from second_brain.store import Store

class FinalIndependentReview(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='sb-final-review-')
        self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def fixture_report(self):
        # An artificial checker input, NOT an assertion that any observation ran.
        (self.root/'second_brain').mkdir()
        (self.root/'second_brain'/'fixture.py').write_text('# fictional runtime\n')
        (self.root/'docs/requirements').mkdir(parents=True)
        (self.root/'fixture.txt').write_text('Synthetic gate fixture; no real observation\n')
        fingerprint=runtime_fingerprint(self.root)[0]
        evidence={'path':'fixture.txt','sha256':hashlib.sha256((self.root/'fixture.txt').read_bytes()).hexdigest()}
        state={'runtime_sha256':fingerprint,'requirements':[{'id':i,'status':'verified','evidence':[evidence]} for i in DECISIONS],
               'soak':{'status':'passed','runtime_sha256':fingerprint,'started_at':'2026-01-01T00:00:00+00:00','finished_at':'2026-01-03T00:00:00+00:00','observed_seconds':172800,'samples':2881,'failures':[]}}
        for name in ('quality_comparison','native_clients','upgrade_restore','platforms'):
            state[name]={'status':'passed','runtime_sha256':fingerprint}
        return state
    def check(self,state):
        (self.root/'docs/requirements/next54-status.json').write_text(json.dumps(state))
        return check_next54(self.root)
    def test_release_rejects_missing_raw_observation_evidence(self):
        self.assertFalse(self.check(self.fixture_report())['passed'], 'A summary without soak samples or native/quality observation files passed')
    def test_release_rejects_nonfinite_observed_seconds(self):
        state=self.fixture_report();state['soak']['observed_seconds']=float('nan')
        self.assertFalse(valid_soak_duration(state['soak']))
        for value in (float('inf'), -1, True, '172800'):
            state['soak']['observed_seconds'] = value
            self.assertFalse(valid_soak_duration(state['soak']), repr(value))
        self.assertFalse(self.check(state)['passed'], 'NaN is not 48 hours of measured duration')
    def test_fingerprint_detects_soak_observer_changes(self):
        (self.root/'scripts').mkdir()
        observer=self.root/'scripts/soak-next54.py';observer.write_text('# original observer\n')
        before=runtime_fingerprint(self.root)[0]
        observer.write_text('# materially different observer\n')
        self.assertNotEqual(before,runtime_fingerprint(self.root)[0], 'The resumed soak must notice an observer change')
    def test_handoff_available_in_public_work_surface(self):
        root=self.root/'instance';Store.create(root).close();b=Brain(root)
        try:self.assertIn('handoff',b.routes()['sync'], 'Internal prepare_handoff cannot be invoked through MCP/CLI operations')
        finally:b.store.close()

if __name__=='__main__':unittest.main(verbosity=2)
