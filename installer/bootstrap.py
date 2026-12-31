#!/usr/bin/env python3
"""Instalador local: descarga verificada, entorno permanente y operaciones explícitas."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import venv
import zipfile
from pathlib import Path, PurePosixPath


def allowed_url(url):
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme in ('https', 'file') or (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1'))


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl):
            raise ValueError('Redirección a una URL insegura')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if not allowed_url(url):
        raise ValueError('Usa HTTPS para descargas remotas')
    with urllib.request.build_opener(SafeRedirect()).open(url, timeout=60) as response:
        return response.read()


def unpack(data, destination):
    with tempfile.TemporaryFile() as f:
        f.write(data); f.seek(0)
        with zipfile.ZipFile(f) as archive:
            seen = set()
            for item in archive.infolist():
                path = PurePosixPath(item.filename)
                mode = item.external_attr >> 16
                reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM'+str(i) for i in range(1,10)} | {'LPT'+str(i) for i in range(1,10)}
                unsafe = any(':' in p or p.endswith((' ', '.')) or p.split('.')[0].upper() in reserved for p in path.parts)
                key = str(path).casefold()
                if key in seen:
                    raise ValueError('Ruta duplicada en ZIP: ' + item.filename)
                seen.add(key)
                if unsafe or path.is_absolute() or '..' in path.parts or '\\' in item.filename or stat.S_ISLNK(mode):
                    raise ValueError('Ruta insegura en ZIP: ' + item.filename)
            archive.extractall(destination)


def run(command, data=None):
    p = subprocess.run([str(x) for x in command], input=json.dumps(data, ensure_ascii=False) if data is not None else None,
                       text=True, encoding='utf-8', capture_output=True, timeout=600)
    if p.returncode:
        raise RuntimeError('Operación fallida: ' + (p.stderr or p.stdout)[-4000:])
    return json.loads(p.stdout)


REQUIRED_COMPONENTS = {'runtime', 'local_memory', 'semantic_dependencies', 'semantic_model', 'semantic_index'}


def required_extras(pkg):
    components = pkg.get('required_components', [])
    ids = [c.get('id') for c in components]
    if len(ids) != len(set(ids)) or set(ids) != REQUIRED_COMPONENTS:
        raise ValueError('Componentes obligatorios ausentes o desconocidos; actualiza la guía y el instalador antes de continuar')
    semantic = next(c for c in components if c['id'] == 'semantic_dependencies')
    if semantic.get('python_extra') != 'semantic':
        raise ValueError('La versión debe incluir las dependencias de búsqueda por significado')
    return '[semantic]'


def manifest_version(manifest, requested=None):
    """Resolve an omitted version only from the manifest's declared default."""
    version = requested if requested is not None else manifest.get('default_version')
    if not isinstance(version, str) or not version.strip():
        raise ValueError('El manifiesto no declara default_version; indica --version explícitamente')
    return version.strip()


