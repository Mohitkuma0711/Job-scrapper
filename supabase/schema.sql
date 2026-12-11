CREATE TABLE IF NOT EXISTS public.jobsdeck_users (
    id text PRIMARY KEY,
    email text NOT NULL,
    data jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE UNIQUE INDEX IF NOT EXISTS jobsdeck_users_email_lower_idx
    ON public.jobsdeck_users (lower(email));

CREATE TABLE IF NOT EXISTS public.jobsdeck_jobs (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES public.jobsdeck_users(id) ON DELETE CASCADE,
    link text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (user_id, link)
);

CREATE INDEX IF NOT EXISTS jobsdeck_jobs_owner_created_idx
    ON public.jobsdeck_jobs (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.jobsdeck_applications (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES public.jobsdeck_users(id) ON DELETE CASCADE,
    job_link text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (user_id, job_link)
);

CREATE INDEX IF NOT EXISTS jobsdeck_applications_owner_applied_idx
    ON public.jobsdeck_applications (user_id, applied_at DESC);

ALTER TABLE public.jobsdeck_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.jobsdeck_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.jobsdeck_applications ENABLE ROW LEVEL SECURITY;
