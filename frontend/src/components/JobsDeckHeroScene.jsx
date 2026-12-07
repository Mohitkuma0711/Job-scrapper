export default function JobsDeckHeroScene() {
  const handlePointerMove = (event) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / bounds.width - 0.5;
    const y = (event.clientY - bounds.top) / bounds.height - 0.5;
    event.currentTarget.style.setProperty("--scene-x", `${x * 7}deg`);
    event.currentTarget.style.setProperty("--scene-y", `${y * -6}deg`);
  };

  const resetPointer = (event) => {
    event.currentTarget.style.setProperty("--scene-x", "0deg");
    event.currentTarget.style.setProperty("--scene-y", "0deg");
  };

  return (
    <div className="hero-scene-wrap">
      <div className="hero-scene-label">
        <span>Product concept</span>
        <span>Sample roles</span>
      </div>
      <div
        className="hero-scene"
        onPointerMove={handlePointerMove}
        onPointerLeave={resetPointer}
        aria-label="Illustrative view of a resume matched with sample job opportunities"
        role="img"
      >
        <div className="scene-orbit scene-orbit-one" aria-hidden="true" />
        <div className="scene-orbit scene-orbit-two" aria-hidden="true" />
        <svg className="scene-connectors" viewBox="0 0 640 520" fill="none" aria-hidden="true">
          <path d="M321 264 130 154M328 264 505 143M322 279 512 372M311 279 136 384" />
          <circle cx="130" cy="154" r="3" />
          <circle cx="505" cy="143" r="3" />
          <circle cx="512" cy="372" r="3" />
          <circle cx="136" cy="384" r="3" />
        </svg>

        <article className="scene-resume">
          <div className="scene-resume-top">
            <span className="scene-file-mark">PDF</span>
            <span className="font-mono text-[10px] text-slate-400">RESUME PROFILE</span>
          </div>
          <div className="scene-avatar">MK</div>
          <div className="scene-line scene-line-title" />
          <div className="scene-line scene-line-short" />
          <div className="scene-divider" />
          <div className="scene-line scene-line-medium" />
          <div className="scene-line" />
          <div className="scene-line scene-line-short" />
          <div className="scene-skills">
            <span>Python</span>
            <span>React</span>
            <span>ML</span>
          </div>
          <div className="scene-match">
            <span>Resume match</span>
            <strong>84%</strong>
          </div>
        </article>

        <article className="scene-job scene-job-one">
          <div className="scene-company-icon scene-company-teal">N</div>
          <div className="scene-job-copy">
            <strong>Frontend Developer</strong>
            <span>Northstar Labs · Sample</span>
          </div>
          <span className="scene-job-score">91%</span>
        </article>
        <article className="scene-job scene-job-two">
          <div className="scene-company-icon scene-company-blue">A</div>
          <div className="scene-job-copy">
            <strong>AI Engineer</strong>
            <span>Atlas Systems · Sample</span>
          </div>
          <span className="scene-job-score">84%</span>
        </article>
        <article className="scene-job scene-job-three">
          <div className="scene-company-icon scene-company-purple">B</div>
          <div className="scene-job-copy">
            <strong>Backend Developer</strong>
            <span>Brightworks · Sample</span>
          </div>
          <span className="scene-job-score">78%</span>
        </article>
        <div className="scene-status scene-status-top">Matched skills <strong>Python · APIs</strong></div>
        <div className="scene-status scene-status-bottom">Application <strong>Ready to review</strong></div>
      </div>
      <p className="hero-scene-note">Illustrative interface with sample roles; not live job results.</p>
    </div>
  );
}
