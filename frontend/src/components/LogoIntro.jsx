import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import BrandLogo from "./BrandLogo";

const SESSION_KEY = "jobsdeck-intro-seen";

export default function LogoIntro({ active, anchorRef, onComplete }) {
  const [phase, setPhase] = useState("center");
  const introRef = useRef(null);
  const finishIntro = useCallback(() => {
    try {
      window.sessionStorage.setItem(SESSION_KEY, "true");
    } catch {
      // The intro remains skippable when session storage is unavailable.
    }
    onComplete();
  }, [onComplete]);

  useLayoutEffect(() => {
    if (!active || !introRef.current || !anchorRef.current) {
      return;
    }

    const target = anchorRef.current.getBoundingClientRect();
    introRef.current.style.setProperty("--travel-x", `${target.left + target.width / 2 - window.innerWidth / 2}px`);
    introRef.current.style.setProperty("--travel-y", `${target.top + target.height / 2 - window.innerHeight / 2}px`);
  }, [active, anchorRef]);

  useEffect(() => {
    if (!active) {
      return undefined;
    }

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let seen = false;
    try {
      seen = window.sessionStorage.getItem(SESSION_KEY) === "true";
    } catch {
      seen = false;
    }

    if (reduceMotion || seen) {
      onComplete();
      return undefined;
    }

    const timers = [];
    timers.push(window.setTimeout(() => setPhase("travel"), 2000));
    timers.push(window.setTimeout(() => setPhase("fade"), 4500));
    timers.push(window.setTimeout(finishIntro, 5100));

    return () => timers.forEach(window.clearTimeout);
  }, [active, finishIntro, onComplete]);

  if (!active) {
    return null;
  }

  return (
    <div className={`logo-intro ${phase === "fade" ? "logo-intro-fade" : ""}`} aria-label="JobsDeck">
      <div
        ref={introRef}
        className={`logo-intro-lockup brand-lockup ${phase === "travel" || phase === "fade" ? "logo-intro-travel" : ""}`}
        aria-hidden="true"
      >
        <BrandLogo alt="" className="brand-logo-intro" />
      </div>
      <div className="intro-light-sweep" aria-hidden="true" />
      <button type="button" className="intro-skip" onClick={finishIntro}>
        Skip intro
      </button>
    </div>
  );
}
