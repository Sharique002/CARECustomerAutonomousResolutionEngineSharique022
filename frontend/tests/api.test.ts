import test from "node:test";
import assert from "node:assert/strict";

import {
  CareApiError,
  getApiBaseUrl,
  getMockResponse,
  isDemoMockEnabled,
  processRequest,
  validateCareResponse,
  warmUpBackend,
} from "../lib/api.ts";

test("processRequest succeeds and sends input, email, and order_id cleanly", async () => {
  let capturedUrl = "";
  let capturedBody: Record<string, unknown> = {};

  const mockFetch: typeof fetch = async (input, init) => {
    capturedUrl = String(input);
    capturedBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
    return new Response(
      JSON.stringify({
        decision_type: "reply",
        confidence: 0.9,
        policy_applied: "order_status_check",
        reason: "Order ORD-1008 is delivered on 2024-03-08.",
        result_state: "completed",
        simulated: true,
        processing_time_ms: 8.4,
        order_context: { order_id: "ORD-1008", status: "delivered", inferred: false },
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  };

  const result = await processRequest(
    {
      text: "  What is the current status of my order?  ",
      email: "henry.marsh@email.com",
      customer_id: "  CUST-1001  ",
      order_id: "ORD-1008",
    },
    { apiBase: "https://care-api-aytm.onrender.com/", fetchFn: mockFetch }
  );

  assert.equal(capturedUrl, "https://care-api-aytm.onrender.com/process");
  assert.deepEqual(capturedBody, {
    input: "What is the current status of my order?",
    email: "henry.marsh@email.com",
    customer_id: "CUST-1001",
    order_id: "ORD-1008",
  });
  assert.equal(result.decision_type, "reply");
  assert.equal(result.order_context?.order_id, "ORD-1008");
  assert.equal(result.is_mock, undefined);
});

test("processRequest fails loudly with CareApiError('network') and NEVER falls back to mock", async () => {
  const failingFetch: typeof fetch = async () => {
    throw new TypeError("fetch failed: ECONNREFUSED");
  };

  await assert.rejects(
    () =>
      processRequest(
        { text: "My item arrived damaged", email: "alice.turner@email.com" },
        { apiBase: "http://127.0.0.1:8000", fetchFn: failingFetch }
      ),
    (err: unknown) => {
      assert.ok(err instanceof CareApiError);
      assert.equal(err.code, "network");
      assert.match(err.message, /Unable to reach/i);
      return true;
    }
  );
});

test("processRequest throws CareApiError('timeout') when request exceeds timeoutMs", async () => {
  const slowFetch: typeof fetch = (_input, init) =>
    new Promise((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => {
        const abortErr = new Error("Aborted");
        abortErr.name = "AbortError";
        reject(abortErr);
      });
    });

  await assert.rejects(
    () =>
      processRequest(
        { text: "Where is ORD-1008?", email: "henry.marsh@email.com" },
        { apiBase: "http://127.0.0.1:8000", timeoutMs: 25, fetchFn: slowFetch }
      ),
    (err: unknown) => {
      assert.ok(err instanceof CareApiError);
      assert.equal(err.code, "timeout");
      assert.match(err.message, /did not respond/i);
      return true;
    }
  );
});

test("processRequest surfaces HTTP 4xx/5xx error details without silent mock fallback", async () => {
  const forbiddenFetch: typeof fetch = async () =>
    new Response(
      JSON.stringify({
        detail: "Access denied: the specified order does not belong to this customer account.",
        status: "access_denied",
      }),
      { status: 403, headers: { "Content-Type": "application/json" } }
    );

  await assert.rejects(
    () =>
      processRequest(
        { text: "Check ORD-1001", email: "henry.marsh@email.com" },
        { apiBase: "http://127.0.0.1:8000", fetchFn: forbiddenFetch }
      ),
    (err: unknown) => {
      assert.ok(err instanceof CareApiError);
      assert.equal(err.code, "http");
      assert.equal(err.statusCode, 403);
      assert.match(err.message, /Access denied/i);
      return true;
    }
  );
});

test("processRequest rejects malformed JSON or invalid schema payloads", async () => {
  const badJsonFetch: typeof fetch = async () =>
    new Response("not-json", { status: 200 });

  await assert.rejects(
    () =>
      processRequest(
        { text: "Check ORD-1008", email: "henry.marsh@email.com" },
        { apiBase: "http://127.0.0.1:8000", fetchFn: badJsonFetch }
      ),
    (err: unknown) => {
      assert.ok(err instanceof CareApiError);
      assert.equal(err.code, "invalid_response");
      return true;
    }
  );

  assert.throws(
    () => validateCareResponse({ decision_type: "reply", confidence: "bad" }),
    (err: unknown) => err instanceof CareApiError && err.code === "invalid_response"
  );
});

test("processRequest rejects empty message before issuing network call", async () => {
  let called = false;
  const neverCalledFetch: typeof fetch = async () => {
    called = true;
    return new Response("{}");
  };

  await assert.rejects(
    () => processRequest({ text: "   " }, { fetchFn: neverCalledFetch }),
    (err: unknown) => err instanceof CareApiError && err.code === "config"
  );
  assert.equal(called, false);
});

test("isDemoMockEnabled never activates in production and getMockResponse marks is_mock cleanly", () => {
  assert.equal(isDemoMockEnabled({ NODE_ENV: "production", NEXT_PUBLIC_CARE_DEMO_MODE: "true" }), false);
  assert.equal(isDemoMockEnabled({ NODE_ENV: "development" }), false);
  assert.equal(isDemoMockEnabled({ NODE_ENV: "development", NEXT_PUBLIC_CARE_DEMO_MODE: "true" }), true);

  const mock = getMockResponse("My item arrived damaged");
  assert.equal(mock.is_mock, true);
  assert.equal(mock.simulated, true);
  assert.equal(mock.decision_type, "refund");
  assert.equal(getApiBaseUrl("https://care-api-aytm.onrender.com///"), "https://care-api-aytm.onrender.com");
});

test("processRequest surfaces gateway 502/503 non-JSON errors clearly and rejects invalid API URLs", async () => {
  const gatewayErrorFetch: typeof fetch = async () =>
    new Response("<html><body>502 Bad Gateway</body></html>", {
      status: 502,
      headers: { "Content-Type": "text/html" },
    });

  await assert.rejects(
    () =>
      processRequest(
        { text: "Check ORD-1008", email: "henry.marsh@email.com" },
        { apiBase: "https://care-api-aytm.onrender.com", fetchFn: gatewayErrorFetch }
      ),
    (err: unknown) => {
      assert.ok(err instanceof CareApiError);
      assert.equal(err.code, "http");
      assert.equal(err.statusCode, 502);
      assert.match(err.message, /temporarily unavailable/i);
      return true;
    }
  );

  assert.throws(
    () => getApiBaseUrl("not-a-valid-url"),
    (err: unknown) => err instanceof CareApiError && err.code === "config"
  );
  assert.throws(
    () => getApiBaseUrl("ftp://care-api.example.com"),
    (err: unknown) => err instanceof CareApiError && err.code === "config"
  );
});

test("warmUpBackend checks /health without throwing when backend is offline", async () => {
  const ok = await warmUpBackend({
    apiBase: "http://127.0.0.1:8000",
    fetchFn: async () => new Response('{"status":"healthy"}', { status: 200 }),
  });
  assert.equal(ok, true);

  const down = await warmUpBackend({
    apiBase: "http://127.0.0.1:8000",
    fetchFn: async () => {
      throw new TypeError("ECONNREFUSED");
    },
  });
  assert.equal(down, false);
});
