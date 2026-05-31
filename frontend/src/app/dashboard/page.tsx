const tasks = [
  ["TASK-1042", "产品经理", "92%", "报告完成"],
  ["TASK-1041", "前端工程师", "86%", "复核中"],
  ["TASK-1040", "数据分析师", "78%", "解析完成"],
];

export default function DashboardPage() {
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-normal">数据看板</h1>
        <p className="mt-2 text-sm text-muted">今日任务、匹配质量和报告进度。</p>
      </div>

      <section className="grid gap-4 md:grid-cols-4">
        {[
          ["任务总数", "43"],
          ["待复核", "7"],
          ["已通过", "31"],
          ["报告导出", "19"],
        ].map(([label, value]) => (
          <div
            className="rounded-lg border border-panel-border bg-panel p-5 shadow-sm"
            key={label}
          >
            <p className="text-sm text-muted">{label}</p>
            <p className="mt-2 font-mono text-2xl font-semibold">{value}</p>
          </div>
        ))}
      </section>

      <section className="overflow-hidden rounded-lg border border-panel-border bg-panel shadow-sm">
        <div className="border-b border-panel-border px-5 py-4">
          <h2 className="text-base font-semibold">最近分析</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="bg-slate-50 text-muted">
              <tr>
                <th className="px-5 py-3 font-medium">任务 ID</th>
                <th className="px-5 py-3 font-medium">目标岗位</th>
                <th className="px-5 py-3 font-medium">匹配度</th>
                <th className="px-5 py-3 font-medium">状态</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-panel-border">
              {tasks.map(([id, role, score, status]) => (
                <tr key={id}>
                  <td className="px-5 py-4 font-mono text-xs">{id}</td>
                  <td className="px-5 py-4">{role}</td>
                  <td className="px-5 py-4 font-medium text-emerald-700">{score}</td>
                  <td className="px-5 py-4">{status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
