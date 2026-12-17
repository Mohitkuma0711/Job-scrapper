import ScoreArc from "./ScoreArc";

export default function JobsDeckHeroScene() {
  return (
    <div className="hero-scene-wrap">
      <div className="hero-scene-label">
        <span>Product concept</span>
        <span>Sample roles</span>
      </div>
      <div
        className="hero-scene"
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
            <span className="font-mono text-[10px] text-[#7a8296]">Resume profile</span>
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
            <ScoreArc score={84} size={40} />
          </div>
        </article>

        <article className="scene-job scene-job-one">
          <div className="scene-company-icon scene-company-teal">N</div>
          <div className="scene-job-copy">
            <strong>Frontend Developer</strong>
            <span>Northstar Labs · Sample</span>
          </div>
          <ScoreArc score={91} size={30} />
        </article>
        <article className="scene-job scene-job-two">
          <div className="scene-company-icon scene-company-blue">A</div>
          <div className="scene-job-copy">
            <strong>AI Engineer</strong>
            <span>Atlas Systems · Sample</span>
          </div>
          <ScoreArc score={84} size={30} />
        </article>
        <article className="scene-job scene-job-three">
          <div className="scene-company-icon scene-company-purple">B</div>
          <div className="scene-job-copy">
            <strong>Backend Developer</strong>
            <span>Brightworks · Sample</span>
          </div>
          <ScoreArc score={78} size={30} />
        </article>
        <div className="scene-status scene-status-top">Matched skills <strong>Python · APIs</strong></div>
        <div className="scene-status scene-status-bottom">Application <strong>Ready to review</strong></div>
      </div>
      <p className="hero-scene-note">Sample roles for illustration, not live listings</p>
    </div>
  );
}
