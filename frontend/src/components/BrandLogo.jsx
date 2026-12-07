export default function BrandLogo({ alt = "JobsDeck", className = "" }) {
  return (
    <img
      src="/jobsdeck-logo.png"
      alt={alt}
      width="663"
      height="540"
      className={`brand-logo-image ${className}`.trim()}
    />
  );
}
