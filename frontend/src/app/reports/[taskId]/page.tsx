"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { apiClient } from "@/lib/api-client";

type InterviewProbabilityRange = {
  minimum: number;
  maximum: number;
};

type ActionPlanItem = {
  priority: string;
  action: string;
  rationale: string | null;
};

type Report = {
  overall_score: number;
  jd_match_score: number;
  market_fit_score: number;
  project_strength_score: number;
  resume_quality_score: number;
  tech_stack_score: number;
  competition_score: number;
  interview_probability_range: InterviewProbabilityRange;
  strengths: string[];
  weaknesses: string[];
  missing_skills: string[];
  suggested_resume_bullets: string[];
  action_plan: ActionPlanItem[];
  caveats: string[];
};

type PendingReport = {
  status: string;
  progress: number;
  current_step: string | null;
  message: string;
};

const scoreItems: Array<[keyof Report, string]> = [
  ["jd_match_score", "JD match"],
  ["market_fit_score", "Market fit"],
  ["project_strength_score", "Project strength"],
  ["resume_quality_score", "Resume quality"],
  ["tech_stack_score", "Tech stack"],
  ["competition_score", "Competition"],
];

export default function ReportPage() {
  const params = useParams<{ taskId: string | string[] }>();
  const taskId = Array.isArray(params.taskId) ? params.taskId[0] : params.taskId;
  const [report, setReport] = useState<Report | null>(null);
  const [pendingReport, setPendingReport] = useState<PendingReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let isCancelled = false;

    async function fetchReport() {
      setIsLoading(true);
      setError(null);
      setPendingReport(null);

      try {
        const result = await apiClient.get<Report | PendingReport>(
          `/api/analysis/${encodeURIComponent(taskId)}/report`,
        );

        if (isCancelled) {
          return;
        }

        if (isReport(result)) {
          setReport(result);
        } else {
          setReport(null);
          setPendingReport(result);
        }
      } catch (fetchError) {
        if (!isCancelled) {
          setReport(null);
          setError(getErrorMessage(fetchError));
        }
      } finally {
        if (!isCancelled) {
          setIsLoading(false);
        }
      }
    }

    fetchReport();

    return () => {
      isCancelled = true;
    };
  }, [taskId]);

  async function copyBullet(text: string, index: number) {
    await navigator.clipboard.writeText(text);
    setCopiedIndex(index);
    window.setTimeout(() => setCopiedIndex(null), 1600);
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-mono text-xs text-muted">{taskId}</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-normal">分析报告</h1>
          <p className="mt-2 text-sm text-muted">
            This is an estimate, not a guarantee.
          </p>
        </div>
      </div>

      {isLoading ? (
        <StatusCard title="正在加载报告" detail="正在读取分析结果..." />
      ) : null}

      {error !== null ? (
        <StatusCard title="无法加载报告" detail={error} tone="error" />
      ) : null}

      {pendingReport !== null ? (
        <StatusCard
          title="报告尚未生成"
          detail={`${pendingReport.current_step ?? pendingReport.message}，当前进度 ${clampScore(
            pendingReport.progress,
          )}%`}
        />
      ) : null}

      {report !== null ? (
        <>
          <section className="grid gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)]">
            <div className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
              <p className="text-sm font-medium text-muted">Overall score</p>
              <div className="mt-4 flex items-end gap-2">
                <span className="font-mono text-5xl font-semibold">
                  {clampScore(report.overall_score)}
                </span>
                <span className="pb-2 text-sm text-muted">/ 100</span>
              </div>
              <div className="mt-5 h-3 overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-emerald-600"
                  style={{ width: `${clampScore(report.overall_score)}%` }}
                />
              </div>
            </div>

            <div className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
              <p className="text-sm font-medium text-muted">
                Interview probability range
              </p>
              <p className="mt-4 font-mono text-4xl font-semibold">
                {report.interview_probability_range.minimum}% -{" "}
                {report.interview_probability_range.maximum}%
              </p>
              <RangeBar range={report.interview_probability_range} />
              <p className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                This is an estimate, not a guarantee.
              </p>
            </div>
          </section>

          <section className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
            <h2 className="text-base font-semibold">Score breakdown</h2>
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              {scoreItems.map(([key, label]) => (
                <ScoreBar
                  key={key}
                  label={label}
                  value={typeof report[key] === "number" ? report[key] : 0}
                />
              ))}
            </div>
          </section>

          <section className="grid gap-4 lg:grid-cols-2">
            <ListCard title="Strengths" items={report.strengths} />
            <ListCard title="Weaknesses" items={report.weaknesses} />
          </section>

          <section className="grid gap-4 lg:grid-cols-2">
            <ListCard
              title="Missing skills"
              items={report.missing_skills}
              emptyText="No missing skills were highlighted."
            />
            <ActionPlanCard items={report.action_plan} />
          </section>

          <section className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
            <h2 className="text-base font-semibold">Suggested resume bullets</h2>
            <div className="mt-4 grid gap-3">
              {report.suggested_resume_bullets.length > 0 ? (
                report.suggested_resume_bullets.map((bullet, index) => (
                  <div
                    className="flex flex-col gap-3 rounded-md border border-panel-border bg-slate-50 p-4 sm:flex-row sm:items-start sm:justify-between"
                    key={`${bullet}-${index}`}
                  >
                    <p className="text-sm leading-6 text-foreground">{bullet}</p>
                    <button
                      className="w-fit shrink-0 rounded-md border border-panel-border bg-white px-3 py-2 text-sm font-medium transition hover:border-sky-300 hover:text-sky-700 focus:outline-none focus:ring-2 focus:ring-sky-200"
                      onClick={() => copyBullet(bullet, index)}
                      type="button"
                    >
                      {copiedIndex === index ? "Copied" : "Copy"}
                    </button>
                  </div>
                ))
              ) : (
                <p className="text-sm text-muted">No suggested bullets were provided.</p>
              )}
            </div>
          </section>

          <ListCard
            title="Caveats"
            items={report.caveats}
            emptyText="No caveats were provided."
          />
        </>
      ) : null}
    </div>
  );
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  const score = clampScore(value);

  return (
    <div className="grid gap-2">
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium">{label}</span>
        <span className="font-mono text-sm text-muted">{score}%</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
        <div
          className="h-full rounded-full bg-sky-600"
          style={{ width: `${score}%` }}
        />
      </div>
    </div>
  );
}

