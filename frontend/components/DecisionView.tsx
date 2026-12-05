"use client";

import type { CareResponse } from "@/lib/api";
import DetailsPanel from "./DetailsPanel";

interface DecisionViewProps {
  data: CareResponse;
}

// ─── Decision Type Config ─────────────────────────

type DecisionConfig = {
  label: string;
  emoji: string;
  glow: string;
  badgeClass: string;
  barColor: string;
};

const DECISION_MAP: Record<string, DecisionConfig> = {
  refund: {
    label: "Refund Eligible (Simulated)",
    emoji: "✅",
    glow: "glow-success",
    badgeClass:
      "bg-[var(--color-success-soft)] text-[var(--color-success)] border border-[var(--color-success)]/20",
    barColor: "bg-[var(--color-success)]",
  },
  cancel: {
    label: "Cancellation Eligible (Simulated)",
    emoji: "🚫",
    glow: "glow-warning",
    badgeClass:
      "bg-[var(--color-warning-soft)] text-[var(--color-warning)] border border-[var(--color-warning)]/20",
    barColor: "bg-[var(--color-warning)]",
  },
  reject: {
    label: "Request Denied",
    emoji: "❌",
    glow: "glow-danger",
    badgeClass:
      "bg-[var(--color-danger-soft)] text-[var(--color-danger)] border border-[var(--color-danger)]/20",
    barColor: "bg-[var(--color-danger)]",
  },
  escalate: {
    label: "Escalated for Review",
    emoji: "🚨",
    glow: "glow-danger",
    badgeClass:
      "bg-[var(--color-danger-soft)] text-[var(--color-danger)] border border-[var(--color-danger)]/20",
    barColor: "bg-[var(--color-danger)]",
  },
  reply: {
    label: "Information Provided",
    emoji: "💬",
    glow: "glow-accent",
    badgeClass:
      "bg-[var(--color-accent-soft)] text-[var(--color-accent)] border border-[var(--color-accent)]/20",
    barColor: "bg-[var(--color-accent)]",
  },
  ask: {
    label: "More Info Needed",
    emoji: "❓",
    glow: "glow-warning",
    badgeClass:
      "bg-[var(--color-warning-soft)] text-[var(--color-warning)] border border-[var(--color-warning)]/20",
    barColor: "bg-[var(--color-warning)]",
  },
  ask_clarification: {
    label: "Clarification Needed",
    emoji: "❓",
    glow: "glow-warning",
    badgeClass:
      "bg-[var(--color-warning-soft)] text-[var(--color-warning)] border border-[var(--color-warning)]/20",
    barColor: "bg-[var(--color-warning)]",
  },
};

const DEFAULT_CONFIG: DecisionConfig = {
  label: "Decision Made",
  emoji: "📋",
  glow: "glow-accent",
  badgeClass:
    "bg-[var(--color-accent-soft)] text-[var(--color-accent)] border border-[var(--color-accent)]/20",
  barColor: "bg-[var(--color-accent)]",
};

// ─── Confidence & Action Status Helpers ──────────

function getConfidenceLabel(
  confidence: number
): { text: string; color: string } {
  if (confidence >= 0.85)
    return { text: "High Confidence", color: "text-[var(--color-success)]" };
  if (confidence >= 0.65)
    return { text: "Medium Confidence", color: "text-[var(--color-warning)]" };
  return { text: "Low Confidence", color: "text-[var(--color-danger)]" };
}

function getActionStatusNote(data: CareResponse): string | null {
  const actionStatus = (data.action_status || "").toLowerCase();
  const resultState = (data.result_state || "").toLowerCase();

  if (actionStatus === "simulated" || resultState === "simulated") {
    return "Policy action is simulated locally — no external payment or order-management API was modified.";
  }
  if (actionStatus === "recommended" || resultState === "recommended") {
    return "Recommended for specialist review — no external support ticket has been assigned.";
  }
  if (actionStatus === "drafted") {
    return "Customer response drafted from verified records.";
  }
  if (actionStatus === "pending" || resultState === "needs_info") {
    return "Awaiting additional customer details before proceeding.";
  }
  if (actionStatus === "failed" || resultState === "failed") {
    return "Action evaluation did not complete.";
  }
  return null;
}

// ─── Fraud Alert Component ────────────────────────