def install(args):
    manifest_url = args.manifest
    manifest = json.loads(fetch(manifest_url))
    version = manifest_version(manifest, args.version)
    pkg = next((p for p in manifest['packages'] if p['version'] == version), None)
    if not pkg: raise ValueError('Versión desconocida en el manifiesto: ' + version)
    if pkg['channel'] != 'stable' and not args.experimental: raise ValueError('La versión experimental requiere --experimental')
    target = Path(args.prefix).expanduser().resolve()
    if target.exists(): raise ValueError('La ruta del runtime ya existe; no se reemplaza')
    windows = platform.system() == 'Windows'
    if windows and 'Windows' not in pkg.get('platforms', []):
        raise ValueError('El paquete elegido no incluye soporte Windows; selecciona la versión compatible del manifiesto')
    if windows and (platform.machine().lower() not in ('amd64', 'x86_64') or sys.version_info[:2] != (3, 12)):
        raise ValueError('Esta versión Windows requiere Python 3.12 de 64 bits (x64)')
    if pkg.get('portable_media') and sys.version_info >= (3, 14):
        raise ValueError('Utiliza Python 3.12; Python 3.14 o posterior no está validado')
    data = fetch(urllib.parse.urljoin(manifest_url, pkg['archive']))
    if len(data) != pkg['bytes'] or hashlib.sha256(data).hexdigest() != pkg['sha256']:
        raise ValueError('El tamaño o SHA-256 del paquete no coincide')
    extras = required_extras(pkg)
    if windows and pkg.get('portable_media'):
        extras = '[semantic,media]'
    python = target / ('venv/Scripts/python.exe' if windows else 'venv/bin/python')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir()
    state = {'schema': 1, 'version': pkg['version'], 'commit': pkg['commit'],
             'runtime': str(python), 'extractor': None,
             'installation_status': 'incomplete',
             'phases': {phase: 'manual_pending' for phase in
                        ('runtime', 'extractor', 'semantic_dependencies', 'instance', 'setup',
                         'onboarding', 'semantic_model', 'semantic_index', 'sync')}}
    active_phase = 'runtime'
    try:
        unpack(data, target / 'unpacked')
        sources = list((target / 'unpacked').glob('*/SOURCE.json'))
        if len(sources) != 1: raise ValueError('El paquete no contiene un único SOURCE.json')
        source = sources[0].parent
        meta = json.loads(sources[0].read_text(encoding="utf-8"))
        if meta.get('commit') != pkg['commit']: raise ValueError('Commit del paquete incorrecto')
        venv.create(target / 'venv', with_pip=True)
        command = [str(python), '-m', 'pip', 'install', '--disable-pip-version-check', str(source) + extras]
        active_phase = 'semantic_dependencies'
        subprocess.run(command, check=True, stdout=sys.stderr, timeout=600)
        state['phases']['runtime'] = 'done'
        state['phases']['semantic_dependencies'] = 'done'
        active_phase = 'extractor'
        extractor = target / 'venv/sb-extract'
        extractor_status = 'manual_pending'
        if platform.system() == 'Darwin' and platform.machine() in ('arm64', 'aarch64') and shutil.which('swiftc'):
            subprocess.run(['swiftc', '-target', 'arm64-apple-macos13.0', str(source/'macos/extract.swift'), '-o', str(extractor)], check=True, timeout=120)
            extractor_status = 'done'
        if windows and pkg.get('portable_media'):
            extractor = target / 'venv/Scripts/second-brain-extract.exe'
            if not extractor.is_file():
                raise ValueError('Falta el extractor local de Windows')
            subprocess.run([str(extractor), 'prepare-audio'], check=True, stdout=sys.stderr, timeout=900)
            extractor_status = 'done'
        state['extractor'] = str(extractor) if extractor_status == 'done' else None
        state['phases']['extractor'] = extractor_status
        (target/'install-state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        return state
    except BaseException:
        # Preserve partial work for inspection and resumption; never report success.
        state['phases'][active_phase] = 'error'
        (target/'install-state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        raise


def cli(args):
    state = json.loads((Path(args.prefix).expanduser().resolve()/'install-state.json').read_text(encoding="utf-8"))
    root = Path(args.root).expanduser().resolve()
    command = [state['runtime'], '-m', 'second_brain', '--root', str(root)]
    if state.get('extractor'): command += ['--extractor', state['extractor']]
    command += args.arguments
    if not args.arguments: raise ValueError('Indica una operación del runtime')
    p = subprocess.run(command, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)
    return p.returncode


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    a = sub.add_parser('install'); a.add_argument('--manifest', required=True, help='URL HTTP(S) o file:// del manifiesto')
    a.add_argument('--prefix', required=True); a.add_argument('--version', help='Versión exacta del manifiesto; si se omite usa default_version del manifiesto'); a.add_argument('--experimental', action='store_true'); a.add_argument('--semantic', action='store_true', help='Compatibilidad con órdenes anteriores; la búsqueda se instala siempre')
    c = sub.add_parser('cli'); c.add_argument('--prefix', required=True); c.add_argument('--root', required=True); c.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.action == 'install': print(json.dumps(install(args), ensure_ascii=False, indent=2)); return 0
        return cli(args)
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired, KeyError, zipfile.BadZipFile) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr); return 1

if __name__ == '__main__': sys.exit(main())
