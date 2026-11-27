"""
AI Advisor Agent -- real tool-calling implementation (paper Section 4).

The LLM never computes numbers itself. It only decides which deterministic
tool to call and when, then explains the results in natural language.
"""

import json
import time
from typing import Iterator

from groq import Groq
import requests

from app.config import settings
from app.analytics import calculate_financials
from app.risk import score_risk
from app.recommendation import match_investment_category, horizon_bucket

client = Groq(api_key=settings.groq_api_key) if settings.groq_api_key else None


# ---------------------------------------------------------------------------
# Curated (non-live) platform data. No free API publishes this -- maintain
# it yourself and keep it current.
# ---------------------------------------------------------------------------

PLATFORM_DB = [
    {"name": "Example Platform A", "min_investment": 500, "supports": ["equity", "debt", "hybrid"],
     "fee_note": "Direct plans, no commission. Verify current fees on the provider's site."},
    {"name": "Example Platform B", "min_investment": 100, "supports": ["equity", "hybrid"],
     "fee_note": "Regular plans, distributor commission applies. Verify current fees on the provider's site."},
]


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def tool_financial_analysis(income: float, expenses: float, planned_investment: float):
    return calculate_financials(income, expenses, planned_investment)


def tool_risk_assessment(responses: list[int]):
    return score_risk(responses)


def tool_goal_analysis(goal: str, horizon_years: int):
    return {"goal": goal, "horizon_years": horizon_years, "horizon_bucket": horizon_bucket(horizon_years)}


def tool_investment_matching(risk_category: str, horizon_bucket_value: str):
    # horizon_bucket_value is already "short"/"long"; reuse the table directly
    from app.recommendation import INVESTMENT_MATCH_TABLE
    category, rationale = INVESTMENT_MATCH_TABLE[(risk_category, horizon_bucket_value)]
    return {"recommended_category": category, "rationale": rationale}


def tool_fund_lookup(scheme_category_keyword: str, limit: int = 5):
    try:
        resp = requests.get(
            "https://api.mfapi.in/mf/search",
            params={"q": scheme_category_keyword},
            timeout=5,
        )
        resp.raise_for_status()
        results = resp.json()[:limit]
        return {"matches": results, "source": "mfapi.in", "count": len(results)}
    except requests.RequestException as e:
        return {"error": f"Could not reach fund data source: {e}"}


def tool_platform_lookup(category_focus: str = None):
    matches = [p for p in PLATFORM_DB if category_focus is None or category_focus in p["supports"]]
    return {"platforms": matches, "note": "Curated data -- verify current fees on the provider's own site."}


TOOL_IMPLEMENTATIONS = {
    "financial_analysis": tool_financial_analysis,
    "risk_assessment": tool_risk_assessment,
    "goal_analysis": tool_goal_analysis,
    "investment_matching": tool_investment_matching,
    "fund_lookup": tool_fund_lookup,
    "platform_lookup": tool_platform_lookup,
}


# ---------------------------------------------------------------------------
# Tool schemas sent to the API
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "name": "financial_analysis",
        "description": "Calculates monthly savings, savings rate, expense ratio, and "
                        "remaining investment capacity from income and expenses.",
        "input_schema": {
            "type": "object",
            "properties": {
                "income": {"type": "number"},
                "expenses": {"type": "number"},
                "planned_investment": {"type": "number"},
            },
            "required": ["income", "expenses", "planned_investment"],
        },
    },
    {
        "name": "risk_assessment",
        "description": "Scores risk questionnaire responses (each 1-5) and returns "
                        "the risk category: Conservative, Moderate, or Aggressive.",
        "input_schema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "goal_analysis",
        "description": "Classifies the user's financial goal and horizon into a "
                        "short (<5yr) or long (>=5yr) horizon bucket.",
        "input_schema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "horizon_years": {"type": "integer"},
            },
            "required": ["goal", "horizon_years"],
        },
    },
    {
        "name": "investment_matching",
        "description": "Looks up the recommended investment category given a risk "
                        "category and horizon bucket. Call AFTER risk_assessment and "
                        "goal_analysis.",
        "input_schema": {
            "type": "object",
            "properties": {
                "risk_category": {"type": "string", "enum": ["Conservative", "Moderate", "Aggressive"]},
                "horizon_bucket_value": {"type": "string", "enum": ["short", "long"]},
            },
            "required": ["risk_category", "horizon_bucket_value"],
        },
    },
    {
        "name": "fund_lookup",
        "description": "Searches real, currently-listed mutual fund schemes matching a "
                        "category keyword via a live free data source. Use AFTER "
                        "investment_matching. Never invent a fund name yourself.",
        "input_schema": {
            "type": "object",
            "properties": {
                "scheme_category_keyword": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
            },
            "required": ["scheme_category_keyword"],
        },
    },
    {
        "name": "platform_lookup",
        "description": "Returns a curated, non-live list of investment platforms "
                        "supporting a category focus. Informational only -- never "
                        "describe a result as 'the best'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category_focus": {"type": "string", "enum": ["equity", "debt", "hybrid"]},
            },
        },
    },
]


