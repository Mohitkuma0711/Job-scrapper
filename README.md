# Resume Auto-Apply

A full-stack job automation app where users upload a resume, set job preferences, scrape matching public listings, generate AI-tailored application content, and track auto-apply status from one dashboard.

## Stack

- Frontend: React + Tailwind CSS + Vite
- Backend: FastAPI
- Database: Supabase PostgreSQL with `asyncpg`
- AI: OpenAI via SDK using `gpt-4o-mini`
- Scraping: `requests` + BeautifulSoup for LinkedIn, Indeed, ZipRecruiter, Glassdoor, Careerflow, and Internshala public listings
- File parsing: PyMuPDF (`fitz`)

## Features

- JWT signup/login with MongoDB-backed users
- PDF resume upload and text extraction
- Job preference capture for role, location, experience, and job type
- Public job scraping from LinkedIn, Indeed, ZipRecruiter, Glassdoor, Careerflow, and Internshala
- OpenAI-generated tailored bullets, short cover letters, and match scores
- Auto-apply tracking with `Pending`, `Applied`, and `Failed` states
- Unlimited auto-apply access for every account
- Dark premium dashboard UI with glassmorphism, animated stats, and skeleton loaders

## Project Structure

```text
resume-autoapply/
├── backend/
│   ├── main.py
│   ├── routes/
│   ├── services/
│   ├── models/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js
└── README.md
```

## Backend Setup

Requires Python 3.10+ for the latest patched dependency versions.

1. Open a terminal in `resume-autoapply/backend`.
2. Copy the example environment file:

```bash
cp .env.example .env
```

3. Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

4. Install dependencies:

```bash
pip install -r requirements.txt
```

5. Start the FastAPI server:

```bash
uvicorn backend.main:app --reload --app-dir ..
```

The API will run on `http://localhost:8000`.

### Supabase Database

The backend reads its database connection from `SUPABASE_DB_URL`.

1. Create a Supabase project.
2. Open the database settings and copy the direct Postgres connection string.
3. Put that value into `backend/.env` as `SUPABASE_DB_URL`.
4. Restart the backend.

Example:

```bash
SUPABASE_DB_URL=postgresql://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres
```

The app creates the required tables on startup, so you do not need to create them manually for the first run.

## Frontend Setup

1. Open a second terminal in `resume-autoapply/frontend`.
2. Copy the frontend env file:

```bash
cp .env.example .env
```

3. Install dependencies:

```bash
npm install
```

4. Start the frontend:

```bash
npm run dev
```

The app will run on `http://localhost:5173`.

## Environment Variables

### Backend

- `APP_NAME`: optional display name for the API
- `APP_DEBUG`: `true` or `false`
- `SUPABASE_DB_URL`: Supabase Postgres connection string
- `JWT_SECRET`: JWT signing secret
- `OPENAI_API_KEY`: OpenAI API key
- `CORS_ORIGINS`: comma-separated frontend origins
- `AUTO_APPLY_MODE`: `dry-run` or `live`
- `INTERNSHALA_EMAIL`: required for live Internshala automation
- `INTERNSHALA_PASSWORD`: required for live Internshala automation

### Frontend

- `VITE_API_BASE_URL`: FastAPI base URL, default `http://localhost:8000/api`

## API Overview

### Auth

- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/auth/me`

### Resume + Applications

- `POST /api/resume/upload`
- `GET /api/applications`
- `POST /api/applications/auto-apply`

### Jobs

- `POST /api/jobs/preferences`
- `POST /api/jobs/discover`
- `GET /api/jobs`
- `POST /api/jobs/ui-copy`

## Notes

- OpenAI-backed tailoring is used whenever `OPENAI_API_KEY` is available. If the key is missing or the request fails, the backend falls back to heuristic matching so the app still works locally.
- `AUTO_APPLY_MODE=dry-run` is the safest default. In that mode, applications are tracked without submitting to third-party sites.
- `AUTO_APPLY_MODE=live` requires Internshala credentials and a browser driver if Selenium fallback is needed.
- LinkedIn listings are scraped from public pages and tracked in the dashboard, but live auto-apply is currently limited to Internshala flows.

## Suggested Next Steps

- Store uploaded resumes in GridFS or object storage for production
- Add background jobs for scheduled scraping and bulk apply
- Add tests around auth, usage limits, and scraper normalization
>>>>>>> ab04850 (Initial commit: resume-autoapply project)