function RangeBar({ range }: { range: InterviewProbabilityRange }) {
  const minimum = clampScore(range.minimum);
  const maximum = clampScore(range.maximum);
  const rangeWidth = Math.min(100 - minimum, Math.max(maximum - minimum, 2));

  return (
    <div className="mt-5 grid gap-2">
      <div className="relative h-3 rounded-full bg-slate-100">
        <div
          className="absolute top-0 h-3 rounded-full bg-sky-600"
          style={{ left: `${minimum}%`, width: `${rangeWidth}%` }}
        />
      </div>
      <div className="flex justify-between font-mono text-xs text-muted">
        <span>0%</span>
        <span>100%</span>
      </div>
    </div>
  );
}

function ListCard({
  title,
  items,
  emptyText = "No items were provided.",
}: {
  title: string;
  items: string[];
  emptyText?: string;
}) {
  return (
    <section className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
      <h2 className="text-base font-semibold">{title}</h2>
      {items.length > 0 ? (
        <ul className="mt-4 grid gap-3 text-sm leading-6 text-muted">
          {items.map((item, index) => (
            <li className="rounded-md bg-slate-50 px-4 py-3" key={`${item}-${index}`}>
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-sm text-muted">{emptyText}</p>
      )}
    </section>
  );
}

function ActionPlanCard({ items }: { items: ActionPlanItem[] }) {
  return (
    <section className="rounded-lg border border-panel-border bg-panel p-6 shadow-sm">
      <h2 className="text-base font-semibold">Action plan</h2>
      {items.length > 0 ? (
        <ol className="mt-4 grid gap-3 text-sm">
          {items.map((item, index) => (
            <li
              className="grid gap-2 rounded-md border border-panel-border bg-slate-50 px-4 py-3"
              key={`${item.action}-${index}`}
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <span className="font-medium text-foreground">{item.action}</span>
                <span className="w-fit rounded-md bg-white px-2 py-1 font-mono text-xs uppercase text-muted">
                  {item.priority}
                </span>
              </div>
              {item.rationale !== null ? (
                <p className="leading-6 text-muted">{item.rationale}</p>
              ) : null}
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-4 text-sm text-muted">No action plan was provided.</p>
      )}
    </section>
  );
}

function StatusCard({
  title,
  detail,
  tone = "default",
}: {
  title: string;
  detail: string;
  tone?: "default" | "error";
}) {
  const toneClass =
    tone === "error"
      ? "border-red-200 bg-red-50 text-red-800"
      : "border-panel-border bg-panel text-foreground";

  return (
    <section className={`rounded-lg border p-6 shadow-sm ${toneClass}`}>
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-2 text-sm leading-6">{detail}</p>
    </section>
  );
}

function isReport(result: Report | PendingReport): result is Report {
  return "overall_score" in result;
}

function clampScore(value: number): number {
  if (!Number.isFinite(value)) {
    return 0;
  }

  return Math.min(100, Math.max(0, Math.round(value)));
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }

  return "Report request failed. Please try again later.";
}
