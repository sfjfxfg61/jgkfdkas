"""Static check: every global name used inside a function must exist in its module (or be a builtin). Catches typos and
missing imports in code paths no test happens to execute."""
import builtins, os, symtable, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
bad = 0
for f in sorted(ROOT.glob("*.py")):
    mod = __import__(f.stem)
    def walk(t):
        global bad
        for s in t.get_symbols():
            if t.get_type() == "function" and s.is_referenced() and s.is_global() and not s.is_assigned():
                if not hasattr(mod, s.get_name()) and not hasattr(builtins, s.get_name()):
                    print(f"  UNDEFINED  {f.name}: {t.get_name()}() uses `{s.get_name()}`"); bad += 1
        for c in t.get_children():
            walk(c)
    walk(symtable.symtable(f.read_text(encoding="utf-8"), f.name, "exec"))
print("name check:", "FAILED" if bad else "all global names resolve")
sys.exit(1 if bad else 0)
