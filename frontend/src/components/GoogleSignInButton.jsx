import { supabase, supabaseConfigured } from "../lib/supabase";

export default function GoogleSignInButton({ disabled, onSuccess, onError }) {
  const handleClick = async () => {
    if (!supabase) {
      onError("Supabase Authentication is not configured for this app.");
      return;
    }

    try {
      const { data, error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: window.location.origin },
      });
      if (error) throw error;
      if (data.url) window.location.assign(data.url);
      else await onSuccess();
    } catch (error) {
      onError(error?.message || "Google sign-in could not be completed.");
    }
  };

  return (
    <div className="space-y-2">
      <button
        type="button"
        disabled={disabled || !supabaseConfigured}
        onClick={handleClick}
        className="flex h-11 w-full items-center justify-center gap-3 rounded-lg border border-white/15 bg-white px-4 text-sm font-medium text-slate-800 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
      >
        <span aria-hidden="true" className="text-base font-medium text-slate-600">G</span>
        Continue with Google
      </button>
      {!supabaseConfigured ? (
        <p role="status" className="text-center text-xs text-white/45">
          Supabase Authentication is not configured for this build.
        </p>
      ) : null}
    </div>
  );
}
