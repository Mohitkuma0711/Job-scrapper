import { useState } from "react";

import StatusBadge from "./StatusBadge";
import { api, extractApiError } from "../lib/api";

function profileForRequest(profile) {
  return {
    ...profile,
    email: profile.email?.trim() || null,
    phone: profile.phone?.trim() || null,
    location: profile.location?.trim() || null,
    education: profile.education?.trim() || null,
    experience: profile.experience?.trim() || null,
    portfolio: profile.portfolio?.trim() || null,
    github: profile.github?.trim() || null,
    linkedin: profile.linkedin?.trim() || null,
    applicationPreferences: profile.applicationPreferences?.trim() || null,
    skills: Array.isArray(profile.skills) ? profile.skills : [],
  };
}

function ProfileField({ label, name, value, onChange, editing, type = "text", multiline = false }) {
  const sharedProps = {
    id: `candidate-${name}`,
    name,
    value: value || "",
    onChange,
    readOnly: !editing,
    className: "input-shell mt-2 w-full",
    maxLength: name === "experience" || name === "education" || name === "applicationPreferences" ? 8000 : 500,
  };

  return (
    <label className="field-label block">
      {label}
      {multiline ? <textarea {...sharedProps} rows={3} /> : <input {...sharedProps} type={type} />}
    </label>
  );
}

