import { useEffect, useState } from "react";

function animateValue(target, setValue) {
  const duration = 900;
  const start = performance.now();

  function step(timestamp) {
    const progress = Math.min((timestamp - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    setValue(Math.round(target * eased));

    if (progress < 1) {
      requestAnimationFrame(step);
    }
  }

  requestAnimationFrame(step);
}

export default function StatCard({ label, value, suffix = "", hint }) {
  const [displayValue, setDisplayValue] = useState(0);

  useEffect(() => {
    animateValue(Number(value) || 0, setDisplayValue);
  }, [value]);

  return (
    <article className="glass-panel mesh-card card-hover rounded-[28px] p-5">
      <div className="mb-5 flex items-center justify-between">
        <p className="text-sm text-white/[0.55]">{label}</p>
        <div className="h-2 w-16 rounded-full bg-gradient-to-r from-coral via-rose-400 to-violet" />
      </div>
      <div className="text-4xl font-bold text-white">
        {displayValue}
        {suffix}
      </div>
      <p className="mt-3 text-sm text-white/50">{hint}</p>
    </article>
  );
}
