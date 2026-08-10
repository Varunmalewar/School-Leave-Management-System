# System Architecture

A visual, plain-English walkthrough of how the School Leave Management System
is put together and how data flows through it.

> **What this system is NOT.** It is *not* an attendance system. It records
> only **exceptions** — Full Leave, Half Leave, Quarter Leave, Late Coming,
> and Early Leaving — reported by teachers. A teacher with no records is
> treated as present.

---

## 1. The big picture

The system has **three entry points** that all feed the same core:

```
                      ┌─────────────────────────────────────────────┐
                      │                 FastAPI app                 │
                      │                                             │
   Teachers (via      │   ┌──────────────┐                          │
   WhatsApp bot)      │   │  WhatsApp    │                          │
   ───────────────▶   │   │  Webhook     │──┐                       │
   POST /whatsapp/    │   └──────────────┘  │                       │
   webhook            │                     ▼                       │
                      │   ┌──────────────┐   ┌──────────────────┐   │
   Admin (JSON API)   │   │  /api/v1/*   │──▶│  Service layer   │──▶│
   ───────────────▶   │   │  (REST)      │   │  (business rules)│   │
   POST/GET/PUT/DEL   │   └──────────────┘   └──────────────────┘   │
                      │                     ▲                       │
   Admin (browser)    │   ┌──────────────┐   │                       │
   ───────────────▶   │   │  /admin/*    │───┘                       │
   Server-rendered    │   │  (Jinja2)    │                           │
   dashboard          │   └──────────────┘                           │
                      │                                             │
                      └──────────────┬──────────────────────────────┘
                                     │  SQLAlchemy ORM
                                     ▼
                        ┌─────────────────────────┐
                        │  Database               │
                        │  SQLite (dev) /         │
                        │  PostgreSQL (prod)      │
                        │  · teachers             │
                        │  · holidays             │
                        │  · leave_records        │
                        │  · admins               │
                        └─────────────────────────┘
```

All three entry points call the **same service-layer business rules**, so a
leave message has identical validation whether it arrives from the WhatsApp
webhook or the administrator API.

---

## 2. Layered architecture

Code is organized into layers with a strict direction of dependency.
**API/web → services → models.** Inner layers never import outer layers.

```
app/
├── main.py                  # App entry point: wires routers + static files
├── api/                     # HTTP/JSON REST surface (transport layer)
│   ├── router.py            #   composes all versioned sub-routers
│   ├── dependencies.py      #   auth dependencies, session injection
│   └── routes/              #   one file per resource (thin controllers)
│       ├── auth.py          #     POST /auth/login
│       ├── health.py        #     GET /health
│       ├── teachers.py      #     teacher CRUD
│       ├── holidays.py      #     holiday CRUD
│       ├── leave_records.py #     leave ingest + listing
│       ├── reports.py       #     monthly/yearly Excel
│       └── whatsapp.py      #     webhook from WhatsApp bridge
├── web/                     # Server-rendered admin dashboard (transport layer)
│   ├── router.py            #   /admin/* routes (forms, redirects)
│   └── templating.py        #   Jinja2 setup + template filters
├── services/                # ★ Business logic lives here (use cases)
│   ├── teachers.py          #   teacher rules
│   ├── holidays.py          #   holiday rules
│   ├── leave_records.py     #   leave-ingestion rules (core)
│   ├── message_parser.py    #   natural-language parser
│   ├── whatsapp.py          #   bot orchestration + friendly replies
│   ├── reports.py           #   Excel workbook generation
│   ├── authentication.py    #   admin login use case
│   └── errors.py            #   domain errors raised by services
├── models/                  # SQLAlchemy ORM entities (persistence layer)
│   ├── enums.py             #   LeaveEventType
│   ├── teacher.py  admin.py  holiday.py  leave_record.py
├── schemas/                 # Pydantic request/response models (validation)
├── database/                # engine, session factory, base, portable types
├── core/                    # config (env), security (JWT/Argon2), logging
├── whatsapp/                # provider adapters (outbound delivery)
├── cli/                     # create_admin command
├── templates/               # Jinja2 HTML templates
└── static/                  # style.css + app.js (dashboard assets)
```