function FraudAlert({ data }: { data: CareResponse }) {
  const fraud = data.fraud_details;
  const isFraud =
    data.policy_applied === "fraud_detection_policy" ||
    data.decision_type === "escalate";

  if (!isFraud || !fraud) return null;

  return (
    <div
      className="glass-card glow-danger-intense p-5 md:p-6 border-[var(--color-danger)]/20 fade-in-up fraud-shake"
      style={{ animationDelay: "0.3s" }}
    >
      <div className="flex items-start gap-3 mb-4">
        <span className="text-2xl">🚨</span>
        <div>
          <h3 className="text-base font-semibold text-[var(--color-danger)]">
            Something doesn&apos;t look right
          </h3>
          <p className="text-sm text-[var(--color-text-secondary)] mt-1">
            Our system detected inconsistencies in this request.
          </p>
        </div>
      </div>

      {/* Mismatch Details */}
      <div className="grid grid-cols-2 gap-3 mb-4">
        {fraud.claimed_tier && (
          <div className="bg-[var(--color-danger-soft)] rounded-xl p-3.5 border border-[var(--color-danger)]/10">
            <span className="text-[10px] uppercase tracking-wider text-[var(--color-danger)]/70 font-medium">
              Claimed
            </span>
            <p className="text-sm font-semibold text-[var(--color-danger)] mt-1">
              {fraud.claimed_tier}
            </p>
          </div>
        )}
        {fraud.actual_tier && (
          <div className="bg-white/[0.03] rounded-xl p-3.5 border border-white/[0.06]">
            <span className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium">
              Actual
            </span>
            <p className="text-sm font-semibold text-[var(--color-text-primary)] mt-1">
              {fraud.actual_tier}
            </p>
          </div>
        )}
      </div>

      {/* Fraud Indicators */}
      {fraud.fraud_indicators && fraud.fraud_indicators.length > 0 && (
        <div className="space-y-1.5 mb-4">
          {fraud.fraud_indicators.map((indicator, i) => (
            <div
              key={i}
              className="flex items-center gap-2 text-xs text-[var(--color-danger)]/80"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-danger)]/60 flex-shrink-0" />
              {indicator}
            </div>
          ))}
        </div>
      )}

      {/* Fraud Score */}
      {fraud.fraud_score !== undefined && (
        <div className="flex items-center gap-3 pt-3 border-t border-white/[0.06]">
          <span className="text-xs text-[var(--color-text-muted)]">
            Risk Score
          </span>
          <div className="flex-1 confidence-bar">
            <div
              className="confidence-bar-fill bg-[var(--color-danger)]"
              style={{ width: `${fraud.fraud_score * 100}%` }}
            />
          </div>
          <span className="text-xs font-medium text-[var(--color-danger)]">
            {Math.round(fraud.fraud_score * 100)}%
          </span>
        </div>
      )}

      <p className="text-sm text-[var(--color-text-secondary)] mt-4 italic">
        Recommended for manual review.
      </p>
    </div>
  );
}

// ─── Main Component ───────────────────────────────

