"""Minimal stand-ins for aiogram / supabase / aiohttp so the project modules can be imported and exercised offline."""
import ast, os, sys, types
from unittest.mock import MagicMock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update({"BOT_TOKEN": "1:x", "ADMIN_ID": "1", "SUPABASE_URL": "http://x", "SUPABASE_KEY": "x"})

class _Base:                       # real classes where subclassing / except-clauses need them
    def __init__(self, *a, **k): pass
class _Exc(Exception): pass
def stub(name, **attrs):
    m = types.ModuleType(name); m.__dict__.update(attrs)
    m.__getattr__ = lambda attr: MagicMock(name=f"{name}.{attr}")
    sys.modules[name] = m; return m
class _Router:                                  # decorators return the function itself, so handlers stay callable in tests
    def __getattr__(self, name): return lambda *a, **k: (lambda f: f)
    def include_routers(self, *a): pass
stub("aiogram", Bot=MagicMock(), Dispatcher=MagicMock(), F=MagicMock(), Router=lambda: _Router(), BaseMiddleware=_Base)
class _Plain:                                  # inspectable keyboard objects (tests read .inline_keyboard / .text / .callback_data / .url)
    def __init__(self, **kw): self.__dict__.update(kw)
for n in ("aiogram.client", "aiogram.client.default", "aiogram.enums", "aiogram.filters"): stub(n)
stub("aiogram.types", InlineKeyboardButton=_Plain, InlineKeyboardMarkup=_Plain)
stub("aiogram.exceptions", TelegramBadRequest=_Exc, TelegramForbiddenError=_Exc)
stub("supabase", create_client=MagicMock(), Client=MagicMock())
stub("aiohttp"); stub("aiohttp.web")
sys.modules["aiohttp"].web = sys.modules["aiohttp.web"]

