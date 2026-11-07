"""Copy compatible installed distributions into this project's venv when network is unavailable.

Normal users should use pip install -r backend/requirements.txt instead. This helper
only reads the specified package stores; it never mutates them or changes Python.
"""
import importlib.metadata as md
import json
import shutil
import sys
from pathlib import Path
from packaging.requirements import Requirement

root = Path(__file__).resolve().parent
stores = [Path(p) for p in sys.argv[1:]]
available = {}
for source in stores:
    for dist in md.distributions(path=[str(source)]):
        available.setdefault(dist.metadata['Name'].lower().replace('_','-'), []).append(dist)
target = root / '.venv' / 'Lib' / 'site-packages'
chosen = {}
def copy_requirement(requirement):
    req = Requirement(requirement)
    if req.marker and not req.marker.evaluate({'extra': ''}):
        return
    name = req.name.lower().replace('_','-')
    if name in chosen:
        if chosen[name] not in req.specifier:
            raise RuntimeError(f'Installed dependency conflict: {name}')
        return
    matches = [d for d in available.get(name,[]) if d.version in req.specifier]
    if not matches:
        raise RuntimeError(f'No offline compatible distribution: {req}')
    dist = matches[0]
    chosen[name] = dist.version
    for f in dist.files or []:
        relative = Path(str(f))
        if '..' in relative.parts or relative.is_absolute():
            continue
        src = Path(dist.locate_file(f))
        dst = target / relative
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src,dst)
    for dependency in dist.requires or []:
        copy_requirement(dependency)
for requirement in ['fastapi','uvicorn','httpx','pytest','pandas','numpy']:
    copy_requirement(requirement)
(root/'offline_python_versions.json').write_text(json.dumps(chosen,indent=2))
print(json.dumps(chosen,indent=2))
