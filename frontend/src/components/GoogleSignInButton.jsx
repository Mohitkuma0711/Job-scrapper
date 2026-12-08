import { useEffect, useRef } from "react";

let googleIdentityScriptPromise;

function loadGoogleIdentityScript() {
  if (window.google?.accounts?.id) {
    return Promise.resolve();
  }
  if (!googleIdentityScriptPromise) {
    googleIdentityScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      script.onload = resolve;
      script.onerror = reject;
      document.head.appendChild(script);
    }).catch((error) => {
      googleIdentityScriptPromise = null;
      throw error;
    });
  }
  return googleIdentityScriptPromise;
}

export default function GoogleSignInButton({ disabled, onCredential, onError }) {
  const containerRef = useRef(null);
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID?.trim();

  useEffect(() => {
    if (!clientId) {
      return undefined;
    }

    let active = true;
    loadGoogleIdentityScript()
      .then(() => {
        if (!active || !containerRef.current) {
          return;
        }

        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => {
            if (response.credential) {
              onCredential(response.credential);
            } else {
              onError("Google sign-in did not return a credential.");
            }
          },
        });
        window.google.accounts.id.renderButton(containerRef.current, {
          type: "standard",
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          logo_alignment: "left",
          width: Math.min(Math.max(containerRef.current.clientWidth, 200), 400),
        });
      })
      .catch(() => {
        if (active) {
          onError("Google sign-in could not load. Check your connection and try again.");
        }
      });

    return () => {
      active = false;
      containerRef.current?.replaceChildren();
    };
  }, [clientId, onCredential, onError]);

  if (!clientId) {
    return (
      <p role="status" className="text-center text-xs text-white/45">
        Google sign-in is not configured for this deployment.
      </p>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`flex min-h-10 justify-center ${disabled ? "pointer-events-none opacity-60" : ""}`}
      aria-disabled={disabled}
    />
  );
}
