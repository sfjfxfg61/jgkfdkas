"""Imports every module with stubs and verifies that each `module.attr` reference resolves (catches cross-module typos)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs
from _stubs import *
import ast, os
os.chdir(Path(__file__).resolve().parents[1])
mods = ["config","strings","catalog","wal","locks","throttle","storage","flows","guard","payments","inbox","support","stats","workers","matching","adminpanel","gate","mirror","main"]
loaded = {}
for m in mods:
    loaded[m] = __import__(m)
print("imported OK:", ", ".join(mods))

bad = 0
for m in mods:
    tree = ast.parse(open(f"{m}.py").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in loaded and node.value.id != m:
            tgt = loaded[node.value.id]
            if not hasattr(tgt, node.attr) or isinstance(getattr(tgt, node.attr), MagicMock) and node.value.id in ("storage","flows","payments","catalog","wal","config","strings","support","inbox","guard","workers","locks","throttle"):
                # config / modules re-exporting MagicMock-backed names are fine only if really defined
                if not hasattr(tgt, node.attr) or node.attr not in tgt.__dict__:
                    print(f"  MISSING  {m}.py:{node.lineno}  {node.value.id}.{node.attr}"); bad += 1
print("cross-module attribute check:", "FAILED" if bad else "all references resolve")
