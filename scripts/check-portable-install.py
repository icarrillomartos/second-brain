"""Real isolated package/bootstrap/SQLite/embedding/MCP/media check for CI.

No credentials, personal instance or installed chat application is used.
The model download is intentional; search itself must remain offline.
"""
import functools
import hashlib
import http.server
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
base = Path(tempfile.mkdtemp(prefix='next-install-'))
root = base / 'memoria con tildes á'
runtime = base / 'programa con espacios'
evidence = repo / 'test-output'
evidence.mkdir(exist_ok=True)
report = {'system': platform.platform(), 'python': sys.version, 'checks': {}}


def command(args, data=None, timeout=1200):
    print("Checking: " + " ".join(map(str, args)), flush=True)
    result = subprocess.run(list(map(str, args)), input=json.dumps(data, ensure_ascii=False) if data is not None else None,
                            capture_output=True, text=True, encoding='utf-8', timeout=timeout)
    with (evidence/'portable-install.log').open('a', encoding='utf-8') as log:
        log.write(str(args)+'\n'+result.stdout+'\n'+result.stderr+'\n')
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:] or result.stdout[-4000:])
    return json.loads(result.stdout)


def save():
    (evidence/'portable-install.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    from second_brain import __version__
    report.update(commit=commit, version=__version__)
    archive = base/'source.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for folder in ('second_brain', 'macos'):
            for path in (repo/folder).rglob('*'):
                if path.suffix in ('.py', '.swift'):
                    z.write(path, 'source/'+path.relative_to(repo).as_posix())
        z.write(repo/'pyproject.toml', 'source/pyproject.toml')
        z.writestr('source/SOURCE.json', json.dumps({'commit': commit}))
    pkg = {'version': __version__, 'commit': commit, 'channel': 'experimental', 'archive': './source.zip',
           'platforms': ['Windows','Darwin'], 'portable_media': True,
           'bytes': archive.stat().st_size, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
           'required_components': [{'id': i, **({'python_extra':'semantic'} if i=='semantic_dependencies' else {})}
                                   for i in ('runtime','local_memory','semantic_dependencies','semantic_model','semantic_index')]}
    (base/'manifest.json').write_text(json.dumps({'packages':[pkg]}), encoding='utf-8')
    server = http.server.ThreadingHTTPServer(('127.0.0.1',0), functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(base)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        report['checks']['bootstrap'] = command([sys.executable, repo/'installer/bootstrap.py','install','--manifest',
            'http://127.0.0.1:%s/manifest.json'%server.server_port,'--prefix',runtime,'--version',__version__,'--experimental'])
    finally:
        server.shutdown(); server.server_close()
    py = Path(report['checks']['bootstrap']['runtime'])
    def cli(*args, data=None):
        extractor = report['checks']['bootstrap'].get('extractor')
        options = ['--extractor', extractor] if extractor else []
        return command([py,'-m','second_brain','--root',root,*options,*args],data)
    def call(op, data): return cli('call','memory',op,data=data)
    report['checks']['init'] = cli('init','--vault',base/'originales separados')
    assert (root/'state.sqlite3').is_file()
    report['checks']['setup'] = cli('setup','--client','all')
    report['checks']['setup_again'] = cli('setup','--client','all')
    assert not (root/'semantic-models').exists()
    report['checks']['model'] = call('semantic_prepare',{})
    call('semantic_index',{})
    empty = call('semantic_status',{})
    assert empty['prepared'] and empty['pending']==0 and empty['building_model'] is None
    source = call('capture',{'title':'Fruta ficticia','text':'Una manzana roja descansa sobre la mesa.','author':'Prueba','role':'external','scope':['test']})
    call('semantic_index',{})
    assert not call('search',{'queries':['alimento carmesí'],'strategy':'lexical'})['cards']
    cards = call('search',{'queries':['alimento carmesí'],'strategy':'semantic'})['cards']
    assert any(c['entity']==source['entity'] and 'semantic' in c['retrieved_by'] for c in cards)
    report['checks']['semantic'] = call('semantic_status',{})
    report['checks']['doctor'] = cli('doctor')
    assert report['checks']['doctor']['integrity']=='ok'
    report['checks']['mcp'] = command([py,repo/'installer/verify.py','--version',__version__])
    # Make the freshly prepared model available to the full regression suite.
    if os.environ.get('GITHUB_ENV'):
        with open(os.environ['GITHUB_ENV'],'a',encoding='utf-8') as f: f.write('SB_TEST_MODEL_INSTANCE='+str(root)+'\n')
    save()

    # Portable document extraction is also tested on Mac, independently of
    # the existing Apple backend. Fixtures contain only synthetic text.
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new('RGB',(1000,220),'white')
    ImageDraw.Draw(image).text((40,60),'SECOND BRAIN TEST 2026',fill='black',font=ImageFont.load_default(size=48))
    picture = base/'image.png'; image.save(picture)
    scanned = base/'scanned.pdf'; image.save(scanned,'PDF')
    for path,mime in ((picture,'image/png'),(scanned,'application/pdf')):
        result = command([sys.executable,'-m','second_brain.extract',path,mime])
        assert result['complete'] and 'BRAIN' in result['text'].upper(),result
        report['checks'][mime] = result
        if os.name == 'nt':
            captured = call('capture', {'title': 'Documento de prueba', 'path': str(path), 'author': 'Prueba', 'role': 'external', 'scope': ['test']})
            assert captured['payload']['status'] == 'extracted', captured
            assert 'BRAIN' in captured['payload']['text'].upper(), captured
            report['checks']['capture-'+mime] = captured['payload']['status']
    if os.name == 'nt':
        audio = base/'speech.wav'
        env = dict(os.environ, SB_FIXTURE_AUDIO=str(audio))
        ps = "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:SB_FIXTURE_AUDIO); $s.Speak('This is a test of the second brain memory. The apple on the table is red.'); $s.Dispose()"
        subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',ps],env=env,check=True,timeout=60)
        result = command([py,'-m','second_brain.extract',audio,'audio/wav'])
        assert result['complete'] and 'apple' in result['text'].lower(), result
        report['checks']['audio/wav'] = result
        captured = call('capture', {'title': 'Audio de prueba', 'path': str(audio), 'author': 'Prueba', 'role': 'external', 'scope': ['test']})
        assert captured['payload']['status'] == 'extracted', captured
        assert 'apple' in captured['payload']['text'].lower(), captured
        report['checks']['capture-audio'] = captured['payload']['status']
    while call('semantic_status', {})['pending']:
        call('semantic_index', {'limit':32})
    report['checks']['final-semantic'] = call('semantic_status', {})
    report['checks']['final-doctor'] = cli('doctor')
    assert report['checks']['final-doctor']['integrity'] == 'ok'
    freeze = subprocess.check_output([py, '-m', 'pip', 'freeze'], text=True, encoding='utf-8')
    (evidence/'installed-dependencies.txt').write_text(freeze, encoding='utf-8')
    report['passed'] = True
    save()
    print(json.dumps({'passed': True,'system':platform.system(),'evidence':str(evidence)},ensure_ascii=False))


try:
    main()
except Exception as exc:
    report['passed'] = False
    report['error'] = str(exc)
    save()
    raise
