# Solin Cosmetics — AI-Powered Premium Beauty Marketplace

A commercial, production-ready cosmetics e-commerce marketplace engineered with a strictly decoupled **three-application architecture**:
1. **Customer Storefront (`frontend/`)** — Framework-free **HTML5, CSS3 (Custom Properties Design System), and Vanilla ES6+ JavaScript** (`fetch` API).
2. **Standalone Administration Studio (`admin-dashboard/`)** — Independently deployable back-office web application with isolated `AdminSession` bearer-token authentication and 4-tier RBAC (`SUPER_ADMIN`, `ADMIN`, `STAFF`, `CUSTOMER`).
3. **REST API & Commerce Core (`backend/`)** — **Python 3.13, Django 5.2, Django REST Framework**, **Neon PostgreSQL**, **Celery & Redis**, **Cloudinary CDN**, **Google & Kakao OAuth 2.0**, **Stripe (Card & Google Pay), PayPal Orders v2, Toss Payments V1**, and a **Database-Grounded RAG AI Beauty Assistant**.

---

## 1. System Architecture & Directory Structure

```text
Solin Cosmetics/
├── frontend/                     # Customer-facing Marketplace (Zero frontend frameworks)
│   ├── index.html                # Dynamic CMS Homepage (Admin-managed Hero image/video, 11 sections)
│   ├── catalog.html              # 5 Categories, 10 DB Filters, Live Search, 6 Sorts, Pagination
│   ├── product.html              # Gallery, Variants, INCI Ingredients, Usage, Reviews, Related
│   ├── reviews.html              # Community Reviews Hub & Verified-Purchase Photo Review Composer
│   ├── about.html                # CMS-driven 7-section Brand Story, Mission, Vision, Values
│   ├── contact.html              # Inquiry Form -> PostgreSQL + Business Hours, Socials, Maps
│   ├── cart.html                 # Persistent Guest & Customer Cart, Stock Checks, Coupons
│   ├── checkout.html             # Authoritative Checkout + Stripe/Google Pay, PayPal, Toss SDKs
│   ├── checkout-result.html      # Post-gateway Cryptographic Payment Verification Receipt
│   ├── login.html                # Email/Password + Real Google OAuth 2.0 & Kakao OAuth 2.0
│   ├── register.html             # Customer Registration & Guest Cart Merge
│   ├── auth-callback.html        # OAuth 2.0 State/Code Exchange Landing Handler
│   ├── account.html              # Customer Dashboard (Beauty Profile, Avatar, Addresses, Security)
│   ├── wishlist.html             # Saved Formulations Wishlist
│   ├── orders.html               # Order History, Payment Ledger, Retry Payment & Live Timeline
│   ├── ai-assistant.html         # Full-Page RAG AI Beauty Concierge & Formulation Comparison Studio
│   ├── vercel.json               # Independent Vercel deployment config for Customer Storefront
│   ├── css/                      # Luxury CSS3 Token System, Responsive Layouts & Page Styles
│   └── js/                       # Modular ES6+ Store, API Client, Global Floating AI Widget & Pages
│
├── admin-dashboard/              # Completely Separate Custom Administration Application
│   ├── login.html                # Isolated Admin Sign-In (blocks CUSTOMER accounts with HTTP 403)
│   ├── index.html                # Executive KPIs, Revenue Analytics & Best-Selling Products
│   ├── products.html             # Product, Multi-Image, Variant & Inventory Stock Management
│   ├── categories.html           # Category, Subcategory & Brand Management
│   ├── orders.html               # Order Fulfilment, Tracking & Live Gateway Partial/Full Refunds
│   ├── customers.html            # Customer Accounts, Spend Analytics & Super-Admin Role Control
│   ├── reviews.html              # Verified Review Moderation (Approve / Reject / Delete)
│   ├── coupons.html              # Promotional Discount Codes Management
│   ├── inquiries.html            # Contact Us Inquiries & Newsletter Subscribers Management
│   ├── content.html              # Hero Studio (Image/Video Upload, Preview, Opacity), About, Footer
│   ├── ai-settings.html          # AI Enable/Disable, LLM Provider/Model Hot-Swap & Chat Analytics
│   ├── audit-logs.html           # Immutable AdminActivityLog Security Trail
│   ├── vercel.json               # Independent Vercel deployment config (e.g., admin.solincosmetics.com)
│   ├── css/admin.css             # Dedicated Back-Office UI System
│   └── js/                       # Admin Bearer Auth Client, SVG Charts, RBAC Shell & Page Controllers
│
├── backend/                      # Django 5.2 + Django REST Framework API Server
│   ├── config/                   # Neon PostgreSQL adapter, base/dev/test/prod settings, WSGI, Celery
│   ├── apps/
│   │   ├── common/               # SecurityHeadersMiddleware, Magic-Byte Upload Validators, Storage
│   │   ├── accounts/             # Custom User, 4-Tier RBAC, Email Auth, Google/Kakao OAuth, Profile
│   │   ├── catalog/              # Categories, Brands, Products, Variants, Inventory, PG Search/Filters
│   │   ├── cart/                 # Guest/User Persistent Carts, Coupons & Usage Validation
│   │   ├── orders/               # Atomic `select_for_update()` Checkout, Stock Reservation & Tracking
│   │   ├── payments/             # Modular Stripe/Google Pay, PayPal, Toss + Idempotent Webhooks/Refunds
│   │   ├── reviews/              # Verified-Purchase Eligibility, Photo Uploads, Helpful Votes
│   │   ├── ai_assistant/         # Modular Gemini/OpenAI/Anthropic + PostgreSQL RAG + Verifier
│   │   ├── cms/                  # Dynamic HeroContent, WebsiteSettings (KRW + ~UZS), Banners, Contact
│   │   └── admin_portal/         # Dedicated AdminSession Auth, Analytics, CMS/Catalog/Ops APIs, Audit
│   ├── requirements/             # base.txt, dev.txt, prod.txt (Gunicorn)
│   └── scripts/                  # Production Render build.sh & entrypoint.sh
│
├── .env.example                  # Complete template of all environment variables (zero secrets)
├── pytest.ini                    # Automated pytest-django configuration
└── render.yaml                   # Render Infrastructure-as-Code Blueprint (Web + Celery + Redis)
```

