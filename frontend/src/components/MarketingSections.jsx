const workflow = [
  {
    number: "01",
    title: "Upload your resume",
    copy: "Add a PDF. JobsDeck extracts readable text and shows you a preview of the parsed content.",
    visual: "resume",
  },
  {
    number: "02",
    title: "Define your goals",
    copy: "Choose a role, location, experience level, and the kind of work you want.",
    visual: "preferences",
  },
  {
    number: "03",
    title: "Review your matches",
    copy: "Search configured sources and compare listings with your resume and skills.",
    visual: "matches",
  },
  {
    number: "04",
    title: "Prepare and track",
    copy: "Review tailored content and keep application status and history together.",
    visual: "tracking",
  },
];

const features = [
  {
    key: "parsing",
    title: "Resume parsing",
    copy: "Extract readable text from a PDF and preview detected sections before searching.",
    visual: (
      <div className="feature-paper" aria-hidden="true">
        <div className="feature-paper-heading" />
        <div />
        <div />
        <div className="feature-paper-short" />
        <div />
        <div className="feature-paper-medium" />
      </div>
    ),
  },
  {
    key: "discovery",
    title: "Job discovery",
    copy: "Search enabled feeds, public APIs, and company career boards from one query.",
    visual: (
      <div className="feature-source-stack" aria-hidden="true">
        <span>Remotive</span>
        <span>Greenhouse</span>
        <span>Lever</span>
      </div>
    ),
  },
  {
    key: "matching",
    title: "Resume matching",
    copy: "Review a score and tailored content for each selected listing before deciding what to do next.",
    visual: (
      <div className="feature-score" aria-hidden="true">
        <div className="feature-score-ring"><span>84</span></div>
        <span>Match score</span>
      </div>
    ),
  },
  {
    key: "content",
    title: "Application content",
    copy: "Generate tailored bullets and a short cover letter, with a fallback when AI credentials are not configured.",
    visual: (
      <div className="feature-letter" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
      </div>
    ),
  },
  {
    key: "tracking",
    title: "Application tracking",
    copy: "See tracked roles and their current status in a single application history.",
    visual: (
      <div className="feature-track" aria-hidden="true">
        <span><i /> Pending</span>
        <span><i /> Applied</span>
        <span><i /> Failed</span>
      </div>
    ),
  },
];

const integrations = [
  {
    group: "Public feeds",
    sources: ["Remotive", "RemoteOK", "We Work Remotely", "Himalayas", "Arbeitnow", "Hacker News"],
  },
  {
    group: "Company boards",
    sources: ["Greenhouse", "Lever", "Ashby"],
  },
  {
    group: "Optional integrations",
    sources: ["Adzuna", "Jooble", "Google Jobs via SerpAPI", "USAJOBS"],
  },
  {
    group: "Existing connectors",
    sources: ["Careerflow", "ZipRecruiter"],
  },
];

export function ProviderStrip() {
  const providers = ["Remotive", "RemoteOK", "We Work Remotely", "Himalayas", "Arbeitnow", "Greenhouse", "Lever", "Ashby"];

  return (
    <section id="source-highlights" className="border-y border-white/[0.08] bg-[#0B1728] py-10 sm:py-12">
      <div className="section-wrap">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <h2 className="max-w-sm text-xl font-medium leading-7 text-white sm:text-2xl">
            Multiple job ecosystems. One workspace.
          </h2>
          <div className="provider-marquee" aria-label="Examples of configured job sources">
            <div className="provider-track">
              <ul>
                {providers.map((provider) => <li key={provider}>{provider}</li>)}
              </ul>
              <ul aria-hidden="true">
                {providers.map((provider) => <li key={provider}>{provider}</li>)}
              </ul>
            </div>
          </div>
        </div>
        <p className="mt-4 text-xs text-white/40">Source names are shown for attribution; no partnership or endorsement is implied.</p>
      </div>
    </section>
  );
}

export function ProblemSolution() {
  return (
    <section className="section-wrap grid gap-12 py-24 sm:py-28 lg:grid-cols-[0.8fr_1.2fr] lg:items-center lg:gap-20">
      <div>
        <p className="section-kicker">The job search</p>
        <h2 className="section-title">Job hunting can take over your day.</h2>
        <p className="section-copy">
          Open tabs, repeat searches, and scattered application notes make it harder to focus on the opportunities that fit.
        </p>
      </div>
      <div className="problem-flow">
        <div className="problem-stack" aria-hidden="true">
          <span>Job board tabs</span>
          <span>Resume versions</span>
          <span>Application notes</span>
          <span>Role searches</span>
        </div>
        <div className="problem-connector" aria-hidden="true" />
        <div className="solution-card">
          <span className="font-mono text-xs text-cyan">JOBSDECK WORKSPACE</span>
          <strong>Search, match, track</strong>
          <span>Configured sources · One application history</span>
        </div>
      </div>
    </section>
  );
}

