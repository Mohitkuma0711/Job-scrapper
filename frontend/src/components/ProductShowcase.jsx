import { useState } from "react";

import BrandLogo from "./BrandLogo";

const previewViews = ["Overview", "Matches", "Applications"];

const matches = [
  ["AI Engineer", "Atlas Systems", "84%"],
  ["Python Developer", "Northstar Labs", "78%"],
];

const applications = [
  ["Frontend Engineer", "Pending"],
  ["Data Analyst", "Applied"],
  ["ML Intern", "Pending"],
];

function PreviewContent({ view }) {
  if (view === "Matches") {
    return (
      <div className="preview-match-list">
        {matches.map(([title, company, score]) => (
          <article key={title}>
            <div><strong>{title}</strong><span>{company} · Sample listing</span></div>
            <b>{score}</b>
          </article>
        ))}
      </div>
    );
  }

  if (view === "Applications") {
    return (
      <div className="preview-application-list">
        {applications.map(([title, status]) => (
          <article key={title}>
            <span>{title}</span>
            <b className={status === "Applied" ? "preview-applied" : ""}>{status}</b>
          </article>
        ))}
      </div>
    );
  }

  return (
    <div className="preview-overview">
      <div className="preview-profile">
        <span className="preview-avatar">JD</span>
        <div><strong>Resume profile</strong><span>Illustrative preview</span></div>
      </div>
      <div className="preview-stats">
        <div><span>Matches</span><strong>12</strong></div>
        <div><span>Applications</span><strong>4</strong></div>
        <div><span>Top match</span><strong>84%</strong></div>
      </div>
      <div className="preview-search">
        <span>Python developer</span><span>Noida, India</span><b>Search</b>
      </div>
      <div className="preview-featured">
        <div><span>Recent opportunity · Sample</span><strong>AI Engineer</strong><small>Atlas Systems · Remote</small></div>
        <b>84% match</b>
      </div>
    </div>
  );
}

export default function ProductShowcase() {
  const [view, setView] = useState("Overview");

  return (
    <section id="product" className="product-showcase">
      <div className="section-wrap py-24 sm:py-28">
        <div className="grid gap-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-end">
          <div>
            <p className="section-kicker">Inside JobsDeck</p>
            <h2 className="section-title">Everything you need to move forward.</h2>
          </div>
          <p className="section-copy mt-0">
            A preview of the existing workspace for searching roles, reviewing matches, and tracking applications.
          </p>
        </div>

        <div className="product-window mt-12">
          <div className="product-window-bar">
            <div className="product-window-brand">
              <BrandLogo className="brand-logo-preview" alt="JobsDeck preview" />
            </div>
            <div className="product-window-tabs" role="tablist" aria-label="Product preview views">
              {previewViews.map((item) => (
                <button
                  key={item}
                  id={`preview-tab-${item.toLowerCase()}`}
                  type="button"
                  role="tab"
                  aria-selected={view === item}
                  aria-controls="preview-panel"
                  onClick={() => setView(item)}
                >
                  {item}
                </button>
              ))}
            </div>
            <span className="preview-label">Sample data</span>
          </div>
          <div className="product-window-body">
            <aside className="preview-sidebar" aria-hidden="true">
              <span className="preview-sidebar-active">Dashboard</span>
              <span>Resume upload</span>
              <span>Applications</span>
            </aside>
            <div
              id="preview-panel"
              className="preview-panel"
              role="tabpanel"
              aria-labelledby={`preview-tab-${view.toLowerCase()}`}
            >
              <div className="preview-heading">
                <div><span className="font-mono text-[10px] uppercase tracking-wider text-cyan">Workspace preview</span><h3>{view}</h3></div>
                <span>Illustrative only</span>
              </div>
              <PreviewContent view={view} />
            </div>
          </div>
        </div>
        <p className="mt-4 text-xs text-white/40">
          The preview uses sample roles and figures to illustrate the interface; it is not connected to a live account.
        </p>
      </div>
    </section>
  );
}