### How a request flows through the layers

```
 HTTP request                     Pydantic validates           Business rules run,
 ──────────────▶  Router  ──────▶ schema  ──────────────▶  Service  ──────▶  ORM model
   (api or web)    thin, no      parse/validate the        holds all logic,   persists to
                    logic        incoming payload          raises domain       the database
                                                           errors on failure
        ◀────────────  JSON / HTML / file  ◀────────────  result  ◀──────  (rows)
```

**Rules of thumb enforced in the code:**

- **Routers are thin.** They parse input, call exactly one service, translate
  domain errors into HTTP status codes. No business decisions.
- **Services are the source of truth.** All validation rules (school closed,
  duplicates, active teacher, phone uniqueness) live here, so every entry point
  gets identical behavior.
- **Models are dumb.** Pure persistence; constraints live in DB + service layer.
- **Schemas validate at the boundary.** Pydantic rejects bad payloads before a
  service is ever called.

---

## 3. Data model

```
 ┌──────────────────┐     ┌─────────────────────────┐     ┌──────────────────┐
 │     admins       │     │      teachers           │     │     holidays     │
 ├──────────────────┤     ├─────────────────────────┤     ├──────────────────┤
 │ id (PK)          │     │ id (PK)                 │     │ id (PK)          │
 │ username  UNIQUE │     │ name                    │     │ holiday_date     │
 │ password_hash    │     │ phone_number  UNIQUE    │     │   (unique, date) │
 │ active           │     │   (normalized E.164)    │     │ reason           │
 │ created_at       │     │ department              │     │ created_at       │
 └──────────────────┘     │ active  (soft delete)   │     └──────────────────┘
                          │ created_at              │
                          └───────────┬─────────────┘
                                      │ 1
                                      │
                                      │ n
                          ┌───────────▼─────────────┐
                          │      leave_records      │   ← the only thing this
                          ├─────────────────────────┤     system records
                          │ id (PK)                 │
                          │ teacher_id  (FK)        │
                          │ leave_date  (date)      │
                          │ event_type  (enum)      │
                          │ arrival_time (nullable) │   only for LATE_COMING
                          │ reason      (nullable)  │
                          │ original_message        │   raw WhatsApp text
                          │ created_at              │
                          └─────────────────────────┘
```

**Key constraints:**

- `leave_records` has a **unique index on `(teacher_id, leave_date, event_type)`**
  — the same teacher cannot have the same exception twice on one date.
- `teachers.phone_number` is **unique and normalized to E.164**
  (`+919876543210`) — this is the identity key the WhatsApp webhook uses.
- Teachers are **soft-deactivated** (`active = False`), never hard-deleted, so
  historical leave records survive.

---

## 4. Core flow: teacher sends a WhatsApp message

This is the system's primary use case.

