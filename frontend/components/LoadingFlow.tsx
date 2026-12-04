"use client";

import { useState, useEffect } from "react";

const LOADING_STEPS = [
  {
    label: "Reading through your message…",
    icon: "🧠",
    duration: 450,
  },
  {
    label: "Pulling up your order history…",
    icon: "📋",
    duration: 500,
  },
  {
    label: "Cross-referencing our policies…",
    icon: "📜",
    duration: 500,
  },
  {
    label: "Deciding the best outcome for you…",
    icon: "⚡",
    duration: 450,
  },
];

interface LoadingFlowProps {
  isVisible?: boolean;
}

export default function LoadingFlow({ isVisible = true }: LoadingFlowProps) {
  const [currentStep, setCurrentStep] = useState(0);
  const [completedSteps, setCompletedSteps] = useState<number[]>([]);

  useEffect(() => {
    if (!isVisible) return;

    const timers: ReturnType<typeof setTimeout>[] = [];
    let elapsed = 0;

    for (let i = 0; i < LOADING_STEPS.length - 1; i++) {
      elapsed += LOADING_STEPS[i].duration;
      const completedIdx = i;
      const nextIdx = i + 1;
      const timer = setTimeout(() => {
        setCompletedSteps((prev) =>
          prev.includes(completedIdx) ? prev : [...prev, completedIdx]
        );
        setCurrentStep(nextIdx);
      }, elapsed);
      timers.push(timer);
    }

    return () => {
      timers.forEach((timer) => clearTimeout(timer));
    };
  }, [isVisible]);

  if (!isVisible) return null;

  return (
    <div
      className="fade-in-up w-full max-w-2xl mx-auto"
      role="status"
      aria-live="polite"
      aria-label="Evaluating support request"
    >
      <div className="glass-card p-6 md:p-8">
        {/* Header */}
        <div className="flex items-center gap-3 mb-6">
          <div className="flex gap-1.5">
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="typing-dot" />
          </div>
          <span className="text-sm text-[var(--color-text-secondary)]">
            CARE is evaluating your request…
          </span>
        </div>

        {/* Steps */}
        <div className="space-y-4">
          {LOADING_STEPS.map((step, index) => {
            const isActive = index === currentStep;
            const isCompleted = completedSteps.includes(index);
            const isPending = index > currentStep;

            return (
              <div
                key={index}
                className={`
                  relative flex items-center gap-4 py-3 px-4 rounded-xl
                  transition-all duration-500 ease-in-out
                  ${isActive ? "bg-[var(--color-accent-soft)] border border-[var(--color-accent)]/20" : ""}
                  ${isCompleted ? "opacity-60" : ""}
                  ${isPending ? "opacity-25" : ""}
                `}
                style={{
                  animationDelay: `${index * 100}ms`,
                }}
              >
                {/* Icon / Checkmark */}
                <div
                  className={`
                    flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center text-base
                    transition-all duration-500
                    ${isCompleted ? "bg-[var(--color-success-soft)]" : ""}
                    ${isActive ? "bg-[var(--color-accent-soft)] pulse-ring" : ""}
                    ${isPending ? "bg-white/[0.04]" : ""}
                  `}
                >
                  {isCompleted ? (
                    <svg
                      width="16"
                      height="16"
                      viewBox="0 0 16 16"
                      fill="none"
                      className="text-[var(--color-success)]"
                    >
                      <path
                        d="M3 8.5l3 3 7-7"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  ) : (
                    <span>{step.icon}</span>
                  )}
                </div>

                {/* Label */}
                <span
                  className={`
                    text-sm font-medium transition-colors duration-300
                    ${isActive ? "text-[var(--color-text-primary)]" : ""}
                    ${isCompleted ? "text-[var(--color-text-secondary)]" : ""}
                    ${isPending ? "text-[var(--color-text-muted)]" : ""}
                  `}
                >
                  {step.label}
                </span>

                {/* Active indicator */}
                {isActive && (
                  <div className="ml-auto flex gap-1">
                    <span className="typing-dot" />
                    <span className="typing-dot" />
                    <span className="typing-dot" />
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Bottom progress line */}
        <div className="mt-6 progress-line h-0.5 rounded-full bg-white/[0.04]" />
      </div>
    </div>
  );
}
