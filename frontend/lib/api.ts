// ─── Types ────────────────────────────────────────────────────

export interface CareRequest {
  text: string;
  email?: string;
  customer_id?: string;
  order_id?: string;
}

export interface ConfidenceBreakdown {
  data_completeness?: number;
  policy_clarity?: number;
  risk_penalty?: number;
  inference_penalty?: number;
}

export interface FraudDetails {
  claimed_tier?: string;
  actual_tier?: string;
  fraud_score?: number;
  fraud_indicators?: string[];
}

export interface CareAction {
  action: string;
  result: Record<string, unknown>;
}

export interface CareOrderContext {
  order_id?: string;
  status?: string;
  product_id?: string;
  inferred?: boolean;
}

export interface CareResponse {
  ticket_id?: string;
  decision_type: string;
  confidence: number;
  confidence_reason?: string;
  confidence_breakdown?: ConfidenceBreakdown;
  policy_applied?: string;
  reason?: string;
  reasoning_steps?: string[];
  inferred?: boolean;
  inference_used?: boolean;
  explanation?: string;
  alternatives?: string;
  requires_escalation?: boolean;
  fraud_details?: FraudDetails;
  actions?: CareAction[];
  action_status?: string;
  result_state?: string;
  simulated?: boolean;
  processing_time_ms?: number;
  order_context?: CareOrderContext | null;
  error?: string;
  status?: string;
  is_mock?: boolean;
}

export type CareApiErrorCode =
  | "timeout"
  | "network"
  | "http"
  | "invalid_response"
  | "config";

export class CareApiError extends Error {
  readonly code: CareApiErrorCode;
  readonly statusCode?: number;
  readonly details?: string;

  constructor(
    code: CareApiErrorCode,
    message: string,
    statusCode?: number,
    details?: string
  ) {
    super(message);
    this.name = "CareApiError";
    this.code = code;
    this.statusCode = statusCode;
    this.details = details;
    Object.setPrototypeOf(this, CareApiError.prototype);
  }
}

export interface ProcessRequestOptions {
  apiBase?: string;
  timeoutMs?: number;
  fetchFn?: typeof fetch;
  signal?: AbortSignal;
}

// ─── Configuration & Helpers ─────────────────────────────────

const DEFAULT_API_BASE = "http://localhost:8000";
const DEFAULT_TIMEOUT_MS = 45000;

function isLoopbackHost(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  return lower === "localhost" || lower === "127.0.0.1" || lower === "[::1]";
}

export function getApiBaseUrl(override?: string): string {
  const runtimeOverride =
    !override && typeof window !== "undefined"
      ? (window as { __CARE_API_URL__?: unknown }).__CARE_API_URL__
      : undefined;
  const runtimeString =
    typeof runtimeOverride === "string" && runtimeOverride.trim()
      ? runtimeOverride
      : undefined;
  const raw =
    override ??
    runtimeString ??
    process.env.NEXT_PUBLIC_API_URL ??
    DEFAULT_API_BASE;
  const trimmed = raw.trim().replace(/\/+$/, "");
  const candidate = trimmed || DEFAULT_API_BASE;

  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new CareApiError(
      "config",
      "CARE API URL configuration is invalid. Expected an HTTP or HTTPS URL."
    );
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new CareApiError(
      "config",
      "CARE API URL must use http:// or https://."
    );
  }

  if (
    !override &&
    typeof window !== "undefined" &&
    window.location?.protocol === "https:" &&
    !isLoopbackHost(window.location.hostname) &&
    isLoopbackHost(parsed.hostname)
  ) {
    throw new CareApiError(
      "config",
      "CARE API endpoint is not configured for production (NEXT_PUBLIC_API_URL points to localhost)."
    );
  }

  return candidate;
}

export function isDemoMockEnabled(
  envOverride?: Record<string, string | undefined>
): boolean {
  const nodeEnv = envOverride ? envOverride.NODE_ENV : process.env.NODE_ENV;
  const demoFlag = envOverride
    ? envOverride.NEXT_PUBLIC_CARE_DEMO_MODE
    : process.env.NEXT_PUBLIC_CARE_DEMO_MODE;
  return nodeEnv !== "production" && demoFlag === "true";
}