```
 Teacher
   │  types "Half leave tomorrow"
   ▼
 ┌───────────────────┐    ┌──────────────────────────────┐
 │ WhatsApp Web      │    │  WhatsApp Bridge (optional)  │
 │ (teacher's phone) │───▶│  free self-hosted bot that   │
 └───────────────────┘    │  relays the message          │
                          └──────────────┬───────────────┘
                                         │ POST /api/v1/whatsapp/webhook
                                         │ headers: X-Webhook-Token
                                         │ body: {"phone_number": "+91...",
                                         │        "original_message": "...",
                                         │        "received_at": "..."}
                                         ▼
                          ┌──────────────────────────────┐
                          │  whatsapp.py (route)        │
                          │  1. verify HMAC token       │
                          │  2. build LeaveRecordIngest │
                          │  3. call WhatsAppBotService │
                          └──────────────┬───────────────┘
                                         ▼
                          ┌──────────────────────────────┐
                          │  WhatsAppBotService          │
                          │  (services/whatsapp.py)      │
                          └──────────────┬───────────────┘
                                         │ delegates to
                                         ▼
                          ┌──────────────────────────────┐
                          │  LeaveRecordService.         │
                          │  ingest_message()            │
                          │  (services/leave_records.py) │
                          │                              │
                          │  ┌────────────────────────┐  │
                          │  │ 1. look up active      │  │
                          │  │    teacher by phone    │  │
                          │  ├────────────────────────┤  │
                          │  │ 2. parse_message()     │  │
                          │  │    → type, date, time, │  │
                          │  │      reason            │  │
                          │  ├────────────────────────┤  │
                          │  │ 3. school open?        │  │
                          │  │    (not Sunday, not a  │  │
                          │  │     configured holiday)│  │
                          │  ├────────────────────────┤  │
                          │  │ 4. duplicate?          │  │
                          │  │    (same teacher+date+ │  │
                          │  │     type)              │  │
                          │  └────────────────────────┘  │
                          └──────────────┬───────────────┘
                                         ▼
                        ┌────────────────┴────────────────┐
                        │        INSERT leave_record      │
                        │        (or raise domain error)  │
                        └────────────────┬────────────────┘
                                         ▼
              ┌──────────────────────────┴──────────────────────────┐
              │  WhatsAppBotService composes a friendly reply:      │
              │                                                      │
              │  ✓ "Half leave recorded for tomorrow."               │
              │  ✓ "The school is closed on this date."  (Sunday/    │
              │      holiday)                                        │
              │  ✓ "This leave is already recorded."  (duplicate)    │
              │  ✓ "This number is not registered."  (unknown)       │
              └──────────────────────────┬──────────────────────────┘
                                         │ 1) provider.send_message()
                                         │    (HTTP bridge OR log-only)
                                         │ 2) returned in response body
                                         ▼
                                      Teacher
```

### The natural-language parser (services/message_parser.py)

| Input | `event_type` | `leave_date` | `arrival_time` | `reason` |
|---|---|---|---|---|
| "full leave on 10/08/2026 for family function" | `full_leave` | 2026-08-10 | — | "for family function" |
| "half leave tomorrow" | `half_leave` | today + 1 | — | — |
| "late coming on 11/08/2026 at 10:30" | `late_coming` | 2026-08-11 | 10:30 | — |
| "not coming, not feeling well today" | `full_leave` | today | — | "not feeling well today" |
| "leaving early monday due to appointment" | `early_leaving` | next Monday | — | "due to appointment" |

It resolves **relative dates** ("today", "tomorrow", "day after tomorrow",
weekday names against the received timestamp) and **times** ("10:30 am",
"12 pm", "by 9") with keyword heuristics. It does **not** check holidays or
Sundays — that is the service layer's job.

---

## 5. Core flow: leave ingestion via the admin JSON API

Same pipeline, different door. The admin calls the REST endpoints directly
with an `Authorization: Bearer` header:

```
 Admin
   │  POST /api/v1/leave-records/ingest   (auth: Bearer JWT)
   │  body: {"phone_number": "...", "original_message": "..."}
   ▼
 api/routes/leave_records.py  ──▶  LeaveRecordService.ingest_message()
   (thin controller)                (same rules as the WhatsApp flow — §4)
                                     │
                                     ▼
                               HTTP response
                               201 Created  /  404 unknown teacher
                               403 inactive /  422 school closed
                               409 duplicate
```

All admin JSON endpoints require `CurrentAdmin` (a valid JWT + active admin).

---

## 6. Authentication & authorization

### Two delivery mechanisms, one shared identity

