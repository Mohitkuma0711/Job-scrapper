import { useState } from "react";

import ScoreArc from "./ScoreArc";
import StatusBadge from "./StatusBadge";

function initials(name = "") {
  return name
    .split(" ")
    .map((chunk) => chunk[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

export default function JobCard({ job, onApply }) {
  const [buttonState, setButtonState] = useState("idle");
  const [feedback, setFeedback] = useState("");
  const [showAnalysis, setShowAnalysis] = useState(false);

  const estimated = job.scoredByAi === false;
  const matched = (job.matchAnalysis?.skills_match?.matched || []).slice(0, 5);
  const missing = (job.matchAnalysis?.skills_match?.missing || []).slice(0, 4);
  const meta = [job.jobType || "Employment type unavailable", job.salary, job.posted].filter(Boolean);

  const handleApply = async () => {
    if (!onApply || buttonState === "loading") {
      return;
    }

    try {
      setButtonState("loading");
      setFeedback("");
      const response = await onApply(job);
      setButtonState("success");
      setFeedback(response?.application?.message || "Review your application before continuing");
      window.setTimeout(() => setButtonState("idle"), 1400);
    } catch (error) {
      setButtonState("idle");
      setFeedback(error.message || "Auto apply could not finish");
    }
  };

  return (
    <article className="glass-panel mesh-card card-hover flex flex-col p-5">
      <div className="flex items-start gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white/[0.06] text-sm font-medium text-[#a3a9b8]">
          {initials(job.company)}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-lg font-medium leading-snug text-white">{job.title}</h3>
          <p className="mt-1 text-sm text-[#a3a9b8]">
            {job.company} · {job.location}
          </p>
          <p className="mt-1 text-xs text-[#7a8296]">{meta.join(" · ")}</p>
        </div>
        <div className="flex shrink-0 flex-col items-center gap-1">
          <ScoreArc score={job.matchScore || 0} size={48} estimated={estimated} />
          <span
            className="text-[11px] text-[#7a8296]"
            title={estimated ? "AI scoring was unavailable, so this score only counts shared skills. It is rescored on your next search." : undefined}
          >
            {estimated ? "Estimated" : "Match"}
          </span>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-[#7a8296]">
        <span className="font-mono">{job.source}</span>
        {!estimated && job.matchCategory ? <span>{job.matchCategory}</span> : null}
        {job.matchAnalysis?.eligibility_status ? <span>{job.matchAnalysis.eligibility_status}</span> : null}
        {job.applicationStatus ? <StatusBadge status={job.applicationStatus} /> : null}
      </div>

      <p className="mt-4 line-clamp-3 text-sm leading-6 text-[#a3a9b8]">
        {job.description || "Description unavailable for this listing"}
      </p>

      {job.tailoredBullets?.length ? (
        <ul className="mt-4 space-y-2">
          {job.tailoredBullets.slice(0, 2).map((bullet) => (
            <li key={bullet} className="rounded-lg border border-white/[0.08] bg-white/[0.02] px-3 py-2 text-sm text-[#a3a9b8]">
              {bullet}
            </li>
          ))}
        </ul>
      ) : null}

      {matched.length || missing.length ? (
        <div className="mt-4 flex flex-wrap gap-2 text-xs">
          {matched.map((skill) => (
            <span key={`matched-${skill}`} className="rounded-md border border-white/[0.08] px-2 py-1 text-[#eef0f5]">{skill}</span>
          ))}
          {missing.map((skill) => (
            <span key={`missing-${skill}`} className="rounded-md border border-dashed border-white/[0.12] px-2 py-1 text-[#7a8296]">Missing {skill}</span>
          ))}
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => setShowAnalysis((value) => !value)}
        className="mt-4 self-start text-sm text-[#a3a9b8] underline decoration-white/20 underline-offset-4 transition-colors hover:text-white"
      >
        {showAnalysis ? "Hide match analysis" : "View match analysis"}
      </button>
      {showAnalysis ? (
        <div className="mt-3 rounded-lg border border-white/[0.08] bg-black/20 p-4 text-sm leading-6 text-[#a3a9b8]">
          <p>{job.matchAnalysis?.reasoning || "A detailed analysis is not available for this older listing"}</p>
          {(job.matchAnalysis?.concerns || []).length ? (
            <p className="mt-2 text-[#7a8296]">Concerns: {job.matchAnalysis.concerns.join(" · ")}</p>
          ) : null}
        </div>
      ) : null}

      <div className="mt-auto pt-5">
      <div className="flex flex-col gap-3 border-t border-white/[0.08] pt-4 sm:flex-row sm:items-center sm:justify-between">
        <p role="status" aria-live="polite" className="text-sm text-[#a3a9b8]">{feedback}</p>

        <div className="flex gap-2">
          <a
            href={job.link}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Open the original listing for ${job.title} at ${job.company} (opens in a new tab)`}
            className="secondary-button min-h-10 px-4 py-2"
          >
            Open listing
            <svg className="ml-1.5 h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M9 2h5v5M14 2 7 9M12 9v4a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </a>
          <button
            type="button"
            onClick={handleApply}
            disabled={buttonState === "loading"}
            className="primary-button min-h-10 min-w-[140px] px-4 py-2"
          >
            {buttonState === "loading" ? (
              <>
                <span className="spinner-ring h-4 w-4 rounded-full" />
                Preparing review
              </>
            ) : buttonState === "success" ? (
              "Review ready"
            ) : (
              "Auto apply"
            )}
          </button>
        </div>
      </div>
      </div>
    </article>
  );
}
