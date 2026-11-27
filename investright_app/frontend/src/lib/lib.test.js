import { describe, expect, it } from "vitest";
import { inr } from "./format";
import { planGoal } from "./finance";
import { parseSseBlock, readSse } from "./sse";
import { applyAdvisorEvent, endAdvisorMessage, startAdvisorMessage } from "./advisorStream";

describe("inr", () => {
  it("groups digits the Indian way", () => {
    expect(inr(100000)).toBe("₹1,00,000");
    expect(inr(1234567.8)).toBe("₹12,34,568");
  });
  it("handles negatives and junk", () => {
    expect(inr(-2500)).toBe("-₹2,500");
    expect(inr(undefined)).toBe("₹0");
  });
});

describe("planGoal", () => {
  it("matches the closed-form SIP future value", () => {
    const { corpus } = planGoal({ target: 0, years: 10, annualReturnPct: 12, monthlySip: 10000 });
    expect(Math.round(corpus)).toBe(2300387);
  });
  it("is linear when the return is zero", () => {
    const plan = planGoal({ target: 120000, years: 1, annualReturnPct: 0, monthlySip: 5000 });
    expect(plan.corpus).toBe(60000);
    expect(plan.requiredSip).toBe(10000);
  });
  it("returns zeros for a zero horizon", () => {
    expect(planGoal({ target: 1, years: 0, annualReturnPct: 8, monthlySip: 1 })).toEqual({ corpus: 0, requiredSip: 0 });
  });
  it("required SIP reaches the target", () => {
    const { requiredSip } = planGoal({ target: 1000000, years: 5, annualReturnPct: 10, monthlySip: 0 });
    const { corpus } = planGoal({ target: 0, years: 5, annualReturnPct: 10, monthlySip: requiredSip });
    expect(Math.round(corpus)).toBe(1000000);
  });
});

describe("sse", () => {
  it("parses an event block", () => {
    expect(parseSseBlock('event: delta\ndata: {"text":"hi"}')).toEqual({ event: "delta", data: { text: "hi" } });
  });
  it("ignores comments and malformed data", () => {
    expect(parseSseBlock(": ping")).toBeNull();
    expect(parseSseBlock("event: delta\ndata: {nope")).toBeNull();
  });
  it("reassembles events split across network chunks", async () => {
    const encoder = new TextEncoder();
    const pieces = ['event: delta\ndata: {"te', 'xt":"a"}\n\nevent: done\r\ndata: {"answer":"a"}\r\n', "\r\n"];
    const body = new ReadableStream({
      start(controller) {
        pieces.forEach((p) => controller.enqueue(encoder.encode(p)));
        controller.close();
      },
    });
    const seen = [];
    for await (const item of readSse({ body })) seen.push(item);
    expect(seen).toEqual([
      { event: "delta", data: { text: "a" } },
      { event: "done", data: { answer: "a" } },
    ]);
  });
});

describe("advisor message reducer", () => {
  const run = (events) => events.reduce(applyAdvisorEvent, startAdvisorMessage());

  it("builds the answer from deltas and finalises it on done", () => {
    const streaming = run([
      { event: "sources", data: [{ type: "financial_profile", label: "Current financial profile" }] },
      { event: "delta", data: { text: "You save " } },
      { event: "delta", data: { text: "₹40,000." } },
    ]);
    expect(streaming.text).toBe("You save ₹40,000.");
    expect(streaming.streaming).toBe(true);
    expect(streaming.sources).toHaveLength(1);

    const done = applyAdvisorEvent(streaming, {
      event: "done",
      data: { answer: "You save ₹40,000 a month.", latency_ms: 900, total_tokens: 321 },
    });
    expect(done.text).toBe("You save ₹40,000 a month.");
    expect(done.streaming).toBe(false);
    expect(done.meta).toEqual({ latencyMs: 900, tokens: 321 });
  });

  it("tracks tool steps", () => {
    const m = run([
      { event: "tool_start", data: { tool: "financial_analysis" } },
      { event: "tool_result", data: { tool: "financial_analysis", ok: true } },
      { event: "tool_start", data: { tool: "fund_lookup" } },
      { event: "tool_result", data: { tool: "fund_lookup", ok: false } },
    ]);
    expect(m.steps.map((s) => s.status)).toEqual(["done", "failed"]);
  });

  it("keeps partial text when stopped or failed", () => {
    const partial = run([{ event: "delta", data: { text: "Half an ans" } }]);
    expect(endAdvisorMessage(partial)).toMatchObject({ text: "Half an ans", streaming: false, stopped: true });
    expect(endAdvisorMessage(partial, { error: "offline" })).toMatchObject({ error: "offline", stopped: false });
  });

  it("surfaces server errors", () => {
    const m = run([{ event: "error", data: { message: "rate limited" } }]);
    expect(m).toMatchObject({ streaming: false, error: "rate limited" });
  });
});
