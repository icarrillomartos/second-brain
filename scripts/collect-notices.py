"""Copy notices from the exact build environment; never fetch them from a fork."""
import importlib.metadata as metadata
import json
import shutil
import sysconfig
from pathlib import Path

root = Path(__file__).resolve().parents[1]
destination = root / "docs/licenses"
destination.mkdir(parents=True, exist_ok=True)
python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
if not python_license.is_file():
    raise SystemExit("The build interpreter's LICENSE.txt is missing; supply its verified notice before packaging")
shutil.copyfile(python_license, destination / "Python-LICENSE.txt")
inventory = []
names = {"pyinstaller", "altgraph", "macholib", "packaging", "pyinstaller-hooks-contrib"}
try:
    metadata.distribution('fastembed')
    from packaging.requirements import Requirement
    pending = ['fastembed']
    while pending:
        name = pending.pop()
        if name in names: continue
        names.add(name)
        for raw in metadata.requires(name) or []:
            requirement = Requirement(raw)
            if requirement.marker is None or requirement.marker.evaluate({'extra': ''}):
                pending.append(requirement.name)
except metadata.PackageNotFoundError:
    pass
for name in sorted(names):
    dist = metadata.distribution(name)
    licenses = [p for p in dist.files or [] if Path(p).name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
    if not licenses:
        supplied = destination / (name + '-LICENSE')
        if not supplied.is_file():
            raise SystemExit("Missing build dependency notice: " + name)
        inventory.append({'name':name,'version':dist.version,'role':'runtime_dependency',
                          'notices':[str(supplied.relative_to(root))], 'source':'Official upstream versioned license; wheel omits notice'})
        continue
    files = []
    for path in licenses:
        target = destination / (name + "-" + Path(path).name)
        shutil.copyfile(dist.locate_file(path), target)
        files.append(str(target.relative_to(root)))
    inventory.append({"name": name, "version": dist.version, "role": "runtime_or_build_dependency", "notices": files})
(destination / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
print(json.dumps({"copied": len(inventory) + 1, "directory": str(destination)}))
