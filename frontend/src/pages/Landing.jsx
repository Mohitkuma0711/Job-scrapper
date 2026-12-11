import { useCallback, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import CreatorFooter, { CreatorSection } from "../components/CreatorFooter";
import FaqSection from "../components/FaqSection";
import GoogleSignInButton from "../components/GoogleSignInButton";
import JobsDeckHeroScene from "../components/JobsDeckHeroScene";
import LogoIntro from "../components/LogoIntro";
import {
  FeaturesSection,
  HowItWorks,
  IntegrationsSection,
  ProductPrinciples,
  ProblemSolution,
  ProviderStrip,
} from "../components/MarketingSections";
import Navbar from "../components/Navbar";
import ProductShowcase from "../components/ProductShowcase";
import { extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

function getAuthErrorMessage(error) {
  const messages = {
    email_exists: "An account with this email already exists. Sign in instead.",
    invalid_credentials: "Email or password is incorrect.",
    invalid_email: "Enter a valid email address.",
    weak_password: "Choose a stronger password.",
    over_email_send_rate_limit: "Too many attempts. Wait a little and try again.",
    provider_disabled: "This sign-in method is not enabled in Supabase Authentication.",
  };
  return messages[error?.code] || extractApiError(error);
}

function shouldShowIntro() {
  try {
    return window.sessionStorage.getItem("jobsdeck-intro-seen") !== "true";
  } catch {
    return true;
  }
}

export default function Landing() {
  const navigate = useNavigate();
  const { isAuthenticated, signIn, signUp, refreshUser, authError } = useAuth();
  const authRef = useRef(null);
  const brandRef = useRef(null);
  const [introActive, setIntroActive] = useState(shouldShowIntro);
  const [mode, setMode] = useState("signup");
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const completeIntro = useCallback(() => setIntroActive(false), []);

  const scrollToAuth = useCallback((nextMode = "signup") => {
    setMode(nextMode);
    setError("");
    window.requestAnimationFrame(() => {
      authRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      authRef.current?.querySelector("input")?.focus({ preventScroll: true });
    });
  }, []);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((currentForm) => ({ ...currentForm, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      const credentials = { name: form.name, email: form.email, password: form.password };
      if (mode === "signup") {
        await signUp(credentials);
      } else {
        await signIn(credentials);
      }
      navigate("/dashboard");
    } catch (requestError) {
      setError(getAuthErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSuccess = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      await refreshUser();
      navigate("/dashboard");
    } catch (requestError) {
      setError(getAuthErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [navigate, refreshUser]);

  return (
    <div id="top" className="min-h-screen">
      <LogoIntro active={introActive} anchorRef={brandRef} onComplete={completeIntro} />
      <Navbar onAuthClick={scrollToAuth} introActive={introActive} brandRef={brandRef} isAuthenticated={isAuthenticated} />

      <main>
        <section className="section-wrap hero-section">
          <div className={`hero-copy ${introActive ? "hero-copy-hidden" : "hero-copy-ready"}`}>
            <p className="hero-status">AI-powered job discovery</p>
            <h1 className="hero-title">Your next opportunity.<br /><span>Found smarter.</span></h1>
            <p className="hero-lead">Stop searching endlessly. Start finding opportunities that fit you.</p>
            <p className="hero-description">
              JobsDeck reads your resume, finds relevant openings from configured job sources, compares your skills with
              real listings, and helps you prepare applications in one workspace.
            </p>
            <div className="hero-actions">
              {isAuthenticated ? (
                <Link to="/dashboard" className="primary-button hero-primary">Open dashboard</Link>
              ) : (
                <button type="button" className="primary-button hero-primary" onClick={() => scrollToAuth("signup")}>
                  Explore jobs
                </button>
              )}
              <a className="secondary-button" href="#workflow">See how it works</a>
            </div>
            <p className="hero-note">
              {isAuthenticated ? "Your job-search workspace is ready." : "Start with a PDF resume and your target role."}
            </p>
          </div>
          <div className={`hero-art ${introActive ? "hero-copy-hidden" : "hero-copy-ready"}`}>
            <JobsDeckHeroScene />
          </div>
        </section>

        <ProviderStrip />
        <ProblemSolution />
        <HowItWorks />
        <ProductShowcase />
        <FeaturesSection />
        <IntegrationsSection />
        <ProductPrinciples />

        <section id="get-started" className="section-wrap py-20 sm:py-24">
          <div className="signup-section">
            <div className="signup-copy">
              <p className="section-kicker">{isAuthenticated ? "Welcome back" : "Get started"}</p>
              <h2 className="section-title">
                {isAuthenticated ? "Continue your job search." : "Put your next search in motion."}
              </h2>
              <p className="section-copy">
                {isAuthenticated
                  ? "Return to your workspace to review matches and track applications."
                  : "Create an account to upload a resume, set job preferences, and review matching listings."}
              </p>
              {!isAuthenticated ? (
                <div className="mt-8 flex items-center gap-3 text-sm text-muted">
                  <span>Already have an account?</span>
                  <button type="button" className="text-cyan underline decoration-white/25 underline-offset-4 hover:decoration-cyan" onClick={() => scrollToAuth("login")}>
                    Sign in
                  </button>
                </div>
              ) : null}
            </div>
            {isAuthenticated ? (
              <aside className="signup-card" aria-label="Signed-in account">
                <p className="section-kicker">You are signed in</p>
                <h3 className="mt-3 text-xl font-semibold text-white">Ready to continue?</h3>
                <Link to="/dashboard" className="primary-button mt-6 w-full">Open dashboard</Link>
              </aside>
            ) : (
              <aside ref={authRef} className="signup-card" aria-labelledby="signup-heading">
                <div className="signup-card-heading">
                  <h3 id="signup-heading">{mode === "signup" ? "Create your account" : "Welcome back"}</h3>
                  <div className="auth-tabs" role="group" aria-label="Account action">
                    <button type="button" aria-pressed={mode === "signup"} onClick={() => { setMode("signup"); setError(""); }}>Sign up</button>
                    <button type="button" aria-pressed={mode === "login"} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
                  </div>
                </div>
                <div className="mt-6">
                  <GoogleSignInButton
                    disabled={loading}
                    onSuccess={handleGoogleSuccess}
                    onError={setError}
                  />
                </div>
                <div className="my-5 flex items-center gap-3 text-xs text-white/35" aria-hidden="true">
                  <span className="h-px flex-1 bg-white/10" />
                  <span>or continue with email</span>
                  <span className="h-px flex-1 bg-white/10" />
                </div>
                <form className="auth-form" onSubmit={handleSubmit}>
                  {mode === "signup" ? (
                    <label className="field-label">
                      Name
                      <input className="input-shell" name="name" autoComplete="name" placeholder="Your name" minLength={2} value={form.name} onChange={handleChange} required />
                    </label>
                  ) : null}
                  <label className="field-label">
                    Email
                    <input className="input-shell" name="email" type="email" autoComplete="email" placeholder="name@example.com" value={form.email} onChange={handleChange} required />
                  </label>
                  <label className="field-label">
                    Password
                    <input className="input-shell" name="password" type="password" autoComplete={mode === "signup" ? "new-password" : "current-password"} placeholder="At least 8 characters" minLength={8} value={form.password} onChange={handleChange} required />
                  </label>
                  {error || authError ? <p role="alert" className="auth-error">{error || authError}</p> : null}
                  <button type="submit" className="primary-button w-full" disabled={loading}>
                    {loading ? <><span className="spinner-ring h-4 w-4 rounded-full" aria-hidden="true" />{mode === "signup" ? "Creating account" : "Signing in"}</> : mode === "signup" ? "Create account" : "Sign in"}
                  </button>
                </form>
              </aside>
            )}
          </div>
        </section>

        <FaqSection />
        <CreatorSection />
      </main>
      <CreatorFooter onAuthClick={scrollToAuth} isAuthenticated={isAuthenticated} />
    </div>
  );
}
