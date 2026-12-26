# Solin Cosmetics — AI-Powered Premium Beauty Marketplace

Production-grade cosmetics e-commerce platform built with a decoupled **Vanilla HTML5 / CSS3 / ES6+ JavaScript** storefront & custom administration dashboard powered by a modular **Django 5.2 + Django REST Framework** API, **Neon PostgreSQL**, **Celery & Redis**, **Cloudinary**, real **Google & Kakao OAuth 2.0**, multi-gateway payments (**Card, Google Pay via Stripe, PayPal, and Toss Payments**), and a **Database-Grounded RAG AI Beauty Assistant**.

---

## Quick Start (Local Development)

### 1. Environment Configuration

Copy `.env.example` to `.env` in the repository root and add your **Neon PostgreSQL** connection string (`DATABASE_URL`):

```powershell
Copy-Item .env.example .env
```

Key Phase 2 environment variables in `.env`:
- `DATABASE_URL`: Your Neon PostgreSQL connection string (`postgresql://user:password@ep-....neon.tech/dbname?sslmode=require`). If left blank in local development, Django uses a non-blocking local SQLite database until `DATABASE_URL` is added.
- `DEFAULT_CURRENCY=KRW` & `SECONDARY_DISPLAY_CURRENCY=UZS` (`DEFAULT_KRW_TO_UZS_RATE=9.30`): Configures primary **KRW** pricing alongside approximate **Uzbekistan So'm (`~ so'm`)** reference pricing.
- `REDIS_URL` *(Optional locally)*: Uses Redis for caching & Celery when provided; automatically falls back to `LocMemCache` and eager task execution when empty.
- `CLOUDINARY_URL` *(Optional locally)*: Uploads images and Hero videos to Cloudinary CDN when provided; automatically falls back to `backend/media/` when empty.

### 2. Virtual Environment & Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements\dev.txt
```

### 3. Database Migrations & Core Taxonomy Seed

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_categories
```

### 4. Run Automated Tests

```powershell
.\.venv\Scripts\pytest.exe backend
```

### 5. Start the API Server

```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver
```

- **Health Check:** `http://localhost:8000/api/v1/health/`
- **Auth Endpoints:** `http://localhost:8000/api/v1/auth/` (`csrf/`, `register/`, `login/`, `logout/`, `me/`, `email/verify/`, `email/resend/`, `password/forgot/`, `password/reset/`, `password/change/`)
- **RBAC Admin Access Check:** `http://localhost:8000/api/v1/admin/access-check/`
