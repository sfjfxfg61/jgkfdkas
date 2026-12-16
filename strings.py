"""User-facing copy. Fully localized: en, de, uk, ru. Every other supported code (es, fr, it, pl, pt) falls back to
English as a WHOLE screen (never a per-string mix). Copy never calls the persona or the service a bot / AI / assistant,
never states unverifiable facts (no "online now", no reply-time promises) and never shows /commands on funnel screens.

Placeholders: {name} persona/profile name (localized + HTML-escaped by the caller in text, plain in buttons), {bio}, {price},
{days}, {date}, {opener} (the user's chosen way to start, already localized), {id}, {contact}.
"""
DB_LANGS = ("ru", "en", "uk", "de", "es", "fr", "it", "pl", "pt")       # users.lang CHECK constraint
UI_LANGS = ("en", "de", "uk", "ru")                                     # languages with full copy
LANG_NAMES = {"en": "English 🇬🇧", "de": "Deutsch 🇩🇪", "uk": "Українська 🇺🇦", "ru": "Русский 🇷🇺"}
OPENERS = ("hi", "ask", "smile", "flirt")                               # micro-engagement choices (+ "skip")

STR: dict[str, dict] = {
    "en": {
        # 18+ gate
        "greet": "Hey {name} 👋\n\nThis place is for adults only. Are you 18 or older?",
        "btn_age_yes": "✅ Yes, I'm 18+",
        "btn_age_no": "❌ No",
        "underage": "Access is only for adults (18+). Are you 18 or older?",
        # micro-engagement before the offer (what the user picks is stored as a tag; nothing is claimed about the persona)
        "intro": "<b>{name}</b> liked your profile 💛\n\nHow would you like to start?",
        "btn_op_hi": "👋 Say hi",
        "btn_op_ask": "❓ Ask a question",
        "btn_op_smile": "😄 Tell a joke",
        "btn_op_flirt": "😉 Flirt a little",
        "btn_op_skip": "👀 Just looking",
        "op_hi": "a friendly hi",
        "op_ask": "a question",
        "op_smile": "a joke",
        "op_flirt": "a little flirt",
        # profile cards
        "card_anchor": "<b>{name}</b> liked your profile 💛\n\n{bio}",
        "card_anchor_op": "<b>{name}</b> liked your profile 💛\n\n{bio}\n\nYour opener: {opener}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "card_unlocked": "<b>{name}</b>\n\n{bio}\n\nYour chat is open 💛",
        # buttons
        "btn_next": "Next profile ▶",
        "btn_boost": "🚀 Boost",
        "btn_back": "◀ Back",
        "btn_report": "⚠️ Report",
        "btn_stories_open": "🔞 Open the channel",
        "btn_open_chat": "💬 Open chat · {name}",
        "btn_home": "💛 See {name}",
        "btn_stop_reminders": "🔕 Stop reminders",
        # boost
        "boost_info": "🚀 <b>Boost</b>\n\nDialogs and private materials are available to profiles with an active Boost.\n\n<b>What the Boost gives you:</b>\n— your messages are always at the top of the list and are seen first;\n— access to content and photos that are not in the public profile;\n— full priority when new matches are picked.\n\nOnly one boost at a time. Choose a duration:",
        "invoice_boost_title": "Boost",
        "invoice_boost_desc": "Boost for {days} days: messages at the top of the list, access to private content and photos, priority in matching.",
        "boost_ok": "🚀 Boost is active until {date}. Your messages go first and the private materials are open.",
        "boost_active": "Your boost is already active until {date} 🚀",
        # unlock / after payment
        "invoice_unlock_title": "Chat · {name}",
        "invoice_unlock_desc": "Private chat: {name}. One-time unlock.",
        "unlocked_ok": "✅ {name}: chat unlocked 💛\n\nTap below to start the conversation 👇",
        "unlocked_nolink": "✅ {name}: chat unlocked! We're preparing your link and will send it here shortly 💛",
        "already_unlocked": "{name}: your chat is already open 💛",
        "chat_open_hint": "{name}: your chat is open 💛 Tap below to continue 👇",
        "pay_review": "✅ Payment received, thank you! We're finalizing it and will get back to you shortly.",
        # checkout errors
        "err_invalid": "Invalid order, please try again.",
        "err_unavailable": "This offer is no longer available.",
        "err_price": "The price has changed. Please open the offer again.",
        "err_already": "You already have this.",
        "err_busy": "Something went wrong. Please try again in a moment.",
        "err_rate": "Too many attempts in a row. Please try again a bit later.",
        # reports
        "report_pick": "What's the problem? Choose a reason:",
        "reason_spam": "Spam",
        "reason_inappropriate": "Inappropriate content",
        "reason_payment": "Payment problem",
        "reason_other": "Something else",
        "report_thanks": "Thanks for letting us know. We'll look into it.",
        "report_limit": "You've already sent several reports. Please try again later.",
        # reminders and the one-off stories promo
        "followup": ["Hey 🙂 {name} liked your profile. Want to say hello?", "{name}: her profile is waiting 💛 Take a look when you have a moment.", "That's my last reminder 🌿 You're welcome back anytime."],
        "followup_cart": "{name}: your chat is still available 💛 One tap and you can start.",
        "promo": "By the way 🔞 We also have a separate channel with 18+ stories. If you're curious, take a look. It has its own access and nothing to do with this chat.",
        # settings
        "stopped": "Done 🌿 No more reminders. You're welcome back anytime.",
        "lang_pick": "Choose your language:",
        "lang_set": "Language set to English 🇬🇧",
        "rate_limited": "You've reached today's message limit. Come back tomorrow 🙂",
        # /paysupport and the command menu
        "paysupport": "💳 <b>Payment help</b>\n\nIf a Stars payment went through but something isn't right (no access, a double charge, a wrong amount), tap the button below. Your request reaches us together with your latest payments. We'll look into it and reply here.",
        "pay_help_contact": "You can also write to us directly: @{contact}",
        "btn_pay_help": "📨 Send a request",
        "pay_help_sent": "Request #{id} is with us ✅ You can add details in one message (what happened, which payment). We'll reply here.",
        "pay_help_note_saved": "Got it, added to your request ✅",
        "pay_help_limit": "Several requests have already been sent today. We're on it, please wait for our reply.",
        "support_reply": "💬 Reply to your request #{id}:",
        "cmd_start": "Start",
        "cmd_lang": "Change language",
        "cmd_paysupport": "Payment help",
        "cmd_terms": "Terms",
        "card_match": "<b>{name}</b> liked you back 🔥\n\nShe has a lot of incoming messages at the moment, so dialogs and private materials are available only to profiles with an active Boost.\n\n<b>What the Boost gives you:</b>\n— your messages are always at the top of the list, {name} sees them first;\n— access to content and photos that are not in the public profile;\n— full priority when new matches are picked.\n\nChoose a duration to open the conversation:",
        "btn_like": "❤️ Like",
        "btn_like_sent": "💛 Like sent",
        "btn_message": "✉️ Leave a message",
        "btn_dm": "💬 Write in DM · {price} ⭐",
        "btn_boost_tier": "{icon} {label} — {price} ⭐",
        "btn_later": "Not now",
        "like_toast": "Like sent 💛",
        "msg_prompt": "✉️ {name}: write your message and send it 💛",
        "msg_placeholder": "Your message…",
        "msg_sent": "Sent ✉️",
        "msg_from": "💬 <b>{name}</b>\n\n{text}",
        "msg_need_profile": "To leave a message, open a profile and tap “✉️ Leave a message” 💛",
        "msg_too_long": "That's a bit long: please keep it under {n} characters.",
        # /terms and /help (service commands; no /command is ever printed inside copy)
        "terms": "📄 <b>Terms</b>\n\n• Adults only (18+).\n• You can like a profile. Our team reviews the like; if it is approved, it is a match.\n• Dialogs and private materials open with an active Boost for 1, 7 or 30 days (the price is shown before you pay). Only one boost is active at a time and it is not tied to a single profile.\n• The Boost gives your messages priority and access to materials that are not in the public profile. We do not promise a reply time.\n• Conversations in direct messages happen in Telegram via the contact shown after payment.\n• Messages left here are passed on to our team.\n• Stars are returned only if our team approves it after a payment request (for example a double charge or an access problem). Refunds are not automatic.\n• Payment questions: choose “Payment help” in the menu.",
        "help": "ℹ️ <b>Help</b>\n\nEverything you need is in the menu next to the message field: Start, Change language, Payment help and Terms.",
        "gate_a": "Welcome to a private space for dating.\nTo open the profile feed, subscribe to our channel with private stories: it's where the girls share what they don't post in public.\nTap the channel, subscribe and check your access 👇",
        "gate_b": "Everything here is truly private 🔒\n\nThe profile feed opens once you join our channel, where the girls tell what they keep quiet about in open places.\n\nSubscribe, then tap “Check access” 👇",
        "gate_c": "One step to the profiles 👇\n\nSubscribe to the private stories channel and tap “Check access”: the feed opens right away.",
        "btn_gate_join": "📢 Subscribe to the channel",
        "btn_gate_check": "✅ Check access",
        "gate_checking": "⏳ Checking…",
        "feed_wait": "Picking profiles for you 💫\n\nThe first ones will show up here in a couple of minutes.",
        "crush": "You have a new crush 👀\n\n<b>{name}</b> checked out your profile and liked it. Looks like you caught her eye: you can like her back or send her a few words to start talking.",
        "btn_like_back": "❤️ Like back",
        "btn_write": "💌 Write a message",
        "btn_crush_next": "➡️ Next",
        "no_more": "No other profiles yet, check back later 💛",
        "boost_nolink": "We're preparing your chat link and will send it here shortly 💛",
    },
    "de": {
        # 18+ gate
        "greet": "Hey {name} 👋\n\nDieser Bereich ist nur für Erwachsene. Bist du 18 oder älter?",
        "btn_age_yes": "✅ Ja, ich bin 18+",
        "btn_age_no": "❌ Nein",
        "underage": "Der Zugang ist nur für Erwachsene (18+). Bist du 18 oder älter?",
        # micro-engagement before the offer (what the user picks is stored as a tag; nothing is claimed about the persona)
        "intro": "<b>{name}</b> hat dein Profil geliked 💛\n\nWie möchtest du starten?",
        "btn_op_hi": "👋 Hallo sagen",
        "btn_op_ask": "❓ Eine Frage stellen",
        "btn_op_smile": "😄 Einen Witz erzählen",
        "btn_op_flirt": "😉 Ein bisschen flirten",
        "btn_op_skip": "👀 Nur schauen",
        "op_hi": "ein freundliches Hallo",
        "op_ask": "eine Frage",
        "op_smile": "ein Witz",
        "op_flirt": "ein kleiner Flirt",
        # profile cards
        "card_anchor": "<b>{name}</b> hat dein Profil geliked 💛\n\n{bio}",
        "card_anchor_op": "<b>{name}</b> hat dein Profil geliked 💛\n\n{bio}\n\nDein Einstieg: {opener}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "card_unlocked": "<b>{name}</b>\n\n{bio}\n\nDein Chat ist offen 💛",
        # buttons
        "btn_next": "Nächstes Profil ▶",
        "btn_boost": "🚀 Boost",
        "btn_back": "◀ Zurück",
        "btn_report": "⚠️ Melden",
        "btn_stories_open": "🔞 Kanal öffnen",
        "btn_open_chat": "💬 Chat öffnen · {name}",
        "btn_home": "💛 {name} ansehen",
        "btn_stop_reminders": "🔕 Erinnerungen stoppen",
        # boost
        "boost_info": "🚀 <b>Boost</b>\n\nDialoge und geschlossene Inhalte sind für Profile mit aktivem Boost verfügbar.\n\n<b>Das bringt der Boost:</b>\n— Deine Nachrichten stehen immer ganz oben und werden zuerst gesehen;\n— Zugang zu Inhalten und Fotos, die nicht im allgemeinen Profil stehen;\n— Volle Priorität bei neuen Matches.\n\nNur ein Boost gleichzeitig. Wähle die Laufzeit:",
        "invoice_boost_title": "Boost",
        "invoice_boost_desc": "Boost für {days} Tage: Nachrichten ganz oben, Zugang zu geschlossenen Inhalten und Fotos, Priorität bei neuen Matches.",
        "boost_ok": "🚀 Boost ist bis {date} aktiv. Deine Nachrichten kommen zuerst, die geschlossenen Inhalte sind offen.",
        "boost_active": "Dein Boost ist bereits bis {date} aktiv 🚀",
        # unlock / after payment
        "invoice_unlock_title": "Chat · {name}",
        "invoice_unlock_desc": "Privater Chat: {name}. Einmalige Freischaltung.",
        "unlocked_ok": "✅ {name}: Chat freigeschaltet 💛\n\nTippe unten, um das Gespräch zu starten 👇",
        "unlocked_nolink": "✅ {name}: Chat freigeschaltet! Wir bereiten deinen Link vor und schicken ihn gleich hier 💛",
        "already_unlocked": "{name}: Dein Chat ist schon offen 💛",
        "chat_open_hint": "{name}: Dein Chat ist offen 💛 Tippe unten, um weiterzumachen 👇",
        "pay_review": "✅ Zahlung erhalten, danke! Wir schließen das gerade ab und melden uns gleich.",
        # checkout errors
        "err_invalid": "Ungültige Bestellung, bitte versuche es erneut.",
        "err_unavailable": "Dieses Angebot ist nicht mehr verfügbar.",
        "err_price": "Der Preis hat sich geändert. Bitte öffne das Angebot erneut.",
        "err_already": "Das hast du bereits.",
        "err_busy": "Etwas ist schiefgelaufen. Bitte versuche es gleich noch einmal.",
        "err_rate": "Zu viele Versuche hintereinander. Bitte versuche es etwas später erneut.",
        # reports
        "report_pick": "Was ist das Problem? Wähle einen Grund:",
        "reason_spam": "Spam",
        "reason_inappropriate": "Unangemessener Inhalt",
        "reason_payment": "Problem mit der Zahlung",
        "reason_other": "Etwas anderes",
        "report_thanks": "Danke für deine Meldung. Wir kümmern uns darum.",
        "report_limit": "Du hast schon mehrere Meldungen gesendet. Bitte versuche es später erneut.",
        # reminders and the one-off stories promo
        "followup": ["Hey 🙂 {name} hat dein Profil geliked. Magst du Hallo sagen?", "{name}: Das Profil wartet auf dich 💛 Schau vorbei, wenn du einen Moment hast.", "Das war meine letzte Erinnerung 🌿 Du bist jederzeit willkommen."],
        "followup_cart": "{name}: Dein Chat ist noch verfügbar 💛 Ein Tipp und du kannst loslegen.",
        "promo": "Übrigens 🔞 Wir haben auch einen separaten Kanal mit 18+ Stories. Wenn du neugierig bist, schau gern vorbei. Er hat einen eigenen Zugang und mit diesem Chat nichts zu tun.",
        # settings
        "stopped": "Erledigt 🌿 Keine Erinnerungen mehr. Du bist jederzeit willkommen.",
        "lang_pick": "Wähle deine Sprache:",
        "lang_set": "Sprache auf Deutsch gestellt 🇩🇪",
        "rate_limited": "Du hast das Nachrichtenlimit für heute erreicht. Komm morgen wieder 🙂",
        # /paysupport and the command menu
        "paysupport": "💳 <b>Hilfe zur Zahlung</b>\n\nWenn eine Stars-Zahlung durchging, aber etwas nicht stimmt (kein Zugang, doppelt abgebucht, falscher Betrag), tippe unten auf den Button. Deine Anfrage erreicht uns zusammen mit deinen letzten Zahlungen. Wir prüfen den Fall und antworten dir hier.",
        "pay_help_contact": "Du kannst uns auch direkt schreiben: @{contact}",
        "btn_pay_help": "📨 Anfrage senden",
        "pay_help_sent": "Anfrage #{id} ist bei uns ✅ Du kannst in einer Nachricht Details ergänzen (was passiert ist, welche Zahlung). Wir antworten dir hier.",
        "pay_help_note_saved": "Alles klar, zu deiner Anfrage hinzugefügt ✅",
        "pay_help_limit": "Heute wurden schon mehrere Anfragen gesendet. Wir kümmern uns darum, bitte warte auf unsere Antwort.",
        "support_reply": "💬 Antwort auf deine Anfrage #{id}:",
        "cmd_start": "Start",
        "cmd_lang": "Sprache ändern",
        "cmd_paysupport": "Hilfe zur Zahlung",
        "cmd_terms": "Bedingungen",
        "card_match": "<b>{name}</b> hat das Like erwidert 🔥\n\nSie hat gerade viele Nachrichten, deshalb sind Dialoge und geschlossene Inhalte nur für Profile mit aktivem Boost verfügbar.\n\n<b>Das bringt der Boost:</b>\n— Deine Nachrichten stehen immer ganz oben, {name} sieht sie als Erste;\n— Zugang zu Inhalten und Fotos, die nicht im allgemeinen Profil stehen;\n— Volle Priorität bei neuen Matches.\n\nWähle die Laufzeit, um den Chat zu öffnen:",
        "btn_like": "❤️ Liken",
        "btn_like_sent": "💛 Like gesendet",
        "btn_message": "✉️ Nachricht hinterlassen",
        "btn_dm": "💬 Per DM schreiben · {price} ⭐",
        "btn_boost_tier": "{icon} {label} — {price} ⭐",
        "btn_later": "Jetzt nicht",
        "like_toast": "Like gesendet 💛",
        "msg_prompt": "✉️ {name}: Schreib deine Nachricht und sende sie ab 💛",
        "msg_placeholder": "Deine Nachricht…",
        "msg_sent": "Gesendet ✉️",
        "msg_from": "💬 <b>{name}</b>\n\n{text}",
        "msg_need_profile": "Um eine Nachricht zu hinterlassen, öffne ein Profil und tippe auf „✉️ Nachricht hinterlassen“ 💛",
        "msg_too_long": "Das ist etwas lang: Bitte höchstens {n} Zeichen.",
        # /terms and /help (service commands; no /command is ever printed inside copy)
        "terms": "📄 <b>Bedingungen</b>\n\n• Nur für Erwachsene (18+).\n• Du kannst ein Profil liken. Unser Team prüft das Like; wird es bestätigt, habt ihr ein Match.\n• Dialoge und geschlossene Inhalte öffnen sich mit einem aktiven Boost für 1, 7 oder 30 Tage (der Preis ist vor der Zahlung sichtbar). Es ist immer nur ein Boost aktiv und er ist nicht an ein einzelnes Profil gebunden.\n• Der Boost gibt deinen Nachrichten Priorität und Zugang zu Inhalten, die nicht im allgemeinen Profil stehen. Eine Antwortzeit versprechen wir nicht.\n• Die Unterhaltung in privaten Nachrichten läuft in Telegram über den Kontakt, der nach der Zahlung angezeigt wird.\n• Hier hinterlassene Nachrichten werden an unser Team weitergegeben.\n• Stars werden nur erstattet, wenn unser Team das nach einer Zahlungsanfrage freigibt (zum Beispiel bei doppelter Abbuchung oder einem Zugangsproblem). Erstattungen erfolgen nicht automatisch.\n• Fragen zur Zahlung: Wähle im Menü „Zahlungshilfe“.",
        "help": "ℹ️ <b>Hilfe</b>\n\nAlles Wichtige findest du im Menü neben dem Eingabefeld: Start, Sprache ändern, Hilfe zur Zahlung und Bedingungen.",
        "gate_a": "Willkommen in einem geschlossenen Raum zum Kennenlernen.\nUm den Profil-Feed zu öffnen, abonniere unseren Kanal mit privaten Geschichten: Dort teilen die Mädels, was sie nicht öffentlich posten.\nTippe auf den Kanal, abonniere und prüfe deinen Zugang 👇",
        "gate_b": "Hier ist wirklich alles privat 🔒\n\nDer Profil-Feed öffnet sich, sobald du unserem Kanal beigetreten bist: Dort erzählen die Mädels, worüber sie an offenen Orten schweigen.\n\nAbonniere und tippe auf „Zugang prüfen“ 👇",
        "gate_c": "Ein Schritt bis zu den Profilen 👇\n\nAbonniere den Kanal mit privaten Geschichten und tippe auf „Zugang prüfen“: Der Feed öffnet sich gleich.",
        "btn_gate_join": "📢 Kanal abonnieren",
        "btn_gate_check": "✅ Zugang prüfen",
        "gate_checking": "⏳ Wir prüfen …",
        "feed_wait": "Wir suchen Profile für dich 💫\n\nDie ersten erscheinen hier in ein paar Minuten.",
        "crush": "Du hast eine neue Sympathie 👀\n\n<b>{name}</b> hat sich dein Profil angesehen und ein Like gegeben. Du scheinst ihr zu gefallen: Du kannst das Like erwidern oder ihr gleich ein paar Worte schreiben, um ins Gespräch zu kommen.",
        "btn_like_back": "❤️ Like erwidern",
        "btn_write": "💌 Nachricht schreiben",
        "btn_crush_next": "➡️ Weiter",
        "no_more": "Noch keine weiteren Profile, schau später wieder vorbei 💛",
        "boost_nolink": "Wir bereiten deinen Chat-Link vor und schicken ihn gleich hier 💛",
    },
    "uk": {
        # 18+ gate
        "greet": "Привіт, {name} 👋\n\nЦей розділ лише для дорослих. Тобі вже є 18?",
        "btn_age_yes": "✅ Так, мені 18+",
        "btn_age_no": "❌ Ні",
        "underage": "Доступ лише для дорослих (18+). Тобі вже є 18?",
        # micro-engagement before the offer (what the user picks is stored as a tag; nothing is claimed about the persona)
        "intro": "<b>{name}</b> вподобала твій профіль 💛\n\nЯк ти хочеш почати?",
        "btn_op_hi": "👋 Привітатись",
        "btn_op_ask": "❓ Поставити запитання",
        "btn_op_smile": "😄 Пожартувати",
        "btn_op_flirt": "😉 Трохи пофліртувати",
        "btn_op_skip": "👀 Просто дивлюсь",
        "op_hi": "привітання",
        "op_ask": "запитання",
        "op_smile": "жарт",
        "op_flirt": "легкий флірт",
        # profile cards
        "card_anchor": "<b>{name}</b> вподобала твій профіль 💛\n\n{bio}",
        "card_anchor_op": "<b>{name}</b> вподобала твій профіль 💛\n\n{bio}\n\nТвій початок: {opener}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "card_unlocked": "<b>{name}</b>\n\n{bio}\n\nТвій чат відкрито 💛",
        # buttons
        "btn_next": "Наступний профіль ▶",
        "btn_boost": "🚀 Буст",
        "btn_back": "◀ Назад",
        "btn_report": "⚠️ Поскаржитись",
        "btn_stories_open": "🔞 Відкрити канал",
        "btn_open_chat": "💬 Відкрити чат · {name}",
        "btn_home": "💛 Профіль · {name}",
        "btn_stop_reminders": "🔕 Вимкнути нагадування",
        # boost
        "boost_info": "🚀 <b>Буст</b>\n\nДіалоги та закриті матеріали доступні для профілів з активним Бустом.\n\n<b>Що дає Буст:</b>\n— твої повідомлення завжди нагорі списку, їх бачать першими;\n— доступ до контенту та фото, яких немає в загальній анкеті;\n— повний пріоритет під час підбору нових збігів.\n\nОдночасно діє один буст. Обери термін:",
        "invoice_boost_title": "Буст",
        "invoice_boost_desc": "Буст на {days} дн.: повідомлення нагорі списку, доступ до закритого контенту та фото, пріоритет під час підбору.",
        "boost_ok": "🚀 Буст активний до {date}. Твої повідомлення йдуть першими, закриті матеріали відкрито.",
        "boost_active": "Твій буст уже активний до {date} 🚀",
        # unlock / after payment
        "invoice_unlock_title": "Чат · {name}",
        "invoice_unlock_desc": "Приватний чат: {name}. Разове відкриття.",
        "unlocked_ok": "✅ {name}: чат відкрито 💛\n\nНатисни нижче, щоб почати розмову 👇",
        "unlocked_nolink": "✅ {name}: чат відкрито! Ми готуємо твоє посилання й скоро надішлемо його тут 💛",
        "already_unlocked": "{name}: твій чат уже відкрито 💛",
        "chat_open_hint": "{name}: твій чат відкрито 💛 Натисни нижче, щоб продовжити 👇",
        "pay_review": "✅ Оплату отримано, дякуємо! Ми завершуємо налаштування і скоро напишемо.",
        # checkout errors
        "err_invalid": "Некоректне замовлення, спробуй ще раз.",
        "err_unavailable": "Ця пропозиція вже недоступна.",
        "err_price": "Ціна змінилась. Відкрий пропозицію ще раз.",
        "err_already": "Це в тебе вже є.",
        "err_busy": "Щось пішло не так. Спробуй ще раз за мить.",
        "err_rate": "Забагато спроб поспіль. Спробуй трохи пізніше.",
        # reports
        "report_pick": "У чому проблема? Обери причину:",
        "reason_spam": "Спам",
        "reason_inappropriate": "Неприйнятний вміст",
        "reason_payment": "Проблема з оплатою",
        "reason_other": "Інше",
        "report_thanks": "Дякуємо за повідомлення. Ми розберемось.",
        "report_limit": "Скарг уже надіслано кілька. Спробуй пізніше.",
        # reminders and the one-off stories promo
        "followup": ["Привіт 🙂 {name} вподобала твій профіль. Привітаєшся?", "{name}: профіль чекає на тебе 💛 Зазирни, коли буде хвилинка.", "Це останнє нагадування 🌿 Ти завжди можеш повернутись."],
        "followup_cart": "{name}: твій чат усе ще доступний 💛 Один дотик, і можна починати.",
        "promo": "До речі 🔞 У нас є окремий канал з 18+ історіями. Якщо цікаво, загляни. Доступ там власний, до цього чату він не належить.",
        # settings
        "stopped": "Готово 🌿 Нагадувань більше не буде. Ти завжди можеш повернутись.",
        "lang_pick": "Обери мову:",
        "lang_set": "Мову змінено на українську 🇺🇦",
        "rate_limited": "Ліміт повідомлень на сьогодні вичерпано. Повертайся завтра 🙂",
        # /paysupport and the command menu
        "paysupport": "💳 <b>Допомога з оплатою</b>\n\nЯкщо оплата Stars пройшла, але щось не так (немає доступу, подвійне списання, неправильна сума), натисни кнопку нижче. Запит дійде до нас разом із твоїми останніми платежами. Ми розберемось і відповімо тут.",
        "pay_help_contact": "Можеш також написати нам напряму: @{contact}",
        "btn_pay_help": "📨 Надіслати запит",
        "pay_help_sent": "Запит №{id} у нас ✅ Можеш одним повідомленням додати подробиці (що сталося, який платіж). Ми відповімо тут.",
        "pay_help_note_saved": "Прийнято, додано до запиту ✅",
        "pay_help_limit": "Сьогодні вже надіслано кілька запитів. Ми розбираємось, дочекайся відповіді.",
        "support_reply": "💬 Відповідь на запит №{id}:",
        "cmd_start": "Почати",
        "cmd_lang": "Змінити мову",
        "cmd_paysupport": "Допомога з оплатою",
        "cmd_terms": "Умови",
        "card_match": "<b>{name}</b> відповіла взаємністю 🔥\n\nУ неї зараз багато вхідних, тому діалоги та закриті матеріали доступні лише для профілів з активним Бустом.\n\n<b>Що дає Буст:</b>\n— твої повідомлення завжди нагорі списку, {name} бачить їх першою;\n— доступ до контенту та фото, яких немає в загальній анкеті;\n— повний пріоритет під час підбору нових збігів.\n\nОбери термін дії, щоб відкрити листування:",
        "btn_like": "❤️ Вподобати",
        "btn_like_sent": "💛 Лайк надіслано",
        "btn_message": "✉️ Залишити повідомлення",
        "btn_dm": "💬 Написати в особисті · {price} ⭐",
        "btn_boost_tier": "{icon} {label} — {price} ⭐",
        "btn_later": "Не зараз",
        "like_toast": "Лайк надіслано 💛",
        "msg_prompt": "✉️ {name}: напиши своє повідомлення й надішли його 💛",
        "msg_placeholder": "Твоє повідомлення…",
        "msg_sent": "Надіслано ✉️",
        "msg_from": "💬 <b>{name}</b>\n\n{text}",
        "msg_need_profile": "Щоб залишити повідомлення, відкрий профіль і натисни «✉️ Залишити повідомлення» 💛",
        "msg_too_long": "Трохи задовго: будь ласка, не більше {n} символів.",
        # /terms and /help (service commands; no /command is ever printed inside copy)
        "terms": "📄 <b>Умови</b>\n\n• Лише для дорослих (18+).\n• Ти можеш поставити лайк профілю. Лайк розглядає наша команда; якщо його схвалено, у вас збіг.\n• Діалоги та закриті матеріали відкриваються з активним Бустом на 1, 7 або 30 днів (ціна видна до оплати). Одночасно діє один буст, він не прив’язаний до одного профілю.\n• Буст дає пріоритет твоїм повідомленням і доступ до матеріалів, яких немає в загальній анкеті. Термін відповіді ми не обіцяємо.\n• Листування в особистих повідомленнях іде в Telegram за контактом, який показано після оплати.\n• Повідомлення, залишені тут, передаються команді.\n• Stars повертаються лише якщо наша команда погодить це після звернення щодо оплати (наприклад, подвійне списання або проблема з доступом). Повернення не відбувається автоматично.\n• Питання щодо оплати: обери в меню «Допомога з оплатою».",
        "help": "ℹ️ <b>Допомога</b>\n\nУсе потрібне є в меню біля поля введення: Почати, Змінити мову, Допомога з оплатою та Умови.",
        "gate_a": "Ласкаво просимо до закритого простору для знайомств.\nЩоб відкрити стрічку анкет, підпишись на наш канал з приватними історіями — там дівчата діляться тим, що не викладають у відкритий доступ.\nНатискай на канал, підписуйся та перевіряй доступ 👇",
        "gate_b": "Тут усе справді закрите 🔒\n\nСтрічка анкет відкривається після підписки на наш канал: там дівчата розповідають те, про що мовчать у відкритих місцях.\n\nПідпишись і натисни «Перевірити доступ» 👇",
        "gate_c": "Один крок до анкет 👇\n\nПідпишись на канал з приватними історіями та натисни «Перевірити доступ»: стрічка відкриється одразу.",
        "btn_gate_join": "📢 Підписатися на канал",
        "btn_gate_check": "✅ Перевірити доступ",
        "gate_checking": "⏳ Перевіряємо…",
        "feed_wait": "Добираємо для тебе анкети 💫\n\nПерші з’являться тут за пару хвилин.",
        "crush": "У тебе нова симпатія 👀\n\n<b>{name}</b> подивилась на твій профіль і поставила лайк. Схоже, ти їй припав до душі — можеш відповісти взаємністю або одразу написати їй пару слів, щоб почати спілкування.",
        "btn_like_back": "❤️ Лайкнути у відповідь",
        "btn_write": "💌 Написати повідомлення",
        "btn_crush_next": "➡️ Наступна",
        "no_more": "Інших анкет поки немає, загляни пізніше 💛",
        "boost_nolink": "Ми готуємо посилання на чат і надішлемо його сюди зовсім скоро 💛",
    },
    "ru": {
        # 18+ gate
        "greet": "Привет, {name} 👋\n\nЭтот раздел только для взрослых. Тебе уже есть 18?",
        "btn_age_yes": "✅ Да, мне 18+",
        "btn_age_no": "❌ Нет",
        "underage": "Доступ только для взрослых (18+). Тебе уже есть 18?",
        # micro-engagement before the offer (what the user picks is stored as a tag; nothing is claimed about the persona)
        "intro": "<b>{name}</b> поставила лайк твоему профилю 💛\n\nКак хочешь начать?",
        "btn_op_hi": "👋 Поздороваться",
        "btn_op_ask": "❓ Задать вопрос",
        "btn_op_smile": "😄 Пошутить",
        "btn_op_flirt": "😉 Немного пофлиртовать",
        "btn_op_skip": "👀 Просто смотрю",
        "op_hi": "приветствие",
        "op_ask": "вопрос",
        "op_smile": "шутка",
        "op_flirt": "лёгкий флирт",
        # profile cards
        "card_anchor": "<b>{name}</b> поставила лайк твоему профилю 💛\n\n{bio}",
        "card_anchor_op": "<b>{name}</b> поставила лайк твоему профилю 💛\n\n{bio}\n\nТвой старт: {opener}.",
        "card_other": "<b>{name}</b>\n\n{bio}",
        "card_unlocked": "<b>{name}</b>\n\n{bio}\n\nТвой чат открыт 💛",
        # buttons
        "btn_next": "Следующий профиль ▶",
        "btn_boost": "🚀 Буст",
        "btn_back": "◀ Назад",
        "btn_report": "⚠️ Пожаловаться",
        "btn_stories_open": "🔞 Открыть канал",
        "btn_open_chat": "💬 Открыть чат · {name}",
        "btn_home": "💛 Профиль · {name}",
        "btn_stop_reminders": "🔕 Отключить напоминания",
        # boost
        "boost_info": "🚀 <b>Буст</b>\n\nДиалоги и закрытые материалы доступны для профилей с активным Бустом.\n\n<b>Что даёт Буст:</b>\n— твои сообщения всегда наверху списка, их видят первыми;\n— доступ к контенту и фото, которых нет в общей анкете;\n— полный приоритет при подборе новых совпадений.\n\nОдновременно действует один буст. Выбери срок:",
        "invoice_boost_title": "Буст",
        "invoice_boost_desc": "Буст на {days} дн.: сообщения наверху списка, доступ к закрытому контенту и фото, приоритет при подборе.",
        "boost_ok": "🚀 Буст активен до {date}. Твои сообщения идут первыми, закрытые материалы открыты.",
        "boost_active": "Твой буст уже активен до {date} 🚀",
        # unlock / after payment
        "invoice_unlock_title": "Чат · {name}",
        "invoice_unlock_desc": "Приватный чат: {name}. Разовое открытие.",
        "unlocked_ok": "✅ {name}: чат открыт 💛\n\nНажми ниже, чтобы начать разговор 👇",
        "unlocked_nolink": "✅ {name}: чат открыт! Мы готовим твою ссылку и скоро пришлём её здесь 💛",
        "already_unlocked": "{name}: твой чат уже открыт 💛",
        "chat_open_hint": "{name}: твой чат открыт 💛 Нажми ниже, чтобы продолжить 👇",
        "pay_review": "✅ Оплата получена, спасибо! Мы завершаем настройку и скоро напишем.",
        # checkout errors
        "err_invalid": "Некорректный заказ, попробуй ещё раз.",
        "err_unavailable": "Это предложение больше недоступно.",
        "err_price": "Цена изменилась. Открой предложение заново.",
        "err_already": "Это у тебя уже есть.",
        "err_busy": "Что-то пошло не так. Попробуй ещё раз через минуту.",
        "err_rate": "Слишком много попыток подряд. Попробуй чуть позже.",
        # reports
        "report_pick": "В чём проблема? Выбери причину:",
        "reason_spam": "Спам",
        "reason_inappropriate": "Неприемлемый контент",
        "reason_payment": "Проблема с оплатой",
        "reason_other": "Другое",
        "report_thanks": "Спасибо за сообщение. Мы разберёмся.",
        "report_limit": "Жалоб уже отправлено несколько. Попробуй позже.",
        # reminders and the one-off stories promo
        "followup": ["Привет 🙂 {name} поставила лайк твоему профилю. Скажешь ей привет?", "{name}: профиль ждёт тебя 💛 Загляни, когда будет минутка.", "Это последнее напоминание 🌿 Возвращаться можно в любой момент."],
        "followup_cart": "{name}: твой чат всё ещё доступен 💛 Одно касание, и можно начинать.",
        "promo": "Кстати 🔞 У нас есть отдельный канал с 18+ историями. Если интересно, загляни. Доступ там свой, к этому чату он не относится.",
        # settings
        "stopped": "Готово 🌿 Напоминаний больше не будет. Возвращаться можно в любой момент.",
        "lang_pick": "Выбери язык:",
        "lang_set": "Язык изменён на русский 🇷🇺",
        "rate_limited": "Лимит сообщений на сегодня исчерпан. Возвращайся завтра 🙂",
        # /paysupport and the command menu
        "paysupport": "💳 <b>Помощь с оплатой</b>\n\nЕсли оплата Stars прошла, но что-то не так (нет доступа, двойное списание, неверная сумма), нажми кнопку ниже. Запрос придёт к нам вместе с твоими последними платежами. Мы разберёмся и ответим здесь.",
        "pay_help_contact": "Можешь также написать нам напрямую: @{contact}",
        "btn_pay_help": "📨 Отправить запрос",
        "pay_help_sent": "Запрос №{id} у нас ✅ Можешь одним сообщением добавить подробности (что случилось, какой платёж). Мы ответим здесь.",
        "pay_help_note_saved": "Принято, добавлено к запросу ✅",
        "pay_help_limit": "Сегодня уже отправлено несколько запросов. Мы разбираемся, дождись ответа.",
        "support_reply": "💬 Ответ на запрос №{id}:",
        "cmd_start": "Начать",
        "cmd_lang": "Сменить язык",
        "cmd_paysupport": "Помощь с оплатой",
        "cmd_terms": "Условия",
        "card_match": "<b>{name}</b> ответила взаимностью 🔥\n\nУ неё сейчас много входящих, поэтому диалоги и закрытые материалы доступны только для профилей с активным Бустом.\n\n<b>Что даёт Буст:</b>\n— твои сообщения всегда наверху списка, {name} видит их первой;\n— доступ к контенту и фото, которых нет в общей анкете;\n— полный приоритет при подборе новых совпадений.\n\nВыбери срок действия, чтобы открыть переписку:",
        "btn_like": "❤️ Лайк",
        "btn_like_sent": "💛 Лайк отправлен",
        "btn_message": "✉️ Оставить сообщение",
        "btn_dm": "💬 Написать в личку · {price} ⭐",
        "btn_boost_tier": "{icon} {label} — {price} ⭐",
        "btn_later": "Не сейчас",
        "like_toast": "Лайк отправлен 💛",
        "msg_prompt": "✉️ {name}: напиши своё сообщение и отправь его 💛",
        "msg_placeholder": "Твоё сообщение…",
        "msg_sent": "Отправлено ✉️",
        "msg_from": "💬 <b>{name}</b>\n\n{text}",
        "msg_need_profile": "Чтобы оставить сообщение, открой профиль и нажми «✉️ Оставить сообщение» 💛",
        "msg_too_long": "Многовато: пожалуйста, не больше {n} символов.",
        # /terms and /help (service commands; no /command is ever printed inside copy)
        "terms": "📄 <b>Условия</b>\n\n• Только для взрослых (18+).\n• Ты можешь поставить лайк профилю. Лайк рассматривает наша команда; если он одобрен, у вас совпадение.\n• Диалоги и закрытые материалы открываются с активным Бустом на 1, 7 или 30 дней (цена видна до оплаты). Одновременно действует один буст, он не привязан к одному профилю.\n• Буст даёт приоритет твоим сообщениям и доступ к материалам, которых нет в общей анкете. Срок ответа мы не обещаем.\n• Переписка в личных сообщениях идёт в Telegram по контакту, который показан после оплаты.\n• Сообщения, оставленные здесь, передаются команде.\n• Stars возвращаются только если наша команда одобрит это после обращения по оплате (например, двойное списание или проблема с доступом). Возврат не происходит автоматически.\n• Вопросы по оплате: выбери в меню «Помощь с оплатой».",
        "help": "ℹ️ <b>Помощь</b>\n\nВсё нужное есть в меню рядом с полем ввода: Начать, Сменить язык, Помощь с оплатой и Условия.",
        "gate_a": "Добро пожаловать в закрытое пространство для знакомств.\nЧтобы открыть ленту анкет, подпишись на наш канал с приватными историями — там девчонки делятся тем, что не выкладывают в открытый доступ.\nЖми на канал, подписывайся и проверяй доступ 👇",
        "gate_b": "Тут всё по-настоящему закрыто 🔒\n\nЛента анкет открывается после подписки на наш канал: там девчонки рассказывают то, о чём молчат в открытых местах.\n\nПодпишись и нажми «Проверить доступ» 👇",
        "gate_c": "Один шаг до анкет 👇\n\nПодпишись на канал с приватными историями и нажми «Проверить доступ»: лента откроется сразу.",
        "btn_gate_join": "📢 Подписаться на канал",
        "btn_gate_check": "✅ Проверить доступ",
        "gate_checking": "⏳ Проверяем…",
        "feed_wait": "Подбираем для тебя анкеты 💫\n\nПервые появятся здесь через пару минут.",
        "crush": "У тебя новая симпатия 👀\n\n<b>{name}</b> посмотрела твой профиль и поставила лайк. Кажется, ты ей приглянулся — можешь ответить взаимностью или сразу написать ей пару слов, чтобы начать общение.",
        "btn_like_back": "❤️ Лайкнуть в ответ",
        "btn_write": "💌 Написать сообщение",
        "btn_crush_next": "➡️ Следующая",
        "no_more": "Других анкет пока нет, загляни позже 💛",
        "boost_nolink": "Мы готовим ссылку на чат и пришлём её сюда совсем скоро 💛",
    },
}


# Day-count words for the boost buttons ("1 день", "7 дней", "30 дней"). Kept outside STR on purpose: the number of plural forms differs per language.
DAY_FORMS = {"en": ("{n} day", "{n} days"), "de": ("{n} Tag", "{n} Tage"),
             "ru": ("{n} день", "{n} дня", "{n} дней"), "uk": ("{n} день", "{n} дні", "{n} днів")}
TIER_ICONS = ("⚡️", "🔥", "👑")                                          # shortest -> longest boost; more tiers reuse the last icon


def days_label(lang: str | None, n: int) -> str:
    forms = DAY_FORMS[ui_lang(lang)]
    if len(forms) == 2:
        return forms[0 if n == 1 else 1].format(n=n)
    if n % 10 == 1 and n % 100 != 11:
        i = 0
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        i = 1
    else:
        i = 2
    return forms[i].format(n=n)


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
