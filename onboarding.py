"""Victoria V2: country suggestions are UI hints, never location verification."""

from __future__ import annotations

# ISO 3166-1 alpha-2. Store confirmed code separately from price bucket.
COUNTRIES = {
    'UA': '🇺🇦 Україна / Ukraine', 'RU': '🇷🇺 Россия / Russia',
    'US': '🇺🇸 United States', 'GB': '🇬🇧 United Kingdom',
    'DE': '🇩🇪 Deutschland / Germany', 'AT': '🇦🇹 Österreich / Austria',
    'CH': '🇨🇭 Schweiz / Switzerland', 'PL': '🇵🇱 Polska / Poland',
    'CA': '🇨🇦 Canada', 'FR': '🇫🇷 France', 'ES': '🇪🇸 España / Spain',
    'IT': '🇮🇹 Italia / Italy', 'PT': '🇵🇹 Portugal',
    'BR': '🇧🇷 Brasil / Brazil', 'MX': '🇲🇽 México / Mexico',
    'AR': '🇦🇷 Argentina', 'KZ': '🇰🇿 Қазақстан / Kazakhstan',
    'BY': '🇧🇾 Беларусь / Belarus', 'CZ': '🇨🇿 Česko / Czechia',
    'NL': '🇳🇱 Nederland / Netherlands', 'BE': '🇧🇪 Belgique / Belgium',
    'IN': '🇮🇳 India', 'TR': '🇹🇷 Türkiye', 'AU': '🇦🇺 Australia',
    'OTHER': '🌍 Other / Другая страна',
}

SUGGESTIONS = {
    'uk': ('UA', 'PL', 'DE', 'CZ', 'US', 'CA'),
    'ru': ('UA', 'RU', 'KZ', 'BY', 'DE', 'US'),
    'en': ('US', 'GB', 'CA', 'AU', 'IN', 'DE'),
    'de': ('DE', 'AT', 'CH', 'PL', 'US', 'GB'),
    'es': ('ES', 'MX', 'AR', 'US', 'DE', 'FR'),
    'fr': ('FR', 'BE', 'CA', 'CH', 'DE', 'US'),
    'it': ('IT', 'CH', 'DE', 'FR', 'US', 'GB'),
    'pl': ('PL', 'DE', 'GB', 'UA', 'US', 'NL'),
    'pt': ('BR', 'PT', 'US', 'DE', 'FR', 'CA'),
}

MARKET_BY_COUNTRY = {
    'UA': 'ua', 'RU': 'cis', 'BY': 'cis', 'KZ': 'cis',
    'US': 'us', 'CA': 'us',
    'DE': 'eu', 'AT': 'eu', 'CH': 'eu', 'GB': 'eu', 'FR': 'eu',
    'IT': 'eu', 'PL': 'eu', 'ES': 'eu', 'PT': 'eu', 'BE': 'eu',
    'NL': 'eu', 'CZ': 'eu',
    'MX': 'latam', 'AR': 'latam', 'BR': 'latam',
    'IN': 'asia', 'TR': 'asia',
}


def country_market(country_code: str) -> str:
    """Price grouping; chosen country is not independently verified."""
    return MARKET_BY_COUNTRY.get((country_code or '').upper(), 'global')


def country_page(lang: str, page: int = 0, page_size: int = 8) -> list[str]:
    preferred = SUGGESTIONS.get(lang, SUGGESTIONS['en'])
    ordered = list(dict.fromkeys([*preferred, *(c for c in COUNTRIES if c != 'OTHER'), 'OTHER']))
    page = max(0, page)
    return ordered[page * page_size:(page + 1) * page_size]


def page_count(lang: str, page_size: int = 8) -> int:
    preferred = SUGGESTIONS.get(lang, SUGGESTIONS['en'])
    count = len(dict.fromkeys([*preferred, *COUNTRIES]))
    return (count + page_size - 1) // page_size