---

## 2. Local Development Setup

### Prerequisites
- **Python 3.12+** (tested on Python 3.13.2)
- **Dedicated Neon PostgreSQL 16+ / 18+ Project** (isolated exclusively for Solin Cosmetics)
- *(Optional locally)* **Redis** & **Cloudinary** — when unset, the backend automatically uses `LocMemCache`, eager Celery tasks, and local `backend/media/` storage without blocking development.

### Step 1 — Configure `.env`
Copy `.env.example` to `.env` in the repository root and set your dedicated Solin Cosmetics Neon `DATABASE_URL`:

```powershell
Copy-Item .env.example .env
```

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.development
DJANGO_SECRET_KEY=generate-a-long-random-secret-key-for-local-dev
DJANGO_DEBUG=True
DATABASE_URL=postgresql://<user>:<password>@ep-<endpoint>-pooler.<region>.aws.neon.tech/cosmetics_db?sslmode=require
EXPECTED_DB_NAME=cosmetics_db
```

> **Neon `-pooler` Compatibility:** `backend/config/database.py` automatically detects `-pooler` hosts (PgBouncer transaction pooling) and configures `psycopg` v3 with `prepare_threshold=None`, `DISABLE_SERVER_SIDE_CURSORS=True`, and safe connection lifecycle management.

### Step 2 — Install Dependencies & Initialize Database

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements\dev.txt

# Verify Neon PostgreSQL connectivity & apply migrations
.\.venv\Scripts\python.exe backend\manage.py verify_database --require-postgres
.\.venv\Scripts\python.exe backend\manage.py migrate

# Seed the 5 core categories, 20 subcategories, ingredients, benefits & CMS singletons
.\.venv\Scripts\python.exe backend\manage.py seed_categories

# (Optional) Seed sample studio K-beauty catalog products for local testing
.\.venv\Scripts\python.exe backend\manage.py seed_sample_products

# Create your initial Super Administrator account
.\.venv\Scripts\python.exe backend\manage.py createsuperuser
```

### Step 3 — Run Both Frontend Applications & API Server

**Terminal 1 — Django REST API & Customer Storefront (`http://localhost:8000`):**
```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver 8000
```

**Terminal 2 — Standalone Custom Admin Dashboard (`http://localhost:8080`):**
```powershell
python -m http.server 8080 --directory admin-dashboard
```

- **Customer Marketplace:** `http://localhost:8000/`
- **AI Beauty Concierge Studio:** `http://localhost:8000/ai-assistant.html`
- **Custom Admin Dashboard:** `http://localhost:8080/login.html`
- **Technical Django Admin:** `http://localhost:8000/django-admin/`
- **Infrastructure Health Probe:** `http://localhost:8000/api/v1/health/`

---

## 3. External Integrations Configuration

### Currency & Dual Display (`KRW` + `~ UZS so'm`)
- Base settlement currency defaults to **`KRW`** (`₩`) with live approximate **Uzbekistan So'm (`~ ... so'm`)** secondary display (`DEFAULT_KRW_TO_UZS_RATE=9.30`, editable anytime in **Admin Studio → Website Content** and toggleable by shoppers in the top bar).

### Google OAuth 2.0 & Kakao OAuth 2.0
1. **Google Cloud Console:** Create an OAuth 2.0 Web Client ID, register authorized redirect URI `<FRONTEND_URL>/auth-callback.html?provider=google`, and set `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, and `GOOGLE_OAUTH_REDIRECT_URI`.
2. **Kakao Developers:** Enable Kakao Login, request `account_email` & `profile_nickname` consent scopes, register `<FRONTEND_URL>/auth-callback.html?provider=kakao`, and set `KAKAO_OAUTH_CLIENT_ID`, `KAKAO_OAUTH_CLIENT_SECRET`, and `KAKAO_OAUTH_REDIRECT_URI`.