```
                    ┌─────────────────────────────┐
                    │   core/security.py          │
                    │                             │
                    │  Argon2  ──▶ password hash   │
                    │  JWT     ──▶ access token    │
                    │            (HS256, exp iat)  │
                    └──────────────┬──────────────┘
                                   │
              ┌────────────────────┴────────────────────┐
              ▼                                         ▼
   ┌────────────────────────┐              ┌───────────────────────────┐
   │  JSON API clients      │              │  Browser dashboard        │
   │  (curl, scripts, apps) │              │  (server-rendered)        │
   │                        │              │                           │
   │  Authorization:        │              │  httpOnly cookie:         │
   │  Bearer <token>        │              │  access_token=<jwt>       │
   │                        │              │  SameSite=Lax, HTTPS-only │
   │  POST /api/v1/auth/    │              │  in production            │
   │  login → get token     │              │                           │
   └───────────┬────────────┘              └─────────────┬─────────────┘
               │                                         │
               └───────────────┬─────────────────────────┘
                               ▼
                  ┌─────────────────────────────────────┐
                  │  api/dependencies.py                │
                  │                                     │
                  │  get_current_admin():               │
                  │    token = Bearer header            │
                  │            OR request.cookies[      │
                  │               "access_token"]       │  ◄── the cookie
                  │    verify JWT (core/security)       │      fallback is
                  │    load Admin, check active         │      why JSON
                  │    else 401 (API) / 303 (web)       │      report routes
                  └─────────────────────────────────────┘      work inside the
                                                               dashboard browser
```

The web dashboard shares the **same JWT**, but JavaScript never sees it — it
lives in an httpOnly cookie. Because `get_current_admin` falls back to the
cookie, the JSON endpoints (e.g. report downloads) work from the browser with
zero extra wiring.

### Login sequence (dashboard)

```
 GET /admin/login  ──▶  show form (or redirect to /admin if already authed)
 POST /admin/login ──▶  authenticate_admin() → JWT → set httpOnly cookie
                        → 303 redirect to /admin
 POST /admin/logout ──▶  delete cookie → 303 to /admin/login
```

Every other `/admin/*` route uses `WebAdmin`, which redirects (303) to login
when unauthenticated.

---

## 7. Core flow: admin dashboard screens

The dashboard is **server-rendered** (Jinja2). Each form mutation follows
**Post/Redirect/Get (PRG)**: POST handles the mutation, then 303-redirects to
the GET listing — so a browser refresh never re-submits a form.

```
 Browser                         web/router.py                  Service + template
 ───────                         ──────────────                  ─────────────────
 GET /admin                      dashboard()          ──▶        dashboard.html
   (cookie auth)                 counts per table                (summary cards)

 GET /admin/teachers             teachers_page()      ──▶        teachers.html
   ?search=&offset=              search + paginate              (list + add form)

 POST /admin/teachers            create_teacher()     ──▶        TeacherService
   (name, phone, dept)           on success: 303 → GET /teachers
                                 on error: re-render page with
                                 message + form values echoed

 GET /admin/teachers/1/edit      teacher_edit_page()  ──▶        teacher_edit.html
 POST /admin/teachers/1          update_teacher()     ──▶        TeacherService
 POST /admin/teachers/1/         deactivate_teacher() ──▶        soft delete
        deactivate

 GET /admin/holidays             holidays_page()      ──▶        holidays.html
 POST /admin/holidays            create_holiday()     ──▶        HolidayService
 POST /admin/holidays/1/delete   delete_holiday()     ──▶        HolidayService

 GET /admin/leave-records        leave_records_page() ──▶        leave_records.html
   ?teacher_id=&event_type=       filter + paginate              (list + filters)
   &start_date=&end_date=

 GET /admin/reports              reports_page()       ──▶        reports.html
                                                                 (download forms)
```

### Report downloads from the dashboard

Excel reports are **POST + JSON** endpoints returning a streaming `.xlsx`, so
they can't be plain links or form submissions. [app/static/app.js](app/static/app.js)
handles it:

```
 reports.html form  ──▶  fetch POST /api/v1/reports/monthly
                          headers: Content-Type: application/json
                          body: {month, year}
                          (httpOnly cookie is sent automatically)
                              │
                              ▼
                         StreamingResponse  (xlsx bytes, in memory)
                              │
                              ▼
                         blob → a[download] → browser saves the file
```

---

## 8. Reports flow (REST API)

