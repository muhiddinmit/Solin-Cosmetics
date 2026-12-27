# Solin Cosmetics — AI-Powered Premium Beauty Marketplace

Production-grade cosmetics e-commerce platform built with a decoupled **Vanilla HTML5 / CSS3 / ES6+ JavaScript** storefront & custom administration dashboard powered by a modular **Django 5.2 + Django REST Framework** API, **Neon PostgreSQL**, **Celery & Redis**, **Cloudinary**, real **Google & Kakao OAuth 2.0**, multi-gateway payments (**Card, Google Pay via Stripe, PayPal, and Toss Payments**), and a **Database-Grounded RAG AI Beauty Assistant**.

---

## Quick Start (Local Development)

### 1. Environment & Dedicated Neon PostgreSQL Setup

1. Create a **dedicated Neon PostgreSQL project** for **Solin Cosmetics** (separate from any other project database).
2. Copy `.env.example` to `.env` in the repository root and set `DATABASE_URL` (plus optional `EXPECTED_DB_NAME` to lock the expected database name):

```powershell
Copy-Item .env.example .env
```

```dotenv
DATABASE_URL=postgresql://<user>:<password>@ep-<your-solin-endpoint>-pooler.<region>.aws.neon.tech/<solin_db_name>?sslmode=require
EXPECTED_DB_NAME=<solin_db_name>
```

Key database architecture features (`backend/config/database.py`):
- **PostgreSQL Primary Engine (`DATABASE_URL`):** Supports both Neon Pooled (`-pooler` PgBouncer, automatically setting `prepare_threshold=None` and `DISABLE_SERVER_SIDE_CURSORS=True` for `psycopg` v3) and Direct Neon compute endpoints (`CONN_HEALTH_CHECKS=True`, `connect_timeout=15`, `sslmode=require`, `channel_binding` passthrough).
- **Production Guard:** SQLite and empty `DATABASE_URL` are strictly blocked in `config.settings.production`.
- **Cross-Project Safety Guard:** Enforces `EXPECTED_DB_NAME` (when set) and blocks accidental connection strings referencing unrelated databases (such as `fragrance`).
- `DEFAULT_CURRENCY=KRW` & `SECONDARY_DISPLAY_CURRENCY=UZS` (`DEFAULT_KRW_TO_UZS_RATE=9.30`): Configures primary **KRW** pricing alongside approximate **Uzbekistan So'm (`~ so'm`)** reference pricing.
- `REDIS_URL` & `CLOUDINARY_URL` *(Optional locally)*: Automatically activate Redis/Celery and Cloudinary CDN when set, falling back safely in local development.

### 2. Virtual Environment & Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements\dev.txt
```

### 3. Verify Neon Connection, Apply Migrations & Seed Core Taxonomy

Once your new Solin Cosmetics `DATABASE_URL` is set in `.env`:

```powershell
.\.venv\Scripts\python.exe backend\manage.py verify_database --require-postgres
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_categories
```

### 4. Run Automated Tests

```powershell
.\.venv\Scripts\pytest.exe backend
```

### 5. Start the Applications Locally

**Customer Storefront & Django REST API (`http://localhost:8000`):**
```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver
```

**Standalone Custom Admin Dashboard (`http://localhost:8080`):**
Run `admin-dashboard/` independently in a second terminal (completely decoupled from `frontend/` and deployable to its own `admin.` subdomain via `admin-dashboard/vercel.json`):
```powershell
python -m http.server 8080 --directory admin-dashboard
```
Open `http://localhost:8080/login.html` and sign in with a `STAFF`, `ADMIN`, or `SUPER_ADMIN` account (create your first Super Admin via `.\.venv\Scripts\python.exe backend\manage.py createsuperuser`).

- **Health Check:** `http://localhost:8000/api/v1/health/`
- **Customer Auth Endpoints:** `http://localhost:8000/api/v1/auth/` (`csrf/`, `register/`, `login/`, `logout/`, `me/`, `email/verify/`, `email/resend/`, `password/forgot/`, `password/reset/`, `password/change/`)
- **Dedicated Admin Auth & Portal API:** `http://localhost:8000/api/v1/admin/` (`auth/login/`, `auth/me/`, `auth/logout/`, `analytics/overview/`, `products/`, `categories/`, `brands/`, `orders/`, `customers/`, `cms/hero/`, `cms/settings/`, `reviews/`, `ai/settings/`, `audit-logs/`)
- **Technical Django Admin:** `http://localhost:8000/django-admin/`
