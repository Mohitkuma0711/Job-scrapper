import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import BrandLogo from "./BrandLogo";

const links = [
  ["Home", "#top"],
  ["Features", "#features"],
  ["How it works", "#workflow"],
  ["Integrations", "#integrations"],
  ["FAQ", "#faq"],
];

export default function Navbar({ onAuthClick, introActive, brandRef, isAuthenticated }) {
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const updateScroll = () => setScrolled(window.scrollY > 12);
    updateScroll();
    window.addEventListener("scroll", updateScroll, { passive: true });
    return () => window.removeEventListener("scroll", updateScroll);
  }, []);

  const closeMenu = () => setMenuOpen(false);

  return (
    <header
      className={`site-header ${scrolled ? "site-header-scrolled" : ""} ${introActive ? "site-header-intro" : ""}`}
    >
      <div className="section-wrap site-header-inner">
        <a
          ref={brandRef}
          className="brand-lockup"
          href="#top"
          aria-label="JobsDeck home"
          data-brand-lockup
          onClick={closeMenu}
        >
          <BrandLogo alt="" className="brand-logo-nav" />
        </a>

        <button
          className="mobile-menu-toggle"
          type="button"
          aria-expanded={menuOpen}
          aria-controls="primary-navigation"
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span />
          <span />
        </button>

        <nav
          id="primary-navigation"
          className={`primary-navigation ${menuOpen ? "primary-navigation-open" : ""}`}
          aria-label="Main navigation"
        >
          {links.map(([label, href]) => (
            <a key={href} href={href} onClick={closeMenu}>{label}</a>
          ))}
          <div className="navigation-actions">
            {isAuthenticated ? (
              <Link to="/dashboard" className="primary-button nav-get-started" onClick={closeMenu}>
                Open dashboard
              </Link>
            ) : (
              <>
                <button type="button" className="nav-sign-in" onClick={() => { closeMenu(); onAuthClick("login"); }}>
                  Sign in
                </button>
                <button type="button" className="primary-button nav-get-started" onClick={() => { closeMenu(); onAuthClick("signup"); }}>
                  Get started
                </button>
              </>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}
