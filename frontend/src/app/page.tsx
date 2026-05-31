import Link from "next/link";

const actions = [
  { label: "新建分析", href: "/analysis/new" },
  { label: "查看看板", href: "/dashboard" },
];

export default function Home() {
  return (
    <div className="grid gap-6">
      <section className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
        <p className="text-sm font-medium text-sky-700">Resume intelligence</p>
        <h1 className="mt-3 text-3xl font-semibold tracking-normal text-foreground">
          AI 简历分析工作台
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">
          集中管理简历解析、匹配结果和报告导出流程。
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          {actions.map((action) => (
            <Link
              className="rounded-md bg-foreground px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-700"
              href={action.href}
              key={action.href}
            >
              {action.label}
            </Link>
          ))}
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {[
          ["待处理", "12", "简历任务"],
          ["平均匹配度", "84%", "近 7 天"],
          ["已生成", "28", "分析报告"],
        ].map(([label, value, meta]) => (
          <div
            className="rounded-lg border border-panel-border bg-panel p-5 shadow-sm"
            key={label}
          >
            <p className="text-sm text-muted">{label}</p>
            <p className="mt-2 font-mono text-3xl font-semibold">{value}</p>
            <p className="mt-2 text-xs text-muted">{meta}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
