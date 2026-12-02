import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";

const TOOL_ID = "tool-dev-care-support";

async function main() {
  const statusEl = document.getElementById("status");
  const msgEl = document.getElementById("care-msg");
  const emailEl = document.getElementById("care-email");
  const cidEl = document.getElementById("care-cid");
  const submitBtn = document.getElementById("submit-btn");

  if (!statusEl || !msgEl || !emailEl || !cidEl || !submitBtn) return;

  let anna;
  try {
    anna = await AnnaAppRuntime.connect();
  } catch (_err) {
    statusEl.textContent = "Standalone preview (no Anna host detected).";
    return;
  }

  await anna.window.set_title({ title: "CARE Customer Support" });
  statusEl.textContent = "Ready.";

  submitBtn.addEventListener("click", async () => {
    const message = msgEl.value.trim();
    const customer_email = emailEl.value.trim();
    const customer_id = cidEl.value.trim();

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

      const result = await anna.tools.invoke({
        tool_id: TOOL_ID,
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
