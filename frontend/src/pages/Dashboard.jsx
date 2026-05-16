import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import DashboardShell from "../components/DashboardShell";
import JobCard from "../components/JobCard";
import SkeletonCard from "../components/SkeletonCard";
import StatCard from "../components/StatCard";
import StatusBadge from "../components/StatusBadge";
import { api, extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

const blankPreferences = {
  jobRole: "",
  location: "",
  experienceLevel: "Entry level",
  jobType: "internship",
};

function fallbackCopy(name) {
  return {
    headline: `Welcome back, ${name || "builder"}`,
    subheadline: "Your dashboard is tuned to surface the best-fit roles, polished resume angles, and one-click application momentum.",
    cta: "Find fresh matches",
  };
}

export default function Dashboard() {
  const { user, updateUser } = useAuth();
  const [preferences, setPreferences] = useState({ ...blankPreferences, ...(user?.preferences || {}) });
  const [jobs, setJobs] = useState([]);
  const [applications, setApplications] = useState([]);
  const [stats, setStats] = useState({
    totalApplied: 0,
    successRate: 0,
    jobsFoundToday: 0,
  });
  const [dashboardCopy, setDashboardCopy] = useState(fallbackCopy(user?.name));
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState([]);

  useEffect(() => {
    setPreferences({ ...blankPreferences, ...(user?.preferences || {}) });
    setDashboardCopy((currentCopy) => currentCopy || fallbackCopy(user?.name));
  }, [user]);

  const loadUiCopy = async (nextStats) => {
    try {
      const dashboardResponse = await api.post("/jobs/ui-copy", { context: "dashboard", metrics: nextStats });
      setDashboardCopy(dashboardResponse.data.copy);
    } catch {
      setDashboardCopy(fallbackCopy(user?.name));
    }
  };

  const loadDashboard = async (showSpinner = true) => {
    if (showSpinner) {
      setLoading(true);
    }

    try {
      const [jobsResponse, applicationsResponse] = await Promise.all([api.get("/jobs"), api.get("/applications")]);
      setJobs(jobsResponse.data.jobs || []);
      setApplications(applicationsResponse.data.applications || []);
      setStats(jobsResponse.data.stats || stats);
      setWarnings([]);

      if (jobsResponse.data.user) {
        updateUser(jobsResponse.data.user);
      }

      await loadUiCopy(jobsResponse.data.stats || stats);
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      if (showSpinner) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const handlePreferenceChange = (event) => {
    const { name, value } = event.target;
    setPreferences((currentPreferences) => ({ ...currentPreferences, [name]: value }));
  };

  const handleDiscoverJobs = async (event) => {
    event.preventDefault();
    setDiscovering(true);
    setError("");

    try {
      const response = await api.post("/jobs/discover", {
        preferences,
        maxResults: 12,
      });
      setJobs(response.data.jobs || []);
      setStats(response.data.stats || stats);
      setWarnings(response.data.warnings || []);

      if (response.data.user) {
        updateUser(response.data.user);
      }

      await loadUiCopy(response.data.stats || stats);
      const applicationsResponse = await api.get("/applications");
      setApplications(applicationsResponse.data.applications || []);
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setDiscovering(false);
      setLoading(false);
    }
  };

  const handleApplyJob = async (job) => {
    try {
      const response = await api.post("/applications/auto-apply", { jobId: job.id });
      await loadDashboard(false);
      return response.data;
    } catch (requestError) {
      throw new Error(extractApiError(requestError));
    }
  };

  return (
    <DashboardShell
        title={dashboardCopy?.headline || fallbackCopy(user?.name).headline}
        subtitle={dashboardCopy?.subheadline || fallbackCopy(user?.name).subheadline}
        action={
          <Link
            to="/upload"
            className="inline-flex items-center rounded-2xl border border-white/10 px-5 py-3 text-sm font-semibold text-white/75 transition hover:border-white/20 hover:text-white"
          >
            Upload resume
          </Link>
        }
      >
        <section className="grid gap-4 lg:grid-cols-3">
          <StatCard label="Total Applied" value={stats.totalApplied} hint="All tracked auto-apply attempts across your workspace." />
          <StatCard label="Success Rate" value={stats.successRate} suffix="%" hint="Applications confirmed as applied successfully." />
          <StatCard label="Jobs Found Today" value={stats.jobsFoundToday} hint="Fresh public matches pulled into today’s shortlist." />
        </section>

        <section className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
          <form onSubmit={handleDiscoverJobs} className="glass-panel mesh-card rounded-[32px] p-6">
            <div className="mb-6 flex items-start justify-between gap-4">
              <div>
                <p className="pill-chip">Discovery settings</p>
                <h2 className="mt-4 text-3xl font-bold text-white">Tune your search</h2>
                <p className="mt-2 text-sm text-white/[0.55]">Save the role signals you want the scrapers and Claude to optimize around.</p>
              </div>
              {!user?.hasResume ? (
                <Link to="/upload" className="pill-chip border-amber-400/20 bg-amber-400/10 text-amber-200">
                  Resume needed
                </Link>
              ) : null}
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <input
                className="input-shell"
                name="jobRole"
                value={preferences.jobRole}
                onChange={handlePreferenceChange}
                placeholder="Job role"
                required
              />
              <input
                className="input-shell"
                name="location"
                value={preferences.location}
                onChange={handlePreferenceChange}
                placeholder="Location"
                required
              />
              <select className="input-shell" name="experienceLevel" value={preferences.experienceLevel} onChange={handlePreferenceChange}>
                <option>Entry level</option>
                <option>0-1 years</option>
                <option>1-3 years</option>
                <option>3-5 years</option>
              </select>
              <select className="input-shell" name="jobType" value={preferences.jobType} onChange={handlePreferenceChange}>
                <option value="internship">Internship</option>
                <option value="full-time">Full-time</option>
              </select>
            </div>

            {error ? <p className="mt-4 rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

            <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-white/[0.45]">Available public job sources will be scanned against these signals, with blocked sources skipped automatically.</p>
              <button
                type="submit"
                disabled={discovering}
                className="inline-flex min-w-[190px] items-center justify-center gap-3 rounded-2xl bg-gradient-to-r from-coral to-violet px-5 py-3 font-semibold text-white shadow-coral transition hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-80"
              >
                {discovering ? <span className="spinner-ring h-4 w-4 rounded-full" /> : null}
                {discovering ? "Fetching matches" : dashboardCopy?.cta || "Find fresh matches"}
              </button>
            </div>
          </form>

          <div className="space-y-6">
            <div className="glass-panel mesh-card rounded-[32px] p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="pill-chip border-violet/20 bg-violet/10 text-white">Access status</p>
                  <h2 className="mt-4 text-2xl font-bold text-white">Unlimited apply mode</h2>
                </div>
                <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1 text-xs text-emerald-300">
                  Free for everyone
                </span>
              </div>

              <div className="mt-5 flex items-end justify-between">
                <div>
                  <p className="text-4xl font-bold text-white">∞</p>
                  <p className="mt-2 text-sm text-white/50">Auto-apply, job discovery, and resume tailoring are uncapped.</p>
                </div>
                <div className="rounded-[24px] border border-white/10 bg-black/20 px-4 py-3 text-right">
                  <p className="text-xs uppercase tracking-[0.16em] text-white/[0.32]">Status</p>
                  <p className="mt-2 font-semibold text-white">{user?.hasResume ? "Ready to scan" : "Upload resume first"}</p>
                </div>
              </div>

              <div className="mt-5 progress-track">
                <div className="progress-fill" style={{ width: "100%" }} />
              </div>
            </div>

            <div className="glass-panel mesh-card rounded-[32px] p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-2xl font-bold text-white">Recent applications</h2>
                <Link to="/applications" className="pill-chip transition hover:border-white/20 hover:text-white">
                  View all
                </Link>
              </div>
              <div className="mt-5 space-y-3">
                {applications.slice(0, 3).map((application) => (
                  <div key={application.id} className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="font-semibold text-white">{application.jobTitle}</p>
                        <p className="mt-1 text-sm text-white/[0.45]">{application.company}</p>
                      </div>
                      <StatusBadge status={application.status} />
                    </div>
                  </div>
                ))}
                {!applications.length ? (
                  <div className="rounded-[24px] border border-dashed border-white/10 bg-black/20 p-5 text-sm text-white/[0.48]">
                    Applications will show up here once you trigger auto-apply from a job card.
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        </section>

        {warnings.length ? (
          <section className="glass-panel rounded-[28px] border border-amber-400/20 bg-amber-400/10 p-5 text-sm text-amber-100">
            <p className="font-semibold">Some sources were partially unavailable.</p>
            <div className="mt-2 space-y-1">
              {warnings.map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </div>
          </section>
        ) : null}

        <section className="space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-3xl font-bold text-white">Matched jobs</h2>
              <p className="mt-2 text-sm text-white/50">Each card includes source, fit score, tailored bullets, and auto-apply action.</p>
            </div>
          </div>

          {loading ? (
            <div className="grid gap-5 xl:grid-cols-2">
              {Array.from({ length: 4 }).map((_, index) => (
                <SkeletonCard key={index} />
              ))}
            </div>
          ) : jobs.length ? (
            <div className="grid gap-5 xl:grid-cols-2">
              {jobs.map((job) => (
                <JobCard key={job.id} job={job} onApply={handleApplyJob} />
              ))}
            </div>
          ) : (
            <div className="glass-panel mesh-card rounded-[32px] p-8 text-center">
              <h3 className="text-2xl font-bold text-white">No jobs yet</h3>
              <p className="mt-3 text-sm text-white/[0.55]">
                Add your preferences, upload your resume, and run discovery to build the first matching batch.
              </p>
            </div>
          )}
        </section>
    </DashboardShell>
  );
}
