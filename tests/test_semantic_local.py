"""Opt-in real local encoder smoke tests; never downloads or reads private memory."""
import os,json,socket,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.store import Store,BrainError
from second_brain.memory import Memory

@unittest.skipUnless(os.environ.get('SB_TEST_MODEL_INSTANCE'), 'Requires prepared public model; no implicit download')
class RealLocalEncoder(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store.create(Path(self.tmp.name)/'brain');self.addCleanup(self.store.close)
        source=Store(os.environ['SB_TEST_MODEL_INSTANCE']);config=source.local('semantic_config');source.close()
        self.store.local('semantic_config',config);self.store.local('semantic_enabled',True)
        self.memory=Memory(self.store)

    def test_mixed_lengths_encode_offline(self):
        with patch.object(socket,'create_connection',side_effect=AssertionError('Network forbidden')):
            encoder=self.memory.semantic.encoder()
            vectors=encoder.encode(['Breve.','Una frase bastante más extensa con varios detalles diferentes.'])
        self.assertEqual(len(vectors),2)
        self.assertEqual(len(vectors[0]),self.memory.semantic.config()['dimensions'])

    def test_long_text_is_segmented_without_loss(self):
        text=('La autonomía necesita responsabilidad compartida. '*400)
        self.store.put('note/long','note',{'title':'Equipos','body':text,'scope':['test'],'status':'current'},[])
        chunks=list(self.memory.semantic.segments(self.store.get('note/long'),self.memory.semantic.encoder()))
        body=[c for c in chunks if c[0]=='body'];self.assertEqual(body[0][1],0);self.assertEqual(body[-1][2],len(text))
        self.assertTrue(all(self.memory.semantic.encoder().tokens(c[3])<=self.memory.semantic.encoder().token_limit for c in chunks))
        self.assertTrue(all(a[2]>=b[1] for a,b in zip(body,body[1:])))

    def test_long_query_degrades_explicitly(self):
        query='concepto '*1000
        out=self.memory.search([query],strategy='hybrid')
        self.assertTrue(out['degraded']);self.assertEqual(out['strategy'],'lexical')
        with self.assertRaises(BrainError):self.memory.search([query],strategy='semantic')

    def test_real_index_and_readable_provenance(self):
        self.store.put('note/fear','note',{'title':'Parálisis','body':'La aversión al fracaso impide iniciar proyectos.','scope':['test'],'status':'current'},[])
        self.store.put('note/food','note',{'title':'Receta','body':'Hervir arroz en agua.','scope':['test'],'status':'current'},[])
        with patch.object(socket,'create_connection',side_effect=AssertionError('Network forbidden')):
            self.memory.semantic.index()
            out=self.memory.search(['miedo a equivocarme'],strategy='semantic')
        self.assertEqual(out['cards'][0]['entity'],'note/fear')
        c=out['cards'][0];p=c['passage'];event=self.store.get(c['entity'],c['revision'])
        self.assertEqual(c['excerpt'],event['payload'][p['field']][p['offset']:p['end']][:600])
