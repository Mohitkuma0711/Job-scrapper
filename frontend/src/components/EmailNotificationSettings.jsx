import { useEffect, useState } from "react";

import { api, extractApiError } from "../lib/api";

export default function EmailNotificationSettings() {
  const [gmail, setGmail] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  const loadStatus = async () => {
    try {
      const response = await api.get("/integrations/gmail/status");
      setGmail(response.data);
    } catch (requestError) {
      setError(extractApiError(requestError));
    }
  };

  useEffect(() => {
    loadStatus();
    const url = new URL(window.location.href);
    const result = url.searchParams.get("gmail");
    if (result === "connected") {
      setFeedback("Gmail connected. You can now enable application confirmations.");
      url.searchParams.delete("gmail");
      url.searchParams.delete("reason");
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    } else if (result === "error") {
      const reason = url.searchParams.get("reason");
      setError(reason === "access_denied" ? "Gmail access was not granted." : "Gmail could not be connected. Please try again.");
      url.searchParams.delete("gmail");
      url.searchParams.delete("reason");
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    }
  }, []);

  const connectGmail = async () => {
    setSaving(true);
    setError("");
    try {
      const response = await api.post("/integrations/gmail/connect");
      window.location.assign(response.data.authorizationUrl);
    } catch (requestError) {
      setError(extractApiError(requestError));
      setSaving(false);
    }
  };

  const toggleNotifications = async (event) => {
    setSaving(true);
    setError("");
    setFeedback("");
    try {
      const response = await api.patch("/settings/notifications", { enabled: event.target.checked });
      setGmail(response.data.gmail);
      setFeedback(event.target.checked ? "Application confirmation emails enabled." : "Application confirmation emails disabled.");
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setSaving(false);
    }
  };

  const disconnectGmail = async () => {
    if (!window.confirm("Disconnect Gmail and turn off application confirmation emails?")) {
      return;
    }
    setSaving(true);
    setError("");
    setFeedback("");
    try {
      const response = await api.delete("/integrations/gmail/disconnect");
      setGmail(response.data.gmail);
      setFeedback("Gmail disconnected. Your application tracking will continue to work.");
    } catch (requestError) {
      setError(extractApiError(requestError));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="glass-panel mesh-card rounded-[32px] p-6" aria-labelledby="email-notifications-heading">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 id="email-notifications-heading" className="text-2xl font-bold text-white">Email Notifications</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-white/55">
            Connect Gmail to receive an email after a provider confirms an application, or after you confirm completing it on the employer website. JobsDeck requests Gmail send permission and basic identity access to verify the address; it does not read your inbox. Application tracking works without Gmail.
          </p>
        </div>
        <span className={`pill-chip ${gmail?.connected ? "text-emerald-200" : "text-white/50"}`}>
          {gmail?.requiresReauth ? "Reconnect required" : gmail?.connected ? "Gmail connected" : "Gmail not connected"}
        </span>
      </div>

      {gmail?.connected ? (
        <div className="mt-5 flex flex-col gap-4 rounded-2xl border border-white/10 bg-black/20 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-semibold text-white">{gmail.email}</p>
            <p className="mt-1 text-xs text-white/45">
              {gmail.requiresReauth ? "Authorization needs to be renewed." : "Verified Gmail account"}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2 text-sm text-white/75">
              <input
                type="checkbox"
                checked={gmail.notificationsEnabled}
                disabled={saving || !gmail.connected || gmail.requiresReauth}
                onChange={toggleNotifications}
                className="accent-coral"
              />
              Send application confirmations
            </label>
            <button type="button" className="secondary-button px-3 py-2 text-xs" disabled={saving} onClick={disconnectGmail}>
              Disconnect Gmail
            </button>
          </div>
        </div>
      ) : (
        <div className="mt-5 flex flex-col gap-4 rounded-2xl border border-white/10 bg-black/20 p-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-white/60">
            {gmail?.requiresReauth
              ? `Reconnect ${gmail.email || "your Gmail account"} to resume email confirmations.`
              : gmail?.configured === false
              ? "Gmail integration needs to be configured by the JobsDeck administrator."
              : "No Gmail account is connected. You can still prepare and track applications."}
          </p>
          <button type="button" className="primary-button shrink-0" disabled={saving || !gmail?.configured} onClick={connectGmail}>
            {saving ? "Connecting…" : gmail?.requiresReauth ? "Reconnect Gmail" : "Connect Gmail"}
          </button>
        </div>
      )}

      {error ? <p role="alert" className="mt-4 rounded-xl border border-rose-400/20 bg-rose-400/10 p-3 text-sm text-rose-200">{error}</p> : null}
      {feedback ? <p role="status" className="mt-4 rounded-xl border border-emerald-400/20 bg-emerald-400/10 p-3 text-sm text-emerald-100">{feedback}</p> : null}
    </section>
  );
}
