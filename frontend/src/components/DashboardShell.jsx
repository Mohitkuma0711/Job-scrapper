import Sidebar from "./Sidebar";

export default function DashboardShell({ title, subtitle, action, children }) {
  return (
    <div className="min-h-screen px-4 py-6 lg:px-8">
      <div className="mx-auto grid max-w-[1440px] gap-8 lg:grid-cols-[256px_1fr]">
        <Sidebar />

        <main className="min-w-0 space-y-6">
          <header className="flex flex-col gap-4 border-b border-white/[0.08] pb-6 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-3xl font-medium tracking-[-0.02em] text-white">{title}</h1>
              {subtitle ? <p className="mt-2 text-sm text-[#a3a9b8]">{subtitle}</p> : null}
            </div>
            {action ? <div className="shrink-0">{action}</div> : null}
          </header>

          {children}
        </main>
      </div>
    </div>
  );
}
