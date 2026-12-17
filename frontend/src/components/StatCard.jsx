export default function StatCard({ label, value, suffix = "", hint }) {
  return (
    <article className="glass-panel mesh-card p-5">
      <p className="text-sm text-[#a3a9b8]">{label}</p>
      <div className="mt-2 text-3xl font-medium tabular-nums text-white">
        {value}
        {suffix}
      </div>
      {hint ? <p className="mt-2 text-xs text-[#7a8296]">{hint}</p> : null}
    </article>
  );
}