export function validateCareResponse(payload: unknown): CareResponse {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new CareApiError(
      "invalid_response",
      "CARE API returned an invalid response payload."
    );
  }

  const record = payload as Record<string, unknown>;
  if (
    typeof record.decision_type !== "string" ||
    !record.decision_type.trim()
  ) {
    throw new CareApiError(
      "invalid_response",
      "CARE API response is missing a valid decision_type."
    );
  }

  if (
    typeof record.confidence !== "number" ||
    !Number.isFinite(record.confidence) ||
    record.confidence < 0 ||
    record.confidence > 1
  ) {
    throw new CareApiError(
      "invalid_response",
      "CARE API response is missing a valid confidence score."
    );
  }

  return payload as CareResponse;
}

function extractHttpErrorMessage(
  status: number,
  body: unknown
): string {
  if (body && typeof body === "object" && !Array.isArray(body)) {
    const rec = body as Record<string, unknown>;
    for (const key of ["detail", "error", "reason", "message"]) {
      const value = rec[key];
      if (typeof value === "string" && value.trim()) {
        return value.trim();
      }
    }
  }
  if (status === 502 || status === 503 || status === 504) {
    return `CARE backend is temporarily unavailable (HTTP ${status}). Wait a moment and retry.`;
  }
  return `CARE API request failed (HTTP ${status}).`;
}

// ─── API Client ───────────────────────────────────────────────

export async function warmUpBackend(
  options: ProcessRequestOptions = {}
): Promise<boolean> {
  try {
    const baseUrl = getApiBaseUrl(options.apiBase);
    const fetchFn = options.fetchFn ?? fetch;
    const response = await fetchFn(`${baseUrl}/health`, {
      method: "GET",
      signal: options.signal,
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function processRequest(
  request: CareRequest,
  options: ProcessRequestOptions = {}
): Promise<CareResponse> {
  const trimmedText = request.text?.trim() ?? "";
  if (!trimmedText) {
    throw new CareApiError(
      "config",
      "Please enter a customer support message before submitting."
    );
  }

  const baseUrl = getApiBaseUrl(options.apiBase);
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const fetchFn = options.fetchFn ?? fetch;

  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) {
      controller.abort();
    } else {
      options.signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    const response = await fetchFn(`${baseUrl}/process`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        input: trimmedText,
        email: request.email?.trim() || undefined,
        customer_id: request.customer_id?.trim() || undefined,
        order_id: request.order_id?.trim() || undefined,
      }),
      signal: controller.signal,
    });

    let parsedBody: unknown = null;
    try {
      parsedBody = await response.json();
    } catch {
      if (!response.ok) {
        throw new CareApiError(
          "http",
          extractHttpErrorMessage(response.status, null),
          response.status
        );
      }
      throw new CareApiError(
        "invalid_response",
        "CARE API returned malformed JSON."
      );
    }

    if (!response.ok) {
      throw new CareApiError(
        "http",
        extractHttpErrorMessage(response.status, parsedBody),
        response.status
      );
    }

    return validateCareResponse(parsedBody);
  } catch (error) {
    if (error instanceof CareApiError) {
      throw error;
    }
    if (timedOut) {
      throw new CareApiError(
        "timeout",
        `CARE backend did not respond within ${Math.round(timeoutMs / 1000)}s. Please try again.`
      );
    }
    if (error instanceof Error && error.name === "AbortError") {
      throw new CareApiError("timeout", "The request was cancelled before completion.");
    }
    throw new CareApiError(
      "network",
      "Unable to reach the CARE backend service. Verify the API server is running and try again.",
      undefined,
      error instanceof Error ? error.message : String(error)
    );
  } finally {
    clearTimeout(timer);
    if (options.signal) {
      options.signal.removeEventListener("abort", onExternalAbort);
    }
  }
}

// ─── Explicit Opt-In Dev Demo Data ───────────────────────────

