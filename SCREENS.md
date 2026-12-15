# Funnel screens, rendered from the real code

Photo + caption where a photo is set. Buttons shown as `[ label ]`, one row per line.


---
## en

**1. 18+ question**

```
Hey Ann 👋

This place is for adults only. Are you 18 or older?
    [ ✅ Yes, I'm 18+ ]  [ ❌ No ]
```

**1b. After “No”: warning, and the question again (as often as needed)**

```
Access is only for adults (18+). Are you 18 or older?
    [ ✅ Yes, I'm 18+ ]  [ ❌ No ]
```

**2. Intro (one tap before the profile)**

```
**Vika** liked your profile 💛

How would you like to start?
    [ 👋 Say hi ]  [ ❓ Ask a question ]
    [ 😄 Tell a joke ]
    [ 😉 Flirt a little ]
    [ 👀 Just looking ]
```

**3. Profile, no pick (“Just looking”)**

```
**Vika** liked your profile 💛

Warm, curious and a little playful. Loves late-night chats, good music and spontaneous plans.
    [ ❤️ Like ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**3b. Profile after the pick “smile”**

```
**Vika** liked your profile 💛

Warm, curious and a little playful. Loves late-night chats, good music and spontaneous plans.

Your opener: a joke.
```

**3c. Same profile after the like (keyboard of the same message)**

```
**Vika** liked your profile 💛

