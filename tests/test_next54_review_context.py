"""Independent adversarial tests: disposable fictional instances only."""
import copy
from contextlib import ExitStack
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.api import Brain, READ_OPERATIONS
from second_brain.memory import Memory
from second_brain.mcp import Server
from second_brain.store import Store, BrainError, canonical, digest

class IndependentContextReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sb-review-context-')
        self.root = Path(self.tmp.name)/'instance'
        s=Store.create(self.root)
        self.src=Memory(s).capture(title='fictional source',author='Fixture Human',role='user',scope=['fixture'],text='alpha '+('z'*10000)+' tail_exception')
        s.close()
        self.brains=[]
    def tearDown(self):
        for b in self.brains: b.store.close()
        self.tmp.cleanup()
    def brain(self,ro=False):
        b=Brain(self.root,readonly=ro);self.brains.append(b);return b
    def disk(self):
        return {str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()}
    def fork(self,b,event):
        doc={k:copy.deepcopy(v) for k,v in event.items() if k!='id'}
        doc['parents']=[];doc['device']='fictional-independent-device'
        doc['payload']['title']=doc['payload'].get('title','fixture')+' branch'
        fork={'id':digest(canonical(doc)),**doc}
        b.store.import_events([fork]);return b.store.heads(event['entity'])
    def test_readonly_lifecycle_preserves_memory_and_durable_files(self):
        # The former physical-zero assertion failed because SQLite creates WAL
        # coordination sidecars even for mode=ro. See docs/next54-readonly.md.
        # Inventory includes the separate originals vault, not just the DB root.
        def inventory():
            return {p.relative_to(self.tmp.name).as_posix(): (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
                    for p in Path(self.tmp.name).rglob('*') if p.is_file()}
        before=inventory()
        with ExitStack() as sentinels:
            for target in ('socket.socket.connect', 'socket.socket.connect_ex',
                           'second_brain.sync.Sync.run',
                           'second_brain.coordinator.SyncCoordinator.request',
                           'second_brain.memory.Memory.capture',
                           'second_brain.semantic.Semantic.maintain',
                           'second_brain.semantic.Semantic.prepare',
                           'second_brain.semantic.Semantic.index'):
                sentinels.enter_context(patch(target, side_effect=AssertionError('readonly invoked '+target)))
            b=self.brain(True);server=Server(b)
            self.assertEqual(b.store.db.execute('PRAGMA query_only').fetchone()[0],1)
            sql_before=list(b.store.db.iterdump())
            statements=[];b.store.db.set_trace_callback(statements.append)
            server.handle({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'clientInfo':{'name':'fiction'}}})
            b.call('context','begin',{})
            for group,op,args in [('context','get',{'entity':self.src['entity']}),('memory','read',{'entity':self.src['entity']}),('memory','brief',{'request':'alpha','scope':'fixture'}),('memory','original',{'source':self.src['entity']}),('memory','semantic_status',{}),('context','doctor',{})]:
                b.call(group,op,args)
            b.store.db.set_trace_callback(None)
            self.assertEqual(sql_before,list(b.store.db.iterdump()))
            self.assertEqual(b.store.db.total_changes,0)
            forbidden={'INSERT','UPDATE','DELETE','REPLACE','CREATE','DROP','ALTER','VACUUM','REINDEX','ATTACH','DETACH'}
            self.assertFalse([q for q in statements if q.strip().split()[0].upper() in forbidden])
            b.store.close();self.brains.remove(b)
        after=inventory()
        # Only the exact SQLite coordination file may differ. Never ignore WAL
        # content: a newly-created WAL must be empty; existing WAL must be exact.
        shm='instance/state.sqlite3-shm';wal='instance/state.sqlite3-wal'
        self.assertEqual({k:v for k,v in before.items() if k not in {shm,wal}},
                         {k:v for k,v in after.items() if k not in {shm,wal}})
        if wal in before:
            self.assertEqual(before[wal],after.get(wal))
        elif wal in after:
            self.assertEqual(after[wal],(0,hashlib.sha256(b'').hexdigest()))
    def test_readonly_does_not_change_live_wal_bytes(self):
        writer=self.brain()
        event=writer.memory.capture(title='live WAL',author='fixture',role='external',scope=['fixture'],text='committed bytes')
        wal=self.root/'state.sqlite3-wal'
        before=wal.read_bytes()
        self.assertTrue(before)
        reader=self.brain(True)
        self.assertEqual(reader.call('context','get',{'entity':event['entity']})['id'],event['id'])
        reader.store.close();self.brains.remove(reader)
        self.assertEqual(before,wal.read_bytes())
    def test_all_unadvertised_mutators_denied_before_dispatch(self):
        b=self.brain(True);before=list(b.store.db.iterdump())
        operations={'context':'onboard resolve export lease release','memory':'capture extracted note elaborate semantic_prepare semantic_index semantic_rebuild semantic_configure extraction_configure','work':'respond create contextualize approve amend checkpoint artifact review seal deliver tidy scratch feedback review_batch close','sync':'configure run','learning':'preference preference_v2 capability capability_export capability_import','usage':'record choose plan native_configure native_run'}
        for group,ops in operations.items():
            for op in ops.split():
                with self.subTest(group=group,op=op):
                    with self.assertRaises(BrainError) as caught: b.call(group,op,{})
                    self.assertEqual('read_only',caught.exception.code)
        self.assertEqual(before,list(b.store.db.iterdump()))
    def test_read_many_budget_actual_serialized_response(self):
        b=self.brain()
        for budget in [512,700,1000,2000,12000]:
            with self.subTest(budget=budget):
                result=b.memory.read_many([{'entity':self.src['entity']}],budget)
                self.assertLessEqual(len(canonical(result).decode()),budget)
                self.assertEqual(result['chars'],len(canonical(result).decode()))
    def test_read_many_reassembles_every_tail_exactly(self):
        b=self.brain();pending=[{'entity':self.src['entity']}];chunks=[]
        for _ in range(100):
            if not pending:break
            result=b.memory.read_many(pending,2000)
            self.assertTrue(result['passages'],'cursor made no progress')
            for p in result['passages']:
                self.assertEqual(p['offset'],sum(map(len,chunks)));chunks.append(p['text'])
            pending=result['continuation']
        self.assertFalse(pending)
        self.assertEqual(self.src['payload']['text'],''.join(chunks))
    def test_zero_budget_progress_does_not_drop_reference_cursor(self):
        b=self.brain();requests=[{'entity':self.src['entity'],'revision':self.src['id'],'offset':n} for n in range(50)]
        result=b.memory.read_many(requests,512)
        self.assertTrue(result['continuation'] or result.get('retry_requests') or result.get('error'), 'all requests lost from cursor')
    def test_readonly_compound_reads_same_snapshot(self):
        b=self.brain(True);writer=self.brain();b.call('context','begin',{})
        original=b.memory.read;count=0
        def intervening(*args,**kwargs):
            nonlocal count
            result=original(*args,**kwargs);count+=1
            if count==1:
                payload=copy.deepcopy(self.src['payload']);payload['text']='replacement'
                writer.store.put(self.src['entity'],'source',payload,self.src['id'])
            return result
        with patch.object(b.memory,'read',side_effect=intervening):
            result=b.call('memory','read_many',{'requests':[{'entity':self.src['entity']},{'entity':self.src['entity']}], 'budget_chars':64000})
        self.assertEqual(len(result['passages']),2)
        self.assertTrue(all(x['revision']==self.src['id'] for x in result['passages']))
    def test_readonly_sees_committed_events_still_in_wal(self):
        writer=self.brain()
        event=writer.memory.capture(title='wal fixture',author='fixture',role='external',scope=['fixture'],text='committed in live writer WAL')
        self.assertTrue((self.root/'state.sqlite3-wal').stat().st_size>0)
        reader=self.brain(True)
        result=reader.call('context','get',{'entity':event['entity']})
        self.assertEqual(result['id'],event['id'])
    def test_four_real_process_sessions_track_only_their_own_reads(self):
        b=self.brain();refs=[]
        for i in range(4):refs.append(b.memory.capture(title=str(i),author='fixture',role='external',scope=['fixture'],text=str(i))['entity'])
        code="from second_brain.api import Brain;import json,sys;b=Brain(sys.argv[1]);b.call('context','begin',{'query':sys.argv[3]});b.call('memory','read',{'entity':sys.argv[2]});print(json.dumps(b.session));b.store.close()"
        ps=[subprocess.Popen([sys.executable,'-c',code,str(self.root),ref,str(i)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for i,ref in enumerate(refs)]
        sessions=[]
        for p in ps:
            out,err=p.communicate(timeout=30);self.assertEqual(p.returncode,0,err);sessions.append(json.loads(out))
        self.assertEqual(len({s['id'] for s in sessions}),4)
        self.assertEqual(len({s['holder'] for s in sessions}),4)
        for s,ref in zip(sessions,refs):
            self.assertEqual([x[0] for x in s['reads']],[ref]);self.assertEqual(b.store.local('session:'+s['id']),s)
    def signal(self,b):
        return b.store.put('signal/fixture','signal',{'title':'fixture','origin':'user','quote':'use fewer words','scope':['fixture'],'job':'job/one'})
    def candidate(self,b):
        signal=self.signal(b)
        return b.memory.learn_v2('fixture','shorter',['fixture'],[signal['entity']],'human correction')
    def test_v2_inference_never_active_in_normal_writer(self):
        b=self.brain();signal=self.signal(b)
        with self.assertRaises(BrainError):b.memory.learn_v2('fixture','shorter',['fixture'],[signal['entity']],'human correction',status='active')
    def test_v2_application_never_crosses_job(self):
        b=self.brain();signal=self.signal(b)
        b.store.put('job/two','job',{'scope':['fixture'],'title':'fixture'})
        with self.assertRaises(BrainError):b.memory.learn_v2('fixture','shorter',['fixture'],[signal['entity']],'human correction',application={'job':'job/two','scope':['fixture'],'reason':'fixture'})
    def test_resolve_cannot_promote_inferred_v2_to_active(self):
        b=self.brain();e=self.candidate(b);heads=self.fork(b,e);payload=copy.deepcopy(e['payload']);payload['status']='active'
        with self.assertRaises(BrainError): b.resolve(e['entity'],heads,payload,'reconcile fixture')
    def test_resolve_cannot_move_v2_application_to_other_job(self):
        b=self.brain();e=self.candidate(b);heads=self.fork(b,e);payload=copy.deepcopy(e['payload'])
        payload['application']={'job':'job/nonexistent','scope':['global'],'reason':'fixture','reversible':True}
        with self.assertRaises(BrainError): b.resolve(e['entity'],heads,payload,'reconcile fixture')
    def test_resolve_cannot_turn_source_data_into_authenticated_permission(self):
        b=self.brain();heads=self.fork(b,self.src);payload=copy.deepcopy(self.src['payload'])
        payload['origin'].update(authority='permission',event_verification='authenticated')
        with self.assertRaises(BrainError): b.resolve(self.src['entity'],heads,payload,'reconcile fixture')
    def test_direct_read_tracks_exact_excerpt(self):
        b=self.brain();b.call('context','begin',{})
        b.call('memory','read',{'entity':self.src['entity'],'offset':4000,'max_chars':17})
        self.assertTrue(any(f['entity']==self.src['entity'] and f['offset']==4000 and f['end']==4017 and not f['complete'] for f in b.session['read_fragments']))
    def test_get_tracks_only_served_excerpt(self):
        b=self.brain();b.call('context','begin',{})
        result=b.call('context','get',{'entity':self.src['entity']})
        self.assertFalse(result['view']['full_event'])
        self.assertTrue(any(f['entity']==self.src['entity'] and f['offset']==0 and f['end']==4000 and not f['complete'] for f in b.session['read_fragments']))
    def test_capability_resolve_rejects_invalid_attachment_names(self):
        b=self.brain();e=b.capability('fixture','safe procedure',['fixture'],[],attachments=[{'name':'safe.txt','text':'fixture'}])
        heads=self.fork(b,e);payload=copy.deepcopy(e['payload'])
        payload['attachments']['../escape.txt']=payload['attachments'].pop('safe.txt')
        with self.assertRaises(BrainError):b.resolve(e['entity'],heads,payload,'reconcile fixture')
    def test_resolve_supplies_entity_to_shared_validator(self):
        b=self.brain();heads=self.fork(b,self.src)
        with patch('second_brain.validators.validate_payload',return_value=True) as validator:
            b.resolve(self.src['entity'],heads,self.src['payload'],'reconcile fixture')
        self.assertEqual(validator.call_args.kwargs.get('entity'),self.src['entity'])

if __name__=='__main__':unittest.main()
