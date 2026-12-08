# JobsDeck

A full-stack job discovery and application-tracking app where users upload a resume, set job preferences, discover matching public listings, prepare application content, and track application status from one dashboard.

## Stack

- Frontend: React + Tailwind CSS + Vite
- Backend: FastAPI
- Database: Firebase Cloud Firestore
- Resume file storage: private Firebase Storage bucket
- AI: backend-only resume/job text processing; generated application evidence is limited to exact resume excerpts
- Job discovery: configurable public APIs/RSS/ATS boards, plus existing Careerflow and ZipRecruiter sources
- File parsing: PyMuPDF (`fitz`)

## Features

- Email/password authentication with JWT sessions
- PDF resume upload and text extraction
- Job preference capture for role, location, experience, and job type
- Job discovery from public job feeds and ATS APIs, with deduplication and per-source caching
- Direct search links for boards that do not provide an approved public API
- Job tailoring and match scores
- Editable application drafts with an in-app review modal and explicit employer-site handoff
- Status tracking with `Draft`, `Needs Review`, `Ready to Apply`, `Submitting`, `Submitted`, `Manual Submission Required`, and `Failed` states; a draft is never marked submitted without a confirmed provider response
- Email notification settings on the dashboard, with Gmail OAuth for application confirmations
- Unlimited auto-apply access for every account
- Marketing landing page with product tour, FAQ, and creator section; dark dashboard UI with skeleton loaders

## Project Structure

```text
Job-scrapper/
├── backend/
│   ├── main.py
│   ├── routes/
│   ├── services/
│   │   ├── application_providers/
│   │   └── sources/
│   ├── integrations/
│   ├── models/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── lib/
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js
└── README.md
```

## Backend Setup

Requires Python 3.10+ for the latest patched dependency versions.

1. Open a terminal in `backend/`.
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

### Firebase Firestore and Storage

1. Create a Firebase project and enable Cloud Firestore and Firebase Storage.
2. Set `FIREBASE_PROJECT_ID` and `FIREBASE_STORAGE_BUCKET` in `backend/.env`.
3. Give the backend service account Firestore read/write access and permission to create Storage objects.
4. For local development, set `GOOGLE_APPLICATION_CREDENTIALS` to a service-account JSON file outside the repository. For a hosted backend, store the JSON contents in the private `FIREBASE_SERVICE_ACCOUNT_JSON` environment variable instead.
5. Deploy the Firebase rules and indexes from the repository root:

```bash
firebase deploy --only firestore:rules,firestore:indexes,storage
```

Firestore stores user, job, and application records. Resume PDFs are stored in the private Storage bucket so files remain outside Firestore's document-size limit. The Firebase rules deny direct client access; the authenticated FastAPI backend uses its service account.

For emulator-based local development, run `firebase emulators:start --only firestore,storage`, set `FIREBASE_PROJECT_ID=jobsdeck-local`, `FIRESTORE_EMULATOR_HOST=127.0.0.1:8080`, and `STORAGE_EMULATOR_HOST=127.0.0.1:9199`, and set `FIREBASE_STORAGE_BUCKET=jobsdeck-local.appspot.com`.

The backend no longer falls back to a local JSON file or SQLite database. It fails startup if Firebase configuration is missing. Existing Supabase or ignored local JSON data is not deleted or migrated automatically; back it up and complete a verified import before decommissioning the old data source.

## Frontend Setup

1. Open a second terminal in `frontend/`.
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
- `FIREBASE_PROJECT_ID`: Firebase project ID
- `FIREBASE_SERVICE_ACCOUNT_JSON`: private service-account JSON for hosted backend environments; alternatively use Application Default Credentials
- `FIREBASE_STORAGE_BUCKET`: private Firebase Storage bucket name used for uploaded resume PDFs
- `GOOGLE_APPLICATION_CREDENTIALS`: optional local path to a service-account JSON file
- `JWT_SECRET_KEY`: private signing key for app authentication tokens
- `JWT_ALGORITHM`: JWT signing algorithm, defaults to `HS256`
- `ACCESS_TOKEN_EXPIRE_MINUTES`: token lifetime in minutes, defaults to `10080`
- `OPENAI_API_KEY`: OpenAI API key
- `GEMINI_API_KEY`: optional backend-only key for selecting exact resume excerpts during application preparation
- `GEMINI_MODEL`: model identifier for application evidence selection; `gemini-4-neon` is the suggested fast, efficient option
- `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET`: Google OAuth web-client credentials; backend only
- `GMAIL_REDIRECT_URI`: exact backend OAuth callback URL registered in Google Cloud
- `GMAIL_TOKEN_ENCRYPTION_KEY`: base64-encoded 32-byte key for encrypting Gmail refresh tokens at rest
- `FRONTEND_BASE_URL`: JobsDeck origin used after OAuth and in notification links
- `CORS_ORIGINS`: comma-separated frontend origins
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

### Application Preparation

Select **Auto Apply** on a matched job to create an editable application draft.
The draft uses the account profile and the saved resume. When available, name,
contact details, location, education, skills, experience, and portfolio links
are prefilled from resume text; saved profile edits take precedence and remain
editable. Greenhouse's public job-board endpoint is used to retrieve application
questions when available. Sensitive declarations are never prefilled, and the
Gemini-backed evidence selector only accepts exact excerpts that also occur in
the saved resume.

