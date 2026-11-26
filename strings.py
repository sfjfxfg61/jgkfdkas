"""User-facing copy. Fully localized: en, de, uk, ru. Every other supported code (es, fr, it, pl, pt) falls back to
English as a WHOLE screen (never a per-string mix). Copy never calls the persona or the service an AI / assistant / bot.

Placeholders: {name} = persona/profile name (already localized + HTML-escaped by the caller), {bio}, {price}, {days}, {date}.
"""
DB_LANGS = ("ru", "en", "uk", "de", "es", "fr", "it", "pl", "pt")       # users.lang CHECK constraint
UI_LANGS = ("en", "de", "uk", "ru")                                     # languages with full copy
LANG_NAMES = {"en": "English 🇬🇧", "de": "Deutsch 🇩🇪", "uk": "Українська 🇺🇦", "ru": "Русский 🇷🇺"}

STR: dict[str, dict] = {
    "en": {
        "greet": "Hey {name} 👋\n\nThis place is for adults only. Are you 18 or older?",
        "btn_age_yes": "✅ Yes, I'm 18+", "btn_age_no": "❌ No",
        "underage": "Sorry, this is for adults only. Take care!",
        "card_anchor": "<b>{name}</b> liked your profile 💛\n\n{bio}\n\nUnlock the chat to start talking with {name}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "btn_unlock": "💬 Unlock chat · {price} ⭐", "btn_next": "Next profile ▶", "btn_boost": "🚀 Boost · {price} ⭐",
        "btn_report": "⚠️ Report", "btn_stories": "🔞 18+ stories channel",
        "btn_open_chat": "💬 Open chat with {name}", "btn_home": "💛 See {name}",
        "rate_limited": "You've reached today's message limit. Come back tomorrow 🙂",
        "stopped": "Okay, I won't message you anymore. Send /start anytime to come back.",
        "lang_pick": "Choose your language:", "lang_set": "Language set to English 🇬🇧",
        "invoice_unlock_title": "Chat with {name}", "invoice_unlock_desc": "Unlock a private chat with {name}.",
        "invoice_boost_title": "Profile boost", "invoice_boost_desc": "Priority in matching for {days} days.",
        "unlocked_ok": "✅ Chat unlocked! {name} is waiting for you 💛\nTap below to start talking 👇",
        "unlocked_nolink": "✅ Chat unlocked! {name} will get in touch with you here shortly 💛",
        "already_unlocked": "You've already unlocked the chat with {name} 💛",
        "chat_open_hint": "Your chat with {name} is open 💛 Tap below to continue 👇",
        "boost_ok": "🚀 Boost activated! Your profile gets priority in matching until {date}.",
        "boost_active": "Your boost is already active until {date} 🚀",
        "pay_review": "✅ Payment received, thank you! We're finalizing it and will get back to you shortly.",
        "err_invalid": "Invalid order, please try again.",
        "err_unavailable": "This offer is no longer available.",
        "err_price": "The price has changed. Please open the offer again.",
        "err_already": "You already have this.",
        "err_busy": "Something went wrong. Please try again in a moment.",
        "report_pick": "What's the problem? Choose a reason:",
        "reason_spam": "Spam", "reason_inappropriate": "Inappropriate content",
        "reason_payment": "Payment problem", "reason_other": "Something else",
        "report_thanks": "Thanks for letting us know. We'll look into it.",
        "report_limit": "You've already sent several reports. Please try again later.",
        "followup": [
            "Hey 🙂 {name} liked your profile. Want to say hello?",
            "Just a small reminder: your chat with {name} is one tap away 💛",
            "My last message, I won't ping you again 🌿 You can come back anytime with /start. (/stop turns these messages off.)",
        ],
        "promo": "By the way 🔞 We also run a separate channel with 18+ stories. If you're curious, take a look. It has its own access and has nothing to do with this chat.",
    },
    "de": {
        "greet": "Hey {name} 👋\n\nDieser Bereich ist nur für Erwachsene. Bist du 18 oder älter?",
        "btn_age_yes": "✅ Ja, ich bin 18+", "btn_age_no": "❌ Nein",
        "underage": "Sorry, das hier ist nur für Erwachsene. Mach's gut!",
        "card_anchor": "<b>{name}</b> hat dein Profil geliked 💛\n\n{bio}\n\nSchalte den Chat frei, um mit {name} zu schreiben.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "btn_unlock": "💬 Chat freischalten · {price} ⭐", "btn_next": "Nächstes Profil ▶", "btn_boost": "🚀 Boost · {price} ⭐",
        "btn_report": "⚠️ Melden", "btn_stories": "🔞 18+ Stories-Kanal",
        "btn_open_chat": "💬 Chat mit {name} öffnen", "btn_home": "💛 {name} ansehen",
        "rate_limited": "Du hast das Nachrichtenlimit für heute erreicht. Komm morgen wieder 🙂",
        "stopped": "Alles klar, ich schreibe dir nicht mehr. Mit /start bist du jederzeit wieder dabei.",
        "lang_pick": "Wähle deine Sprache:", "lang_set": "Sprache auf Deutsch gestellt 🇩🇪",
        "invoice_unlock_title": "Chat mit {name}", "invoice_unlock_desc": "Schalte einen privaten Chat mit {name} frei.",
        "invoice_boost_title": "Profil-Boost", "invoice_boost_desc": "Vorrang beim Matching für {days} Tage.",
        "unlocked_ok": "✅ Chat freigeschaltet! {name} wartet auf dich 💛\nTippe unten und schreib los 👇",
        "unlocked_nolink": "✅ Chat freigeschaltet! {name} meldet sich gleich hier bei dir 💛",
        "already_unlocked": "Du hast den Chat mit {name} schon freigeschaltet 💛",
        "chat_open_hint": "Dein Chat mit {name} ist offen 💛 Tippe unten, um weiterzumachen 👇",
        "boost_ok": "🚀 Boost aktiviert! Dein Profil hat bis {date} Vorrang beim Matching.",
        "boost_active": "Dein Boost ist bereits bis {date} aktiv 🚀",
        "pay_review": "✅ Zahlung erhalten, danke! Wir schließen das gerade ab und melden uns gleich.",
        "err_invalid": "Ungültige Bestellung, bitte versuche es erneut.",
        "err_unavailable": "Dieses Angebot ist nicht mehr verfügbar.",
        "err_price": "Der Preis hat sich geändert. Bitte öffne das Angebot erneut.",
        "err_already": "Das hast du bereits.",
        "err_busy": "Etwas ist schiefgelaufen. Bitte versuche es gleich noch einmal.",
        "report_pick": "Was ist das Problem? Wähle einen Grund:",
        "reason_spam": "Spam", "reason_inappropriate": "Unangemessener Inhalt",
        "reason_payment": "Problem mit der Zahlung", "reason_other": "Etwas anderes",
        "report_thanks": "Danke für deine Meldung. Wir kümmern uns darum.",
        "report_limit": "Du hast schon mehrere Meldungen gesendet. Bitte versuche es später erneut.",
        "followup": [
            "Hey 🙂 {name} hat dein Profil geliked. Magst du Hallo sagen?",
            "Kleine Erinnerung: Dein Chat mit {name} ist nur einen Tipp entfernt 💛",
            "Meine letzte Nachricht, danach kommt nichts mehr 🌿 Mit /start bist du jederzeit wieder dabei. (/stop schaltet diese Nachrichten ab.)",
        ],
        "promo": "Übrigens 🔞 Wir betreiben auch einen separaten Kanal mit 18+ Stories. Wenn du neugierig bist, schau gern vorbei. Dort gibt es einen eigenen Zugang, mit diesem Chat hat das nichts zu tun.",
    },
    "uk": {
        "greet": "Привіт, {name} 👋\n\nЦей розділ лише для дорослих. Тобі вже є 18?",
        "btn_age_yes": "✅ Так, мені 18+", "btn_age_no": "❌ Ні",
        "underage": "Вибач, це лише для дорослих. Бережи себе!",
        "card_anchor": "<b>{name}</b> вподобала твій профіль 💛\n\n{bio}\n\nВідкрий чат, щоб почати спілкування з {name}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "btn_unlock": "💬 Відкрити чат · {price} ⭐", "btn_next": "Наступний профіль ▶", "btn_boost": "🚀 Буст · {price} ⭐",
        "btn_report": "⚠️ Поскаржитись", "btn_stories": "🔞 Канал з 18+ історіями",
        "btn_open_chat": "💬 Відкрити чат з {name}", "btn_home": "💛 Подивитись {name}",
        "rate_limited": "Ліміт повідомлень на сьогодні вичерпано. Повертайся завтра 🙂",
        "stopped": "Добре, я більше не писатиму. Надішли /start, коли захочеш повернутись.",
        "lang_pick": "Обери мову:", "lang_set": "Мову змінено на українську 🇺🇦",
        "invoice_unlock_title": "Чат з {name}", "invoice_unlock_desc": "Відкрий приватний чат з {name}.",
        "invoice_boost_title": "Буст профілю", "invoice_boost_desc": "Пріоритет у підборі на {days} дн.",
        "unlocked_ok": "✅ Чат відкрито! {name} на тебе чекає 💛\nНатисни нижче, щоб почати спілкування 👇",
        "unlocked_nolink": "✅ Чат відкрито! {name} скоро напише тобі тут 💛",
        "already_unlocked": "Чат з {name} уже відкрито 💛",
        "chat_open_hint": "Твій чат з {name} відкрито 💛 Натисни нижче, щоб продовжити 👇",
        "boost_ok": "🚀 Буст активовано! Твій профіль матиме пріоритет у підборі до {date}.",
        "boost_active": "Твій буст уже активний до {date} 🚀",
        "pay_review": "✅ Оплату отримано, дякуємо! Ми завершуємо налаштування і скоро напишемо.",
        "err_invalid": "Некоректне замовлення, спробуй ще раз.",
        "err_unavailable": "Ця пропозиція вже недоступна.",
        "err_price": "Ціна змінилась. Відкрий пропозицію ще раз.",
        "err_already": "Це в тебе вже є.",
        "err_busy": "Щось пішло не так. Спробуй ще раз за мить.",
        "report_pick": "У чому проблема? Обери причину:",
        "reason_spam": "Спам", "reason_inappropriate": "Неприйнятний вміст",
        "reason_payment": "Проблема з оплатою", "reason_other": "Інше",
        "report_thanks": "Дякуємо за повідомлення. Ми розберемось.",
        "report_limit": "Скарг уже надіслано кілька. Спробуй пізніше.",
        "followup": [
            "Привіт 🙂 {name} вподобала твій профіль. Скажеш їй привіт?",
            "Невелике нагадування: чат з {name} за один дотик 💛",
            "Моє останнє повідомлення, далі не турбуватиму 🌿 Повернутись можна будь-коли через /start. (/stop вимикає такі повідомлення.)",
        ],
        "promo": "До речі 🔞 У нас є окремий канал з 18+ історіями. Якщо цікаво, заглянь. Доступ там окремий, до цього чату він не стосується.",
    },
    "ru": {
        "greet": "Привет, {name} 👋\n\nЭтот раздел только для взрослых. Тебе уже есть 18?",
        "btn_age_yes": "✅ Да, мне 18+", "btn_age_no": "❌ Нет",
        "underage": "Извини, это только для взрослых. Береги себя!",
        "card_anchor": "<b>{name}</b> поставила лайк твоему профилю 💛\n\n{bio}\n\nОткрой чат, чтобы начать общение с {name}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "btn_unlock": "💬 Открыть чат · {price} ⭐", "btn_next": "Следующий профиль ▶", "btn_boost": "🚀 Буст · {price} ⭐",
        "btn_report": "⚠️ Пожаловаться", "btn_stories": "🔞 Канал с 18+ историями",
        "btn_open_chat": "💬 Открыть чат с {name}", "btn_home": "💛 Посмотреть {name}",
        "rate_limited": "Лимит сообщений на сегодня исчерпан. Возвращайся завтра 🙂",
        "stopped": "Хорошо, больше не буду писать. Отправь /start, когда захочешь вернуться.",
        "lang_pick": "Выбери язык:", "lang_set": "Язык изменён на русский 🇷🇺",
        "invoice_unlock_title": "Чат с {name}", "invoice_unlock_desc": "Открой приватный чат с {name}.",
        "invoice_boost_title": "Буст профиля", "invoice_boost_desc": "Приоритет в подборе на {days} дн.",
        "unlocked_ok": "✅ Чат открыт! {name} ждёт тебя 💛\nНажми ниже, чтобы начать общение 👇",
        "unlocked_nolink": "✅ Чат открыт! {name} скоро напишет тебе здесь 💛",
        "already_unlocked": "Чат с {name} уже открыт 💛",
        "chat_open_hint": "Твой чат с {name} открыт 💛 Нажми ниже, чтобы продолжить 👇",
        "boost_ok": "🚀 Буст активирован! Твой профиль в приоритете при подборе до {date}.",
        "boost_active": "Твой буст уже активен до {date} 🚀",
        "pay_review": "✅ Оплата получена, спасибо! Мы завершаем настройку и скоро напишем.",
        "err_invalid": "Некорректный заказ, попробуй ещё раз.",
        "err_unavailable": "Это предложение больше недоступно.",
        "err_price": "Цена изменилась. Открой предложение заново.",
        "err_already": "Это у тебя уже есть.",
        "err_busy": "Что-то пошло не так. Попробуй ещё раз через минуту.",
        "report_pick": "В чём проблема? Выбери причину:",
        "reason_spam": "Спам", "reason_inappropriate": "Неприемлемый контент",
        "reason_payment": "Проблема с оплатой", "reason_other": "Другое",
        "report_thanks": "Спасибо за сообщение. Мы разберёмся.",
        "report_limit": "Жалоб уже отправлено несколько. Попробуй позже.",
        "followup": [
            "Привет 🙂 {name} поставила лайк твоему профилю. Скажешь ей привет?",
            "Небольшое напоминание: чат с {name} в одно касание 💛",
            "Моё последнее сообщение, дальше не беспокою 🌿 Вернуться можно в любой момент через /start. (/stop отключает такие сообщения.)",
        ],
        "promo": "Кстати 🔞 У нас есть отдельный канал с 18+ историями. Если интересно, загляни. Доступ там свой, к этому чату он не относится.",
    },
}


def ui_lang(lang: str | None) -> str:
    """Language whose copy is used for this user. Unsupported UI languages fall back to English as a whole."""
    return lang if lang in STR else "en"


def t(lang: str | None, key: str, **kw):
    v = STR[ui_lang(lang)][key]
    if isinstance(v, list):
        return [x.format(**kw) for x in v] if kw else list(v)
    return v.format(**kw) if kw else v


def detect_lang(code: str | None) -> str:
    """Telegram language_code ('uk', 'ru', 'de-AT', 'pt-br') -> a code allowed by users.lang, else 'en'."""
    c = (code or "").lower().replace("_", "-").split("-")[0]
    return c if c in DB_LANGS else "en"
