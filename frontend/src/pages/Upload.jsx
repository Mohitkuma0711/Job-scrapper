import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import DashboardShell from "../components/DashboardShell";
import { api, extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

function formatUploadedAt(value) {
  if (!value) {
    return "";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  return parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export default function Upload() {
  const fileInputRef = useRef(null);
  const { user, updateUser, refreshUser } = useAuth();
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const [resumeInfo, setResumeInfo] = useState(null);
  const [currentResume, setCurrentResume] = useState(null);
  const [loadingCurrent, setLoadingCurrent] = useState(true);
  const [showUploadZone, setShowUploadZone] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const response = await api.get("/resume");
        if (active) {
          setCurrentResume(response.data.resume || null);
        }
      } catch (requestError) {
        if (active) {
          setError(extractApiError(requestError));
        }
      } finally {
        if (active) {
          setLoadingCurrent(false);
        }
      }
    };
    load();
    return () => {
      active = false;
    };
  }, []);

  const handleFile = async (file) => {
    if (!file) {
      return;
    }

    if (!/\.(pdf|docx)$/i.test(file.name)) {
      setError("Please upload a PDF or DOCX resume.");
      return;
    }

    setUploading(true);
    setError("");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await api.post("/resume/upload", formData);
      setResumeInfo(response.data.resume);
      updateUser(response.data.user);
      const stored = await api.get("/resume");
      setCurrentResume(stored.data.resume || null);
      setShowUploadZone(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setUploading(false);
    }
  };

  const handleView = async () => {
    setError("");
    try {
      const response = await api.get("/resume/download");
      window.open(response.data.url, "_blank", "noopener,noreferrer");
    } catch (requestError) {
      setError(extractApiError(requestError));
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete your saved resume? Match scores will need a new upload.")) {
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await api.delete("/resume");
      setCurrentResume(null);
      setResumeInfo(null);
      setShowUploadZone(true);
      await refreshUser();
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setDeleting(false);
    }
  };

  const onDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    handleFile(event.dataTransfer.files?.[0]);
  };

  const currentCard = loadingCurrent ? (
    <div className="mt-5 space-y-3">
      <div className="shimmer-block h-5 w-1/2 rounded-full" />
      <div className="shimmer-block h-3 w-2/3 rounded-full" />
    </div>
  ) : currentResume ? (
    <div className="mt-5 space-y-5">
      <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="truncate font-semibold text-white">{currentResume.filename || "Saved resume"}</p>
          {currentResume.version ? (
            <span className="pill-chip">Version {currentResume.version}</span>
          ) : null}
        </div>
        <p className="mt-1 text-sm text-white/[0.45]">
          {[formatUploadedAt(currentResume.uploadedAt), currentResume.pageCount ? `${currentResume.pageCount} page(s)` : ""]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>

      <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
        <p className="text-sm text-white/[0.45]">Candidate</p>
        <p className="mt-2 font-semibold text-white">{currentResume.profileSummary?.name || "Not detected"}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {(currentResume.profileSummary?.topSkills || []).map((skill) => (
            <span key={skill} className="pill-chip">
              {skill}
            </span>
          ))}
          {!(currentResume.profileSummary?.topSkills || []).length ? (
            <span className="text-sm text-white/[0.45]">No skills detected yet.</span>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <button type="button" className="secondary-button" onClick={handleView}>
          View
        </button>
        <button type="button" className="secondary-button" onClick={() => setShowUploadZone(true)} disabled={deleting}>
          Replace
        </button>
        <button type="button" className="secondary-button" onClick={handleDelete} disabled={deleting}>
          {deleting ? "Deleting…" : "Delete"}
        </button>
      </div>
    </div>
  ) : (
    <div className="mt-5 rounded-[24px] border border-white/10 bg-black/20 p-4">
      <p className="font-semibold text-white">No resume saved yet</p>
      <p className="mt-1 text-sm text-white/[0.55]">
        Upload a PDF or DOCX to extract your profile and start matching jobs.
      </p>
    </div>
  );

  const showZone = showUploadZone || (!loadingCurrent && !currentResume);

  return (
    <DashboardShell
      title="Upload your resume"
      action={
        <Link
          to="/dashboard"
          className="secondary-button"
        >
          Back to dashboard
        </Link>
      }
    >
      <section className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
        <div className="glass-panel mesh-card space-y-6 rounded-[34px] p-6">
          <div>
            <h2 className="text-2xl font-bold text-white">Current resume</h2>
            {currentCard}
          </div>

          {showZone ? (
            <div
              className={`upload-zone rounded-[28px] transition ${dragging ? "scale-[1.01] border-coral/30" : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onMouseLeave={() => setDragging(false)}
            >
              <div className="rounded-[28px] border border-dashed border-white/[0.15] bg-black/20 p-8 text-center">
                <h3 className="text-xl font-bold text-white">
                  {currentResume ? "Drag and drop the replacement resume" : "Drag and drop your resume"}
                </h3>

                <div className="mt-6 flex flex-col items-center justify-center gap-3 sm:flex-row">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="primary-button"
                    disabled={uploading}
                  >
                    {uploading ? "Uploading…" : currentResume ? "Choose replacement" : "Choose resume"}
                  </button>
                  <span className="text-sm text-white/40">PDF and DOCX files, up to 10 MB.</span>
                </div>

                <input
                  ref={fileInputRef}
                  type="file"
                  accept="application/pdf,.pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  className="hidden"
                  onChange={(event) => handleFile(event.target.files?.[0])}
                />

                {currentResume ? (
                  <button
                    type="button"
                    className="mt-4 text-sm text-white/40 underline-offset-4 hover:underline"
                    onClick={() => setShowUploadZone(false)}
                    disabled={uploading}
                  >
                    Cancel
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          {error ? (
            <p className="rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p>
          ) : null}

          {user?.hasResume && !showZone ? (
            <div className="rounded-[24px] border border-emerald-400/20 bg-emerald-400/10 px-4 py-4 text-sm text-emerald-200">
              A parsed resume is attached to your account. Replacing it refreshes your job match scores.
            </div>
          ) : null}
        </div>

        <div className="space-y-6">
          <div className="glass-panel mesh-card space-y-4 rounded-[32px] p-6">
            {[
              "Resume text is extracted page by page.",
              "The parsed content is stored with your profile.",
              "Gemini extracts a factual profile and evaluates job relevance; a conservative fallback is used if it is unavailable.",
            ].map((line) => (
              <div key={line} className="rounded-[24px] border border-white/10 bg-black/20 px-4 py-3 text-sm text-white/[0.62]">
                {line}
              </div>
            ))}
          </div>

          <div className="glass-panel mesh-card rounded-[32px] p-6">
            <h2 className="text-2xl font-bold text-white">Parsed preview</h2>
            {uploading ? (
              <div className="mt-5 space-y-3">
                <div className="shimmer-block h-5 w-2/3 rounded-full" />
                <div className="shimmer-block h-3 w-full rounded-full" />
                <div className="shimmer-block h-3 w-11/12 rounded-full" />
                <div className="shimmer-block h-3 w-3/4 rounded-full" />
              </div>
            ) : resumeInfo ? (
              <div className="mt-5 space-y-5">
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-sm text-white/[0.45]">File</p>
                  <p className="mt-2 font-semibold text-white">{resumeInfo.filename}</p>
                  <p className="mt-1 text-sm text-white/[0.45]">{resumeInfo.pageCount} page(s)</p>
                </div>

                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-sm text-white/[0.45]">Detected sections</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {(resumeInfo.sections || []).map((section) => (
                      <span key={section} className="pill-chip">
                        {section}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-sm text-white/[0.45]">Preview</p>
                  <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-white/[0.62]">{resumeInfo.preview}</p>
                </div>
              </div>
            ) : (
              <p className="mt-5 text-sm leading-7 text-white/[0.55]">
                Upload a resume to see the extracted text and detected headings.
              </p>
            )}
          </div>
        </div>
      </section>
    </DashboardShell>
  );
}