export default function ApplicationReviewModal({ application: initialApplication, onClose, onApplicationUpdated }) {
  const [application, setApplication] = useState(initialApplication);
  const [profile, setProfile] = useState(initialApplication.profile || {});
  const [answers, setAnswers] = useState(initialApplication.answers || {});
  const [coverLetter, setCoverLetter] = useState(initialApplication.coverLetter || "");
  const [confirmedSensitiveFields, setConfirmedSensitiveFields] = useState(
    initialApplication.confirmedSensitiveFields || [],
  );
  const [editing, setEditing] = useState((initialApplication.missingInformation || []).length > 0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  const handleProfileChange = (event) => {
    const { name, value } = event.target;
    setProfile((current) => ({ ...current, [name]: value }));
  };

  const saveDraft = async (saveAsDraft) => {
    setError("");
    setFeedback("");
    setSaving(true);
    try {
      const response = await api.patch(`/applications/${application.id}`, {
        profile: profileForRequest(profile),
        coverLetter,
        answers,
        confirmedSensitiveFields,
        saveAsDraft,
      });
      setApplication(response.data.application);
      onApplicationUpdated?.(response.data.application);
      setFeedback(saveAsDraft ? "Draft saved. Nothing has been submitted." : "Application details saved for review.");
      return response.data.application;
    } catch (requestError) {
      setError(extractApiError(requestError));
      throw requestError;
    } finally {
      setSaving(false);
    }
  };

  const handleSaveDraft = async () => {
    try {
      await saveDraft(true);
    } catch {
      return;
    }
  };

  const handleContinue = async () => {
    const tab = window.open("about:blank", "_blank");
    if (tab) {
      tab.opener = null;
    }

    try {
      await saveDraft(false);
      const response = await api.post(`/applications/${application.id}/continue`);
      const updatedApplication = response.data.application;
      setApplication(updatedApplication);
      onApplicationUpdated?.(updatedApplication);
      if (tab && updatedApplication.applicationUrl) {
        tab.location.replace(updatedApplication.applicationUrl);
      } else {
        tab?.close();
        setFeedback("Your browser blocked a new tab. Use the employer application link below.");
      }
    } catch (requestError) {
      tab?.close();
      setError(extractApiError(requestError));
    }
  };

  const handleConfirmSubmit = async () => {
    try {
      await saveDraft(false);
      const response = await api.post(`/applications/${application.id}/submit`);
      setApplication(response.data.application);
      onApplicationUpdated?.(response.data.application);
    } catch (requestError) {
      setError(extractApiError(requestError));
    }
  };

  const updateAnswer = (key, value, sensitive = false) => {
    setAnswers((current) => ({ ...current, [key]: value }));
    if (sensitive) {
      toggleSensitiveConfirmation(key, false);
    }
  };

  const toggleSensitiveConfirmation = (key, isConfirmed) => {
    setConfirmedSensitiveFields((current) => (
      isConfirmed ? [...new Set([...current, key])] : current.filter((field) => field !== key)
    ));
  };

  const renderQuestion = (question) => {
    const answer = answers[question.key] || "";
    const inputId = `application-question-${question.key}`;
    const isFileField = question.type === "input_file";
    const isCheckbox = question.type === "checkbox";

    return (
      <div key={question.key} className="rounded-2xl border border-white/10 bg-black/20 p-4">
        <label htmlFor={inputId} className="block text-sm font-medium text-white/85">
          {question.label}
          {question.required ? <span className="ml-1 text-coral" aria-label="required">*</span> : null}
        </label>
        {question.sensitive ? (
          <p className="mt-1 text-xs text-amber-200/75">Sensitive declaration. JobsDeck will not infer or prefill this answer.</p>
        ) : null}

        {isFileField ? (
          <p className="mt-3 text-sm text-white/60">Selected resume: {application.resume?.filename || "No resume selected"}</p>
        ) : isCheckbox ? (
          <label className="mt-3 flex items-start gap-3 text-sm text-white/65">
            <input
              id={inputId}
              type="checkbox"
              checked={answer === "true"}
              disabled={!editing}
              onChange={(event) => {
                updateAnswer(question.key, event.target.checked ? "true" : "");
                if (question.sensitive) {
                  toggleSensitiveConfirmation(question.key, event.target.checked);
                }
              }}
              className="mt-1 accent-coral"
            />
            <span>I confirm this declaration</span>
          </label>
        ) : question.options?.length ? (
          <select
            id={inputId}
            value={answer}
            disabled={!editing}
            required={question.required}
            onChange={(event) => updateAnswer(question.key, event.target.value, question.sensitive)}
            className="input-shell mt-2 w-full"
          >
            <option value="">Select an answer</option>
            {question.options.map((option) => (
              <option key={`${question.key}-${option.value}`} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        ) : question.type === "textarea" ? (
          <textarea
            id={inputId}
            value={answer}
            disabled={!editing}
            required={question.required}
            maxLength={5000}
            rows={3}
            onChange={(event) => updateAnswer(question.key, event.target.value, question.sensitive)}
            className="input-shell mt-2 w-full"
          />
        ) : (
          <input
            id={inputId}
            type={question.type === "input_email" ? "email" : "text"}
            value={answer}
            disabled={!editing}
            required={question.required}
            maxLength={2000}
            onChange={(event) => updateAnswer(question.key, event.target.value, question.sensitive)}
            className="input-shell mt-2 w-full"
          />
        )}

        {question.sensitive && !isCheckbox && answer ? (
          <label className="mt-3 flex items-start gap-3 text-xs text-white/60">
            <input
              type="checkbox"
              checked={confirmedSensitiveFields.includes(question.key)}
              disabled={!editing}
              onChange={(event) => toggleSensitiveConfirmation(question.key, event.target.checked)}
              className="mt-0.5 accent-coral"
            />
            <span>I confirm this answer is accurate and I want to provide it.</span>
          </label>
        ) : null}
      </div>
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-3 backdrop-blur-md sm:p-6"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !saving) {
          onClose();
        }
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="application-review-title"
        className="glass-panel mesh-card max-h-[94vh] w-full max-w-5xl overflow-y-auto rounded-[30px] p-5 sm:p-8"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="pill-chip">{application.atsLabel || "Employer website"} · Application review</p>
            <h2 id="application-review-title" className="mt-3 text-2xl font-bold text-white sm:text-3xl">
              {application.jobTitle}
            </h2>
            <p className="mt-1 text-sm text-white/60">
              {application.company} · {application.jobLocation || "Location not listed"} · {application.matchScore || 0}% match
            </p>
            <div className="mt-3"><StatusBadge status={application.status} /></div>
          </div>
          <button type="button" className="secondary-button px-3 py-2" onClick={onClose} aria-label="Close application review">
            Close
          </button>
        </div>

        <div className="mt-5 rounded-2xl border border-amber-300/20 bg-amber-300/[0.07] p-4 text-sm leading-6 text-amber-100/85">
          {application.submissionMessage || "Review all information before continuing."} JobsDeck has not submitted this application.
        </div>

        {application.missingInformation?.length ? (
          <section className="mt-5 rounded-2xl border border-rose-300/20 bg-rose-300/[0.07] p-4" aria-live="polite">
            <h3 className="font-semibold text-rose-100">Information to review</h3>
            <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-rose-100/75">
              {application.missingInformation.map((item) => <li key={item}>{item}</li>)}
            </ul>
          </section>
        ) : null}

        {error ? <p role="alert" className="mt-4 rounded-xl border border-rose-400/20 bg-rose-400/10 p-3 text-sm text-rose-200">{error}</p> : null}
        {feedback ? <p role="status" className="mt-4 rounded-xl border border-emerald-400/20 bg-emerald-400/10 p-3 text-sm text-emerald-100">{feedback}</p> : null}

        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <section className="space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-xl font-semibold text-white">Candidate profile</h3>
              <button type="button" className="secondary-button px-3 py-2 text-xs" onClick={() => setEditing(true)}>
                Edit Application
              </button>
            </div>
            <p className="text-xs leading-5 text-white/45">
              Details found in your resume are prefilled where available. Review them before sharing.
            </p>

            <ProfileField label="Full name" name="fullName" value={profile.fullName} onChange={handleProfileChange} editing={editing} />
            <ProfileField label="Email" name="email" value={profile.email} onChange={handleProfileChange} editing={editing} type="email" />
            <ProfileField label="Phone" name="phone" value={profile.phone} onChange={handleProfileChange} editing={editing} type="tel" />
            <ProfileField label="Location" name="location" value={profile.location} onChange={handleProfileChange} editing={editing} />
            <ProfileField label="Education" name="education" value={profile.education} onChange={handleProfileChange} editing={editing} multiline />
            <label className="field-label block">
              Skills
              <input
                name="skills"
                value={(profile.skills || []).join(", ")}
                readOnly={!editing}
                onChange={(event) => setProfile((current) => ({
                  ...current,
                  skills: event.target.value.split(",").map((skill) => skill.trim()).filter(Boolean).slice(0, 50),
                }))}
                className="input-shell mt-2 w-full"
              />
            </label>
            <ProfileField label="Experience" name="experience" value={profile.experience} onChange={handleProfileChange} editing={editing} multiline />
            <ProfileField label="Portfolio URL" name="portfolio" value={profile.portfolio} onChange={handleProfileChange} editing={editing} type="url" />
            <ProfileField label="GitHub URL" name="github" value={profile.github} onChange={handleProfileChange} editing={editing} type="url" />
            <ProfileField label="LinkedIn URL" name="linkedin" value={profile.linkedin} onChange={handleProfileChange} editing={editing} type="url" />
            <ProfileField
              label="Application preferences"
              name="applicationPreferences"
              value={profile.applicationPreferences}
              onChange={handleProfileChange}
              editing={editing}
              multiline
            />
          </section>

          <section className="space-y-5">
            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <h3 className="font-semibold text-white">Selected resume</h3>
              <p className="mt-2 text-sm text-white/65">{application.resume?.filename || "No resume available"}</p>
              <p className="mt-1 text-xs text-white/40">
                {application.resume?.uploadedAt ? `Uploaded ${new Date(application.resume.uploadedAt).toLocaleDateString()}` : ""}
              </p>
            </div>

            <div>
              <label htmlFor="application-cover-letter" className="text-xl font-semibold text-white">Cover letter</label>
              <textarea
                id="application-cover-letter"
                value={coverLetter}
                readOnly={!editing}
                maxLength={8000}
                rows={10}
                onChange={(event) => setCoverLetter(event.target.value)}
                className="input-shell mt-3 w-full"
              />
              {application.experienceSummary ? (
                <div className="mt-3 rounded-2xl border border-white/10 bg-black/20 p-4">
                  <h4 className="text-sm font-semibold text-white">Relevant resume evidence</h4>
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-white/60">{application.experienceSummary}</p>
                </div>
              ) : null}
            </div>

            <div>
              <h3 className="text-xl font-semibold text-white">Application questions</h3>
              {application.questions?.length ? (
                <div className="mt-3 space-y-3">{application.questions.map(renderQuestion)}</div>
              ) : (
                <p className="mt-3 rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-white/55">
                  This employer does not expose a public application form schema. Review and answer any additional questions on the employer website.
                </p>
              )}
            </div>
          </section>
        </div>

        <div className="mt-7 flex flex-col-reverse gap-3 border-t border-white/10 pt-5 sm:flex-row sm:justify-end">
          <button type="button" className="secondary-button" onClick={handleSaveDraft} disabled={saving}>
            {saving ? "Saving…" : "Save Draft"}
          </button>
          {application.submissionSupported ? (
            <>
              <button
                type="button"
                className="secondary-button"
                onClick={handleContinue}
                disabled={saving}
              >
                {saving ? "Saving…" : "Continue on Employer Website"}
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={saving}
                onClick={handleConfirmSubmit}
              >
                Confirm &amp; Submit
              </button>
            </>
          ) : (
            <button type="button" className="primary-button" onClick={handleContinue} disabled={saving}>
              {saving ? "Opening employer site…" : "Continue on Employer Website"}
            </button>
          )}
        </div>

        {application.applicationUrl ? (
          <p className="mt-4 text-right text-xs text-white/40">
            Employer link:{" "}
            <a href={application.applicationUrl} target="_blank" rel="noopener noreferrer" className="text-white/65 underline">
              Open in a new tab
            </a>
          </p>
        ) : null}
      </section>
    </div>
  );
}
