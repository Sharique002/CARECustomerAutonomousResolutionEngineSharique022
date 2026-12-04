"use client";

import { useEffect } from "react";

interface RouteErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

function isChunkLoadError(error: Error): boolean {
  const text = `${error.name} ${error.message}`.toLowerCase();
  return (
    text.includes("chunkloaderror") ||
    text.includes("loading chunk") ||
    text.includes("failed to fetch dynamically imported module")
  );
}

export default function RouteError({ error, reset }: RouteErrorProps) {
  const chunkIssue = isChunkLoadError(error);

  useEffect(() => {
    console.error("CARE route boundary caught an error:", error.name);
  }, [error]);

  return (
    <main className="min-h-dvh flex items-center justify-center px-4 py-12">
      <div
        role="alert"
        className="glass-card max-w-lg w-full p-6 md:p-8 text-center space-y-5 border-[var(--color-danger)]/20"
      >
        <div className="w-14 h-14 rounded-full bg-[var(--color-danger-soft)] flex items-center justify-center mx-auto">
          <span className="text-2xl" aria-hidden="true">
            ⚠️
          </span>
        </div>
        <div className="space-y-2">
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
            {chunkIssue
              ? "A new version of CARE is available"
              : "Something interrupted the page"}
          </h1>
          <p className="text-sm text-[var(--color-text-secondary)]">
            {chunkIssue
              ? "The browser tried to load an outdated page bundle after a deployment update. Reload to load the latest assets."
              : "An unexpected client error occurred while rendering this view. You can retry without losing access to CARE."}
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="px-5 py-2.5 rounded-xl text-sm font-medium bg-[var(--color-accent)] text-white hover:brightness-110 transition-all duration-200"
          >
            Reload page
          </button>
          {!chunkIssue && (
            <button
              type="button"
              onClick={reset}
              className="px-5 py-2.5 rounded-xl text-sm font-medium text-[var(--color-text-secondary)] bg-white/[0.04] border border-white/[0.08] hover:bg-white/[0.08] hover:text-[var(--color-text-primary)] transition-all duration-200"
            >
              Try again
            </button>
          )}
        </div>
      </div>
    </main>
  );
}
