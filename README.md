# Telegram Stars sales-funnel bot

Deploy: Render **Web Service**, Build `pip install -r requirements.txt`, Start `python main.py`, set `PYTHON_VERSION=3.12`.
Run exactly **one** instance (long polling). Point UptimeRobot (HTTP, 5 min) at `https://<service>.onrender.com/health`.

## Env vars

### Required (bot refuses to start and lists what is missing)
| Var | Notes |
|---|---|
| `BOT_TOKEN` | BotFather token |
| `SUPABASE_URL` | project URL |
| `SUPABASE_KEY` | **service_role** key (server-side only) |
| `ADMIN_ID` | numeric Telegram id of the admin |

### Strongly recommended
| Var | Notes |
|---|---|
| `OPERATOR_DM_USERNAME` | operator @username for the "Personal DMs" button. **If unset the DM button is hidden** (no crash). |
| `PRIVATE_CHANNEL_URL` | static invite link (fallback) |
| `PRIVATE_CHANNEL_ID` | `-100…`: enables single-use invite links + auto-removal on expiry (bot = channel admin with invite + ban rights) |

### Optional
| Var | Default | Notes |
|---|---|---|
| `PORT` | 8080 | Render sets it |
| `FOLLOWUPS_ENABLED` | true | reminder chain on/off |
| `REMINDER_TIME` / `REMINDER_TIMEZONE` | 10:00 / Europe/Berlin | reminders only in an 11h window from this time |
| `PERSONA_NAME` | Mia | |
| `DAILY_MESSAGE_LIMIT` | 60 | hard cap of text messages per user per UTC day (extra messages are not stored/processed; one notice is sent) |
| `RATE_BURST` / `RATE_WINDOW_SEC` | 5 / 10 | in-memory flood guard: more than N texts per window are dropped silently |
| `WARMUP_QUESTIONS` | 3 | 0..3 warm-up questions after 18+ (0 = straight to pitch). The q3 answer picks a hot/soft/neutral pitch. |
| `HANDOFF_HOURS` | 36 | how long a lead clicking "DM" is parked with the operator (1..168) |
| `HANDOFF_RETURN_ENABLED` | true | after that, an unpaid lead gets a gentle message and returns to the funnel |
| `STARS_PRICE` / `ACCESS_DAYS` | 250 / 30 | base plan `access` (`ACCESS_DAYS=0` = lifetime) |
| `PLANS_JSON` | – | extra/override plans, e.g. `{"vip":{"stars":1500,"days":0},"long":{"stars":600,"days":90}}`. Key `[a-z0-9_]{1,16}`, stars 1..10000, days 0..3650 (0 = lifetime). Invalid JSON/entries are logged and skipped. |
| `PITCH_PLANS` | access | comma list of plan keys shown on the pitch keyboard, e.g. `access,long,vip` |
| `EXPIRED_PLAN` | renew | plan shown first to users whose access expired |

Built-in plans (when `ACCESS_DAYS>0`): `access` (STARS_PRICE), `renew` (80%, same days), `long` (250%, 3× days), `vip` (8×, lifetime).
Only the plans listed in `PITCH_PLANS` / `EXPIRED_PLAN` are offered to users.

### Deprecated: tolerated, ignored, safe to delete in Render
`PUB_LINK_DE/EN/ES/FR/RU/UK`, `VIP_PROMOS_ENABLED`, `CHATTER_IDS`, all crypto vars. If present, the bot logs one INFO line at startup.

## Payments
Invoice payload: `plan:<key>:<stars>:<user_id>`. `pre_checkout` rejects: bad payload, non-XTR currency, unknown plan, amount different
from the current plan price, invoice of another user. A payment that arrives with an unknown plan (config changed meanwhile) is still
recorded and granted with the default plan, and the admin is alerted.

## Partners
If `users.ref` equals an active `traffic_partners.code` (case-insensitive) at payment time, a row is inserted into
`traffic_commissions` (idempotent: `payment_id` is UNIQUE). `commission_stars = floor(gross × pct / 100)`. Partners earn nothing on their own purchases.
Traffic links: `https://t.me/<bot>?start=<code>`.

## Funnel
`start → age_ok → (warm-up) → pitched → invoice | dm_click → paid`. DM click parks the lead for `HANDOFF_HOURS`; if still unpaid the
worker (`handoff_return` job) sends a soft message and restarts the reminder chain. Admin "Pause" is a manual, non-expiring stop.

## Admin commands
`/stats [days]` funnel with step conversion and drop-off, revenue, avg check, ARPU · `/sources [days]` per-ref funnel, revenue, partner commission ·
`/partners` earned / paid out / owed · `/user <id>`
User commands: `/start <ref>`  `/stop`  `/lang en|de`
