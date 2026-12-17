import { useState } from "react";

import StatusBadge from "./StatusBadge";

function initials(name = "") {
  return name
    .split(" ")
    .map((chunk) => chunk[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function scoreStyles(score) {
  if (score >= 80) {
    return {
      badge: "bg-emerald-400/12 text-emerald-300 border-emerald-400/20",
    };
  }
  if (score >= 60) {
    return {
      badge: "bg-amber-400/12 text-amber-200 border-amber-400/20",
    };
  }
  return {
    badge: "bg-rose-400/12 text-rose-300 border-rose-400/20",
  };
}

export default function JobCard({ job, onApply }) {
  const [buttonState, setButtonState] = useState("idle");
  const [feedback, setFeedback] = useState("");
  const [showAnalysis, setShowAnalysis] = useState(false);

  const styles = scoreStyles(job.matchScore || 0);

  const updateSpotlight = (event) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty("--spotlight-x", `${event.clientX - bounds.left}px`);
    event.currentTarget.style.setProperty("--spotlight-y", `${event.clientY - bounds.top}px`);
  };

  const handleApply = async () => {
    if (!onApply || buttonState === "loading") {
      return;
    }

    try {
      setButtonState("loading");
      setFeedback("");
      const response = await onApply(job);
      setButtonState("success");
      setFeedback(response?.application?.message || "Review your application before continuing.");
      window.setTimeout(() => setButtonState("idle"), 1400);
    } catch (error) {
      setButtonState("idle");
      setFeedback(error.message || "Auto-apply could not finish.");
    }
  };

  return (
    <article
      className="spotlight-card glass-panel mesh-card card-hover rounded-2xl p-5"
      onPointerMove={updateSpotlight}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white/[0.06] font-display text-lg font-bold text-white">
            {initials(job.company)}
          </div>
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="pill-chip">{job.source}</span>
              <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${styles.badge}`}>
                {job.matchScore || 0}% match
              </span>
              {job.scoredByAi === false ? (
                <span
                  className="pill-chip border-amber-400/20 bg-amber-400/10 text-amber-200"
                  title="AI scoring was unavailable, so this score only counts shared skills. It will be rescored on your next search."
                >
                  Estimated score
                </span>
              ) : (
                <span className="pill-chip">{job.matchCategory || "Match analysis"}</span>
              )}
              {job.applicationStatus ? <StatusBadge status={job.applicationStatus} /> : null}
            </div>
            <h3 className="text-xl font-bold text-white">{job.title}</h3>
            <p className="mt-1 text-sm text-white/[0.55]">
              {job.company} • {job.location}
            </p>
            <p className="mt-1 text-xs text-white/[0.45]">{job.jobType || "Employment type unavailable"}{job.salary ? ` • ${job.salary}` : ""}{job.posted ? ` • ${job.posted}` : ""}</p>
          </div>
        </div>

        <a
          href={job.link}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Open the original listing for ${job.title} at ${job.company} (opens in a new tab)`}
          className="secondary-button shrink-0 px-3 py-2 text-xs"
        >
          Open original site
          <svg className="ml-1 inline-block h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M9 2h5v5M14 2 7 9M12 9v4a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </a>
      </div>

      <p className="mt-5 line-clamp-3 text-sm leading-7 text-white/[0.58]">
        {job.description || "Description unavailable for this listing."}
      </p>

      {job.tailoredBullets?.length ? (
        <div className="mt-5 space-y-2">
          {job.tailoredBullets.slice(0, 2).map((bullet) => (
            <div key={bullet} className="rounded-2xl border border-white/[0.08] bg-white/[0.03] px-4 py-3 text-sm text-white/[0.68]">
              {bullet}
            </div>
          ))}
        </div>
      ) : null}

      <div className="mt-4 flex flex-wrap gap-2 text-xs">
        {(job.matchAnalysis?.skills_match?.matched || []).slice(0, 5).map((skill) => <span key={`matched-${skill}`} className="rounded-full bg-emerald-400/10 px-2 py-1 text-emerald-200">{skill}</span>)}
        {(job.matchAnalysis?.skills_match?.missing || []).slice(0, 4).map((skill) => <span key={`missing-${skill}`} className="rounded-full bg-rose-400/10 px-2 py-1 text-rose-200">Missing: {skill}</span>)}
        {job.matchAnalysis?.eligibility_status ? <span className="rounded-full bg-white/[0.06] px-2 py-1 text-white/70">{job.matchAnalysis.eligibility_status}</span> : null}
      </div>

      <button type="button" onClick={() => setShowAnalysis((value) => !value)} className="mt-4 text-sm font-semibold text-cyan-200 underline underline-offset-4">
        {showAnalysis ? "Hide match analysis" : "View match analysis"}
      </button>
      {showAnalysis ? (
        <div className="mt-3 rounded-2xl border border-white/[0.08] bg-black/15 p-4 text-sm text-white/[0.7]">
          <p>{job.matchAnalysis?.reasoning || "A detailed analysis is not available for this older listing."}</p>
          {(job.matchAnalysis?.concerns || []).length ? <p className="mt-2 text-amber-100">Concerns: {job.matchAnalysis.concerns.join(" • ")}</p> : null}
        </div>
      ) : null}

      <div className="mt-6 flex flex-col gap-3 border-t border-white/[0.08] pt-5 sm:flex-row sm:items-center sm:justify-between">
        <p role="status" aria-live="polite" className="text-sm text-white/[0.65]">{feedback}</p>

        <button
          type="button"
          onClick={handleApply}
          disabled={buttonState === "loading"}
          className="primary-button min-h-11 min-w-[150px] text-sm"
        >
          {buttonState === "loading" ? (
            <>
              <span className="spinner-ring h-4 w-4 rounded-full" />
              Preparing review
            </>
          ) : buttonState === "success" ? (
            <>
              <span className="text-lg leading-none">✓</span>
              Review ready
            </>
          ) : (
            "Auto Apply"
          )}
        </button>
      </div>
    </article>
  );
}
