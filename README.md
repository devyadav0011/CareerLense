# CareerLense AI 2.0

**Tagline:** *Your Next Career. On Autopilot.* — *Learn. Build. Apply. Get Hired.*

Production platform powering [https://careerlense.xyz](https://careerlense.xyz): AI-assisted resume building and tailoring, multi-format parsing with confidence scoring, explainable job discovery & eligibility matching, opt-in 16-state application workflows, interview preparation, coding & aptitude practice, and dedicated Employer (`CareerLense Hire`) & College TPO (`CareerLense Campus`) portals.

---

## Architecture Overview

- **Backend:** Python 3.12+ / Flask (`app/__init__.py`) with modular blueprints (`app/routes/`) and domain services (`app/services/`).
- **Database & Migrations:** SQLAlchemy (`app/models/`) with idempotent schema initialization & non-destructive legacy migration (`app/migrations.py`). Defaults to SQLite locally (`instance/career_lense.db`) and supports PostgreSQL + `pgvector` in production via `DATABASE_URL`.
- **Background Workers:** Database-backed job queue with exponential backoff retries and dead-letter handling (`app/workers/`, `worker.py`).
- **AI Orchestration:** Configurable Gemini / OpenAI providers with Pydantic structured validation, daily token budgeting, prompt-injection wrapping, and deterministic `HeuristicFallbackProvider` (`app/services/ai_orchestrator.py`).
- **Security Controls:** CSRF token enforcement (`WTF_CSRF_ENABLED`), Fernet secret encryption (`TOKEN_ENCRYPTION_KEY`), RFC 6238 TOTP 2FA, magic-byte upload verification, SSRF private-IP blocking, sliding-window rate limiting, AST + isolated subprocess Python code sandbox, and role-based access control (`app/utils/security.py`).
- **Frontend & PWA:** Responsive Tailwind + vanilla JS workspace (`app/templates/`, `app/static/`), global `Ctrl+K` / `Cmd+K` command palette, light/dark themes, Service Worker (`sw.js`), Web App Manifest (`manifest.webmanifest`), and dynamic XML sitemaps.
- **Browser Companion:** Chrome Manifest V3 extension (`browser_extension/`) pairing via `Bearer clx_...` tokens for JD extraction, compatibility checks, cover letters, and user-controlled form autofill.

---

## Key Capabilities

1. **Auth, Security & Onboarding:** Email/password, email OTP verification, password reset, optional TOTP 2FA, Google/GitHub OAuth (when configured), and 8-step intelligent onboarding.
2. **Smart Profile & AI Career Twin:** Editable user-owned profile (`UserProfile`, `UserPreference`, skills, education, experience, projects, certifications), JSON data export (`/api/profile/export`), and permanent deletion (`/api/profile/account`).
3. **Resume Suite:** Multi-format parsing (PDF, DOCX, TXT, PNG/JPG with OCR fallback), field-level confidence metadata, ATS & readability checks, multi-template builder (`modern`, `minimal`, `executive`, `student`), PDF & DOCX export, and factual JD tailoring (`ResumeVersion`).
4. **Job Discovery & Explainable Matching:** Public Greenhouse & Lever feed ingestion, scam risk assessment & moderation reporting, semantic hashing vector ranking, and 7-component matching with mandatory eligibility verification gate.
5. **Opt-In Auto Apply & 16-State Tracker:** Explicit consent opt-in/revoke, idempotency-key deduplication, missing-info & approval human-in-the-loop gates, honest `manual_action_required` handling for unintegrated external boards, Kanban board, CSV export, and Gmail OAuth draft/send integration.
6. **AI Agent, Tools & Career Development:** Tool-calling Career Agent, 15 multilingual writing tools (English, Hindi, Hinglish), 26 free public career tools (including Indian CTC-to-in-hand estimator, salary hike, CGPA, stipend, notice period, offer compare), AI Interview Coach, Career Academy Python Sandbox + Aptitude tests, 30-to-365 day roadmaps, GitHub Analyzer, Company Research, and Public Portfolios (`/p/<slug>`).
7. **Employers, Campuses, Billing & Admin:** Employer Portal (`/for-employers`), College TPO Portal (`/for-colleges`), Razorpay INR subscriptions & HMAC webhook verification (`/api/webhooks/razorpay`), referral credit rewards, community mentoring, and Admin Console (`/admin`) with feature flags and audit logs.

---

## Quick Start (Local Development)

1. **Create and activate a virtual environment, then install dependencies:**

   ```bash
   python -m venv venv
   # Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   # macOS/Linux:
   source venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Configure environment variables:**

   Copy `.env.example` to `.env` and fill in secrets/keys as needed (optional external keys degrade gracefully to local heuristic / sandbox modes):

   ```bash
   cp .env.example .env
   ```

3. **Run the web server and background worker:**

   ```bash
   python run.py
   # In a separate terminal (processes async emails, feed syncs, autopilot runs):
   python worker.py
   ```

   Visit [http://127.0.0.1:5000](http://127.0.0.1:5000). Health check: `/api/health`.

---

## Testing & Verification

Run the complete test suite:

```bash
pytest -v
```

Validate production boot and health check:

```bash
python -c "from app import create_app; app = create_app(); c = app.test_client(); r = c.get('/api/health'); print(r.status_code, r.get_json()); assert r.status_code == 200"
```

---

## Environment Variables (`.env.example`)

- **Core:** `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, `DATABASE_URL`, `REDIS_URL`, `FLASK_ENV`, `APP_BASE_URL`, `MAX_UPLOAD_SIZE_MB`
- **AI:** `AI_PROVIDER` (`gemini` | `openai` | `heuristic`), `GEMINI_API_KEY`, `OPENAI_API_KEY`, `AI_DAILY_TOKEN_BUDGET`
- **OAuth & Integrations:** `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `NIMBLUX_API_URL`, `NIMBLUX_API_KEY`
- **Payments & Email:** `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`
- **Analytics & SEO:** `POSTHOG_KEY`, `POSTHOG_HOST`, `GA_MEASUREMENT_ID`, `SENTRY_DSN`, `GOOGLE_SITE_VERIFICATION`, `BING_SITE_VERIFICATION`, `ADSENSE_CLIENT`

---

## Browser Extension (`browser_extension/`)

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select `D:\CareerLense\browser_extension` (see `browser_extension/README.md`).
3. Pair via **Integrations -> Generate Pairing Token** (`POST /api/auth/extension-token`).

---

## Deployment

- **Render (`render.yaml`):** Deploys `careerlense-web` (`gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 run:app`), `careerlense-worker` (`python worker.py`), and managed PostgreSQL (`careerlense-db`).
- **Docker (`Dockerfile`):** Python 3.12 slim image exposing port `5000` via Gunicorn.
- **CI (`.github/workflows/ci.yml`):** Runs `pytest -v` and production app boot validation on pushes and pull requests.
