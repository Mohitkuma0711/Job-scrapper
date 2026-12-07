import { Link } from "react-router-dom";

import BrandLogo from "./BrandLogo";

const socials = [
  { name: "Instagram", url: "https://www.instagram.com/mohit___saviorles/" },
  { name: "LinkedIn", url: "https://www.linkedin.com/in/mohit-kumar-781649308/" },
  { name: "GitHub", url: "https://github.com/Mohitkuma0711" },
];

function SocialMark({ name }) {
  const marks = { Instagram: "IG", LinkedIn: "in", GitHub: "<>" };

  return <span className="creator-social-icon" aria-hidden="true">{marks[name]}</span>;
}

export function CreatorSection() {
  return (
    <section id="creator" className="section-wrap py-20 sm:py-24">
      <div className="creator-card">
        <div>
          <p className="section-kicker">The creator</p>
          <h2 className="mt-4 text-2xl font-semibold text-white sm:text-3xl">Built with curiosity. Designed for opportunity.</h2>
        </div>
        <div className="creator-profile">
          <div>
            <h3>Mohit Kumar</h3>
            <p className="mt-1 text-sm text-cyan">Creator of JobsDeck · Computer Science Student</p>
            <p className="mt-4 max-w-2xl text-sm leading-7 text-muted">
              I&apos;m passionate about building useful technology that solves real-world problems. JobsDeck is my attempt
              to make the job-search process smarter, more organized, and more accessible.
            </p>
            <ul className="mt-5 flex flex-wrap gap-x-5 gap-y-3">
              {socials.map((social) => (
                <li key={social.name}>
                  <a href={social.url} target="_blank" rel="noopener noreferrer" className="creator-social">
                    <SocialMark name={social.name} />{social.name}
                    <span className="sr-only"> (opens in a new tab)</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

export default function Footer({ onAuthClick, isAuthenticated }) {
  const year = new Date().getFullYear();

  return (
    <footer className="site-footer">
      <div className="section-wrap">
        <div className="footer-main">
          <div className="max-w-sm">
            <a href="#top" className="inline-flex" aria-label="JobsDeck home">
              <BrandLogo alt="" className="brand-logo-footer" />
            </a>
            <p className="mt-4 text-sm leading-6 text-muted">
              Discover relevant openings, review resume matches, and keep application activity together.
            </p>
          </div>
          <nav aria-label="Footer navigation" className="footer-links">
            <a href="#features">Features</a>
            <a href="#workflow">How it works</a>
            <a href="#integrations">Sources</a>
            <a href="#faq">FAQ</a>
            {isAuthenticated ? (
              <Link to="/dashboard">Open dashboard</Link>
            ) : (
              <button type="button" onClick={() => onAuthClick("login")}>Sign in</button>
            )}
          </nav>
          <div>
            <p className="font-mono text-xs uppercase tracking-wider text-white/45">Connect</p>
            <ul className="mt-4 space-y-3">
              {socials.map((social) => (
                <li key={social.name}>
                  <a href={social.url} target="_blank" rel="noopener noreferrer" className="text-sm text-white/70 transition-colors hover:text-cyan">
                    <SocialMark name={social.name} />{social.name}<span className="sr-only"> (opens in a new tab)</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="footer-bottom">
          <p>© {year} JobsDeck</p>
          <p className="font-display text-lg font-medium text-white">Make your next move count.</p>
        </div>
      </div>
    </footer>
  );
}
