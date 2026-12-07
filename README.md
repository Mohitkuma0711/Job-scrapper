# JobsDeck

A full-stack job discovery and application-tracking app where users upload a resume, set job preferences, discover matching public listings, prepare application content, and track application status from one dashboard.

## Stack

- Frontend: React + Tailwind CSS + Vite
- Backend: FastAPI
- Database: Supabase PostgreSQL with `asyncpg`
- AI: OpenAI via SDK using `gpt-4o-mini`
- Job discovery: configurable public APIs/RSS/ATS boards, plus existing Careerflow and ZipRecruiter sources
- File parsing: PyMuPDF (`fitz`)

## Features

- Email/password authentication with JWT sessions
- PDF resume upload and text extraction
- Job preference capture for role, location, experience, and job type
- Job discovery from public job feeds and ATS APIs, with deduplication and per-source caching
- Direct search links for boards that do not provide an approved public API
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

### Authentication

The app uses email/password authentication and JWT bearer tokens. Set
`JWT_SECRET_KEY` in `backend/.env` to a unique random value of at least 32
characters. Keep this value private and do not commit it.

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
- `JWT_SECRET_KEY`: private signing key for app authentication tokens
- `JWT_ALGORITHM`: JWT signing algorithm, defaults to `HS256`
- `ACCESS_TOKEN_EXPIRE_MINUTES`: token lifetime in minutes, defaults to `10080`
- `OPENAI_API_KEY`: OpenAI API key
- `CORS_ORIGINS`: comma-separated frontend origins
- `AUTO_APPLY_MODE`: `dry-run` or `live`
- `INTERNSHALA_EMAIL`: required for live Internshala automation
- `INTERNSHALA_PASSWORD`: required for live Internshala automation
- `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`: optional Adzuna API credentials
- `JOOBLE_API_KEY`: optional Jooble API key
- `SERPAPI_API_KEY`: optional SerpAPI key for Google Jobs and ATS site searches
- `USAJOBS_API_KEY` and `USAJOBS_EMAIL`: optional USAJOBS developer credentials

### Job Source Discovery

Source switches, page/result limits, timeouts, retry settings, cache TTLs, and
the external search links are configured in `backend/job_sources.yaml`.
Greenhouse, Lever, Ashby, and (if a public endpoint becomes available) Workable
board slugs are listed in
`backend/company_slugs.json`; add or remove a slug there to change which public
boards are queried. The starter list has 50+ distinct company slugs, including
India-based boards such as Groww, Naukri, InMobi, Slice, Meesho, Freshworks, and
Zeta. API credentials belong in `backend/.env` or the process environment,
never in the YAML file.

The following feeds and public APIs are enabled by default: Remotive, RemoteOK,
We Work Remotely RSS, Himalayas, Arbeitnow, Hacker News Who Is Hiring, and the
configured Greenhouse, Lever, and Ashby boards. Adzuna, Jooble, SerpAPI, and
USAJOBS are disabled by default; enable them after configuring their credentials.
Workable is
skipped because its documented API requires an authorized Workable account
token and does not provide a public aggregator API. NCS is skipped because no
official public API or feed is configured.

Credential registration:

- Adzuna: [developer.adzuna.com](https://developer.adzuna.com/)
- Jooble: [jooble.org API access](https://jooble.org/api/about)
- SerpAPI: [serpapi.com/manage-api-key](https://serpapi.com/manage-api-key)
- USAJOBS: [developer.usajobs.gov](https://developer.usajobs.gov/); provide both the API key and the registered contact email

To enable a source, set its `enabled` flag in `backend/job_sources.yaml`, add
the required key(s) to `backend/.env`, and restart the backend. Run the mocked
adapter tests from the project root with:

```bash
python -m unittest discover -s backend/tests -v
```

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
- LinkedIn, Indeed, Naukri, Glassdoor, Internshala, Unstop, and Wellfound are not scraped for job discovery; the dashboard provides pre-filled search links instead.
- `AUTO_APPLY_MODE=dry-run` is the safest default. In that mode, applications are tracked without submitting to third-party sites.
- `AUTO_APPLY_MODE=live` requires Internshala credentials and a browser driver if Selenium fallback is needed.
- Live auto-apply remains limited to the existing Internshala flow; it is separate from job discovery.

## Suggested Next Steps

- Store uploaded resumes in GridFS or object storage for production
- Add background jobs for scheduled scraping and bulk apply
- Add tests around auth, usage limits, and scraper normalization
