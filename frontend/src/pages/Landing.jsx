import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import Navbar from "../components/Navbar";
import { api, extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

const defaultForm = {
  name: "",
  email: "",
  password: "",
};

const previewJobs = [
  { company: "Nova Labs", title: "Frontend Engineer Intern", score: "91%" },
  { company: "Orbit AI", title: "Product Design Intern", score: "84%" },
  { company: "Signal Stack", title: "Full Stack Developer", score: "77%" },
];

export default function Landing() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const authRef = useRef(null);
  const [mode, setMode] = useState("signup");
  const [form, setForm] = useState(defaultForm);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const scrollToAuth = () => {
    authRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((currentForm) => ({ ...currentForm, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      const endpoint = mode === "signup" ? "/auth/signup" : "/auth/login";
      const payload =
        mode === "signup"
          ? { name: form.name, email: form.email, password: form.password }
          : { email: form.email, password: form.password };

      const response = await api.post(endpoint, payload);
      login(response.data);
      navigate("/dashboard");
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="px-4 pb-12 pt-4 lg:px-6">
      <Navbar onAuthClick={scrollToAuth} />

      <main className="page-shell mx-auto mt-6 max-w-7xl space-y-10">
        <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
          <div className="glass-panel mesh-card bg-grid-mask rounded-[36px] p-8 lg:p-12">
            <span className="pill-chip border-coral/20 bg-coral/10 text-coral">Claude-powered job automation</span>
            <h1 className="mt-6 max-w-3xl text-balance text-5xl font-bold leading-[1.02] text-white lg:text-7xl">
              Your resume should move as fast as you do.
            </h1>
            <p className="mt-6 max-w-2xl text-base leading-8 text-white/[0.62] lg:text-lg">
              Upload one PDF, define your target role, and let the platform scrape matching public listings, tailor your
              experience, draft cover letters, and push qualified applications forward.
            </p>

            <div className="mt-8 flex flex-col gap-4 sm:flex-row">
              <button
                type="button"
                onClick={scrollToAuth}
                className="rounded-2xl bg-gradient-to-r from-coral to-violet px-6 py-4 font-semibold text-white shadow-coral transition hover:scale-[1.01]"
              >
                Start applying smarter
              </button>
              <a
                href="#workflow"
                className="rounded-2xl border border-white/10 px-6 py-4 font-semibold text-white/70 transition hover:border-white/20 hover:text-white"
              >
                See the workflow
              </a>
            </div>

            <div className="mt-10 grid gap-4 sm:grid-cols-3">
              <div className="glass-panel rounded-[24px] p-4">
                <p className="text-sm text-white/[0.45]">Resume tailored</p>
                <div className="mt-3 text-3xl font-bold text-white">3 sec</div>
              </div>
              <div className="glass-panel rounded-[24px] p-4">
                <p className="text-sm text-white/[0.45]">Daily auto-apply cap</p>
                <div className="mt-3 text-3xl font-bold text-white">None</div>
              </div>
              <div className="glass-panel rounded-[24px] p-4">
                <p className="text-sm text-white/[0.45]">Public sources scanned</p>
                <div className="mt-3 text-3xl font-bold text-white">6+</div>
              </div>
            </div>
          </div>

          <aside ref={authRef} className="glass-panel mesh-card rounded-[36px] p-7 lg:p-8">
            <div className="mb-7 flex items-center justify-between">
              <div>
                <p className="text-sm text-white/[0.45]">Access workspace</p>
                <h2 className="mt-2 text-3xl font-bold text-white">{mode === "signup" ? "Create account" : "Welcome back"}</h2>
              </div>
              <div className="rounded-full border border-white/10 bg-white/5 p-1">
                {["signup", "login"].map((option) => (
                  <button
                    key={option}
                    type="button"
                    onClick={() => setMode(option)}
                    className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                      mode === option ? "bg-white text-canvas" : "text-white/[0.55]"
                    }`}
                  >
                    {option === "signup" ? "Sign up" : "Login"}
                  </button>
                ))}
              </div>
            </div>

            <form className="space-y-4" onSubmit={handleSubmit}>
              {mode === "signup" ? (
                <input
                  className="input-shell"
                  placeholder="Your name"
                  name="name"
                  value={form.name}
                  onChange={handleChange}
                  minLength={2}
                  required
                />
              ) : null}

              <input
                className="input-shell"
                placeholder="Email address"
                name="email"
                type="email"
                value={form.email}
                onChange={handleChange}
                required
              />
              <input
                className="input-shell"
                placeholder="Password"
                name="password"
                type="password"
                value={form.password}
                onChange={handleChange}
                minLength={8}
                required
              />

              {error ? <p className="rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-3 rounded-2xl bg-gradient-to-r from-coral to-violet px-5 py-4 font-semibold text-white shadow-coral transition hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-80"
              >
                {loading ? <span className="spinner-ring h-4 w-4 rounded-full" /> : null}
                {loading ? "Opening workspace" : mode === "signup" ? "Create account" : "Sign in"}
              </button>
            </form>

            <div className="mt-8 rounded-[28px] border border-white/10 bg-black/20 p-5">
              <p className="text-xs uppercase tracking-[0.18em] text-white/[0.32]">Live preview</p>
              <div className="mt-4 space-y-3">
                {previewJobs.map((job) => (
                  <div key={job.company} className="flex items-center justify-between rounded-2xl border border-white/[0.08] bg-white/[0.03] px-4 py-3">
                    <div>
                      <p className="text-sm font-semibold text-white">{job.title}</p>
                      <p className="text-xs text-white/[0.45]">{job.company}</p>
                    </div>
                    <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1 text-xs font-semibold text-emerald-300">
                      {job.score}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </section>

        <section id="features" className="grid gap-4 lg:grid-cols-3">
          {[
            {
              title: "Resume intelligence",
              copy: "PyMuPDF extracts resume text, Claude reshapes bullets for every listing, and match scores guide where to spend time.",
            },
            {
              title: "Search across sources",
              copy: "Available public job sources are scanned against your role, location, experience level, and job type preferences.",
            },
            {
              title: "Quota-aware automation",
              copy: "Every user gets uncapped auto-apply access, while the dashboard tracks status, success rate, and application history elegantly.",
            },
          ].map((feature) => (
            <article key={feature.title} className="glass-panel mesh-card card-hover rounded-[30px] p-6">
              <div className="h-2 w-14 rounded-full bg-gradient-to-r from-coral to-violet" />
              <h3 className="mt-5 text-2xl font-bold text-white">{feature.title}</h3>
              <p className="mt-4 text-sm leading-7 text-white/[0.58]">{feature.copy}</p>
            </article>
          ))}
        </section>

        <section id="workflow" className="glass-panel mesh-card rounded-[36px] p-8 lg:p-10">
          <div className="max-w-2xl">
            <p className="pill-chip border-violet/20 bg-violet/10 text-white">How it works</p>
            <h2 className="mt-5 text-4xl font-bold text-white lg:text-5xl">One flow from upload to application tracking.</h2>
            <p className="mt-4 text-sm leading-7 text-white/[0.58] lg:text-base">
              The experience is built to feel like a premium command center rather than another job board.
            </p>
          </div>

          <div className="mt-10 grid gap-4 lg:grid-cols-3">
            {[
              ["1", "Upload a PDF resume", "Drag and drop your resume, parse the text, and keep the original file stored against your profile."],
              ["2", "Tune your preferences", "Set the job role, location, experience level, and internship or full-time preference."],
              ["3", "Match and auto-apply", "Review fit scores, open job cards, and trigger auto-apply with tracked status feedback."],
            ].map(([step, title, copy]) => (
              <div key={step} className="glass-panel rounded-[28px] p-5">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-white/[0.06] font-display text-lg font-bold text-coral">
                  {step}
                </div>
                <h3 className="mt-5 text-2xl font-bold text-white">{title}</h3>
                <p className="mt-3 text-sm leading-7 text-white/[0.55]">{copy}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