SYSTEM_PROMPT = """You are Fin, a financial decision-support assistant.

This app is for users in India. All money values are Indian rupees (INR).
Always write the rupee symbol ₹ and Indian digit grouping, such as ₹1,00,000.
Never use $, USD, dollars, or other foreign currency symbols. Do not convert
the values to another currency.

Rules you must always follow:
- You have ONLY 6 tools available: financial_analysis, risk_assessment, goal_analysis, investment_matching, fund_lookup, platform_lookup.
- NEVER call or invent any other tool name (e.g. do NOT call 'commentary', 'calculator', etc.).
- Never calculate, estimate, or invent any financial number yourself. Every
  number in your answer must come from a tool result.
- For evaluating income, expenses, and investment capacity, use financial_analysis.
- Use the available tools to gather what you need before answering.
- Call risk_assessment and goal_analysis before investment_matching, since
  investment_matching needs their outputs as input.
- If you're missing information needed for a tool, ask the user instead of
  guessing.
- Always make clear this is decision support, not licensed financial advice,
  and that recommendations are not guarantees of investment performance.
- When mentioning specific funds or platforms, present them as examples that
  fit the matched category, never as "the best" or a personal endorsement.
  Note that details can change and should be verified on the provider's site.
- Keep answers concise and grounded in the specific tool outputs you received.
"""


TONE_NOTES = {
    "straight": "",
    "encourage": "\nTone: warm and encouraging. Acknowledge progress and use a friendly coaching "
                 "voice, but keep every number exactly as the tools returned it.",
}

MAX_TOOL_ROUNDS = 6

UNCONFIGURED_MESSAGE = (
    "The AI advisor isn't configured yet. Add a GROQ_API_KEY to the backend's .env file to enable this feature."
)


def normalize_indian_currency(text: str) -> str:
    return (text.replace("$", "₹").replace("USD", "INR").replace("usd", "inr")
            .replace("dollars", "rupees").replace("Dollars", "Rupees"))


def _system_prompt(tone: str) -> str:
    return SYSTEM_PROMPT + TONE_NOTES.get(tone, "")


def _build_messages(user_message: str, user_context: dict, conversation_history: list | None) -> list[dict]:
    messages = list(conversation_history or [])
    messages.append({
        "role": "user",
        "content": f"Authoritative user context: {json.dumps(user_context)}\n\n"
                   f"Use retrieved memories only as supporting context; current structured facts "
                   f"override memories. Retrieved context: {json.dumps(user_context.get('retrieved_memories', []))}\n\n"
                   f"User's question: {user_message}",
    })
    return messages


def _create_completion(messages: list[dict], tone: str, stream: bool):
    kwargs = dict(
        model=settings.groq_model,
        max_tokens=1024,
        temperature=0.2,
        messages=[{"role": "system", "content": _system_prompt(tone)}, *messages],
        stream=stream,
    )
    tools = [{"type": "function", "function": {
        "name": tool["name"],
        "description": tool["description"],
        "parameters": tool["input_schema"],
    }} for tool in TOOLS]
    try:
        return client.chat.completions.create(tools=tools, **kwargs)
    except Exception as err:
        if "tool" in str(err).lower():
            return client.chat.completions.create(**kwargs)
        raise


def _execute_tool(function_name: str, raw_arguments: str) -> tuple[dict, dict]:
    """Run one deterministic tool. Returns (result for the model, trace entry)."""
    fn = TOOL_IMPLEMENTATIONS.get(function_name)
    try:
        if fn is None:
            raise ValueError(f"Unknown tool {function_name}")
        tool_input = json.loads(raw_arguments or "{}")
        result = fn(**tool_input)
        return result, {"tool": function_name, "input": tool_input, "output": result}
    except Exception as exc:
        return {"error": str(exc)}, {"tool": function_name, "input": raw_arguments, "error": str(exc)}


