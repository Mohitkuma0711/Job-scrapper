import Sidebar from "./Sidebar";

export default function DashboardShell({ title, subtitle, action, children }) {
  return (
    <div className="min-h-screen px-4 py-6 lg:px-6">
      <div className="mx-auto grid max-w-7xl gap-6 lg:grid-cols-[280px_1fr]">
        <Sidebar />

        <main className="space-y-6">
          <section className="glass-panel mesh-card rounded-3xl p-6 lg:p-8">
            <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
              <div className="max-w-2xl">
                <h1 className="text-4xl font-bold leading-tight text-white lg:text-5xl">{title}</h1>
                {subtitle ? (
                  <p className="mt-4 max-w-2xl text-sm leading-7 text-white/60 lg:text-base">{subtitle}</p>
                ) : null}
              </div>
              {action ? <div className="shrink-0">{action}</div> : null}
            </div>
          </section>

          {children}
        </main>
      </div>
    </div>
  );
}
