from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from words import LANGS, WORDS, t, telegram_language
from onboarding import COUNTRIES, SUGGESTIONS, country_market, country_page, page_count
from catalog import DEFAULT_MATRIX, plans, new_payload, parse_invoice
from main import menu, language_keyboard


def test_nine_languages_complete_v2_strings():
    assert set(LANGS) == {'ru','en','uk','de','es','fr','it','pl','pt'}
    for lg in LANGS:
        assert lg in WORDS
        for key in ('welcome','confirm_language','country_select','country_confirm','channel_prompt',
                    'vip_afterpay','hello','plans','access','invoice_daddy','payment_terms'):
            assert key in WORDS[lg], (lg,key)
        assert '{' not in t(lg,'confirm_language',language='English')
    assert telegram_language('pl-PL') == 'pl'
    assert len([b for row in language_keyboard().inline_keyboard for b in row]) == 9


def test_menu_is_two_buttons_without_chat_support_or_about():
    for lg in LANGS:
        buttons = [b.callback_data for row in menu(lg).inline_keyboard for b in row]
        assert buttons == ['menu:plans','menu:access']


def test_country_market_and_pagination():
    assert country_market('UA') == 'ua'
    assert country_market('DE') == 'eu'
    assert country_market('US') == 'us'
    assert country_market('BR') == 'latam'
    assert country_market('OTHER') == 'global'
    for lg in LANGS:
        assert len(country_page(lg)) == 8
        assert country_page(lg)[0] == SUGGESTIONS[lg][0]
        all_ids = [code for page in range(page_count(lg)) for code in country_page(lg,page)]
        assert len(all_ids) == len(set(all_ids)) == len(COUNTRIES)


def test_new_prices_and_old_signed_invoice_compatibility():
    for market, data in DEFAULT_MATRIX.items():
        assert data['trial'] == 250
        assert data['vip'] in (1500,2500)
        for code in ('secret','mistress','daddy'):
            p = new_payload(42,code,market)
            amount = plans(market)[code].stars
            assert parse_invoice(p,42,amount).code == code


@pytest.mark.asyncio
async def test_first_time_start_shows_language_confirmation(monkeypatch):
    import main
    user = {'user_id':42,'lang':'en','onboarding_complete':False,'is_paid':False}
    monkeypatch.setattr(main,'reg',AsyncMock(return_value=user))
    monkeypatch.setattr(main.store,'rpc',AsyncMock())
    monkeypatch.setattr(main.store,'event',AsyncMock())
    msg = SimpleNamespace(from_user=SimpleNamespace(id=42,language_code='en'),text='/start',answer=AsyncMock())
    await main.start(msg,SimpleNamespace())
    text = msg.answer.call_args.args[0]
    board = msg.answer.call_args.kwargs['reply_markup']
    assert 'English' in text
    assert board.inline_keyboard[0][0].callback_data == 'onboard:language'


@pytest.mark.asyncio
async def test_confirm_country_saves_country_and_market_then_offers_optional_blog(monkeypatch):
    import main
    user = {'user_id':42,'lang':'uk','onboarding_complete':False,'is_paid':False}
    monkeypatch.setattr(main,'reg',AsyncMock(return_value=user))
    patch = AsyncMock(return_value={**user,'country_code':'UA','market':'ua','region_confirmed':True})
    monkeypatch.setattr(main.store,'patch',patch)
    gate = AsyncMock()
    monkeypatch.setattr(main,'send_gate',gate)
    c = SimpleNamespace(data='country:set:UA',from_user=SimpleNamespace(id=42),answer=AsyncMock(),message=SimpleNamespace())
    await main.country_set(c,SimpleNamespace())
    assert patch.call_args.kwargs['market'] == 'ua'
    assert patch.call_args.kwargs['country_code'] == 'UA'
    gate.assert_awaited_once()


def test_english_public_channel_fallback_when_no_separate_language_channel(monkeypatch):
    from config import cfg
    monkeypatch.setenv('PUB_LINK_EN', '-1000000000001')
    for lg in ('it','pl','pt','de','fr','es','uk','ru'):
        monkeypatch.delenv('PUB_LINK_' + lg.upper(), raising=False)
        assert cfg.public_for(lg) == '-1000000000001', lg
    monkeypatch.setenv('PUB_LINK_DE', '-1000000000002')
    assert cfg.public_for('de') == '-1000000000002'
    assert cfg.public_for('pt') == '-1000000000001'
    monkeypatch.delenv('PUB_LINK_EN', raising=False)
    assert cfg.public_for('pt') == ''


@pytest.mark.asyncio
async def test_vip_access_has_call_button_but_main_menu_does_not(monkeypatch):
    import main
    from datetime import datetime, timedelta, timezone
    expires = (datetime.now(timezone.utc)+timedelta(days=20)).isoformat()
    user = {'user_id':42,'lang':'en','market':'eu','is_paid':True,
            'premium_until':expires,'calls_until':expires}
    monkeypatch.setattr(main.store,'rpc',AsyncMock(return_value=user))
    monkeypatch.setattr(main,'fresh_invite',AsyncMock(return_value='https://t.me/+test'))
    msg = SimpleNamespace(answer=AsyncMock())
    await main.display_access(msg,SimpleNamespace(),user)
    callbacks = [b.callback_data for row in msg.answer.call_args.kwargs['reply_markup'].inline_keyboard
                 for b in row if b.callback_data]
    assert 'menu:call' in callbacks
    assert 'menu:call' not in [b.callback_data for row in main.menu('en').inline_keyboard for b in row]
