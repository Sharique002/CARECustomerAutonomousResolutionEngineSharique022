"use client";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body className="antialiased bg-[#0a0a0f] text-[#f0f0f5] min-h-dvh flex items-center justify-center px-4 py-12 font-sans">
        <div
          role="alert"
          className="max-w-lg w-full rounded-2xl p-6 md:p-8 text-center space-y-5 bg-[#111118] border border-white/10"
        >
          <h1 className="text-lg font-semibold">CARE encountered a page error</h1>
          <p className="text-sm text-[#8888a0]">
            Please reload the application to fetch a fresh copy of the interface.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-5 py-2.5 rounded-xl text-sm font-medium bg-[#7c6bf0] text-white"
            >
              Reload page
            </button>
            <button
              type="button"
              onClick={reset}
              className="px-5 py-2.5 rounded-xl text-sm font-medium bg-white/5 border border-white/10 text-[#f0f0f5]"
            >
              Retry
            </button>
          </div>
        </div>
      </body>
    </html>
  );
}
