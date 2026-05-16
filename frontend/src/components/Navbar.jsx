export default function Navbar({ onAuthClick }) {
  return (
    <header className="glass-panel page-shell sticky top-4 z-20 mx-auto flex max-w-7xl items-center justify-between px-5 py-4">
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-coral to-violet font-display text-lg font-bold text-white shadow-coral">
          RA
        </div>
        <div>
          <p className="font-display text-lg font-bold text-white">Resume Auto-Apply</p>
          <p className="text-xs text-white/[0.45]">Tailor. Match. Apply.</p>
        </div>
      </div>

      <nav className="hidden items-center gap-8 text-sm text-white/60 md:flex">
        <a href="#features" className="transition hover:text-white">
          Features
        </a>
        <a href="#workflow" className="transition hover:text-white">
          Workflow
        </a>
        <button
          type="button"
          onClick={onAuthClick}
          className="rounded-full border border-coral/25 bg-coral/10 px-5 py-2 text-sm font-semibold text-white transition hover:border-coral/50 hover:bg-coral/20"
        >
          Launch App
        </button>
      </nav>
    </header>
  );
}
