# TailorBird — AI Wardrobe & Styling Intelligence

**TailorBird** is a full-stack personal wardrobe management and climate-aware outfit styling platform. It digitizes your closet, evaluates occasion suitability and live local weather, schedules balanced 7-day outfit racks with smart garment & footwear rotation, and pairs AI styling assistance with a fashion community.

---

## Key Features

### 1. Digital Wardrobe & Closet Intelligence
- **Upload & Automatic Classification**: Upload garments individually or in batches with automated visual attribute extraction (category, color family, fabric/pattern hints, season, and formality) and an inline review queue.
- **Wear Tracking & Laundry Cycle**: Log outfits with one click to update wear counts, move items into laundry automatically, and keep freshly available pieces in rotation.
- **Private Media Delivery**: Secure server-mediated media pipeline with signed asset URLs and automatic client image optimization.

### 2. Daily Fit & Climate-Aware Recommendations
- **Live Weather & City Search**: Real-time worldwide city search and opt-in browser geolocation (`geolocation=(self)`), adapting outfit formality and layering to temperature, rain, and wind conditions—with zero hardcoded weather defaults.
- **Occasion Styling**: Choose curated occasions from the **Browse All** selector (Office, College, Date Night, Wedding, Festive, Gym, Travel, Custom Occasion, and more).
- **Smart Rotation Policy**: Avoids back-to-back repetition across primary garments and rotates footwear on alternate days while utilizing every eligible pair in your closet.

### 3. 7-Day Weekly Wardrobe Rack
- **Side-by-Side 7-Day Planner**: Plans Monday through Sunday together using multi-level constraint optimization so tops, bottoms, and shoes are distributed cleanly across the week.
- **Targeted Regeneration**: Refresh any individual day without disrupting the rest of your scheduled week, plus Google Calendar sync support.

### 4. Occasion Vault, Gap Analysis & AI Stylist
- **Occasion Vault & Wardrobe Gaps**: Evaluate closet readiness for specific events and surface high-impact missing pieces.
- **Style Learning & AI Assistant**: Conversational stylist grounded in your real wardrobe inventory, adapting recommendations from accepts, skips, likes, and dislikes.

### 5. Community & Account Security
- **Social Experience**: Curated community feed, moments, polls, saved lookbooks, user discovery, and notifications.
- **Authentication & Security**: Email/username + password sign-in, Google OAuth 2.0 with guided password creation (`CreatePassword`), in-app password updates in Settings, distributed sliding-window rate limiting, strict CORS, and hardened HTTP security headers.

---

## Architecture & Tech Stack

```text
React 18 + TypeScript + Vite Frontend (Tailwind CSS, Framer Motion, Recharts)
         │
         ▼
FastAPI REST API (Python 3.11+, SQLAlchemy 2.0, Pydantic v2)
    ├── Domain Services (Wardrobe, Daily Fit, Weekly Planner, Rotation Policy, Weather, Auth)
    ├── Cache & Rate Limiting Layer (Redis — graceful DB fallback when disabled)
    ├── Async Background Worker (RQ — image processing & training jobs)
    ├── Private Object Storage (S3-compatible media storage via signed URLs)
    └── PostgreSQL Database + Alembic Migrations
```

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Router, Framer Motion, Lucide Icons, Recharts |
| **Backend API** | FastAPI, Uvicorn, SQLAlchemy 2.0, Psycopg 3, Alembic, Pydantic Settings, Python-JOSE, Bcrypt |
| **Caching & Queue** | Redis, RQ (`python -m app.worker`) |
| **Storage & Media** | S3-compatible private bucket (`boto3`), Pillow, OpenCV |
| **ML / Analytics** | NumPy, Pandas, Scikit-learn, PyTorch / TorchVision, ONNX Runtime |

---

## Repository Structure

```text
ai-wardrobe/
├── backend/
│   ├── alembic/                  # Database schema migrations
│   ├── app/
│   │   ├── ai/                   # Vision classification & styling intelligence modules
│   │   ├── api/                  # Versioned FastAPI route handlers (/api/v1)
│   │   ├── core/                 # Config, security, Redis, rate limiting, dependencies
│   │   ├── jobs/                 # Asynchronous RQ task definitions
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── repositories/         # Data access layer
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Recommendation, rotation, planner, weather, storage & auth logic
│   │   ├── main.py               # FastAPI application entrypoint
│   │   └── worker.py             # RQ background worker entrypoint
│   ├── scripts/                  # Database indexing & verification helpers
│   ├── tests/                    # Backend pytest suite
│   ├── alembic.ini
│   └── requirements.txt
├── database/                     # SQL role setup & seed utilities
├── frontend/
│   ├── public/                   # Static web assets & icons
│   ├── src/
│   │   ├── components/           # UI primitives, WeatherCard, Wardrobe modals, layout shell
│   │   ├── context/              # Global AppContext & ThemeContext state
│   │   ├── pages/                # Home, Wardrobe, DailyFit, WeeklyPlanner, Settings, Admin, etc.
│   │   ├── services/             # Typed API client, caching, and weather helpers
│   │   └── utils/                # Image placeholder/URL helpers, formatting, classnames
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── pytest.ini
└── README.md
```

---

## Local Development Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & **npm**
- **PostgreSQL** database (e.g., Neon or local PostgreSQL)
- **Redis** *(optional in development; set `REDIS_ENABLED=false` to run without Redis)*

### 1. Backend Setup

```bash
cd backend

# Create and activate a virtual environment
python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / macOS:
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Configure environment variables from template
cp .env.example .env
```

Update `backend/.env` with your local/provider credentials:
- **Database**: `DATABASE_URL` (`postgresql+psycopg://...`)
- **Auth & URLs**: `JWT_SECRET_KEY`, `FRONTEND_URL`, `BACKEND_URL`
- **Google OAuth *(optional)***: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`
- **Redis *(optional)***: `REDIS_ENABLED`, `REDIS_URL`
- **Media Storage *(optional)***: `STORAGE_PROVIDER` and bucket credentials

Apply database migrations and start the API server:

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 2. Background Worker *(Optional)*

To process asynchronous image analysis and model jobs via RQ when `REDIS_ENABLED=true`:

```bash
cd backend
python -m app.worker
```

### 3. Frontend Setup

```bash
cd frontend

# Install Node dependencies
npm install

# Configure public environment variables
cp .env.example .env
# Ensure VITE_API_BASE_URL=http://localhost:8000/api/v1

# Start Vite dev server
npm run dev
```

Visit `http://localhost:5173` in your browser.

---

## Testing & Build Verification

### Backend Tests
Run the full pytest suite from the repository root (configured via [pytest.ini](pytest.ini)):

```bash
pytest -v
```

### Frontend Typecheck & Production Build
Verify TypeScript types and build optimized static assets:

```bash
cd frontend
npm run build
```

---

## Security & Deployment Notes
- Never commit `.env` files, private keys, or deployment secrets (`*.pem`, credentials) to version control.
- When serving over HTTPS in production, configure reverse-proxy headers with `Permissions-Policy: camera=(self), microphone=(), geolocation=(self)` so browser live-location prompts are permitted for your domain.
- Ensure Google OAuth **Authorized redirect URIs** in Google Cloud Console match `${BACKEND_URL}/api/v1/auth/google/callback`.
