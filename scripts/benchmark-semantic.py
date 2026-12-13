"""Offline reproducible synthetic evaluation; never reads a personal instance.

Run after preparing a public model: --model-instance PATH supplies only its model
path. Frozen 40 topics x two paraphrases, 20 exact IDs, 400 distractors, plus an
independent answerability holdout. Odd topics are held out; no model fitting.

Optional ``--answers answers.json`` evaluates a preserved answer trial. The file
must be a JSON list of objects with ``query`` and ``strategy`` matching a benchmark
case, ``abstained`` (boolean), ``supported`` (boolean or null), and nullable
non-negative integer ``input_tokens`` and ``output_tokens``. The ``supported``
value must come from external review; this script never infers it from retrieval
scores. No answers are generated or assumed when the option is omitted.
"""
import argparse,json,sys,tempfile,time,statistics,math,hashlib,platform
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from second_brain.store import Store
from second_brain.memory import Memory
from second_brain.evaluation import evaluate_answers, summarize_unanswerable
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--model-instance',required=True,help='Instancia que aporta solo la ruta del modelo semántico.')
p.add_argument('--output',required=True)
p.add_argument('--answers',help='Lista JSON opcional de respuestas de un ensayo real conservado; supported requiere revisión externa.')
a=p.parse_args()
source=Store(a.model_instance);config=source.local('semantic_config');source.close()
assert config,'Model must be prepared and indexed'
fixture=Path(__file__).resolve().parents[1]/'tests/fixtures/semantic_cases.json'
cases=json.loads(fixture.read_text(encoding='utf-8'));queries=[]
with tempfile.TemporaryDirectory() as directory:
 s=Store.create(Path(directory)/'brain');m=Memory(s)
 for i,(title,body,es,en) in enumerate(cases):
  s.put('note/topic-%03d'%i,'note',{'title':title,'body':body,'scope':['evaluation'],'status':'current','topics':[title]},[])
  for language,q in [('es',es),('en',en)]: queries.append({'id':'topic-%03d-%s'%(i,language),'group':'note/topic-%03d'%i,'query':q,'expected':'note/topic-%03d'%i,'type':'paraphrase','language':language,'split':'heldout' if i%2 else 'development','classification':'answerable'})
 for i in range(20):
  code='ZXQ-%04d'%(7380+i);entity='note/exact-%03d'%i
  s.put(entity,'note',{'title':code,'body':'El expediente '+code+' registra la entrega del lote '+str(i)+'.','scope':['evaluation'],'status':'current'},[])
  queries.append({'id':'exact-%03d'%i,'group':entity,'query':code,'expected':entity,'type':'exact','language':'es','split':'heldout','classification':'answerable'})
 holdout_path=fixture.parent/'semantic_holdout.json'
 holdout=json.loads(holdout_path.read_text(encoding='utf-8'))
 for item in holdout['queries']:
  if item['classification']=='answerable':
   queries.append({'id':item['id'],'group':item['expected'],'topic':item['topic'],'query':item['query'],'expected':item['expected'],'type':'paraphrase','language':'es','split':'independent','classification':'answerable'})
  else:
   queries.append({'id':item['id'],'group':item['id'],'query':item['query'],'expected':None,'type':'unanswerable','language':'es','split':'independent','classification':'unanswerable'})
 for i in range(400):
  s.put('note/distractor-%04d'%i,'note',{'title':'Registro de inventario '+str(i),'body':'El almacén contiene piezas cerámicas del lote '+str(i)+'. Recuento de cajas, color de embalaje y ubicación en estantería.','scope':['evaluation'],'status':'current'},[])
 # Prepare a fresh fixture index from only the local model path. Do not copy its
 # legacy generation/configuration into this new index.
 m.semantic.prepare(model_path=config['path'])
 t=time.perf_counter()
 while m.semantic.index(limit=256,max_chunks=1024)['build_pending']: pass
 index_seconds=time.perf_counter()-t
 effective_config=m.semantic.config()
 rows=[]
 for case in queries:
  for strategy in ['lexical','semantic','hybrid']:
   start=time.perf_counter();out=m.search([case['query']],strategy=strategy,limit=10,budget_chars=12000)
   elapsed=time.perf_counter()-start;ids=[c['entity'] for c in out['cards']]
   rank=ids.index(case['expected'])+1 if case['expected'] is not None and case['expected'] in ids else None
   row={**case,'strategy':strategy,'rank':rank,'seconds':elapsed,'chars':out['chars'],'returned':len(ids)}
   if case['classification']=='answerable':
    row.update({'recall_at_10':int(rank is not None), 'reciprocal_rank':1/rank if rank else 0,
                'ndcg_at_10':1/math.log2(rank+1) if rank else 0})
   else:
    row.update({'recall_at_10':None,'reciprocal_rank':None,'ndcg_at_10':None})
   rows.append(row)
 summary=[]
 for split in ['development','heldout','independent']:
  for kind in ['paraphrase','exact']:
   for strategy in ['lexical','semantic','hybrid']:
    group=[r for r in rows if r['split']==split and r['type']==kind and r['strategy']==strategy]
    if not group:continue
    latencies=sorted(r['seconds'] for r in group)
    summary.append({'split':split,'type':kind,'strategy':strategy,'n':len(group),
     'recall_at_10':statistics.mean(r['recall_at_10'] for r in group),
     'mrr':statistics.mean(r['reciprocal_rank'] for r in group),'ndcg_at_10':statistics.mean(r['ndcg_at_10'] for r in group),
     'p50_seconds':statistics.median(latencies),'p95_seconds':latencies[min(len(latencies)-1,int(len(latencies)*.95))],
     'mean_chars':statistics.mean(r['chars'] for r in group)})
 answer_rows=json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else None
 result={'corpus_entities':s.db.execute('SELECT count(*) FROM cards').fetchone()[0],'fixture_sha256':hashlib.sha256(fixture.read_bytes()).hexdigest(),
  'model':{k:v for k,v in effective_config.items() if k not in ['path']},'runtime':platform.python_version(),
  'index_seconds':index_seconds,'sqlite_main_bytes':(s.root/'state.sqlite3').stat().st_size,
  'sqlite_wal_bytes':(s.root/'state.sqlite3-wal').stat().st_size if (s.root/'state.sqlite3-wal').exists() else 0,
  'model_bytes':sum((Path(effective_config['path'])/name).stat().st_size for name in effective_config['files']),
  'holdout_sha256':hashlib.sha256(holdout_path.read_bytes()).hexdigest(),
  'scope':'synthetic; not personal memory; retrieval scores do not establish answer quality; literal baseline without agent query expansion',
  'summary':summary,'unanswerable_retrieval':summarize_unanswerable([r for r in rows if r['classification']=='unanswerable']),
  'answer_evaluation':evaluate_answers(rows,answer_rows),'queries':rows}
 Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'index_seconds':index_seconds,'summary':summary,'unanswerable_retrieval':result['unanswerable_retrieval'],'answer_evaluation':result['answer_evaluation']},ensure_ascii=False,indent=2))
 s.close()
