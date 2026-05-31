"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { apiClient } from "@/lib/api-client";

const POLL_INTERVAL_MS = 2000;
const TERMINAL_STATUSES = new Set(["succeeded", "failed"]);

type AnalysisStatus = {
  task_id: string;
  status: string;
  progress: number;
  current_step: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
};

export default function AnalysisProgressPage() {
  const params = useParams<{ taskId: string | string[] }>();
  const taskId = Array.isArray(params.taskId) ? params.taskId[0] : params.taskId;
  const [status, setStatus] = useState<AnalysisStatus | null>(null);
  const [networkError, setNetworkError] = useState<string | null>(null);

  useEffect(() => {
    let isCancelled = false;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;
    let abortController: AbortController | null = null;

    async function pollStatus() {
      abortController?.abort();
      abortController = new AbortController();

      try {
        const nextStatus = await apiClient.get<AnalysisStatus>(
          `/api/analysis/${encodeURIComponent(taskId)}/status`,
          { signal: abortController.signal },
        );

        if (isCancelled) {
          return;
        }

        setStatus(nextStatus);
        setNetworkError(null);

        if (!TERMINAL_STATUSES.has(nextStatus.status)) {
          timeoutId = setTimeout(pollStatus, POLL_INTERVAL_MS);
        }
      } catch (error) {
        if (isCancelled || abortController?.signal.aborted) {
          return;
        }

        setNetworkError(getErrorMessage(error));
        timeoutId = setTimeout(pollStatus, POLL_INTERVAL_MS);
      }
    }

    pollStatus();

    return () => {
      isCancelled = true;
      abortController?.abort();
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
      }
    };
  }, [taskId]);

  const progress = clampProgress(status?.progress ?? 0);
  const statusLabel = getStatusLabel(status?.status);
  const isSucceeded = status?.status === "succeeded";
  const isFailed = status?.status === "failed";

  return (
    <div className="grid gap-6" aria-live="polite">
      <div>
        <p className="font-mono text-xs text-muted">{taskId}</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-normal">分析进度</h1>
        <p className="mt-2 text-sm text-muted">
          系统正在处理简历和岗位信息，页面会自动刷新最新状态。
        </p>
      </div>

      <section
        className="grid max-w-3xl gap-5 rounded-lg border border-panel-border bg-panel p-6 shadow-sm"
        aria-labelledby="analysis-status-title"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 id="analysis-status-title" className="text-base font-semibold">
              {status === null ? "正在读取任务状态" : statusLabel}
            </h2>
            <p className="mt-1 text-sm text-muted">
              {status?.current_step ?? "正在连接分析服务，请稍候..."}
            </p>
          </div>
          <span className="w-fit rounded-md bg-slate-100 px-3 py-1 text-sm font-medium text-foreground">
            {progress}%
          </span>
        </div>

        <div className="grid gap-2">
          <div
            className="h-3 overflow-hidden rounded-full bg-slate-100"
            role="progressbar"
            aria-label="分析进度"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progress}
          >
            <div
              className="h-full rounded-full bg-sky-600 transition-all duration-500"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-xs text-muted">
            {isSucceeded || isFailed ? "分析已结束，轮询已停止。" : "每 2 秒自动更新一次。"}
          </p>
        </div>

        {status === null ? (
          <div className="rounded-md border border-panel-border bg-slate-50 px-4 py-3 text-sm text-muted" role="status">
            正在加载分析状态...
          </div>
        ) : null}

        {networkError !== null ? (
          <div
            className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
            role="alert"
          >
            暂时无法获取最新状态：{networkError}。系统会继续自动重试。
          </div>
        ) : null}

        {isSucceeded ? (
          <div className="flex flex-col gap-3 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-emerald-800">分析已完成，可以查看完整报告。</p>
            <Link
              className="w-fit rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2"
              href={`/reports/${encodeURIComponent(taskId)}`}
            >
              查看报告
            </Link>
          </div>
        ) : null}

        {isFailed ? (
          <div
            className="grid gap-3 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            role="alert"
          >
            <p>{status.error_message ?? "分析失败，请稍后重试。"}</p>
            <p>建议检查简历文件和岗位描述是否完整，然后重新发起分析。</p>
            <Link
              className="w-fit rounded-md border border-red-300 bg-white px-4 py-2 font-medium text-red-800 transition hover:bg-red-100 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-2"
              href="/analysis/new"
            >
              重新创建分析
            </Link>
          </div>
        ) : null}
      </section>
    </div>
  );
}

function clampProgress(value: number): number {
  if (!Number.isFinite(value)) {
    return 0;
  }

  return Math.min(100, Math.max(0, Math.round(value)));
}

function getStatusLabel(status: string | undefined): string {
  switch (status) {
    case "pending":
      return "等待分析";
    case "running":
      return "正在分析";
    case "succeeded":
      return "分析完成";
    case "failed":
      return "分析失败";
    default:
      return "分析状态";
  }
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }

  return "网络连接异常";
}
