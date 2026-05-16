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
      border: "border-l-4 border-l-emerald-400",
      badge: "bg-emerald-400/12 text-emerald-300 border-emerald-400/20",
    };
  }
  if (score >= 50) {
    return {
      border: "border-l-4 border-l-amber-400",
      badge: "bg-amber-400/12 text-amber-200 border-amber-400/20",
    };
  }
  return {
    border: "border-l-4 border-l-rose-400",
    badge: "bg-rose-400/12 text-rose-300 border-rose-400/20",
  };
}

export default function JobCard({ job, onApply }) {
  const [buttonState, setButtonState] = useState("idle");
  const [feedback, setFeedback] = useState("");

  const styles = scoreStyles(job.matchScore || 0);

  const handleApply = async () => {
    if (!onApply || buttonState === "loading") {
      return;
    }

    try {
      setButtonState("loading");
      setFeedback("");
      const response = await onApply(job);
      setButtonState("success");
      setFeedback(response?.application?.message || "Application tracked.");
      window.setTimeout(() => setButtonState("idle"), 1400);
    } catch (error) {
      setButtonState("idle");
      setFeedback(error.message || "Auto-apply could not finish.");
    }
  };

  return (
    <article className={`glass-panel mesh-card card-hover rounded-[30px] p-5 ${styles.border}`}>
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
              {job.applicationStatus ? <StatusBadge status={job.applicationStatus} /> : null}
            </div>
            <h3 className="text-xl font-bold text-white">{job.title}</h3>
            <p className="mt-1 text-sm text-white/[0.55]">
              {job.company} • {job.location}
            </p>
          </div>
        </div>

        <a
          href={job.link}
          target="_blank"
          rel="noreferrer"
          className="pill-chip transition hover:border-white/20 hover:text-white"
        >
          Open listing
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

      <div className="mt-6 flex flex-col gap-3 border-t border-white/[0.08] pt-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-white/30">AI cover note ready</p>
          <p className="mt-2 text-sm text-white/[0.55]">{feedback || "Tailored resume bullets and a short cover letter are prepared."}</p>
        </div>

        <button
          type="button"
          onClick={handleApply}
          className="inline-flex min-w-[150px] items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-coral to-violet px-5 py-3 text-sm font-semibold text-white shadow-coral transition hover:scale-[1.01]"
        >
          {buttonState === "loading" ? (
            <>
              <span className="spinner-ring h-4 w-4 rounded-full" />
              Applying
            </>
          ) : buttonState === "success" ? (
            <>
              <span className="text-lg leading-none">✓</span>
              Applied
            </>
          ) : (
            "Auto Apply"
          )}
        </button>
      </div>
    </article>
  );
}
