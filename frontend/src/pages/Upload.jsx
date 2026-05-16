import { useRef, useState } from "react";
import { Link } from "react-router-dom";

import DashboardShell from "../components/DashboardShell";
import { api, extractApiError } from "../lib/api";
import { useAuth } from "../lib/auth-context";

export default function Upload() {
  const fileInputRef = useRef(null);
  const { user, updateUser } = useAuth();
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [resumeInfo, setResumeInfo] = useState(null);

  const handleFile = async (file) => {
    if (!file) {
      return;
    }

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Please upload a PDF resume.");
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
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    handleFile(event.dataTransfer.files?.[0]);
  };

  return (
    <DashboardShell
      title="Resume upload that feels native to the workflow"
      subtitle="Drop in a PDF, parse the text with PyMuPDF, and keep the original file attached to your profile for downstream tailoring."
      action={
        <Link
          to="/dashboard"
          className="inline-flex items-center rounded-2xl border border-white/10 px-5 py-3 text-sm font-semibold text-white/75 transition hover:border-white/20 hover:text-white"
        >
          Back to dashboard
        </Link>
      }
    >
      <section className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
        <div
          className={`upload-zone glass-panel mesh-card rounded-[34px] p-6 transition ${dragging ? "scale-[1.01] border-coral/30" : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onMouseLeave={() => setDragging(false)}
          style={{ pointerEvents: "none" }}
        >
          <div className="rounded-[28px] border border-dashed border-white/[0.15] bg-black/20 p-8 text-center">
            <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-[28px] bg-white/[0.06] text-3xl text-coral">↥</div>
            <h2 className="mt-6 text-3xl font-bold text-white">Drag and drop your resume</h2>
            <p className="mx-auto mt-4 max-w-xl text-sm leading-7 text-white/[0.55]">
              We parse readable PDF text, save the original file in MongoDB, and make the extracted content available for Claude-based tailoring.
            </p>

            <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row" style={{ pointerEvents: "auto" }}>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="rounded-2xl bg-gradient-to-r from-coral to-violet px-6 py-3 font-semibold text-white shadow-coral transition hover:scale-[1.01]"
              >
                {uploading ? "Uploading…" : "Choose PDF"}
              </button>
              <span className="text-sm text-white/40">Only PDF files are supported.</span>
            </div>

            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf"
              className="hidden"
              onChange={(event) => handleFile(event.target.files?.[0])}
            />
          </div>

          {error ? <p className="mt-4 rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</p> : null}

          {user?.hasResume ? (
            <div className="mt-5 rounded-[24px] border border-emerald-400/20 bg-emerald-400/10 px-4 py-4 text-sm text-emerald-200">
              A parsed resume is already attached to your account. Uploading a new file will replace the existing one.
            </div>
          ) : null}
        </div>

        <div className="space-y-6">
          <div className="glass-panel mesh-card rounded-[32px] p-6">
            <p className="pill-chip border-violet/20 bg-violet/10 text-white">What happens next</p>
            <div className="mt-5 space-y-4">
              {[
                "Resume text is extracted page by page with PyMuPDF.",
                "The parsed content is stored with your profile in MongoDB.",
                "Claude uses the parsed resume to tailor bullets and generate short cover letters for every matched job.",
              ].map((line) => (
                <div key={line} className="rounded-[24px] border border-white/10 bg-black/20 px-4 py-3 text-sm text-white/[0.62]">
                  {line}
                </div>
              ))}
            </div>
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
                Upload a resume to see extracted text, detected headings, and the payload that powers matching.
              </p>
            )}
          </div>
        </div>
      </section>
    </DashboardShell>
  );
}
