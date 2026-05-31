export default function Home() {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

  return (
    <main className="min-h-screen bg-slate-50">
      <section className="mx-auto flex min-h-screen max-w-5xl flex-col justify-center px-6 py-16">
        <p className="mb-3 text-sm font-semibold uppercase text-emerald-700">
          Initial scaffold
        </p>
        <h1 className="max-w-3xl text-4xl font-semibold text-gray-950 sm:text-6xl">
          AI Resume Matcher
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-8 text-gray-700">
          A starter workspace for resume analysis, job matching, API services,
          background workers, and local infrastructure.
        </p>
        <div className="mt-10 flex flex-wrap gap-3">
          <a
            className="rounded-md bg-gray-950 px-5 py-3 text-sm font-medium text-white transition hover:bg-gray-800"
            href={`${apiBaseUrl}/health`}
          >
            Backend Health
          </a>
          <a
            className="rounded-md border border-gray-300 px-5 py-3 text-sm font-medium text-gray-950 transition hover:bg-white"
            href="https://nextjs.org/docs/app"
            rel="noreferrer"
            target="_blank"
          >
            App Router Docs
          </a>
        </div>
      </section>
    </main>
  );
}