Warm, curious and a little playful. Loves late-night chats, good music and spontaneous plans.
    [ 💛 Like sent ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**3d. A profile without copy in this language (whole card in English)**

```
**Zoe**

Easygoing, loves hiking and board games.
    [ ❤️ Like ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**4. Match (the admin approved the like)**

```
**Vika** liked you back 🔥

She has a lot of incoming messages at the moment, so dialogs and private materials are available only to profiles with an active Boost.

**What the Boost gives you:**
— your messages are always at the top of the list, Vika sees them first;
— access to content and photos that are not in the public profile;
— full priority when new matches are picked.

Choose a duration to open the conversation:
    [ ⚡️ 1 day — 250 ⭐ ]
    [ 🔥 7 days — 500 ⭐ ]
    [ 👑 30 days — 1000 ⭐ ]
    [ ✉️ Leave a message ]
    [ ⚠️ Report ]
```

**5. “Leave a message”: prompt (opens the reply field)**

```
✉️ Vika: write your message and send it 💛

[input hint: Your message…]
```

**5b. After sending**

```
Sent ✉️
    [ 💛 See Vika ]
```

**5c. The profile answers (the admin replies to the message card)**

```
💬 **Vika**

Hi! Great to hear from you 💛
    [ ✉️ Leave a message ]
```

**5d. Message too long**

```
That's a bit long: please keep it under 1000 characters.
```

**5e. Text typed without choosing a profile**

```
To leave a message, open a profile and tap “✉️ Leave a message” 💛
    [ 💛 See Vika ]
```

**6. Boost offer (own message: after the first like, then every BOOST_PROMO_EVERY-th profile; never inside a profile)**

```
🚀 **Boost**

Dialogs and private materials are available to profiles with an active Boost.

**What the Boost gives you:**
— your messages are always at the top of the list and are seen first;
— access to content and photos that are not in the public profile;
— full priority when new matches are picked.

Only one boost at a time. Choose a duration:
    [ ⚡️ 1 day — 250 ⭐ ]
    [ 🔥 7 days — 500 ⭐ ]
    [ 👑 30 days — 1000 ⭐ ]
    [ Not now ]
```

**7. Invoices (Telegram payment sheet)**

```
Chat · Vika
Private chat: Vika. One-time unlock.
100 ⭐

Boost · Boost for 1 days: messages at the top of the list, access to private content and photos, priority in matching.
250 ⭐
Boost · Boost for 7 days: messages at the top of the list, access to private content and photos, priority in matching.
500 ⭐
Boost · Boost for 30 days: messages at the top of the list, access to private content and photos, priority in matching.
1000 ⭐
```

**8. After the DM payment (chat unlocked)**

```
✅ Vika: chat unlocked 💛

Tap below to start the conversation 👇
    [ 💬 Open chat · Vika ]
    [ 🚀 Boost ]
    [ ⚠️ Report ]
```

**8b. After a boost**

```
🚀 Boost is active until 07.12.2026. Your messages go first and the private materials are open.
```

**8c. Chat unlocked, link not set yet**

```
✅ Vika: chat unlocked! We're preparing your link and will send it here shortly 💛
```

**9.1 Reminder 1 (24 h / 4 d / 10 d)**

```
Hey 🙂 Vika liked your profile. Want to say hello?
    [ 💛 See Vika ]
    [ 🔕 Stop reminders ]
```

**9.2 Reminder 2 (24 h / 4 d / 10 d)**

```
Vika: her profile is waiting 💛 Take a look when you have a moment.
    [ 💛 See Vika ]
    [ 🔕 Stop reminders ]
```

**9.3 Reminder 3 (24 h / 4 d / 10 d)**

```
That's my last reminder 🌿 You're welcome back anytime.
    [ 💛 See Vika ]
    [ 🔕 Stop reminders ]
```

**9.4 Reminder 1 after an abandoned checkout**

```
Vika: your chat is still available 💛 One tap and you can start.
    [ 💬 Write in DM · 100 ⭐ ]
    [ 🔕 Stop reminders ]
```

**10. Stories-channel promo** (15 min after 18+, then every PROMO_REPEAT_DAYS = 2 days; /stop or the button stops it)

```
By the way 🔞 We also have a separate channel with 18+ stories. If you're curious, take a look. It has its own access and nothing to do with this chat.
    [ 🔞 Open the channel ]  → channel link
```

**11. After opting out**

```
Done 🌿 No more reminders. You're welcome back anytime.
```

**12. /paysupport**

```
💳 **Payment help**

If a Stars payment went through but something isn't right (no access, a double charge, a wrong amount), tap the button below. Your request reaches us together with your latest payments. We'll look into it and reply here.

You can also write to us directly: @support_name
```

**13. /terms**

```
📄 **Terms**

• Adults only (18+).
• You can like a profile. Our team reviews the like; if it is approved, it is a match.
• Dialogs and private materials open with an active Boost for 1, 7 or 30 days (the price is shown before you pay). Only one boost is active at a time and it is not tied to a single profile.
• The Boost gives your messages priority and access to materials that are not in the public profile. We do not promise a reply time.
• Conversations in direct messages happen in Telegram via the contact shown after payment.
• Messages left here are passed on to our team.
• Stars are returned only if our team approves it after a payment request (for example a double charge or an access problem). Refunds are not automatic.
• Payment questions: choose “Payment help” in the menu.
```

**14. /help**

```
ℹ️ **Help**

Everything you need is in the menu next to the message field: Start, Change language, Payment help and Terms.
```


---
## de

**1. 18+ question**

```
Hey Ann 👋

Dieser Bereich ist nur für Erwachsene. Bist du 18 oder älter?
    [ ✅ Ja, ich bin 18+ ]  [ ❌ Nein ]
```

**1b. After “No”: warning, and the question again (as often as needed)**

```
Der Zugang ist nur für Erwachsene (18+). Bist du 18 oder älter?
    [ ✅ Ja, ich bin 18+ ]  [ ❌ Nein ]
```

**2. Intro (one tap before the profile)**

```
**Vika** hat dein Profil geliked 💛

Wie möchtest du starten?
    [ 👋 Hallo sagen ]  [ ❓ Eine Frage stellen ]
    [ 😄 Einen Witz erzählen ]
    [ 😉 Ein bisschen flirten ]
    [ 👀 Nur schauen ]
```

**3. Profile, no pick (“Just looking”)**

```
**Vika** hat dein Profil geliked 💛

Herzlich, neugierig und ein bisschen verspielt. Liebt späte Gespräche, gute Musik und spontane Pläne.
    [ ❤️ Liken ]  [ Nächstes Profil ▶ ]
    [ ✉️ Nachricht hinterlassen ]  [ ⚠️ Melden ]
```

**3b. Profile after the pick “smile”**

```
**Vika** hat dein Profil geliked 💛

Herzlich, neugierig und ein bisschen verspielt. Liebt späte Gespräche, gute Musik und spontane Pläne.

Dein Einstieg: ein Witz.
```

**3c. Same profile after the like (keyboard of the same message)**

```
**Vika** hat dein Profil geliked 💛

Herzlich, neugierig und ein bisschen verspielt. Liebt späte Gespräche, gute Musik und spontane Pläne.
    [ 💛 Like gesendet ]  [ Nächstes Profil ▶ ]
    [ ✉️ Nachricht hinterlassen ]  [ ⚠️ Melden ]
```

**3d. A profile without copy in this language (whole card in English)**

```
**Zoe**

Easygoing, loves hiking and board games.
    [ ❤️ Like ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**4. Match (the admin approved the like)**

```
**Vika** hat das Like erwidert 🔥

Sie hat gerade viele Nachrichten, deshalb sind Dialoge und geschlossene Inhalte nur für Profile mit aktivem Boost verfügbar.

**Das bringt der Boost:**
— Deine Nachrichten stehen immer ganz oben, Vika sieht sie als Erste;
— Zugang zu Inhalten und Fotos, die nicht im allgemeinen Profil stehen;
— Volle Priorität bei neuen Matches.

Wähle die Laufzeit, um den Chat zu öffnen:
    [ ⚡️ 1 Tag — 250 ⭐ ]
    [ 🔥 7 Tage — 500 ⭐ ]
    [ 👑 30 Tage — 1000 ⭐ ]
    [ ✉️ Nachricht hinterlassen ]
    [ ⚠️ Melden ]
```

**5. “Leave a message”: prompt (opens the reply field)**

```
✉️ Vika: Schreib deine Nachricht und sende sie ab 💛

[input hint: Deine Nachricht…]
```

**5b. After sending**

```
Gesendet ✉️
    [ 💛 Vika ansehen ]
```

**5c. The profile answers (the admin replies to the message card)**

```
💬 **Vika**

Hi! Great to hear from you 💛
    [ ✉️ Nachricht hinterlassen ]
```

**5d. Message too long**

```
Das ist etwas lang: Bitte höchstens 1000 Zeichen.
```

**5e. Text typed without choosing a profile**

```
Um eine Nachricht zu hinterlassen, öffne ein Profil und tippe auf „✉️ Nachricht hinterlassen“ 💛
    [ 💛 Vika ansehen ]
```

**6. Boost offer (own message: after the first like, then every BOOST_PROMO_EVERY-th profile; never inside a profile)**

```
🚀 **Boost**

Dialoge und geschlossene Inhalte sind für Profile mit aktivem Boost verfügbar.

**Das bringt der Boost:**
— Deine Nachrichten stehen immer ganz oben und werden zuerst gesehen;
— Zugang zu Inhalten und Fotos, die nicht im allgemeinen Profil stehen;
— Volle Priorität bei neuen Matches.

Nur ein Boost gleichzeitig. Wähle die Laufzeit:
    [ ⚡️ 1 Tag — 250 ⭐ ]
    [ 🔥 7 Tage — 500 ⭐ ]
    [ 👑 30 Tage — 1000 ⭐ ]
    [ Jetzt nicht ]
```

**7. Invoices (Telegram payment sheet)**

```
Chat · Vika
Privater Chat: Vika. Einmalige Freischaltung.
100 ⭐

Boost · Boost für 1 Tage: Nachrichten ganz oben, Zugang zu geschlossenen Inhalten und Fotos, Priorität bei neuen Matches.
250 ⭐
Boost · Boost für 7 Tage: Nachrichten ganz oben, Zugang zu geschlossenen Inhalten und Fotos, Priorität bei neuen Matches.
500 ⭐
Boost · Boost für 30 Tage: Nachrichten ganz oben, Zugang zu geschlossenen Inhalten und Fotos, Priorität bei neuen Matches.
1000 ⭐
```

**8. After the DM payment (chat unlocked)**

```
✅ Vika: Chat freigeschaltet 💛

Tippe unten, um das Gespräch zu starten 👇
    [ 💬 Chat öffnen · Vika ]
    [ 🚀 Boost ]
    [ ⚠️ Melden ]
```

**8b. After a boost**

```
🚀 Boost ist bis 07.12.2026 aktiv. Deine Nachrichten kommen zuerst, die geschlossenen Inhalte sind offen.
```

**8c. Chat unlocked, link not set yet**

```
✅ Vika: Chat freigeschaltet! Wir bereiten deinen Link vor und schicken ihn gleich hier 💛
```

**9.1 Reminder 1 (24 h / 4 d / 10 d)**

```
Hey 🙂 Vika hat dein Profil geliked. Magst du Hallo sagen?
    [ 💛 Vika ansehen ]
    [ 🔕 Erinnerungen stoppen ]
```

**9.2 Reminder 2 (24 h / 4 d / 10 d)**

```
Vika: Das Profil wartet auf dich 💛 Schau vorbei, wenn du einen Moment hast.
    [ 💛 Vika ansehen ]
    [ 🔕 Erinnerungen stoppen ]
```

**9.3 Reminder 3 (24 h / 4 d / 10 d)**

```
Das war meine letzte Erinnerung 🌿 Du bist jederzeit willkommen.
    [ 💛 Vika ansehen ]
    [ 🔕 Erinnerungen stoppen ]
```

**9.4 Reminder 1 after an abandoned checkout**

```
Vika: Dein Chat ist noch verfügbar 💛 Ein Tipp und du kannst loslegen.
    [ 💬 Per DM schreiben · 100 ⭐ ]
    [ 🔕 Erinnerungen stoppen ]
```

**10. Stories-channel promo** (15 min after 18+, then every PROMO_REPEAT_DAYS = 2 days; /stop or the button stops it)

```
Übrigens 🔞 Wir haben auch einen separaten Kanal mit 18+ Stories. Wenn du neugierig bist, schau gern vorbei. Er hat einen eigenen Zugang und mit diesem Chat nichts zu tun.
    [ 🔞 Kanal öffnen ]  → channel link
```

**11. After opting out**

```
Erledigt 🌿 Keine Erinnerungen mehr. Du bist jederzeit willkommen.
```

**12. /paysupport**

```
💳 **Hilfe zur Zahlung**

Wenn eine Stars-Zahlung durchging, aber etwas nicht stimmt (kein Zugang, doppelt abgebucht, falscher Betrag), tippe unten auf den Button. Deine Anfrage erreicht uns zusammen mit deinen letzten Zahlungen. Wir prüfen den Fall und antworten dir hier.

Du kannst uns auch direkt schreiben: @support_name
```

**13. /terms**

```
📄 **Bedingungen**

• Nur für Erwachsene (18+).
• Du kannst ein Profil liken. Unser Team prüft das Like; wird es bestätigt, habt ihr ein Match.
• Dialoge und geschlossene Inhalte öffnen sich mit einem aktiven Boost für 1, 7 oder 30 Tage (der Preis ist vor der Zahlung sichtbar). Es ist immer nur ein Boost aktiv und er ist nicht an ein einzelnes Profil gebunden.
• Der Boost gibt deinen Nachrichten Priorität und Zugang zu Inhalten, die nicht im allgemeinen Profil stehen. Eine Antwortzeit versprechen wir nicht.
• Die Unterhaltung in privaten Nachrichten läuft in Telegram über den Kontakt, der nach der Zahlung angezeigt wird.
• Hier hinterlassene Nachrichten werden an unser Team weitergegeben.
• Stars werden nur erstattet, wenn unser Team das nach einer Zahlungsanfrage freigibt (zum Beispiel bei doppelter Abbuchung oder einem Zugangsproblem). Erstattungen erfolgen nicht automatisch.
• Fragen zur Zahlung: Wähle im Menü „Zahlungshilfe“.
```

**14. /help**

```
ℹ️ **Hilfe**

Alles Wichtige findest du im Menü neben dem Eingabefeld: Start, Sprache ändern, Hilfe zur Zahlung und Bedingungen.
```


---
## uk

**1. 18+ question**

```
Привіт, Ann 👋

Цей розділ лише для дорослих. Тобі вже є 18?
    [ ✅ Так, мені 18+ ]  [ ❌ Ні ]
```

**1b. After “No”: warning, and the question again (as often as needed)**

```
Доступ лише для дорослих (18+). Тобі вже є 18?
    [ ✅ Так, мені 18+ ]  [ ❌ Ні ]
```

**2. Intro (one tap before the profile)**

```
**Вікуся** вподобала твій профіль 💛

Як ти хочеш почати?
    [ 👋 Привітатись ]  [ ❓ Поставити запитання ]
    [ 😄 Пожартувати ]
    [ 😉 Трохи пофліртувати ]
    [ 👀 Просто дивлюсь ]
```

**3. Profile, no pick (“Just looking”)**

```
**Вікуся** вподобала твій профіль 💛

Тепла, цікава й трохи грайлива. Любить нічні розмови, гарну музику та спонтанні плани.
    [ ❤️ Вподобати ]  [ Наступний профіль ▶ ]
    [ ✉️ Залишити повідомлення ]  [ ⚠️ Поскаржитись ]
```

**3b. Profile after the pick “smile”**

```
**Вікуся** вподобала твій профіль 💛

Тепла, цікава й трохи грайлива. Любить нічні розмови, гарну музику та спонтанні плани.

Твій початок: жарт.
```

**3c. Same profile after the like (keyboard of the same message)**

```
**Вікуся** вподобала твій профіль 💛

Тепла, цікава й трохи грайлива. Любить нічні розмови, гарну музику та спонтанні плани.
    [ 💛 Лайк надіслано ]  [ Наступний профіль ▶ ]
    [ ✉️ Залишити повідомлення ]  [ ⚠️ Поскаржитись ]
```

**3d. A profile without copy in this language (whole card in English)**

```
**Zoe**

Easygoing, loves hiking and board games.
    [ ❤️ Like ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**4. Match (the admin approved the like)**

```
**Вікуся** відповіла взаємністю 🔥

У неї зараз багато вхідних, тому діалоги та закриті матеріали доступні лише для профілів з активним Бустом.

**Що дає Буст:**
— твої повідомлення завжди нагорі списку, Вікуся бачить їх першою;
— доступ до контенту та фото, яких немає в загальній анкеті;
— повний пріоритет під час підбору нових збігів.

Обери термін дії, щоб відкрити листування:
    [ ⚡️ 1 день — 250 ⭐ ]
    [ 🔥 7 днів — 500 ⭐ ]
    [ 👑 30 днів — 1000 ⭐ ]
    [ ✉️ Залишити повідомлення ]
    [ ⚠️ Поскаржитись ]
```

**5. “Leave a message”: prompt (opens the reply field)**

```
✉️ Вікуся: напиши своє повідомлення й надішли його 💛

[input hint: Твоє повідомлення…]
```

**5b. After sending**

```
Надіслано ✉️
    [ 💛 Профіль · Вікуся ]
```

**5c. The profile answers (the admin replies to the message card)**

```
💬 **Вікуся**

Hi! Great to hear from you 💛
    [ ✉️ Залишити повідомлення ]
```

**5d. Message too long**

```
Трохи задовго: будь ласка, не більше 1000 символів.
```

**5e. Text typed without choosing a profile**

```
Щоб залишити повідомлення, відкрий профіль і натисни «✉️ Залишити повідомлення» 💛
    [ 💛 Профіль · Вікуся ]
```

**6. Boost offer (own message: after the first like, then every BOOST_PROMO_EVERY-th profile; never inside a profile)**

```
🚀 **Буст**

Діалоги та закриті матеріали доступні для профілів з активним Бустом.

**Що дає Буст:**
— твої повідомлення завжди нагорі списку, їх бачать першими;
— доступ до контенту та фото, яких немає в загальній анкеті;
— повний пріоритет під час підбору нових збігів.

Одночасно діє один буст. Обери термін:
    [ ⚡️ 1 день — 250 ⭐ ]
    [ 🔥 7 днів — 500 ⭐ ]
    [ 👑 30 днів — 1000 ⭐ ]
    [ Не зараз ]
```

**7. Invoices (Telegram payment sheet)**

```
Чат · Вікуся
Приватний чат: Вікуся. Разове відкриття.
100 ⭐

Буст · Буст на 1 дн.: повідомлення нагорі списку, доступ до закритого контенту та фото, пріоритет під час підбору.
250 ⭐
Буст · Буст на 7 дн.: повідомлення нагорі списку, доступ до закритого контенту та фото, пріоритет під час підбору.
500 ⭐
Буст · Буст на 30 дн.: повідомлення нагорі списку, доступ до закритого контенту та фото, пріоритет під час підбору.
1000 ⭐
```

**8. After the DM payment (chat unlocked)**

```
✅ Вікуся: чат відкрито 💛

Натисни нижче, щоб почати розмову 👇
    [ 💬 Відкрити чат · Вікуся ]
    [ 🚀 Буст ]
    [ ⚠️ Поскаржитись ]
```

**8b. After a boost**

```
🚀 Буст активний до 07.12.2026. Твої повідомлення йдуть першими, закриті матеріали відкрито.
```

**8c. Chat unlocked, link not set yet**

```
✅ Вікуся: чат відкрито! Ми готуємо твоє посилання й скоро надішлемо його тут 💛
```

**9.1 Reminder 1 (24 h / 4 d / 10 d)**

```
Привіт 🙂 Вікуся вподобала твій профіль. Привітаєшся?
    [ 💛 Профіль · Вікуся ]
    [ 🔕 Вимкнути нагадування ]
```

**9.2 Reminder 2 (24 h / 4 d / 10 d)**

```
Вікуся: профіль чекає на тебе 💛 Зазирни, коли буде хвилинка.
    [ 💛 Профіль · Вікуся ]
    [ 🔕 Вимкнути нагадування ]
```

**9.3 Reminder 3 (24 h / 4 d / 10 d)**

```
Це останнє нагадування 🌿 Ти завжди можеш повернутись.
    [ 💛 Профіль · Вікуся ]
    [ 🔕 Вимкнути нагадування ]
```

**9.4 Reminder 1 after an abandoned checkout**

```
Вікуся: твій чат усе ще доступний 💛 Один дотик, і можна починати.
    [ 💬 Написати в особисті · 100 ⭐ ]
    [ 🔕 Вимкнути нагадування ]
```

**10. Stories-channel promo** (15 min after 18+, then every PROMO_REPEAT_DAYS = 2 days; /stop or the button stops it)

```
До речі 🔞 У нас є окремий канал з 18+ історіями. Якщо цікаво, загляни. Доступ там власний, до цього чату він не належить.
    [ 🔞 Відкрити канал ]  → channel link
```

**11. After opting out**

```
Готово 🌿 Нагадувань більше не буде. Ти завжди можеш повернутись.
```

**12. /paysupport**

```
💳 **Допомога з оплатою**

Якщо оплата Stars пройшла, але щось не так (немає доступу, подвійне списання, неправильна сума), натисни кнопку нижче. Запит дійде до нас разом із твоїми останніми платежами. Ми розберемось і відповімо тут.

Можеш також написати нам напряму: @support_name
```

**13. /terms**

```
📄 **Умови**

• Лише для дорослих (18+).
• Ти можеш поставити лайк профілю. Лайк розглядає наша команда; якщо його схвалено, у вас збіг.
• Діалоги та закриті матеріали відкриваються з активним Бустом на 1, 7 або 30 днів (ціна видна до оплати). Одночасно діє один буст, він не прив’язаний до одного профілю.
• Буст дає пріоритет твоїм повідомленням і доступ до матеріалів, яких немає в загальній анкеті. Термін відповіді ми не обіцяємо.
• Листування в особистих повідомленнях іде в Telegram за контактом, який показано після оплати.
• Повідомлення, залишені тут, передаються команді.
• Stars повертаються лише якщо наша команда погодить це після звернення щодо оплати (наприклад, подвійне списання або проблема з доступом). Повернення не відбувається автоматично.
• Питання щодо оплати: обери в меню «Допомога з оплатою».
```

**14. /help**

```
ℹ️ **Допомога**

Усе потрібне є в меню біля поля введення: Почати, Змінити мову, Допомога з оплатою та Умови.
```


---
## ru

**1. 18+ question**

```
Привет, Ann 👋

Этот раздел только для взрослых. Тебе уже есть 18?
    [ ✅ Да, мне 18+ ]  [ ❌ Нет ]
```

**1b. After “No”: warning, and the question again (as often as needed)**

```
Доступ только для взрослых (18+). Тебе уже есть 18?
    [ ✅ Да, мне 18+ ]  [ ❌ Нет ]
```

**2. Intro (one tap before the profile)**

```
**Вика** поставила лайк твоему профилю 💛

Как хочешь начать?
    [ 👋 Поздороваться ]  [ ❓ Задать вопрос ]
    [ 😄 Пошутить ]
    [ 😉 Немного пофлиртовать ]
    [ 👀 Просто смотрю ]
```

**3. Profile, no pick (“Just looking”)**

```
**Вика** поставила лайк твоему профилю 💛

Тёплая, любознательная и немного игривая. Любит ночные разговоры, хорошую музыку и спонтанные планы.
    [ ❤️ Лайк ]  [ Следующий профиль ▶ ]
    [ ✉️ Оставить сообщение ]  [ ⚠️ Пожаловаться ]
```

**3b. Profile after the pick “smile”**

```
**Вика** поставила лайк твоему профилю 💛

Тёплая, любознательная и немного игривая. Любит ночные разговоры, хорошую музыку и спонтанные планы.

Твой старт: шутка.
```

**3c. Same profile after the like (keyboard of the same message)**

```
**Вика** поставила лайк твоему профилю 💛

Тёплая, любознательная и немного игривая. Любит ночные разговоры, хорошую музыку и спонтанные планы.
    [ 💛 Лайк отправлен ]  [ Следующий профиль ▶ ]
    [ ✉️ Оставить сообщение ]  [ ⚠️ Пожаловаться ]
```

**3d. A profile without copy in this language (whole card in English)**

```
**Zoe**

Easygoing, loves hiking and board games.
    [ ❤️ Like ]  [ Next profile ▶ ]
    [ ✉️ Leave a message ]  [ ⚠️ Report ]
```

**4. Match (the admin approved the like)**

```
**Вика** ответила взаимностью 🔥

У неё сейчас много входящих, поэтому диалоги и закрытые материалы доступны только для профилей с активным Бустом.

**Что даёт Буст:**
— твои сообщения всегда наверху списка, Вика видит их первой;
— доступ к контенту и фото, которых нет в общей анкете;
— полный приоритет при подборе новых совпадений.

Выбери срок действия, чтобы открыть переписку:
    [ ⚡️ 1 день — 250 ⭐ ]
    [ 🔥 7 дней — 500 ⭐ ]
    [ 👑 30 дней — 1000 ⭐ ]
    [ ✉️ Оставить сообщение ]
    [ ⚠️ Пожаловаться ]
```

**5. “Leave a message”: prompt (opens the reply field)**

```
✉️ Вика: напиши своё сообщение и отправь его 💛

[input hint: Твоё сообщение…]
```

**5b. After sending**

```
Отправлено ✉️
    [ 💛 Профиль · Вика ]
```

**5c. The profile answers (the admin replies to the message card)**

```
💬 **Вика**

Hi! Great to hear from you 💛
    [ ✉️ Оставить сообщение ]
```

**5d. Message too long**

```
Многовато: пожалуйста, не больше 1000 символов.
```

**5e. Text typed without choosing a profile**

```
Чтобы оставить сообщение, открой профиль и нажми «✉️ Оставить сообщение» 💛
    [ 💛 Профиль · Вика ]
```

**6. Boost offer (own message: after the first like, then every BOOST_PROMO_EVERY-th profile; never inside a profile)**

```
🚀 **Буст**

Диалоги и закрытые материалы доступны для профилей с активным Бустом.

**Что даёт Буст:**
— твои сообщения всегда наверху списка, их видят первыми;
— доступ к контенту и фото, которых нет в общей анкете;
— полный приоритет при подборе новых совпадений.

Одновременно действует один буст. Выбери срок:
    [ ⚡️ 1 день — 250 ⭐ ]
    [ 🔥 7 дней — 500 ⭐ ]
    [ 👑 30 дней — 1000 ⭐ ]
    [ Не сейчас ]
```

**7. Invoices (Telegram payment sheet)**

```
Чат · Вика
Приватный чат: Вика. Разовое открытие.
100 ⭐

Буст · Буст на 1 дн.: сообщения наверху списка, доступ к закрытому контенту и фото, приоритет при подборе.
250 ⭐
Буст · Буст на 7 дн.: сообщения наверху списка, доступ к закрытому контенту и фото, приоритет при подборе.
500 ⭐
Буст · Буст на 30 дн.: сообщения наверху списка, доступ к закрытому контенту и фото, приоритет при подборе.
1000 ⭐
```

**8. After the DM payment (chat unlocked)**

```
✅ Вика: чат открыт 💛

Нажми ниже, чтобы начать разговор 👇
    [ 💬 Открыть чат · Вика ]
    [ 🚀 Буст ]
    [ ⚠️ Пожаловаться ]
```

**8b. After a boost**

```
🚀 Буст активен до 07.12.2026. Твои сообщения идут первыми, закрытые материалы открыты.
```

**8c. Chat unlocked, link not set yet**

```
✅ Вика: чат открыт! Мы готовим твою ссылку и скоро пришлём её здесь 💛
```

**9.1 Reminder 1 (24 h / 4 d / 10 d)**

```
Привет 🙂 Вика поставила лайк твоему профилю. Скажешь ей привет?
    [ 💛 Профиль · Вика ]
    [ 🔕 Отключить напоминания ]
```

**9.2 Reminder 2 (24 h / 4 d / 10 d)**

```
Вика: профиль ждёт тебя 💛 Загляни, когда будет минутка.
    [ 💛 Профиль · Вика ]
    [ 🔕 Отключить напоминания ]
```

**9.3 Reminder 3 (24 h / 4 d / 10 d)**

```
Это последнее напоминание 🌿 Возвращаться можно в любой момент.
    [ 💛 Профиль · Вика ]
    [ 🔕 Отключить напоминания ]
```

**9.4 Reminder 1 after an abandoned checkout**

```
Вика: твой чат всё ещё доступен 💛 Одно касание, и можно начинать.
    [ 💬 Написать в личку · 100 ⭐ ]
    [ 🔕 Отключить напоминания ]
```

**10. Stories-channel promo** (15 min after 18+, then every PROMO_REPEAT_DAYS = 2 days; /stop or the button stops it)

```
Кстати 🔞 У нас есть отдельный канал с 18+ историями. Если интересно, загляни. Доступ там свой, к этому чату он не относится.
    [ 🔞 Открыть канал ]  → channel link
```

**11. After opting out**

```
Готово 🌿 Напоминаний больше не будет. Возвращаться можно в любой момент.
```

**12. /paysupport**

```
💳 **Помощь с оплатой**

Если оплата Stars прошла, но что-то не так (нет доступа, двойное списание, неверная сумма), нажми кнопку ниже. Запрос придёт к нам вместе с твоими последними платежами. Мы разберёмся и ответим здесь.

Можешь также написать нам напрямую: @support_name
```

**13. /terms**

```
📄 **Условия**

• Только для взрослых (18+).
• Ты можешь поставить лайк профилю. Лайк рассматривает наша команда; если он одобрен, у вас совпадение.
• Диалоги и закрытые материалы открываются с активным Бустом на 1, 7 или 30 дней (цена видна до оплаты). Одновременно действует один буст, он не привязан к одному профилю.
• Буст даёт приоритет твоим сообщениям и доступ к материалам, которых нет в общей анкете. Срок ответа мы не обещаем.
• Переписка в личных сообщениях идёт в Telegram по контакту, который показан после оплаты.
• Сообщения, оставленные здесь, передаются команде.
• Stars возвращаются только если наша команда одобрит это после обращения по оплате (например, двойное списание или проблема с доступом). Возврат не происходит автоматически.
• Вопросы по оплате: выбери в меню «Помощь с оплатой».
```

**14. /help**

```
ℹ️ **Помощь**

Всё нужное есть в меню рядом с полем ввода: Начать, Сменить язык, Помощь с оплатой и Условия.
```
