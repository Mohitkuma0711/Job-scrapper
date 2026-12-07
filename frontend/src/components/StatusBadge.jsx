const styles = {
  DRAFT: "border-sky-400/25 bg-sky-400/12 text-sky-200",
  NEEDS_REVIEW: "border-amber-400/25 bg-amber-400/12 text-amber-200",
  READY: "border-cyan-400/25 bg-cyan-400/12 text-cyan-200",
  SUBMITTING: "border-violet-400/25 bg-violet-400/12 text-violet-200",
  SUBMITTED: "border-emerald-400/25 bg-emerald-400/12 text-emerald-300",
  MANUAL_REQUIRED: "border-amber-400/25 bg-amber-400/12 text-amber-200",
  STATUS_UNKNOWN: "border-slate-400/25 bg-slate-400/12 text-slate-200",
  FAILED: "border-rose-400/25 bg-rose-400/12 text-rose-300",
  Applied: "border-emerald-400/25 bg-emerald-400/12 text-emerald-300",
  Pending: "border-amber-400/25 bg-amber-400/12 text-amber-200",
  Failed: "border-rose-400/25 bg-rose-400/12 text-rose-300",
};

const labels = {
  DRAFT: "Draft",
  NEEDS_REVIEW: "Needs Review",
  READY: "Ready to Apply",
  SUBMITTING: "Submitting",
  SUBMITTED: "Submitted",
  MANUAL_REQUIRED: "Manual Submission Required",
  STATUS_UNKNOWN: "Status Unconfirmed",
  FAILED: "Failed",
};

export default function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
        styles[status] || "border-white/10 bg-white/5 text-white/70"
      }`}
    >
      {labels[status] || status}
    </span>
  );
}
