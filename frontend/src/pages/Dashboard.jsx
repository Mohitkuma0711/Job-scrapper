import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import DashboardShell from "../components/DashboardShell";
import ApplicationReviewModal from "../components/ApplicationReviewModal";
import EmailNotificationSettings from "../components/EmailNotificationSettings";
import JobCard from "../components/JobCard";
import SkeletonCard from "../components/SkeletonCard";
import StatCard from "../components/StatCard";
import StatusBadge from "../components/StatusBadge";
import { api, extractApiError, isResumeRequired } from "../lib/api";
import { useAuth } from "../lib/auth-context";

const blankPreferences = {
  jobRole: "",
  location: "",
  experienceLevel: "Entry level",
  jobType: "internship",
};

function fallbackCopy(name) {
  return {
    headline: name ? `Welcome back, ${name}` : "Welcome back",
    subheadline: "Matches, applications, and search settings in one place.",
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
  const [resumeRequired, setResumeRequired] = useState(false);
  const [warnings, setWarnings] = useState([]);
  const [discoveryMessage, setDiscoveryMessage] = useState("");
  const [searchLinks, setSearchLinks] = useState([]);
  const [sourceCounts, setSourceCounts] = useState({});
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [jobFilter, setJobFilter] = useState("recommended");
  const [sort, setSort] = useState("relevance");

  useEffect(() => {
    setPreferences({ ...blankPreferences, ...(user?.preferences || {}) });
    setDashboardCopy((currentCopy) => currentCopy || fallbackCopy(user?.name));
  }, [user]);

  useEffect(() => {
    setResumeRequired(!user?.resume?.text);
  }, [user?.resume?.text]);

  const loadUiCopy = async (nextStats) => {
    try {
      const dashboardResponse = await api.post("/jobs/ui-copy", { context: "dashboard", metrics: nextStats });
      setDashboardCopy(dashboardResponse.data.copy);
    } catch {
      setDashboardCopy(fallbackCopy(user?.name));
    }
  };

  const loadDashboard = async (showSpinner = true) => {
    setError("");
    if (showSpinner) {
      setLoading(true);
    }

    try {
      const minScore = jobFilter === "all" || ["remote", "internship", "full-time", "part-time"].includes(jobFilter) ? 0 : jobFilter === "excellent" ? 90 : jobFilter === "strong" ? 80 : jobFilter === "good" ? 70 : 55;
      const params = { minScore, sort };
      if (jobFilter === "moderate") params.category = "Moderate Match";
      if (jobFilter === "remote") params.location = "remote";
      if (["internship", "full-time", "part-time"].includes(jobFilter)) params.jobType = jobFilter;
      const [jobsResponse, applicationsResponse] = await Promise.all([api.get("/jobs", { params }), api.get("/applications")]);
      setJobs(jobsResponse.data.jobs || []);
      setApplications(applicationsResponse.data.applications || []);
      setStats(jobsResponse.data.stats || stats);
      setWarnings([]);
      setDiscoveryMessage("");
      setSourceCounts(jobsResponse.data.sourceCounts || {});
      setSearchLinks(jobsResponse.data.searchLinks || []);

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
  }, [jobFilter, sort]);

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
      setDiscoveryMessage(response.data.message || "");
      setSearchLinks(response.data.searchLinks || []);
      setSourceCounts(response.data.sourceCounts || {});

      if (response.data.user) {
        updateUser(response.data.user);
      }

      await loadUiCopy(response.data.stats || stats);
      const applicationsResponse = await api.get("/applications");
      setApplications(applicationsResponse.data.applications || []);
    } catch (requestError) {
      if (isResumeRequired(requestError)) {
        setResumeRequired(true);
      } else {
        setError(extractApiError(requestError));
      }
    } finally {
      setDiscovering(false);
      setLoading(false);
    }
  };

  const handleApplyJob = async (job) => {
    try {
      const response = await api.post("/applications/prepare", { jobId: job.id });
      const application = response.data.application;
      setSelectedApplication(application);
      setApplications((current) => [
        application,
        ...current.filter((item) => item.id !== application.id),
      ]);
      setJobs((current) => current.map((item) => (
        item.id === job.id ? { ...item, applicationStatus: application.status } : item
      )));
      return response.data;
    } catch (requestError) {
      if (isResumeRequired(requestError)) {
        setResumeRequired(true);
        return;
      }
      throw new Error(extractApiError(requestError));
    }
  };

  const handleApplicationUpdated = (application) => {
    setSelectedApplication(application);
    setApplications((current) => [
      application,
      ...current.filter((item) => item.id !== application.id),
    ]);
    setJobs((current) => current.map((job) => (
      job.id === application.jobId ? { ...job, applicationStatus: application.status } : job
    )));
  };

  return (
    <>
    <DashboardShell
        title={dashboardCopy?.headline || fallbackCopy(user?.name).headline}
        subtitle={dashboardCopy?.subheadline || fallbackCopy(user?.name).subheadline}
        action={
          <div className="flex flex-wrap gap-3">
            <Link to="/" className="secondary-button">Home</Link>
            <Link to="/upload" className="secondary-button">Upload resume</Link>
          </div>
        }
      >
        <section className="grid gap-4 lg:grid-cols-3">
          <StatCard label="Total Applied" value={stats.totalApplied} />
          <StatCard label="Success Rate" value={stats.successRate} suffix="%" />
          <StatCard label="Jobs Found Today" value={stats.jobsFoundToday} />
        </section>

        <EmailNotificationSettings />

        <section className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
          <form onSubmit={handleDiscoverJobs} className="glass-panel mesh-card rounded-3xl p-6">
            <div className="mb-6 flex items-start justify-between gap-4">
              <h2 className="text-3xl font-bold text-white">Tune your search</h2>
              {!user?.hasResume ? (
                <Link to="/upload" className="pill-chip border-amber-400/20 bg-amber-400/10 text-amber-200">
                  Resume needed
                </Link>
              ) : null}
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <label className="field-label">
                Role
                <input
                  className="input-shell"
                  name="jobRole"
                  value={preferences.jobRole}
                  onChange={handlePreferenceChange}
                  placeholder="e.g. Data analyst"
                  required
                />
              </label>
              <label className="field-label">
                Location
                <input
                  className="input-shell"
                  name="location"
                  value={preferences.location}
                  onChange={handlePreferenceChange}
                  placeholder="City or remote"
                  required
                />
              </label>
              <label className="field-label">
                Experience level
                <select
                  className="input-shell"
                  name="experienceLevel"
                  value={preferences.experienceLevel}
                  onChange={handlePreferenceChange}
                >
                  <option>Entry level</option>
                  <option>0-1 years</option>
                  <option>1-3 years</option>
                  <option>3-5 years</option>
                </select>
              </label>
              <label className="field-label">
                Job type
                <select className="input-shell" name="jobType" value={preferences.jobType} onChange={handlePreferenceChange}>
                  <option value="internship">Internship</option>
                  <option value="full-time">Full-time</option>
                </select>
              </label>
            </div>

            {resumeRequired ? (
              <p className="mt-4 rounded-2xl border border-amber-400/20 bg-amber-400/10 px-4 py-3 text-sm text-amber-100">
                Upload your resume to find matches.{" "}
                <Link className="font-semibold underline" to="/upload">Upload a resume</Link>
              </p>
            ) : null}

            {error ? <p className="mt-4 rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

            <div className="mt-6 flex justify-end">
              <button
                type="submit"
                disabled={discovering}
                className="primary-button min-h-11 min-w-[190px]"
              >
                {discovering ? <span className="spinner-ring h-4 w-4 rounded-full" /> : null}
                {discovering ? "Fetching matches" : dashboardCopy?.cta || "Find fresh matches"}
              </button>
            </div>
          </form>

          <div className="space-y-6">
            <div className="glass-panel mesh-card rounded-[32px] p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-2xl font-bold text-white">Unlimited apply mode</h2>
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
                  <p className="font-semibold text-white">{user?.hasResume ? "Ready to scan" : "Upload resume first"}</p>
                </div>
              </div>
            </div>

            <div className="glass-panel mesh-card rounded-[32px] p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-2xl font-bold text-white">Recent applications</h2>
                <Link to="/applications" className="secondary-button px-3 py-2 text-xs">
                  All applications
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
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-3xl font-bold text-white">Matched jobs</h2><p className="mt-1 text-sm text-white/50">Recommended listings score 55% or higher.</p></div>
            <div className="flex flex-wrap gap-2">
              <select aria-label="Match filter" className="input-shell min-w-[150px] py-2" value={jobFilter} onChange={(event) => setJobFilter(event.target.value)}><option value="recommended">Recommended</option><option value="excellent">Excellent matches</option><option value="strong">Strong matches</option><option value="good">Good matches</option><option value="moderate">Moderate matches</option><option value="remote">Remote jobs</option><option value="internship">Internship</option><option value="full-time">Full-time</option><option value="part-time">Part-time</option><option value="all">All matches</option></select>
              <select aria-label="Sort jobs" className="input-shell min-w-[150px] py-2" value={sort} onChange={(event) => setSort(event.target.value)}><option value="relevance">Most relevant</option><option value="recent">Recently posted</option></select>
            </div>
          </div>

          {Object.keys(sourceCounts).length ? (
            <div className="flex flex-wrap gap-2" aria-label="Jobs found by source">
              {Object.entries(sourceCounts).map(([source, count]) => (
                <span key={source} className="pill-chip">{source}: {count}</span>
              ))}
            </div>
          ) : null}

          {searchLinks.length ? (
            <div className="glass-panel rounded-[28px] p-5">
              <p className="text-sm font-semibold text-white">Search other job boards</p>
              <p className="mt-1 text-xs text-white/50">Open these boards directly to search their listings.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                {searchLinks.map((item) => (
                  <a
                    key={item.name}
                    href={item.url}
                    target="_blank"
                    rel="noreferrer"
                    className="secondary-button px-3 py-2 text-xs"
                  >
                    Search on {item.name}
                  </a>
                ))}
              </div>
            </div>
          ) : null}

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
                {discoveryMessage || "Set a role and location above, then search for matches."}
              </p>
            </div>
          )}
        </section>
    </DashboardShell>
    {selectedApplication ? (
      <ApplicationReviewModal
        key={selectedApplication.id}
        application={selectedApplication}
        onClose={() => setSelectedApplication(null)}
        onApplicationUpdated={handleApplicationUpdated}
      />
    ) : null}
    </>
  );
}
