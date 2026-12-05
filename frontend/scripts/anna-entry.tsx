import { Component, StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import HomePage from "@/app/page";

interface ErrorBoundaryState {
  hasError: boolean;
}

class AnnaErrorBoundary extends Component<
  { children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error): void {
    console.error("CARE UI error boundary caught:", error.name);
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <main className="min-h-dvh flex items-center justify-center px-4 py-12">
          <div
            role="alert"
            className="glass-card max-w-lg w-full p-6 md:p-8 text-center space-y-5 border-[var(--color-danger)]/20"
          >
            <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
              CARE encountered a page error
            </h1>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Please reload the application to fetch a fresh copy of the interface.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="px-5 py-2.5 rounded-xl text-sm font-medium bg-[var(--color-accent)] text-white hover:brightness-110 transition-all duration-200"
              >
                Reload page
              </button>
              <button
                type="button"
                onClick={() => this.setState({ hasError: false })}
                className="px-5 py-2.5 rounded-xl text-sm font-medium text-[var(--color-text-secondary)] bg-white/[0.04] border border-white/[0.08] hover:bg-white/[0.08] hover:text-[var(--color-text-primary)] transition-all duration-200"
              >
                Try again
              </button>
            </div>
          </div>
        </main>
      );
    }

    return this.props.children;
  }
}

export function AnnaAppShell() {
  return (
    <AnnaErrorBoundary>
      <div className="hero-bg" aria-hidden="true">
        <div className="hero-bg-image" />
        <div className="hero-bg-glow" />
        <div className="hero-bg-scanline" />
        <div className="hero-bg-vignette" />
      </div>
      <div className="ambient-bg" />
      <div className="relative z-10">
        <HomePage />
      </div>
    </AnnaErrorBoundary>
  );
}

const mountNode = document.getElementById("root");
if (mountNode) {
  createRoot(mountNode).render(
    <StrictMode>
      <AnnaAppShell />
    </StrictMode>
  );
}
