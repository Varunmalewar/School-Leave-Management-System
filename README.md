# School Leave Management System

An API for recording teacher attendance exceptions reported through WhatsApp. It is deliberately **not** an attendance system: teachers are considered present unless they submit a leave, late-coming, or early-leaving message.

> **New here?** Start with [architecture.md](architecture.md) — a visual walkthrough of the layers, data model, and every request flow.

## Current status

Foundation and database-model modules completed:

- Clean application boundaries (`api`, `services`, `models`, `schemas`, `database`, `utils`, `whatsapp`)
- Environment-driven configuration and structured logging
- Versioned API router and health endpoint
- Docker and Docker Compose development/production starting point
- Tooling configuration for Ruff and pytest
- SQLAlchemy 2.0 session dependency and portable UTC timestamp type
- Teacher, Holiday, LeaveRecord, and Admin models with relationships and integrity constraints
- Alembic configuration and a tested initial database migration
- Argon2 password hashing, JWT administrator login, and protected Teacher CRUD APIs
- Protected Holiday CRUD APIs with duplicate-date protection and date-range filtering
- Natural-language leave-message parser (leave type, relative dates, times, reasons)
- Leave-record ingestion API with business-rule validation: active-teacher lookup by WhatsApp number, Sunday and holiday closure checks, and per-teacher per-date per-type duplicate protection
- Leave-history listing with combined filters (teacher, leave type, date range) and pagination
- Monthly and yearly Excel report endpoints (pandas + openpyxl) that stream `.xlsx` workbooks in memory — no files written to disk
- WhatsApp web-bot integration: a provider adapter (log-only by default, or an HTTP bridge for a free WhatsApp Web bot), a token-authenticated webhook that feeds the existing ingestion pipeline, and automated friendly replies to teachers — including the "school is closed" message on Sundays and holidays
- Administrator web dashboard: a server-rendered management console (Jinja2) at `/admin` with login/logout, teacher CRUD, holiday CRUD, filtered leave-history browsing, and one-click Excel report downloads

The remaining approved work (outlined in the original guide) is the administrator web dashboard, which the API already supports.

## Run locally

1. Create and activate a virtual environment.
2. Install dependencies: `pip install -e ".[dev]"`
3. Copy `.env.example` to `.env` and set real values where appropriate.
4. Run: `uvicorn app.main:app --reload`
5. Open `http://127.0.0.1:8000/docs`.

## Database migrations

Apply the latest schema before running the API:

`python -m alembic upgrade head`

Create subsequent revisions only after model changes:

`python -m alembic revision --autogenerate -m "describe change"`
## Administrator access

After applying migrations, create the first administrator locally; the command prompts for the password so it is not placed in shell history:

`python -m app.cli.create_admin admin`

Authenticate with `POST /api/v1/auth/login`, then send its `access_token` as `Authorization: Bearer <token>` when using teacher endpoints. The same credentials open the dashboard at `/admin/login`.

## Administrator dashboard

Open `http://127.0.0.1:8000/admin/login` and sign in with the administrator you created above. The dashboard is server-rendered and shares the same JWT used by the JSON API, but keeps the token in an httpOnly cookie (SameSite=Lax, HTTPS-only in production) so browser JavaScript never sees it — the JSON endpoints keep working with both the cookie and a plain `Authorization: Bearer` header.

Screens:

- **Dashboard** — summary counts with quick links.
- **Teachers** — search by name/phone, add, edit, and soft-deactivate (historical leave records are preserved).
- **Holidays** — add and remove configured closure dates.
- **Leave Records** — browse and filter by teacher, leave type, and date range with pagination.
- **Reports** — download monthly and yearly Excel workbooks without leaving the browser.

## Health check

`GET /api/v1/health` returns application status and environment without exposing secrets.

## WhatsApp note

The application uses a provider adapter, not a WhatsApp client embedded in the core domain. A self-hosted WhatsApp Web bridge may be used for low-cost deployments, but it is an unofficial integration and can be unreliable or violate WhatsApp terms. This trade-off is explicit in the adapter, and an official Business API provider can be added later without touching the webhook or service layer.

To enable the integration:

1. Set `WHATSAPP_WEBHOOK_TOKEN` to a long random shared secret, and `WHATSAPP_BRIDGE_URL` to your bridge's send endpoint.
2. Point the bridge's inbound handler at `POST {API_BASE}/api/v1/whatsapp/webhook`, sending `X-Webhook-Token: <token>` and a JSON body of `{"phone_number": "+919876543210", "original_message": "Half leave tomorrow", "received_at": "2026-08-07T09:00:00Z"}`.
3. When `WHATSAPP_BRIDGE_URL` is empty (development/tests), replies are only logged; the response body always carries the composed reply so a synchronous bridge can deliver it.

