"""Tests that run offline without aiogram; production integration still needs staging."""
import ast
import asyncio
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config import cfg
from catalog import DEFAULT_MATRIX, plans, new_payload, parse_invoice, signature
from onboarding import COUNTRIES, country_page, page_count
from words import LANGS, WORDS


def test_channel_fallback_and_override():
    with patch.dict('os.environ', {'PUB_LINK_EN': '-1001234567890'}, clear=True):
        for lang in LANGS:
            assert cfg.public_for(lang) == '-1001234567890'
    with patch.dict('os.environ', {'PUB_LINK_EN': '-1001234567890', 'PUB_LINK_DE': '-1009876543210'}, clear=True):
        assert cfg.public_for('de') == '-1009876543210'
        assert cfg.public_for('it') == '-1001234567890'
    with patch.dict('os.environ', {}, clear=True):
        assert cfg.public_for('it') == ''


def test_all_nine_locales_and_country_pages():
    assert set(LANGS) == {'ru', 'en', 'uk', 'de', 'es', 'fr', 'it', 'pl', 'pt'}
    for lang in LANGS:
        assert all(k in WORDS[lang] for k in ('hello', 'plans', 'access', 'channel_join', 'country_select', 'vip_afterpay'))
        countries = [item for page in range(page_count(lang)) for item in country_page(lang, page)]
        assert len(countries) == len(set(countries)) == len(COUNTRIES)


def test_new_and_legacy_signed_prices():
    for market, values in DEFAULT_MATRIX.items():
        assert values['trial'] == 250
        for code in ('secret', 'mistress', 'daddy'):
            price = plans(market)[code].stars
            payload = new_payload(42, code, market)
            assert parse_invoice(payload, 42, price).code == code
    old = 'simple2:42:trial:ua:100:1:abc'
    assert parse_invoice(old + ':' + signature(old), 42, 100, allow_expired=True).amount == 100


def test_actual_async_public_invitation_fallback():
    tree = ast.parse(Path(__file__).resolve().parents[1].joinpath('main.py').read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'public_channel_link')
    module = ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[]))
    ctx = {'cfg': cfg, '_public_cache': {}, 'time': time, 'datetime': datetime, 'timedelta': timedelta, 'timezone': timezone}
    exec(compile(module, 'main.py', 'exec'), ctx)

    async def scenario():
        bot = SimpleNamespace(create_chat_invite_link=AsyncMock(return_value=SimpleNamespace(invite_link='https://t.me/+test')))
        with patch.dict('os.environ', {'PUB_LINK_EN': '-1001234567890'}, clear=True):
            assert await ctx['public_channel_link'](bot, 'it') == 'https://t.me/+test'
            assert bot.create_chat_invite_link.call_args.kwargs['creates_join_request'] is False
            assert bot.create_chat_invite_link.call_args.args[0] == -1001234567890
            assert await ctx['public_channel_link'](bot, 'pl') == 'https://t.me/+test'
            assert bot.create_chat_invite_link.await_count == 1
        with patch.dict('os.environ', {'PUB_LINK_PL': 'https://t.me/+polish'}, clear=True):
            assert await ctx['public_channel_link'](bot, 'pl') == 'https://t.me/+polish'
    asyncio.run(scenario())


def test_paid_channel_still_uses_join_request_and_vip_can_request_call():
    tree = ast.parse(Path(__file__).resolve().parents[1].joinpath('main.py').read_text())
    asyncs = {n.name: n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)}
    link = ast.get_source_segment(Path(__file__).resolve().parents[1].joinpath('main.py').read_text(), asyncs['fresh_invite'])
    assert 'creates_join_request=True' in link
    access = ast.get_source_segment(Path(__file__).resolve().parents[1].joinpath('main.py').read_text(), asyncs['display_access'])
    assert '"menu:call"' in access
