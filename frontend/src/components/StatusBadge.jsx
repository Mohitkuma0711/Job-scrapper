const styles = {
  Applied: "border-emerald-400/25 bg-emerald-400/12 text-emerald-300",
  Pending: "border-amber-400/25 bg-amber-400/12 text-amber-200",
  Failed: "border-rose-400/25 bg-rose-400/12 text-rose-300",
};

export default function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
        styles[status] || "border-white/10 bg-white/5 text-white/70"
      }`}
    >
      {status}
    </span>
  );
}
