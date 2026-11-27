// Folds the server's advisor events into one chat message object.
//
// message = { role: "bot", text, streaming, sources, steps, error, meta }

export const TOOL_LABELS = {
  financial_analysis: "Calculating your savings and capacity",
  risk_assessment: "Scoring your risk answers",
  goal_analysis: "Classifying your goal and horizon",
  investment_matching: "Matching an investment category",
  fund_lookup: "Looking up listed funds",
  platform_lookup: "Checking platform notes",
};

export function startAdvisorMessage() {
  return { role: "bot", text: "", streaming: true, sources: [], steps: [], error: null, meta: null };
}

export function applyAdvisorEvent(message, { event, data }) {
  switch (event) {
    case "sources":
      return { ...message, sources: data };
    case "tool_start":
      return { ...message, steps: [...message.steps, { tool: data.tool, status: "running" }] };
    case "tool_result": {
      const steps = [...message.steps];
      for (let i = steps.length - 1; i >= 0; i -= 1) {
        if (steps[i].tool === data.tool && steps[i].status === "running") {
          steps[i] = { ...steps[i], status: data.ok ? "done" : "failed" };
          break;
        }
      }
      return { ...message, steps };
    }
    case "delta":
      return { ...message, text: message.text + data.text };
    case "done":
      return {
        ...message,
        text: data.answer,
        streaming: false,
        meta: { latencyMs: data.latency_ms, tokens: data.total_tokens },
      };
    case "error":
      return { ...message, streaming: false, error: data.message };
    default:
      return message;
  }
}

// Called when the user presses Stop or the connection drops mid-answer.
export function endAdvisorMessage(message, { error = null } = {}) {
  return { ...message, streaming: false, error: error ?? message.error, stopped: !error };
}
