// Status reads as quiet text; only the dot carries a toned color.
const tones = {
  DRAFT: "bg-[#7a8296]",
  NEEDS_REVIEW: "bg-[#e0b45c]",
  READY: "bg-[#12b8aa]",
  SUBMITTING: "bg-[#a3a9b8]",
  SUBMITTED: "bg-[#4cc38a]",
  MANUAL_REQUIRED: "bg-[#e0b45c]",
  STATUS_UNKNOWN: "bg-[#7a8296]",
  FAILED: "bg-[#e5484d]",
  Applied: "bg-[#4cc38a]",
  Pending: "bg-[#e0b45c]",
  Failed: "bg-[#e5484d]",
};

const labels = {
  DRAFT: "Draft",
  NEEDS_REVIEW: "Needs review",
  READY: "Ready to apply",
  SUBMITTING: "Submitting",
  SUBMITTED: "Submitted",
  MANUAL_REQUIRED: "Manual submission required",
  STATUS_UNKNOWN: "Status unconfirmed",
  FAILED: "Failed",
};

export default function StatusBadge({ status }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-xs text-[#a3a9b8]">
      <span className={`h-1.5 w-1.5 rounded-full ${tones[status] || "bg-[#7a8296]"}`} aria-hidden="true" />
      {labels[status] || status}
    </span>
  );
}