function WorkflowVisual({ type }) {
  if (type === "resume") {
    return <div className="workflow-visual workflow-paper"><span /><i /><i /><i /><b>PDF</b></div>;
  }
  if (type === "preferences") {
    return <div className="workflow-visual workflow-controls"><span>Role</span><i>Software engineer</i><span>Location</span><i>Delhi NCR</i></div>;
  }
  if (type === "matches") {
    return <div className="workflow-visual workflow-match"><b>Python Developer</b><span>Resume match</span><strong>84%</strong></div>;
  }
  return <div className="workflow-visual workflow-status"><span>Pending</span><span>Applied</span><span>Application history</span></div>;
}

export function HowItWorks() {
  return (
    <section id="workflow" className="section-wrap py-24 sm:py-28">
      <div className="max-w-3xl">
        <p className="section-kicker">How it works</p>
        <h2 className="section-title">A clearer path from resume to follow-up.</h2>
      </div>
      <div className="workflow-grid mt-12">
        {workflow.map((step) => (
          <article key={step.number} className="workflow-step">
            <WorkflowVisual type={step.visual} />
            <span className="workflow-number">{step.number}</span>
            <h3>{step.title}</h3>
            <p>{step.copy}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export function FeaturesSection() {
  return (
    <section id="features" className="section-wrap py-24 sm:py-28">
      <div className="grid gap-8 md:grid-cols-[0.9fr_1.1fr] md:items-end">
        <div>
          <p className="section-kicker">The workspace</p>
          <h2 className="section-title">Tools for each part of the search.</h2>
        </div>
        <p className="section-copy mt-0">
          Start with the resume you have, explore enabled sources, and keep the next steps organized.
        </p>
      </div>
      <div className="feature-grid mt-12">
        {features.map((feature) => (
          <article key={feature.title} className={`feature-card feature-card-${feature.key}`}>
            <div className="feature-card-copy">
              <h3>{feature.title}</h3>
              <p>{feature.copy}</p>
            </div>
            <div className="feature-card-visual">{feature.visual}</div>
          </article>
        ))}
        <article className="feature-card feature-card-workspace">
          <div className="feature-card-copy">
            <h3>One job-search workspace</h3>
            <p>Move between resume upload, matching, and application history without losing context.</p>
          </div>
          <div className="workspace-mini" aria-hidden="true">
            <span>Resume</span><b>→</b><span>Matches</span><b>→</b><span>Applications</span>
          </div>
        </article>
      </div>
    </section>
  );
}

export function IntegrationsSection() {
  return (
    <section id="integrations" className="section-wrap py-24 sm:py-28">
      <div className="integration-panel">
        <div className="max-w-2xl">
          <p className="section-kicker">Job sources</p>
          <h2 className="section-title">A configurable set of public sources.</h2>
          <p className="section-copy">
            JobsDeck brings configured job feeds and public career boards together. Availability depends on source settings,
            credentials, and provider responses.
          </p>
        </div>
        <div className="integration-grid">
          {integrations.map((group) => (
            <div key={group.group} className="integration-group">
              <h3>{group.group}</h3>
              <ul>
                {group.sources.map((source) => <li key={source}>{source}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <p className="mt-6 text-xs leading-5 text-white/40">
          Optional integrations require configuration and credentials. Sites without a supported public feed may be offered as external search links.
        </p>
      </div>
    </section>
  );
}

export function ProductPrinciples() {
  return (
    <section className="section-wrap py-20 sm:py-24">
      <div className="principles-panel">
        <p className="section-kicker">A thoughtful job search</p>
        <h2 className="mt-4 max-w-3xl text-3xl font-semibold leading-tight text-white sm:text-4xl">
          Designed around a better job-search experience.
        </h2>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          <p>Spend less time repeating the same search across disconnected sources.</p>
          <p>See how a listing relates to the resume you uploaded.</p>
          <p>Keep application status and history easy to review.</p>
        </div>
      </div>
    </section>
  );
}
