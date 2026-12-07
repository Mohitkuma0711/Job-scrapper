import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import ApplicationReviewModal from "../components/ApplicationReviewModal";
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
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [processingApplicationId, setProcessingApplicationId] = useState("");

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

  const appliedCount = applications.filter((application) => application.status === "SUBMITTED").length;
  const pendingCount = applications.filter((application) => ["DRAFT", "NEEDS_REVIEW", "READY", "MANUAL_REQUIRED"].includes(application.status)).length;
  const failedCount = applications.filter((application) => application.status === "FAILED").length;
  const trackedApplications = applications;

  const handleApplicationUpdated = (updatedApplication) => {
    setSelectedApplication(updatedApplication);
    setApplications((current) => current.map((application) => (
      application.id === updatedApplication.id ? updatedApplication : application
    )));
  };

  const handleManualConfirmation = async (application) => {
    const confirmed = window.confirm(
      "Confirm that you completed this application on the employer website? JobsDeck will record that you confirmed it; JobsDeck did not submit it. An email may be sent if notifications are enabled.",
    );
    if (!confirmed) {
      return;
    }
    setProcessingApplicationId(application.id);
    setError("");
    try {
      const response = await api.post(`/applications/${application.id}/manual-confirmation`, { confirm: true });
      setApplications((current) => current.map((item) => item.id === application.id ? response.data.application : item));
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setProcessingApplicationId("");
    }
  };

  const handleRetryEmail = async (application) => {
    setProcessingApplicationId(application.id);
    setError("");
    try {
      const response = await api.post(`/notifications/${application.id}/retry`);
      setApplications((current) => current.map((item) => item.id === application.id ? response.data.application : item));
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setProcessingApplicationId("");
    }
  };

  return (
    <>
    <DashboardShell
      title="Applications"
      action={
        <Link
          to="/dashboard"
          className="secondary-button"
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
          <p className="text-sm text-white/[0.45]">In progress</p>
          <div className="mt-3 text-4xl font-bold text-amber-200">{pendingCount}</div>
        </div>
        <div className="glass-panel mesh-card rounded-[28px] p-5">
          <p className="text-sm text-white/[0.45]">Failed</p>
          <div className="mt-3 text-4xl font-bold text-rose-300">{failedCount}</div>
        </div>
      </section>

      <div className="glass-panel mesh-card rounded-[32px] p-6">
        <h2 className="text-2xl font-bold text-white">No daily cap</h2>
      </div>

      {error ? <p className="rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

      <section className="glass-panel mesh-card rounded-[32px] p-6">
        <h2 className="text-3xl font-bold text-white">Application tracker</h2>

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
                      {application.status === "SUBMITTED"
                        ? `Submitted on ${shortDate(application.appliedAt)}`
                        : application.createdAt
                          ? `Prepared on ${shortDate(application.createdAt)}`
                          : "Not submitted"}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {application.status === "MANUAL_REQUIRED" ? (
                      <button
                        type="button"
                        disabled={processingApplicationId === application.id}
                        onClick={() => handleManualConfirmation(application)}
                        className="secondary-button shrink-0 px-3 py-2 text-xs"
                      >
                        I submitted on employer site
                      </button>
                    ) : null}
                    {["DRAFT", "NEEDS_REVIEW", "READY", "MANUAL_REQUIRED"].includes(application.status) ? (
                      <button
                        type="button"
                        onClick={() => setSelectedApplication(application)}
                        className="secondary-button shrink-0 px-3 py-2 text-xs"
                      >
                        Review application
                      </button>
                    ) : null}
                    <a
                      href={application.applicationUrl || application.jobLink}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`Open the employer application page for ${application.jobTitle} at ${application.company} (opens in a new tab)`}
                      className="secondary-button shrink-0 px-3 py-2 text-xs"
                    >
                      Employer website
                    </a>
                  </div>
                </div>
                <p className="mt-3 text-sm leading-6 text-white/55">{application.message}</p>
                {application.notificationStatus ? (
                  <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-white/55">
                    <span>
                      Email confirmation: {application.notificationStatus.replaceAll("_", " ").toLowerCase()}
                      {application.notificationEmail ? ` · ${application.notificationEmail}` : ""}
                    </span>
                    {["EMAIL_PENDING", "EMAIL_FAILED"].includes(application.notificationStatus)
                      && (application.notificationStatus === "EMAIL_PENDING" || application.notificationRetrySafe) ? (
                        <button
                          type="button"
                          disabled={processingApplicationId === application.id}
                          onClick={() => handleRetryEmail(application)}
                          className="text-cyan-200 underline disabled:opacity-50"
                        >
                          Retry email
                        </button>
                      ) : null}
                    {application.emailError ? <span className="text-amber-100/70">{application.emailError}</span> : null}
                  </div>
                ) : null}
                <SubmissionScreenshot screenshot={application.submissionScreenshot} />
              </article>
            ))}
          </div>
        ) : (
          <div className="mt-6 rounded-[26px] border border-dashed border-white/10 bg-black/20 p-6 text-sm leading-7 text-white/[0.55]">
            No application drafts or submissions yet. Prepare an application from a matched job card to begin.
          </div>
        )}
      </section>

      <section className="space-y-4">
        <h2 className="text-3xl font-bold text-white">Full application history</h2>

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
                    {application.company} • {application.atsLabel || application.source} • {shortDate(application.appliedAt || application.createdAt)}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {["DRAFT", "NEEDS_REVIEW", "READY", "MANUAL_REQUIRED"].includes(application.status) ? (
                    <button type="button" onClick={() => setSelectedApplication(application)} className="secondary-button px-3 py-2 text-xs">
                      Review application
                    </button>
                  ) : null}
                  <a
                    href={application.applicationUrl || application.jobLink}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Open the employer application page for ${application.jobTitle} at ${application.company} (opens in a new tab)`}
                    className="secondary-button px-3 py-2 text-xs"
                  >
                    Employer website
                  </a>
                </div>
              </div>

              <div className="mt-5 grid gap-4 lg:grid-cols-[0.75fr_1.25fr]">
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-sm leading-7 text-white/60">{application.message}</p>
                  <p className="mt-4 text-sm font-semibold text-white">{application.matchScore}% match score</p>
                </div>
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Cover letter snapshot</p>
                  <p className="mt-3 text-sm leading-7 text-white/60">{(application.coverLetter || "").slice(0, 260) || "No cover letter was stored for this application."}</p>
                </div>
              </div>
              {application.missingInformation?.length ? (
                <p className="mt-4 text-sm text-amber-100/70">Still needed: {application.missingInformation.join(", ")}</p>
              ) : null}
              {application.statusHistory?.length ? (
                <ol className="mt-4 flex flex-wrap gap-2 text-xs text-white/45">
                  {application.statusHistory.map((event, index) => (
                    <li key={`${event.status}-${event.at}-${index}`} className="rounded-full border border-white/10 px-3 py-1">
                      {event.status.replaceAll("_", " ")} · {shortDate(event.at)}
                    </li>
                  ))}
                </ol>
              ) : null}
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
    {selectedApplication ? (
      <ApplicationReviewModal
        key={selectedApplication.id}
        application={selectedApplication}
        onClose={() => setSelectedApplication(null)}
        onApplicationUpdated={handleApplicationUpdated}
      />
    ) : null}
    </>
  );
}
