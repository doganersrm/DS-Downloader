"""Every local Python module the app imports must be copied by Kurulum.bat.

Guards against shipping an update that omits a new module (the app would then
fail to start with ImportError, as happened when diagnostics.py was added).
"""
import ast
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

local = {p.stem for p in ROOT.glob('*.py')}                      # modules that live beside app.py
imported = set()
for src in ROOT.glob('*.py'):
    tree = ast.parse(src.read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                imported.add(n.name.split('.')[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split('.')[0])
needed = (imported & local) | {'app', 'version'}

bat = (ROOT / 'Kurulum.bat').read_bytes().decode('ascii')
listed = set()
import re
m = re.search(r'for %%F in \(([^)]*)\)', bat)
assert m, 'Kurulum.bat dosya listesi bulunamadı'
for token in m.group(1).split():
    if token.endswith('.py'):
        listed.add(token[:-3])

missing = sorted(needed - listed)
assert not missing, f'Kurulum.bat şu modülleri kopyalamıyor: {missing}'
# app.py imports every module through the app; spot-check the known set is present.
for required in ('app', 'bridge', 'handoff', 'video', 'updater', 'diagnostics', 'motw', 'ui_cards', 'version'):
    assert required in listed, f'{required}.py Kurulum.bat listesinde yok'
print('Packaging: Kurulum.bat copies every imported local module')