export default function DecisionView({ data }: DecisionViewProps) {
  const decisionType = data.decision_type?.toLowerCase() ?? "unknown";
  const config = DECISION_MAP[decisionType] ?? DEFAULT_CONFIG;
  const confidence = data.confidence ?? 0;
  const confidenceLabel = getConfidenceLabel(confidence);
  const confidencePercent = Math.round(confidence * 100);
  const actionNote = getActionStatusNote(data);
  const latencyMs =
    typeof data.processing_time_ms === "number" &&
    Number.isFinite(data.processing_time_ms) &&
    data.processing_time_ms > 0
      ? Math.round(data.processing_time_ms)
      : null;

  return (
    <div className="fade-in-up w-full max-w-2xl mx-auto space-y-5">
      {/* Explicit Demo Banner (only for opt-in dev demo previews) */}
      {data.is_mock && (
        <div
          id="care-demo-banner"
          className="px-4 py-3 rounded-xl bg-[var(--color-warning-soft)] border border-[var(--color-warning)]/30 text-xs font-medium text-[var(--color-warning)] text-center"
        >
          DEMO — SIMULATED RESPONSE (local development fixture; live CARE backend was not called)
        </div>
      )}

      {/* ── Response Header ─────────────────────────── */}
      <div className="flex items-center gap-3 px-1">
        <div className="w-8 h-8 rounded-full bg-[var(--color-accent-soft)] flex items-center justify-center">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
            <path
              d="M7 1v12M1 7h12"
              stroke="var(--color-accent)"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </div>
        <span className="text-sm text-[var(--color-text-secondary)]">
          Here&apos;s what I found for you:
        </span>
      </div>

      {/* ── Decision Card ──────────────────────────── */}
      <div className={`glass-card ${config.glow} p-6 md:p-8 scale-in-glow`}>
        {/* Decision Badge */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <div className="flex items-center gap-3 flex-wrap">
            <span className="text-2xl">{config.emoji}</span>
            <span className={`decision-badge ${config.badgeClass}`}>
              {config.label}
            </span>
            {data.order_context?.order_id && (
              <span className="px-2.5 py-1 rounded-full text-xs bg-white/[0.04] border border-white/[0.08] text-[var(--color-text-secondary)]">
                {data.order_context.order_id}
                {data.order_context.status
                  ? ` · ${data.order_context.status}`
                  : ""}
              </span>
            )}
          </div>

          {/* Confidence */}
          <div className="flex flex-col items-end gap-1">
            <div className="flex items-center gap-2">
              <span className={`text-lg font-bold ${confidenceLabel.color}`}>
                {confidencePercent}%
              </span>
              <span className="text-[10px] text-[var(--color-text-muted)]">
                •
              </span>
              <span className={`text-xs font-medium ${confidenceLabel.color}`}>
                {confidenceLabel.text}
              </span>
            </div>
            {latencyMs !== null && (
              <span className="text-[10px] text-[var(--color-text-muted)]">
                Processed in {latencyMs}ms
              </span>
            )}
          </div>
        </div>

        {/* Confidence Bar */}
        <div className="confidence-bar mb-5">
          <div
            className={`confidence-bar-fill ${config.barColor}`}
            style={{ width: `${confidencePercent}%` }}
          />
        </div>

        {/* Visible Decision Metadata Summary Strip */}
        <div
          id="care-decision-metadata"
          className="flex flex-wrap items-center gap-2 mb-5 text-xs"
        >
          <span className="px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[var(--color-text-secondary)]">
            Decision: {data.decision_type}
          </span>
          {data.policy_applied && (
            <span className="px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[var(--color-text-secondary)]">
              Policy: {data.policy_applied.replace(/_/g, " ")}
            </span>
          )}
          {(data.result_state || data.action_status) && (
            <span className="px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[var(--color-text-secondary)]">
              State: {(data.result_state || data.action_status || "").replace(/_/g, " ")}
            </span>
          )}
          {typeof data.simulated === "boolean" && (
            <span
              className={`px-2.5 py-1 rounded-full border ${
                data.simulated
                  ? "bg-[var(--color-warning-soft)] border-[var(--color-warning)]/25 text-[var(--color-warning)]"
                  : "bg-[var(--color-success-soft)] border-[var(--color-success)]/25 text-[var(--color-success)]"
              }`}
            >
              {data.simulated ? "Simulated" : "Live Action"}
            </span>
          )}
          {typeof data.requires_escalation === "boolean" && (
            <span
              className={`px-2.5 py-1 rounded-full border ${
                data.requires_escalation
                  ? "bg-[var(--color-danger-soft)] border-[var(--color-danger)]/25 text-[var(--color-danger)]"
                  : "bg-white/[0.04] border-white/[0.08] text-[var(--color-text-secondary)]"
              }`}
            >
              {data.requires_escalation
                ? "Escalation Required"
                : "No Escalation"}
            </span>
          )}
          {data.ticket_id && (
            <span className="px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[var(--color-text-secondary)] font-mono">
              {data.ticket_id}
            </span>
          )}
        </div>

        {/* Reason */}
        {data.reason && (
          <div className="mb-5">
            <p className="text-base text-[var(--color-text-primary)] leading-relaxed">
              {data.reason}
            </p>
          </div>
        )}

        {/* Truthful Action Status Disclosure */}
        {actionNote && (
          <div className="mb-5 px-3.5 py-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06] text-xs text-[var(--color-text-muted)]">
            {actionNote}
          </div>
        )}

        {/* Explanation */}
        {data.explanation && (
          <div className="mb-6 bg-white/[0.02] rounded-xl p-4 border border-white/[0.05]">
            <p className="text-sm text-[var(--color-text-secondary)] leading-relaxed">
              {data.explanation}
            </p>
          </div>
        )}

        {/* Alternatives */}
        {data.alternatives && (
          <div className="mb-5 bg-white/[0.02] rounded-xl p-4 border border-white/[0.05]">
            <p className="text-xs uppercase tracking-wider text-[var(--color-text-muted)] font-medium mb-1">
              Recommended Alternatives
            </p>
            <p className="text-sm text-[var(--color-text-secondary)] leading-relaxed">
              {data.alternatives}
            </p>
          </div>
        )}

        {/* Inference Notice */}
        {data.inferred && (
          <div className="flex items-start gap-2.5 mb-6 px-4 py-3 rounded-xl bg-[var(--color-info-soft)] border border-[var(--color-info)]/15">
            <span className="text-sm mt-0.5">💡</span>
            <p className="text-sm text-[var(--color-info)] leading-relaxed">
              We used your recent purchase to understand your request.
            </p>
          </div>
        )}

        {/* Details Panel */}
        <DetailsPanel data={data} />
      </div>

      {/* ── Fraud Alert (rendered outside the main card for clarity) ── */}
      <FraudAlert data={data} />

      {/* ── Escalation Notice ───────────────────────── */}
      {data.requires_escalation && !data.fraud_details && (
        <div
          className="glass-card p-5 border-[var(--color-warning)]/20 fade-in-up"
          style={{ animationDelay: "0.2s" }}
        >
          <div className="flex items-start gap-3">
            <span className="text-lg">👤</span>
            <div>
              <p className="text-sm font-medium text-[var(--color-warning)]">
                Recommended for human specialist review
              </p>
              <p className="text-xs text-[var(--color-text-muted)] mt-1">
                No external ticketing queue was modified in this local evaluation.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
