import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";

const BUNDLED_HANDLE = "care-support";
const DEV_FALLBACK_TOOL_ID = "tool-dev-care-support";

async function resolveToolId(anna) {
  const mapped = globalThis.window?.__ANNA_TOOL_IDS__?.[BUNDLED_HANDLE];
  if (typeof mapped === "string" && mapped.trim()) {
    return mapped.trim();
  }
  try {
    const listed = await anna.tools.list({});
    const tools = Array.isArray(listed?.tools) ? listed.tools : [];
    const match =
      tools.find((t) => typeof t?.tool_id === "string" && t.tool_id.includes("care-support")) ||
      tools.find((t) => typeof t?.tool_id === "string" && t.tool_id.length > 0);
    if (match?.tool_id) {
      return match.tool_id;
    }
  } catch (_err) {
    // Fall back cleanly if tools.list is unavailable
  }
  return DEV_FALLBACK_TOOL_ID;
}

async function main() {
  const statusEl = document.getElementById("status");
  const msgEl = document.getElementById("care-msg");
  const emailEl = document.getElementById("care-email");
  const cidEl = document.getElementById("care-cid");
  const orderEl = document.getElementById("care-order-id");
  const submitBtn = document.getElementById("submit-btn");

  if (!statusEl || !msgEl || !emailEl || !cidEl || !orderEl || !submitBtn) return;

  let anna;
  try {
    anna = await AnnaAppRuntime.connect();
  } catch (_err) {
    statusEl.textContent = "Standalone preview (no Anna host detected).";
    return;
  }

  await anna.window.set_title({ title: "CARE Customer Support" });
  const toolId = await resolveToolId(anna);
  statusEl.textContent = "Ready.";

  submitBtn.addEventListener("click", async () => {
    const message = msgEl.value.trim();
    const customer_email = emailEl.value.trim();
    const customer_id = cidEl.value.trim();
    const order_id = orderEl.value.trim();

    if (!message) {
      statusEl.textContent = "Validation error: Support message is required.";
      return;
    }

    submitBtn.disabled = true;
    statusEl.textContent = "Evaluating request through CARE…";

    try {
      const args = { message };
      if (customer_email) args.customer_email = customer_email;
      if (customer_id) args.customer_id = customer_id;
      if (order_id) args.order_id = order_id;

      const result = await anna.tools.invoke({
        tool_id: toolId,
        method: "care_support",
        args,
      });
      statusEl.textContent = JSON.stringify(result, null, 2);
    } catch (err) {
      statusEl.textContent = "Error: " + (err?.message || String(err));
    } finally {
      submitBtn.disabled = false;
    }
  });
}

main();
