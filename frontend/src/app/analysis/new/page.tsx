"use client";

import { useRouter } from "next/navigation";
import { type ChangeEvent, type FormEvent, useMemo, useState } from "react";

import { apiClient } from "@/lib/api-client";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".md", ".markdown", ".txt"] as const;
const ACCEPTED_MIME_TYPES = new Set<string>([
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/markdown",
  "text/plain",
]);

type ResumeUploadResponse = {
  resume_id: string;
  filename: string;
  file_type: string;
  created_at: string;
};

type AnalysisSubmissionResponse = {
  task_id: string;
  status: string;
  progress: number;
};

type ApiErrorBody = {
  detail?: string;
};

export default function NewAnalysisPage() {
  const router = useRouter();
  const [resumeFile, setResumeFile] = useState<File | null>(null);
  const [jobDescription, setJobDescription] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const acceptedFileTypes = useMemo(() => ACCEPTED_EXTENSIONS.join(","), []);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    setError(null);

    if (file !== null && !isSupportedFile(file)) {
      event.target.value = "";
      setResumeFile(null);
      setError("请上传 PDF、DOCX、Markdown 或 TXT 格式的简历文件。");
      return;
    }

    setResumeFile(file);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const trimmedDescription = jobDescription.trim();
    if (resumeFile === null) {
      setError("请先选择一份简历文件。");
      return;
    }
    if (!isSupportedFile(resumeFile)) {
      setError("简历格式不受支持，请上传 PDF、DOCX、Markdown 或 TXT 文件。");
      return;
    }
    if (trimmedDescription.length === 0) {
      setError("请填写岗位描述，系统需要它来生成匹配分析。");
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      const uploadResult = await uploadResume(resumeFile);
      const analysisResult = await apiClient.post<AnalysisSubmissionResponse>(
        "/api/analysis",
        {
          resume_id: uploadResult.resume_id,
          job_description: trimmedDescription,
          job_title: emptyToNull(jobTitle),
          company: emptyToNull(company),
        },
      );

      router.push(`/analysis/${analysisResult.task_id}`);
    } catch (submitError) {
      setError(getErrorMessage(submitError));
      setIsSubmitting(false);
    }
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-normal">新建分析</h1>
        <p className="mt-2 text-sm text-muted">
          上传简历，填写岗位描述，然后创建一份新的匹配分析。
        </p>
      </div>

      <form
        className="grid max-w-3xl gap-5 rounded-lg border border-panel-border bg-panel p-6 shadow-sm"
        onSubmit={handleSubmit}
      >
        <label className="grid gap-2">
          <span className="text-sm font-medium">简历文件</span>
          <input
            accept={acceptedFileTypes}
            className="rounded-md border border-dashed border-panel-border bg-slate-50 px-3 py-8 text-sm"
            disabled={isSubmitting}
            onChange={handleFileChange}
            type="file"
          />
          <span className="text-xs text-muted">
            支持 PDF、DOCX、Markdown 和 TXT 文件。
          </span>
        </label>

        <label className="grid gap-2">
          <span className="text-sm font-medium">岗位描述</span>
          <textarea
            className="min-h-44 resize-y rounded-md border border-panel-border bg-white px-3 py-2 text-sm leading-6 outline-none transition focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
            disabled={isSubmitting}
            onChange={(event) => setJobDescription(event.target.value)}
            placeholder="粘贴岗位职责、任职要求和加分项..."
            value={jobDescription}
          />
        </label>

        <div className="grid gap-5 md:grid-cols-2">
          <label className="grid gap-2">
            <span className="text-sm font-medium">目标岗位（可选）</span>
            <input
              className="rounded-md border border-panel-border bg-white px-3 py-2 text-sm outline-none transition focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
              disabled={isSubmitting}
              onChange={(event) => setJobTitle(event.target.value)}
              placeholder="例如：高级前端工程师"
              type="text"
              value={jobTitle}
            />
          </label>

          <label className="grid gap-2">
            <span className="text-sm font-medium">公司（可选）</span>
            <input
              className="rounded-md border border-panel-border bg-white px-3 py-2 text-sm outline-none transition focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
              disabled={isSubmitting}
              onChange={(event) => setCompany(event.target.value)}
              placeholder="例如：示例科技"
              type="text"
              value={company}
            />
          </label>
        </div>

        {error !== null ? (
          <div
            className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
            role="alert"
          >
            {error}
          </div>
        ) : null}

        <button
          className="w-fit rounded-md bg-foreground px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-400"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? "正在创建..." : "创建分析"}
        </button>
      </form>
    </div>
  );
}

async function uploadResume(file: File): Promise<ResumeUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/api/resumes/upload`, {
    body: formData,
    method: "POST",
  });

  if (!response.ok) {
    throw new Error(await readApiError(response, "简历上传失败，请稍后重试。"));
  }

  return response.json() as Promise<ResumeUploadResponse>;
}

function isSupportedFile(file: File): boolean {
  const filename = file.name.toLowerCase();
  const hasSupportedExtension = ACCEPTED_EXTENSIONS.some((extension) =>
    filename.endsWith(extension),
  );
  const hasSupportedMimeType =
    file.type.length === 0 || ACCEPTED_MIME_TYPES.has(file.type);

  return hasSupportedExtension && hasSupportedMimeType;
}

function emptyToNull(value: string): string | null {
  const trimmedValue = value.trim();
  return trimmedValue.length > 0 ? trimmedValue : null;
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }

  return "创建分析失败，请检查输入后重试。";
}

async function readApiError(
  response: Response,
  fallbackMessage: string,
): Promise<string> {
  try {
    const body = (await response.json()) as ApiErrorBody;
    if (typeof body.detail === "string" && body.detail.length > 0) {
      return body.detail;
    }
  } catch {
    return fallbackMessage;
  }

  return fallbackMessage;
}
