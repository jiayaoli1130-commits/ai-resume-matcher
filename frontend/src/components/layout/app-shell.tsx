import Link from "next/link";
import { Navigation } from "./navigation";

export function AppShell({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <div className="min-h-screen bg-background">
      <aside className="fixed inset-y-0 left-0 hidden w-64 border-r border-panel-border bg-panel px-4 py-5 lg:block">
        <Link className="block rounded-md px-3 py-2" href="/">
          <span className="text-lg font-semibold">AI Jianli</span>
          <span className="mt-1 block text-xs text-muted">Resume Matcher</span>
        </Link>
        <Navigation />
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 border-b border-panel-border bg-panel/95 backdrop-blur">
          <div className="flex h-16 items-center justify-between px-4 sm:px-6 lg:px-8">
            <div>
              <p className="text-sm font-medium text-foreground">工作台</p>
              <p className="text-xs text-muted">AI 简历匹配与报告管理</p>
            </div>
            <Link
              className="rounded-md border border-panel-border px-3 py-2 text-sm font-medium transition hover:border-sky-300 hover:text-sky-700"
              href="/analysis/new"
            >
              新建分析
            </Link>
          </div>
          <div className="border-t border-panel-border px-2 py-2 lg:hidden">
            <Navigation compact />
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
