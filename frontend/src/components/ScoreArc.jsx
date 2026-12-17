// The match score is JobsDeck's one signature detail: a thin teal arc with a
// tabular figure. Use it wherever a resume-to-job score is shown, and nowhere else.
export default function ScoreArc({ score = 0, size = 44, estimated = false, label }) {
  const value = Math.max(0, Math.min(100, Math.round(Number(score) || 0)));
  const stroke = size >= 48 ? 3 : 2.5;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;

  return (
    <span
      className="score-arc"
      style={{ width: size, height: size }}
      role="img"
      aria-label={label || `${value}% match${estimated ? ", estimated" : ""}`}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="rgba(238, 240, 245, 0.1)" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={estimated ? "#7a8296" : "#12b8aa"}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${(value / 100) * circumference} ${circumference}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <span className="score-arc-value" style={{ fontSize: Math.max(10, Math.round(size * 0.27)) }}>{value}</span>
    </span>
  );
}
