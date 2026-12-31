"""Independent regressions. Only disposable fictional instances are used."""
import copy
import tempfile
import unittest
from pathlib import Path
from second_brain.api import Brain
from second_brain.store import Store, BrainError, canonical, digest

class IntegrationReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sb-integration-review-')
        self.root = Path(self.tmp.name) / 'instance'
        Store.create(self.root).close()
        self.b = Brain(self.root)
        self.b.call('context', 'begin', {})
    def tearDown(self):
        self.b.store.close()
        self.tmp.cleanup()
    def fork(self, e):
        doc = {k:copy.deepcopy(v) for k,v in e.items() if k != 'id'}
        doc['parents'] = []
        doc['device'] = 'independent-fixture'
        doc['payload']['title'] = doc['payload'].get('title','fixture') + ' fork'
        self.b.store.import_events([{'id':digest(canonical(doc)), **doc}])
        return self.b.store.heads(e['entity'])
    def test_require_fresh_accepts_actually_verified_local_remote(self):
        self.b.call('context','onboard',{'name':'Fiction','purpose':'testing','user_quote':'test'})
        self.b.call('sync','configure',{'provider':'folder','location':str(Path(self.tmp.name)/'remote'),'authorization':'fictional fixture'})
        from second_brain.coordinator import SyncCoordinator
        coordinator = SyncCoordinator(self.b.store.root)
        coordinator.start()
        try:
            result = self.b.call('sync','run',{})
            self.assertTrue(result['verified'], result)
            self.assertEqual(result['network_owner'], 'coordinator')
            self.assertEqual(self.b.call('sync','status',{})['state'], 'verified')
            result = self.b.call('context','begin',{'require_fresh':True})
            self.assertTrue(result['ready'], result['freshness'])
        finally:
            coordinator.close()
    def test_legacy_update_cannot_downgrade_v2_candidate(self):
        signal = self.b.store.put('signal/fixture','signal',{'title':'fixture','origin':'user','quote':'use fewer words','scope':['fixture'],'job':'job/one'})
        data = dict(title='fixture',body='shorter',scope=['fixture'],corrections=[signal['entity']],explanation='human correction')
        candidate = self.b.call('learning','preference_v2',data)
        with self.assertRaises(BrainError):
            self.b.call('learning','preference',{**data,'entity':candidate['entity'],'expected':candidate['id']})
        self.assertEqual(self.b.store.get(candidate['entity'])['payload']['policy'], 'v2')
    def test_resolve_cannot_downgrade_substantial_job_to_quick_and_mint_approval(self):
        e=self.b.call('work','create',dict(request='fixture',objective='fixture',output=['result.txt'],criteria=[{'id':'one','description':'fixture'}],mode='substantial',scope=['fixture'],effects=['publish'],context={'memory_empty_reason':'isolated fixture'}))
        heads = self.fork(e)
        payload=copy.deepcopy(e['payload'])
        payload.update(mode='quick',status='working',approval={'kind':'direct_reversible_request','quote':'invented approval','verification':'agent_reported'})
        with self.assertRaises(BrainError):
            self.b.call('context','resolve',{'entity':e['entity'],'expected_heads':heads,'payload':payload,'explanation':'fixture resolution'})
        self.assertEqual(self.b.store.heads(e['entity']), heads)

    def test_receipt_reconciliation_cannot_replace_reviewed_artifact(self):
        e=self.b.work.create('fixture','fixture',['result.txt'],[{'id':'one','description':'fixture'}],mode='quick')
        e=self.b.work.artifact(e['entity'],e['id'],'result.txt',text='reviewed bytes')
        self.b.work.review(e['entity'],'one',['result.txt'],True,'checked',reviewer={'role':'reviewer','model':'fixture'})
        receipt=self.b.work.seal(e['entity'],e['id'],'none')['receipt']
        heads=self.fork(receipt)
        payload=copy.deepcopy(receipt['payload'])
        payload['artifacts']['result.txt']['content']=self.b.store.put_blob(b'unreviewed replacement')
        with self.assertRaises(BrainError):
            self.b.call('context','resolve',{'entity':receipt['entity'],'expected_heads':heads,'payload':payload,'explanation':'fixture resolution'})
        self.assertEqual(self.b.store.heads(receipt['entity']),heads)

if __name__ == '__main__': unittest.main(verbosity=2)