```
 Admin (Bearer)  POST /api/v1/reports/monthly {month, year}
                 POST /api/v1/reports/yearly  {year}
                          │
                          ▼
                 api/routes/reports.py
                          │
                          ▼
                 ReportService (services/reports.py)
                 · SELECT leave_records JOIN teachers
                   WHERE leave_date BETWEEN start AND end
                 · pandas DataFrame → openpyxl → BytesIO
                 · NO files written to disk
                          │
                          ▼
                 404 if the period is empty,
                 otherwise StreamingResponse
                 `attachment; filename="leave-report-2026-08.xlsx"`
```

---

## 9. Configuration & environment

Everything is driven by environment variables (or a `.env` file), read once
and cached by `core/config.py`:

| Setting | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `development` \| `test` \| `production` |
| `DATABASE_URL` | `sqlite:///./data/slms.db` | Postgres in production |
| `JWT_SECRET_KEY` | (dev placeholder) | **hard-fails in production if unchanged** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 480 | JWT lifetime |
| `WHATSAPP_BRIDGE_URL` | *(empty)* | empty → replies are log-only |
| `WHATSAPP_WEBHOOK_TOKEN` | *(empty)* | shared secret protecting the webhook |
| `API_V1_PREFIX` | `/api/v1` | versioned route prefix |

**Migrations** are managed with Alembic (`alembic/`); run
`python -m alembic upgrade head` before starting.

---

## 10. What happens at startup / request lifecycle

```
 1. uvicorn app.main:app
 2. FastAPI lifespan runs → configure_logging()
 3. Routers registered:
      /api/v1/*   (JSON REST — api_router)
      /admin/*    (server-rendered dashboard — web_router)
      /static/*   (css/js — StaticFiles mount)
 4. Per request:
      get_db_session() opens one SQLAlchemy session
      (dependency overridden with in-memory SQLite in tests)
      router → service → ORM → commit/rollback → session closed
```

---

## 11. WhatsApp provider adapter (outbound replies)

The core domain never embeds a WhatsApp client. Delivery goes through an
interface in `app/whatsapp/providers.py`:

```
           ┌───────────────────────────────┐
           │  WhatsAppProvider (ABC)       │
           │    send_message(phone, body)  │
           └──────┬──────────────┬─────────┘
                  │              │
      ┌───────────▼──┐    ┌──────▼───────────────────┐
      │ LogOnly      │    │ HttpBridge               │
      │ (default: no │    │ (free WhatsApp Web bot)  │
      │  bridge URL) │    │  POST {phone, body}      │
      └──────────────┘    └──────────────────────────┘

   chosen by get_whatsapp_provider() based on WHATSAPP_BRIDGE_URL
```

Swap in an official Business API later by adding a third adapter — the webhook
and service layer never change.

---

## 12. Testing strategy

```
 tests/
 ├── api/          # REST endpoint tests (auth, teachers, holidays,
 │                 #   leave records, reports, whatsapp webhook)
 ├── services/     # unit tests for parser, rules, report builder
 ├── web/          # dashboard tests (login, CRUD screens, filters,
 │                 #   static assets) via TestClient
 └── conftest.py   # shared fixtures (in-memory SQLite + StaticPool,
                   #   dependency override of get_db_session)
```

The test suite runs against **in-memory SQLite with a `StaticPool`** so the
TestClient and the app share one connection — fast, isolated, no real database.

---

## 13. Module map (feature → files)

| Concern | Files |
|---|---|
| App assembly | `app/main.py` |
| REST API | `app/api/router.py`, `app/api/routes/*` |
| Dashboard | `app/web/router.py`, `app/templates/*`, `app/static/*` |
| Business rules | `app/services/*` |
| Leave parser | `app/services/message_parser.py` |
| WhatsApp bot | `app/api/routes/whatsapp.py`, `app/services/whatsapp.py`, `app/whatsapp/providers.py` |
| Reports | `app/api/routes/reports.py`, `app/services/reports.py` |
| Auth | `app/core/security.py`, `app/services/authentication.py`, `app/api/dependencies.py` |
| Persistence | `app/models/*`, `app/database/*`, `alembic/` |
| Config & logging | `app/core/config.py`, `app/core/logging.py` |
| Admin provisioning | `app/cli/create_admin.py` |