export function getMockResponse(text: string): CareResponse {
  const lower = text.toLowerCase();

  if (
    lower.includes("fraud") ||
    lower.includes("scam") ||
    lower.includes("premium member")
  ) {
    return {
      decision_type: "escalate",
      confidence: 0.95,
      confidence_reason:
        "Simulated demo fixture: clear fraud indicators and policy match.",
      confidence_breakdown: {
        data_completeness: 0.95,
        policy_clarity: 0.98,
        risk_penalty: -0.15,
        inference_penalty: 0,
      },
      policy_applied: "fraud_detection_policy",
      reason:
        "Social engineering or fraud indicators detected (demo simulation).",
      reasoning_steps: [
        "Simulated demo response (backend not contacted)",
        "Tier mismatch detected — customer claims Premium but is Standard",
        "Escalation recommended for human review",
      ],
      inferred: false,
      inference_used: false,
      explanation:
        "DEMO SIMULATION: This local preview demonstrates how tier mismatch escalation is displayed.",
      requires_escalation: true,
      action_status: "recommended",
      result_state: "recommended",
      simulated: true,
      is_mock: true,
      fraud_details: {
        claimed_tier: "Premium",
        actual_tier: "Standard",
        fraud_score: 0.85,
        fraud_indicators: [
          "Tier mismatch claim",
          "Demanding instant refund",
          "Social engineering language",
        ],
      },
    };
  }

  if (
    lower.includes("damaged") ||
    lower.includes("broken") ||
    lower.includes("defect")
  ) {
    return {
      decision_type: "refund",
      confidence: 0.95,
      confidence_reason:
        "Simulated demo fixture: damaged item policy scenario.",
      confidence_breakdown: {
        data_completeness: 0.98,
        policy_clarity: 0.95,
        risk_penalty: 0,
        inference_penalty: 0,
      },
      policy_applied: "damaged_item_policy",
      reason:
        "Damaged item refund policy applies (simulated demo evaluation; no payment processed).",
      reasoning_steps: [
        "Simulated demo response (backend not contacted)",
        "Issue type: damaged",
        "Damaged item policy evaluated",
      ],
      inferred: false,
      inference_used: false,
      explanation:
        "DEMO SIMULATION: This local preview shows how damaged-item policy evaluations appear.",
      requires_escalation: false,
      action_status: "simulated",
      result_state: "simulated",
      simulated: true,
      is_mock: true,
    };
  }

  if (lower.includes("cancel")) {
    return {
      decision_type: "cancel",
      confidence: 0.95,
      confidence_reason:
        "Simulated demo fixture: processing order cancellation scenario.",
      confidence_breakdown: {
        data_completeness: 0.95,
        policy_clarity: 0.98,
        risk_penalty: 0,
        inference_penalty: 0,
      },
      policy_applied: "return_policy",
      reason:
        "Order eligible for cancellation (simulated demo evaluation; no OMS connected).",
      reasoning_steps: [
        "Simulated demo response (backend not contacted)",
        "Issue type: cancellation",
        "Order status: processing",
      ],
      inferred: false,
      inference_used: false,
      explanation:
        "DEMO SIMULATION: This local preview illustrates a simulated cancellation eligibility result.",
      requires_escalation: false,
      action_status: "simulated",
      result_state: "simulated",
      simulated: true,
      is_mock: true,
    };
  }

  return {
    decision_type: "ask_clarification",
    confidence: 0.65,
    confidence_reason:
      "Simulated demo fixture: clarification requested without backend.",
    confidence_breakdown: {
      data_completeness: 0.5,
      policy_clarity: 0.5,
      risk_penalty: 0,
      inference_penalty: 0,
    },
    policy_applied: "standard_policy",
    reason: "Additional order and issue details required (simulated demo).",
    reasoning_steps: [
      "Simulated demo response (backend not contacted)",
      "Clarification requested",
    ],
    inferred: false,
    inference_used: false,
    explanation:
      "DEMO SIMULATION: Connect a live CARE backend to evaluate real orders and policies.",
    requires_escalation: false,
    action_status: "pending",
    result_state: "needs_info",
    simulated: true,
    is_mock: true,
  };
}
