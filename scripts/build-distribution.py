"""Build GitHub release installation assets from a verified versioned source ZIP."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(archive, output, repository):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Invalid repository')
    raw = archive.read_bytes()
    with zipfile.ZipFile(archive) as z:
        manifests = [n for n in z.namelist() if n.endswith('/SOURCE.json')]
        if len(manifests) != 1:
            raise ValueError('Expected one source manifest')
        source = json.loads(z.read(manifests[0]))
        prefix = manifests[0].removesuffix('SOURCE.json')
        for name, digest in source['files'].items():
            if hashlib.sha256(z.read(prefix + name)).hexdigest() != digest:
                raise ValueError('Invalid source hash: ' + name)
    version = source['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Only stable semantic versions can be published here')
    manifest = json.loads((ROOT/'distribution/manifest-template.json').read_text())
    # Compatibility must be reviewed for each version, never inferred.
    if manifest['default_version'] != version:
        raise ValueError('Update the reviewed distribution manifest for this version first')
    package = next(p for p in manifest['packages'] if p['version'] == version)
    base = f'https://github.com/{repository}/releases/download/{version}/'
    package.update(archive=base+archive.name, bytes=len(raw),
                   sha256=hashlib.sha256(raw).hexdigest(), commit=source['commit'],
                   public_distribution='github_release', recommended=True, channel='stable')
    manifest['manifest_url'] = base+'manifest.json'
    manifest['distribution_repository'] = 'https://github.com/'+repository
    output.mkdir(parents=True, exist_ok=True)
    resources = {'entry': manifest['entry'], **manifest['resources']}
    for key, relative in resources.items():
        name = Path(relative).name
        path = ROOT/'installer/bootstrap.py' if key == 'bootstrap' else ROOT/'distribution'/name
        content = path.read_bytes()
        (output/name).write_bytes(content)
        manifest['resource_sha256'][key] = hashlib.sha256(content).hexdigest()
        if key == 'entry':
            manifest['entry'] = base+name
        else:
            manifest['resources'][key] = base+name
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repository', required=True)
    args = parser.parse_args()
    result = build(args.archive, args.output, args.repository)
    print(json.dumps({'version': result['default_version'], 'manifest': result['manifest_url']}))
