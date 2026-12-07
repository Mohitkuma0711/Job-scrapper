export default function StatCard({ label, value, suffix = "", hint }) {
  return (
    <article className="glass-panel mesh-card rounded-2xl p-5">
      <p className="text-sm text-white/[0.55]">{label}</p>
      <div className="text-4xl font-bold text-white">
        {value}
        {suffix}
      </div>
      {hint ? <p className="mt-3 text-sm text-white/50">{hint}</p> : null}
    </article>
  );
}