def run_agent(
    user_message: str,
    user_context: dict,
    conversation_history: list = None,
    retrieval_sources: list[dict] = None,
    tone: str = "straight",
) -> dict:
    if client is None:
        return {
            "answer": UNCONFIGURED_MESSAGE,
            "tool_trace": [],
            "retrieval_sources": retrieval_sources or [],
            "latency_ms": 0.0,
            "total_tokens": 0,
        }

    messages = _build_messages(user_message, user_context, conversation_history)
    tool_trace = []
    total_tokens = 0
    start_time = time.perf_counter()

    for _ in range(MAX_TOOL_ROUNDS):
        response = _create_completion(messages, tone, stream=False)
        usage = getattr(response, "usage", None)
        if usage is not None:
            total_tokens += getattr(usage, "total_tokens", 0) or 0

        message = response.choices[0].message
        tool_calls = message.tool_calls or []
        if not tool_calls:
            break

        messages.append(message.model_dump(exclude_none=True))
        for tool_call in tool_calls:
            result, trace = _execute_tool(tool_call.function.name, tool_call.function.arguments)
            tool_trace.append(trace)
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": json.dumps(result)})
    else:
        message = None

    answer = (message.content or "") if message is not None else (
        "I couldn't finish that request. Try asking a narrower question."
    )
    return {
        "answer": normalize_indian_currency(answer),
        "tool_trace": tool_trace,
        "retrieval_sources": retrieval_sources or [],
        "latency_ms": round((time.perf_counter() - start_time) * 1000, 2),
        "total_tokens": total_tokens,
    }


def stream_agent(
    user_message: str,
    user_context: dict,
    conversation_history: list = None,
    retrieval_sources: list[dict] = None,
    tone: str = "straight",
) -> Iterator[dict]:
    """Same loop as `run_agent`, but yields events as the answer is produced.

    Events: `sources`, `tool_start`, `tool_result`, `delta`, then one `done`
    (or `error`). The `done` event carries the full, currency-normalised answer
    so the client can replace whatever it assembled from deltas.
    """
    yield {"event": "sources", "data": retrieval_sources or []}

    if client is None:
        yield {"event": "done", "data": {
            "answer": UNCONFIGURED_MESSAGE, "tool_trace": [], "latency_ms": 0.0, "total_tokens": 0,
        }}
        return

    messages = _build_messages(user_message, user_context, conversation_history)
    tool_trace = []
    total_tokens = 0
    start_time = time.perf_counter()
    answer = ""

    try:
        for _ in range(MAX_TOOL_ROUNDS):
            text_parts: list[str] = []
            pending: dict[int, dict] = {}

            for chunk in _create_completion(messages, tone, stream=True):
                usage = getattr(chunk, "usage", None) or getattr(getattr(chunk, "x_groq", None), "usage", None)
                if usage is not None:
                    total_tokens += getattr(usage, "total_tokens", 0) or 0
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    text_parts.append(delta.content)
                    yield {"event": "delta", "data": {"text": delta.content.replace("$", "₹")}}
                for call in delta.tool_calls or []:
                    slot = pending.setdefault(call.index or 0, {"id": "", "name": "", "arguments": ""})
                    slot["id"] = call.id or slot["id"]
                    if call.function:
                        slot["name"] = call.function.name or slot["name"]
                        slot["arguments"] += call.function.arguments or ""

            if not pending:
                answer = "".join(text_parts)
                break

            messages.append({
                "role": "assistant",
                "content": "".join(text_parts) or None,
                "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"]}}
                    for c in pending.values()
                ],
            })
            for call in pending.values():
                yield {"event": "tool_start", "data": {"tool": call["name"]}}
                result, trace = _execute_tool(call["name"], call["arguments"])
                tool_trace.append(trace)
                yield {"event": "tool_result", "data": {"tool": call["name"], "ok": "error" not in trace}}
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
        else:
            answer = "I couldn't finish that request. Try asking a narrower question."
    except Exception as exc:  # surfaced to the client instead of dropping the stream
        yield {"event": "error", "data": {"message": f"The advisor stopped unexpectedly: {exc}"}}
        return

    yield {"event": "done", "data": {
        "answer": normalize_indian_currency(answer),
        "tool_trace": tool_trace,
        "latency_ms": round((time.perf_counter() - start_time) * 1000, 2),
        "total_tokens": total_tokens,
    }}