Saving or preparing a draft does not submit it. The employer website is opened
only after the user chooses **Continue on Employer Website**. Direct submission
is currently unavailable: Greenhouse submission requires an employer-issued
Job Board API key, Lever's application endpoint requires an employer admin API
key, and no authorized Ashby or other employer submission credentials are
configured. The **Confirm & Submit** action therefore stays disabled. JobsDeck
records a submission only after a provider integration returns a confirmed
success response.

Candidate profiles, saved jobs, and applications are stored in Firestore
collections. Resume PDFs are stored in private Firebase Storage objects. The
deployed Firestore and Storage rules deny direct client access; the backend's
service account bypasses those rules, so protected API routes must continue to
enforce JWT authentication and user ownership. Never expose the service-account
credentials to the frontend.

### Gmail Application Confirmations

1. Enable the Gmail API in a Google Cloud project and configure the OAuth
   consent screen. Create a **Web application** OAuth client and add the exact
   `GMAIL_REDIRECT_URI` as an authorized redirect URI. Add `openid`, `email`,
   and `https://www.googleapis.com/auth/gmail.send` as requested scopes; JobsDeck
   does not request mailbox-reading access.
2. Set `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`,
   `GMAIL_REDIRECT_URI=http://localhost:8000/api/integrations/gmail/callback`,
   and `GMAIL_TOKEN_ENCRYPTION_KEY` in `backend/.env`. Generate the encryption
   key with `openssl rand -base64 32`. In production, use HTTPS and a managed
   secret store; keep the encryption key stable and separate from the database.
3. Restart the backend, open **Email Notifications** on the dashboard, connect
   Gmail, then enable **Send application confirmations**. OAuth tokens remain
   backend-only; refresh tokens are AES-GCM encrypted before storage.

The application record contains a durable notification outbox state and uses
conditional updates to prevent duplicate sends. Delivery failures do not change
the application status; safe failures can be retried from the application
tracker without resubmitting. Ambiguous Gmail delivery results are not retried
automatically, to avoid duplicate messages. A manual employer-site application
is only recorded and emailed after the user explicitly confirms completion; its
message states that JobsDeck did not submit it.

This project currently has no employer-authorized direct-submission adapter, so
automated application submission and its automatic success email cannot occur
yet. The email pathway for provider-confirmed submissions is ready for an
authorized adapter; manual completion confirmation is available now.

To test locally, start the backend and frontend using the setup steps above,
sign in, upload a PDF resume, discover jobs, select **Auto Apply**, review/edit
the draft, and use **Save Draft** or **Continue on Employer Website**. The
application tracker should show `Needs Review`, `Draft`, `Ready to Apply`, or
`Manual Submission Required`; none of these states means the employer received
an application.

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

- `VITE_API_BASE_URL`: FastAPI base URL; Vite development proxies `/api` to
  `http://127.0.0.1:8000`, while production must use the deployed backend URL
  ending in `/api`.

### Cloudflare

The frontend is a Vite single-page app. For the `workers.dev` deployment, use
`frontend` as the working directory, run `npm run build`, then deploy with
`npx wrangler deploy`. The included `frontend/wrangler.jsonc` serves the built
`dist` assets and sends `/api/*` requests through `frontend/worker.js` to the
backend. The non-secret Worker variable `API_BASE_URL` is configured in
`frontend/wrangler.jsonc` and points to the deployed FastAPI API base URL.
Update it there if the backend URL changes. Without this variable, the Worker
returns a clear `503` instead of sending API requests to static assets and
returning `405`.

Set `VITE_GOOGLE_CLIENT_ID` in the Cloudflare build environment and
`GOOGLE_CLIENT_ID` in the backend environment to the same Google OAuth Web
client ID. Add the deployed Workers origin to its authorized JavaScript
origins in Google Cloud. The client ID is public; no Google client secret is
used by the browser. Add the deployed frontend origin to the backend's
`CORS_ORIGINS` and set `FRONTEND_BASE_URL` to that origin.
For Cloudflare Pages instead, set the project root to `frontend`, build command
to `npm run build`, and build output directory to `dist`. Pages will use its
SPA fallback for React Router routes when no top-level `404.html` is present.

## API Overview

### Auth

- `POST /api/auth/signup`
- `POST /api/auth/login`
- `POST /api/auth/google`
- `GET /api/auth/me`

### Resume + Applications

- `POST /api/resume/upload`
- `GET /api/applications`
- `POST /api/applications/prepare`
- `POST /api/applications/auto-apply`
- `PATCH /api/applications/{application_id}`
- `POST /api/applications/{application_id}/continue`
- `POST /api/applications/{application_id}/submit`
- `POST /api/applications/{application_id}/manual-confirmation`
- `POST /api/notifications/{application_id}/retry`

### Gmail

- `GET /api/integrations/gmail/status`
- `POST /api/integrations/gmail/connect`
- `GET /api/integrations/gmail/callback`
- `DELETE /api/integrations/gmail/disconnect`
- `PATCH /api/settings/notifications`

### Jobs

- `POST /api/jobs/preferences`
- `POST /api/jobs/discover`
- `GET /api/jobs`
- `POST /api/jobs/ui-copy`

## Notes

- OpenAI-backed tailoring is used whenever `OPENAI_API_KEY` is available. If the key is missing or the request fails, the backend falls back to heuristic matching so the app still works locally.
- LinkedIn, Indeed, Naukri, Glassdoor, Internshala, Unstop, and Wellfound are not scraped for job discovery; the dashboard provides pre-filled search links instead.

## Suggested Next Steps

- Store uploaded resumes in object storage for production
- Add background jobs for scheduled scraping and bulk apply
- Add tests around auth, usage limits, and scraper normalization
