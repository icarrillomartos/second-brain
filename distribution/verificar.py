#!/usr/bin/env python3
"""Prueba local, sintética y temporal del runtime instalado. No toca instancias existentes.
Ejecutar con el Python del entorno instalado: python verificar-instalacion.py --version 5.3.0
"""
import argparse,json,os,queue,threading,subprocess,sys,tempfile
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--version',default='5.3.0')
args=parser.parse_args()
with tempfile.TemporaryDirectory(prefix='second-brain-verificacion-') as folder:
    base=Path(folder);root=base/'instancia';vault=base/'originales'
    def cli(*parts):
        r=subprocess.run([sys.executable,'-m','second_brain','--root',str(root),*map(str,parts)],capture_output=True,text=True,encoding="utf-8",timeout=45)
        if r.returncode:raise RuntimeError('No se pudo ejecutar '+str(parts[0])+': '+r.stderr[-1800:])
        return json.loads(r.stdout)
    cli('init','--vault',vault)
    cli('setup','--client','both')
    cfg=json.loads((root/'.mcp.json').read_text(encoding="utf-8"))['mcpServers']['second_brain']
    env=os.environ.copy();env.update(cfg.get('env',{}))
    with (base/'servidor.log').open('w+') as log:
        proc=subprocess.Popen([cfg['command'],*cfg['args']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,encoding="utf-8",env=env)
        incoming = queue.Queue()
        def read_lines():
            for line in proc.stdout:
                incoming.put(line)
            incoming.put(None)
        threading.Thread(target=read_lines, daemon=True).start()
        serial=0
        def request(method,params=None):
            global serial
            serial+=1
            req={'jsonrpc':'2.0','id':serial,'method':method}
            if params is not None:req['params']=params
            proc.stdin.write(json.dumps(req,ensure_ascii=False)+'\n');proc.stdin.flush()
            try: line=incoming.get(timeout=45)
            except queue.Empty: raise TimeoutError('El servidor no respondió en 45 segundos')
            if not line:raise RuntimeError('El servidor cerró el transporte MCP')
            reply=json.loads(line)
            if 'error' in reply:raise RuntimeError(str(reply['error']))
            return reply['result']
        def call(group,operation,data):
            result=request('tools/call',{'name':'sb_'+group,'arguments':{'operation':operation,'data':data}})
            if result.get('isError'):raise RuntimeError(str(result['content']))
            return json.loads(result['content'][0]['text'])
        try:
            hello=request('initialize',{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'verificacion-local','version':'1'}})
            assert hello['serverInfo']['version']==args.version,hello
            names={t['name'] for t in request('tools/list')['tools']}
            assert names=={'sb_context','sb_memory','sb_work','sb_sync','sb_learning','sb_usage'},names
            assert call('context','begin',{}).get('ready') is True
            source=call('memory','capture',{'title':'Dato ficticio de instalación','author':'Prueba sintética','role':'external','scope':['verificacion'],'text':'El ensayo utiliza un paquete azul.'})
            call('memory','read',{'entity':source['entity'],'revision':source['id']})
            note=call('memory','note',{'title':'Color de ensayo','body':'El paquete de ensayo es azul.','author':'assistant','category':'synthesis','scope':['verificacion'],'provenance':[{'entity':source['entity'],'revision':source['id'],'location':'texto completo','access':'full'}]})
            source2=call('memory','capture',{'title':'Corrección ficticia','author':'Prueba sintética','role':'external','scope':['verificacion'],'text':'Corrección de la prueba: el paquete es verde.'})
            call('memory','read',{'entity':source2['entity'],'revision':source2['id']})
            updated=call('memory','note',{'title':'Color de ensayo','body':'El paquete de ensayo es verde.','author':'assistant','category':'synthesis','scope':['verificacion'],'provenance':[{'entity':source2['entity'],'revision':source2['id'],'location':'texto completo','access':'full'}],'entity':note['entity'],'expected':note['id']})
            found=call('memory','search',{'queries':['paquete verde'],'strategy':'lexical','kinds':['note'],'scope':'verificacion'})
            assert any(c['entity']==note['entity'] and c['revision']==updated['id'] for c in found['cards'])
            read=call('memory','read',{'entity':note['entity'],'revision':updated['id']})
            assert read['text']=='El paquete de ensayo es verde.'
            closed=call('work','respond',{'request_id':'prueba-local-v1','request':'Resume el dato ficticio de la prueba','objective':'Verificar persistencia y cierre rápido','name':'prueba.md','text':read['text'],'checks':[{'id':'dato','description':'Incluye el valor corregido','passed':True,'explanation':'Leído por MCP desde la revisión vigente'}],'memory_summary':'Prueba sintética temporal, sin datos personales.'})
            assert closed.get('complete') and closed.get('receipt')
            print(json.dumps({'passed':True,'version':args.version,'tools':len(names),'checks':['init','setup-both','initialize','tools-list','begin','capture','read','note','correction','search','quick-reply-receipt'],'scope':'Instancia ficticia temporal en el sistema actual; sin cliente gráfico, semántica, nube ni recorrido de usuario en equipo nuevo.'},ensure_ascii=False,indent=2))
        finally:
            if proc.poll() is None:
                proc.stdin.close()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