### Payment Gateways (Sandbox First — Zero Simulated Payments)
All totals, coupons, shipping fees, and stock reservations are computed exclusively on the backend. Raw card numbers and CVVs never touch our servers.
1. **Stripe (Credit/Debit Card + Google Pay):** Set `STRIPE_PUBLIC_KEY` (`pk_test_...`), `STRIPE_SECRET_KEY` (`sk_test_...`), `STRIPE_WEBHOOK_SECRET` (`whsec_...`), and `STRIPE_SETTLEMENT_CURRENCY=krw`. Point webhook endpoint to `https://<API_HOST>/api/v1/payments/webhooks/stripe/` (`payment_intent.succeeded`, `payment_intent.payment_failed`, `charge.refunded`).
2. **PayPal (Orders v2):** Set `PAYPAL_MODE=sandbox`, `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, and `PAYPAL_WEBHOOK_ID`. Point webhook endpoint to `https://<API_HOST>/api/v1/payments/webhooks/paypal/`.
3. **Toss Payments (Korean Domestic Cards & EasyPay):** Set `TOSS_CLIENT_KEY` (`test_ck_...`), `TOSS_SECRET_KEY` (`test_sk_...`), and `TOSS_WEBHOOK_SECRET`. Point webhook endpoint to `https://<API_HOST>/api/v1/payments/webhooks/toss/`.

### AI Beauty Assistant (Modular LLM + PostgreSQL RAG)
- Set any one (or all) of `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY` in `.env`.
- Switch active provider (`gemini`, `openai`, `anthropic`), model name, temperature, welcome prompt, suggested questions, and system instructions live from **Admin Studio → AI Assistant** without code changes.
- Every product ID returned by an LLM is verified against active PostgreSQL `Product` rows (`apps/ai_assistant/rag/verifier.py`) so invented products, prices, ingredients, or stock are impossible.

---

## 4. Automated Testing & Security Verification

Run the complete **61-test automated verification suite** (covering schema constraints, Neon DB config isolation, email & Google/Kakao OAuth, 10 catalog DB filters & search, admin auth isolation & 4-tier RBAC, Hero media lifecycle, cart/coupons/checkout stock locks, Stripe/PayPal/Toss verification & duplicate webhook replay protection, admin partial/full refunds, RAG anti-hallucination, verified-purchase photo reviews, CSRF, SQLi/path-traversal guards, rate limiting, and `O(1)` N+1 query budgets):

```powershell
.\.venv\Scripts\pytest.exe -v
```

Run Django's production deployment security audit:

```powershell
$env:DJANGO_SECRET_KEY = "replace-with-50-char-production-secret-key-for-audit-check"
$env:DJANGO_ALLOWED_HOSTS = "api.solincosmetics.com"
.\.venv\Scripts\python.exe backend\manage.py check --deploy --settings=config.settings.production --fail-level WARNING
```

---

## 5. Production Deployment Guide

### A. Database & Media CDN
1. **Neon PostgreSQL:** Copy your pooled (`-pooler`) connection string with `?sslmode=require` from the Neon Console.
2. **Cloudinary:** Copy your `CLOUDINARY_URL` (`cloudinary://API_KEY:API_SECRET@CLOUD_NAME`) from the Cloudinary Dashboard so all Hero images/videos, product galleries, avatars, and customer review photos persist directly to Cloudinary CDN.

### B. Backend API, Celery Worker & Redis on Render
1. Push the repository to GitHub.
2. In the Render Dashboard, choose **New → Blueprint** and select the repository (`render.yaml`).
3. Populate the `sync: false` environment variables in Render (`DATABASE_URL`, `EXPECTED_DB_NAME`, `CLOUDINARY_URL`, `DJANGO_ALLOWED_HOSTS`, `FRONTEND_URL`, `ADMIN_DASHBOARD_URL`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, plus OAuth, payment, and AI keys).
4. Render automatically runs `backend/scripts/build.sh` (`verify_database`, `collectstatic`, `migrate`, `seed_categories`), launches Gunicorn via `backend/scripts/entrypoint.sh`, and probes `/api/v1/health/`.

### C. Customer Storefront on Vercel (`solincosmetics.com`)
1. Import the repository into Vercel as Project 1 (**Root Directory:** `frontend`).
2. Update `YOUR-BACKEND-HOST` in `frontend/vercel.json` to your Render API domain (e.g. `solin-cosmetics-api.onrender.com`) so `/api/*` and `/media/*` proxy seamlessly over first-party HTTPS.
3. Deploy — zero build step required (pure static HTML5/CSS3/ES6+).

### D. Standalone Admin Studio on Vercel Subdomain (`admin.solincosmetics.com`)
1. Import the repository into Vercel as Project 2 (**Root Directory:** `admin-dashboard`) and attach your `admin.` subdomain.
2. Update `YOUR-BACKEND-HOST` in `admin-dashboard/vercel.json` to your Render API domain.
3. Sign in at `https://admin.<your-domain>/login.html` with an authorized `SUPER_ADMIN`, `ADMIN`, or `STAFF` account.
