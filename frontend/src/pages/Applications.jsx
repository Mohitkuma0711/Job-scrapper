import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import DashboardShell from "../components/DashboardShell";
import StatusBadge from "../components/StatusBadge";
import { api, extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

function shortDate(value) {
  if (!value) {
    return "Not yet applied";
  }
  return new Date(value).toLocaleString();
}

function screenshotSrc(screenshot) {
  if (!screenshot?.imageB64) {
    return "";
  }
  return `data:${screenshot.contentType || "image/png"};base64,${screenshot.imageB64}`;
}

function SubmissionScreenshot({ screenshot }) {
  const src = screenshotSrc(screenshot);

  if (!src) {
    return null;
  }

  return (
    <div className="mt-4 rounded-[24px] border border-white/10 bg-black/20 p-3">
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Final submission screenshot</p>
        {screenshot.capturedAt ? <p className="text-xs text-white/[0.42]">{shortDate(screenshot.capturedAt)}</p> : null}
      </div>
      <a href={src} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-[18px] border border-white/10">
        <img src={src} alt="Final submitted application screen" className="max-h-80 w-full object-cover object-top" />
      </a>
    </div>
  );
}

export default function Applications() {
  const { user, updateUser } = useAuth();
  const [applications, setApplications] = useState([]);
  const [stats, setStats] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadApplications = async () => {
    setLoading(true);
    setError("");

    try {
      const [applicationsResponse, jobsResponse] = await Promise.all([api.get("/applications"), api.get("/jobs")]);
      setApplications(applicationsResponse.data.applications || []);
      setStats(jobsResponse.data.stats || stats);

      if (applicationsResponse.data.user) {
        updateUser(applicationsResponse.data.user);
      } else if (jobsResponse.data.user) {
        updateUser(jobsResponse.data.user);
      }
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadApplications();
  }, []);

  const appliedCount = applications.filter((application) => application.status === "Applied").length;
  const pendingCount = applications.filter((application) => application.status === "Pending").length;
  const failedCount = applications.filter((application) => application.status === "Failed").length;
  const trackedApplications = applications.filter((application) => ["Applied", "Pending"].includes(application.status));

  return (
    <DashboardShell
      title="Every application, one clean timeline"
      subtitle="Track pending submissions, confirmed apply events, and failures in one place without losing the tailored context prepared for each job."
      action={
        <Link
          to="/dashboard"
          className="inline-flex items-center rounded-2xl border border-white/10 px-5 py-3 text-sm font-semibold text-white/75 transition hover:border-white/20 hover:text-white"
        >
          Back to dashboard
        </Link>
      }
    >
      <section className="grid gap-4 lg:grid-cols-4">
        <div className="glass-panel mesh-card rounded-[28px] p-5">
          <p className="text-sm text-white/[0.45]">Total tracked</p>
          <div className="mt-3 text-4xl font-bold text-white">{applications.length}</div>
        </div>
        <div className="glass-panel mesh-card rounded-[28px] p-5">
          <p className="text-sm text-white/[0.45]">Applied</p>
          <div className="mt-3 text-4xl font-bold text-emerald-300">{appliedCount}</div>
        </div>
        <div className="glass-panel mesh-card rounded-[28px] p-5">
          <p className="text-sm text-white/[0.45]">Pending</p>
          <div className="mt-3 text-4xl font-bold text-amber-200">{pendingCount}</div>
        </div>
        <div className="glass-panel mesh-card rounded-[28px] p-5">
          <p className="text-sm text-white/[0.45]">Failed</p>
          <div className="mt-3 text-4xl font-bold text-rose-300">{failedCount}</div>
        </div>
      </section>

      <section className="grid gap-6 xl:grid-cols-[0.8fr_1.2fr]">
        <div className="glass-panel mesh-card rounded-[32px] p-6">
          <p className="pill-chip border-coral/20 bg-coral/10 text-coral">Unlimited access</p>
          <h2 className="mt-4 text-2xl font-bold text-white">No daily cap</h2>
          <p className="mt-3 text-sm leading-7 text-white/[0.55]">
            Auto-apply, tracking, and resume tailoring are available without a free-plan limit.
          </p>
          <div className="mt-5 progress-track">
            <div className="progress-fill" style={{ width: "100%" }} />
          </div>
        </div>

        <div className="glass-panel mesh-card rounded-[32px] p-6">
          <h2 className="text-2xl font-bold text-white">Status legend</h2>
          <div className="mt-5 flex flex-wrap gap-3">
            <StatusBadge status="Applied" />
            <StatusBadge status="Pending" />
            <StatusBadge status="Failed" />
          </div>
        </div>
      </section>

      {error ? <p className="rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

      <section className="glass-panel mesh-card rounded-[32px] p-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="pill-chip border-emerald-400/20 bg-emerald-400/10 text-emerald-300">Applied jobs</p>
            <h2 className="mt-4 text-3xl font-bold text-white">Jobs applied or queued</h2>
            <p className="mt-2 text-sm text-white/[0.55]">Every job you trigger auto-apply for appears here, including Pending dry-run submissions.</p>
          </div>
          <div className="rounded-[22px] border border-white/10 bg-black/20 px-5 py-4 text-right">
            <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Tracked</p>
            <p className="mt-2 text-3xl font-bold text-emerald-300">{trackedApplications.length}</p>
          </div>
        </div>

        {loading ? (
          <div className="mt-6 grid gap-4 xl:grid-cols-2">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                <div className="shimmer-block h-5 w-1/2 rounded-full" />
                <div className="mt-4 shimmer-block h-3 w-full rounded-full" />
                <div className="mt-2 shimmer-block h-3 w-2/3 rounded-full" />
              </div>
            ))}
          </div>
        ) : trackedApplications.length ? (
          <div className="mt-6 grid gap-4 xl:grid-cols-2">
            {trackedApplications.map((application) => (
              <article key={application.id} className="rounded-[26px] border border-emerald-400/15 bg-emerald-400/[0.06] p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-xl font-bold text-white">{application.jobTitle}</h3>
                      <StatusBadge status={application.status} />
                    </div>
                    <p className="mt-2 text-sm text-white/[0.48]">
                      {application.company} • {application.source}
                    </p>
                    <p className="mt-3 text-sm text-white/[0.62]">
                      {application.status === "Applied" ? "Applied" : "Tracked"} on {shortDate(application.appliedAt)}
                    </p>
                  </div>
                  <a
                    href={application.jobLink}
                    target="_blank"
                    rel="noreferrer"
                    className="pill-chip shrink-0 transition hover:border-white/20 hover:text-white"
                  >
                    Open listing
                  </a>
                </div>
                <SubmissionScreenshot screenshot={application.submissionScreenshot} />
              </article>
            ))}
          </div>
        ) : (
          <div className="mt-6 rounded-[26px] border border-dashed border-white/10 bg-black/20 p-6 text-sm leading-7 text-white/[0.55]">
            No jobs have been auto-applied or queued yet. Use Auto Apply from a matched job card to add one here.
          </div>
        )}
      </section>

      <section className="space-y-4">
        <div>
          <h2 className="text-3xl font-bold text-white">Full application history</h2>
          <p className="mt-2 text-sm text-white/[0.5]">Every pending, applied, and failed attempt stays in this timeline.</p>
        </div>

        {loading ? (
          Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="glass-panel mesh-card rounded-[30px] p-6">
              <div className="shimmer-block h-5 w-1/3 rounded-full" />
              <div className="mt-4 shimmer-block h-3 w-full rounded-full" />
              <div className="mt-2 shimmer-block h-3 w-4/5 rounded-full" />
            </div>
          ))
        ) : applications.length ? (
          applications.map((application) => (
            <article key={application.id} className="glass-panel mesh-card rounded-[30px] p-6">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-3">
                    <h2 className="text-2xl font-bold text-white">{application.jobTitle}</h2>
                    <StatusBadge status={application.status} />
                  </div>
                  <p className="mt-2 text-sm text-white/[0.45]">
                    {application.company} • {application.source} • {shortDate(application.appliedAt)}
                  </p>
                </div>
                <a
                  href={application.jobLink}
                  target="_blank"
                  rel="noreferrer"
                  className="pill-chip transition hover:border-white/20 hover:text-white"
                >
                  Open listing
                </a>
              </div>

              <div className="mt-5 grid gap-4 lg:grid-cols-[0.75fr_1.25fr]">
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Result</p>
                  <p className="mt-3 text-sm leading-7 text-white/60">{application.message}</p>
                  <p className="mt-4 text-sm font-semibold text-white">{application.matchScore}% match score</p>
                </div>
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Cover letter snapshot</p>
                  <p className="mt-3 text-sm leading-7 text-white/60">{(application.coverLetter || "").slice(0, 260) || "No cover letter was stored for this application."}</p>
                </div>
              </div>
              <SubmissionScreenshot screenshot={application.submissionScreenshot} />
            </article>
          ))
        ) : (
          <div className="glass-panel mesh-card rounded-[32px] p-8 text-center">
            <h3 className="text-2xl font-bold text-white">No application history yet</h3>
            <p className="mt-3 text-sm text-white/[0.55]">
              Discover jobs from the dashboard and trigger auto-apply to start building your timeline.
            </p>
          </div>
        )}
      </section>
    </DashboardShell>
  );
}
