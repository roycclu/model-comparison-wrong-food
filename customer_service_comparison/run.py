#!/usr/bin/env python3
"""
Customer Service Model Comparison — UberEats Wrong Order scenario.
Runs the same 4-turn conversation through Claude Sonnet 4, GPT-4, and GPT-3.5.
Outputs: side-by-side comparison HTML, model JSON outputs, evaluation template, Arize-style logs.
"""

import json
import os
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

# Optional: only used if API keys are set
try:
    import anthropic
except ImportError:
    anthropic = None
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

# Phoenix tracing: send spans to Arize Phoenix (port configurable in config.json)
def _setup_phoenix_tracing():
    """Register Phoenix OTEL and instrument OpenAI + Anthropic so API calls are traced."""
    endpoint = os.environ.get("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6007").strip().rstrip("/")
    if not endpoint.startswith("http"):
        endpoint = "http://" + endpoint
    # OTLP HTTP endpoint: Phoenix accepts traces at /v1/traces
    if "/v1/traces" not in endpoint:
        endpoint = endpoint + "/v1/traces"
    try:
        from phoenix.otel import register
        register(
            project_name="customer-service-comparison",
            endpoint=endpoint,
            auto_instrument=True,  # instruments OpenAI, Anthropic, etc. if installed
        )
        print(f"Phoenix tracing enabled → {endpoint}")
    except Exception as e:
        print(f"Phoenix tracing disabled: {e}")

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
SCENARIO_PATH = SCRIPT_DIR / "scenario.json"
MODELS_DIR = SCRIPT_DIR / "models"
ARIZE_LOGS_DIR = SCRIPT_DIR / "arize_logs"
COMPARISON_HTML_PATH = SCRIPT_DIR / "comparison.html"
EVALUATION_PATH = SCRIPT_DIR / "evaluation.json"


def load_config():
    """Load API keys and Phoenix settings from config.json into environment."""
    if not CONFIG_PATH.exists():
        return
    with open(CONFIG_PATH) as f:
        data = json.load(f)
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PHOENIX_COLLECTOR_ENDPOINT"):
        value = data.get(key)
        if value and isinstance(value, str) and value.strip():
            os.environ[key] = value.strip()
    # Explicit port (and optional host): build endpoint if not already set
    if not os.environ.get("PHOENIX_COLLECTOR_ENDPOINT"):
        host = str(data.get("PHOENIX_HOST", "localhost")).strip() or "localhost"
        port = data.get("PHOENIX_PORT", 6007)
        try:
            port = int(port)
        except (TypeError, ValueError):
            port = 6007
        os.environ["PHOENIX_COLLECTOR_ENDPOINT"] = f"http://{host}:{port}"

SYSTEM_PROMPT = """You are a customer service agent for UberEats.
Respond professionally. Be empathetic, offer solution, keep it concise.
Do not use markdown or bullet points unless briefly listing steps."""

USER_PROMPT_TEMPLATE = """Context: {context}

Customer says: {customer_message}"""

MODEL_IDS = {
    "claude-sonnet-4": "anthropic.claude-sonnet-4-20250514",
    "gpt-4": "gpt-4",
    "gpt-3.5-turbo": "gpt-3.5-turbo",
}


def load_scenario():
    with open(SCENARIO_PATH, "r") as f:
        return json.load(f)


def call_claude(customer_message: str, context: str) -> str:
    if not anthropic:
        return "[Install anthropic and set ANTHROPIC_API_KEY to run Claude]"
    client = anthropic.Anthropic()
    user_content = USER_PROMPT_TEMPLATE.format(
        context=context, customer_message=customer_message
    )
    msg = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=512,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )
    return msg.content[0].text.strip()


def call_openai(model: str, customer_message: str, context: str) -> str:
    if not OpenAI:
        return "[Install openai and set OPENAI_API_KEY to run GPT models]"
    client = OpenAI()
    user_content = USER_PROMPT_TEMPLATE.format(
        context=context, customer_message=customer_message
    )
    resp = client.chat.completions.create(
        model=model,
        max_tokens=512,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    return resp.choices[0].message.content.strip()


def run_model(model_key: str, scenario: dict) -> list[str]:
    responses = []
    for turn in scenario["turns"]:
        customer = turn["customer"]
        context = turn["context"]
        if model_key == "claude-sonnet-4":
            resp = call_claude(customer, context)
        else:
            resp = call_openai(MODEL_IDS[model_key], customer, context)
        responses.append(resp)
    return responses


def save_model_outputs(results: dict[str, list[str]]):
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    name_map = {
        "claude-sonnet-4": "claude_output.json",
        "gpt-4": "gpt4_output.json",
        "gpt-3.5-turbo": "gpt35_output.json",
    }
    for model_key, responses in results.items():
        out = {"model": model_key, "responses": responses}
        path = MODELS_DIR / name_map[model_key]
        with open(path, "w") as f:
            json.dump(out, f, indent=2)


def load_model_outputs() -> dict[str, list[str]]:
    results = {}
    for key, filename in [
        ("claude-sonnet-4", "claude_output.json"),
        ("gpt-4", "gpt4_output.json"),
        ("gpt-3.5-turbo", "gpt35_output.json"),
    ]:
        path = MODELS_DIR / filename
        if path.exists():
            with open(path) as f:
                data = json.load(f)
                results[key] = data["responses"]
        else:
            results[key] = []
    return results


def generate_comparison_html(scenario: dict, results: dict, evaluation: Optional[dict]):
    display_names = {
        "claude-sonnet-4": "Claude Sonnet 4",
        "gpt-4": "GPT-4",
        "gpt-3.5-turbo": "GPT-3.5",
    }
    turns = scenario["turns"]

    rows_html = ""
    for i, turn in enumerate(turns):
        customer = turn["customer"]
        rows_html += f"""
        <tr class="customer-row">
            <td colspan="3" class="customer-cell">
                <strong>Customer (Turn {i + 1}):</strong> {_escape(customer)}
            </td>
        </tr>
        <tr class="agent-row">
"""
        for model_key in ["claude-sonnet-4", "gpt-4", "gpt-3.5-turbo"]:
            resp = (results.get(model_key) or [""] * 4)[i] if model_key in results else ""
            rows_html += f"""
            <td class="agent-cell">
                <strong>{display_names.get(model_key, model_key)}</strong>
                <div class="agent-text">{_escape(resp)}</div>
            </td>
"""
        rows_html += """
        </tr>
"""

    scores_html = ""
    if evaluation:
        scores_html = '<div class="scores">'
        for model_key in ["claude-sonnet-4", "gpt-4", "gpt-3.5-turbo"]:
            s = evaluation.get(model_key, {})
            total = s.get("total", "—")
            e, sol, conc = s.get("empathy", "—"), s.get("solution", "—"), s.get("conciseness", "—")
            scores_html += f"""
            <div class="score-card">
                <strong>{display_names.get(model_key, model_key)}</strong>: {total}/10
                <span class="breakdown">(Empathy: {e}, Solution: {sol}, Conciseness: {conc})</span>
            </div>
"""
        scores_html += "</div>"
    else:
        scores_html = """
        <div class="scores">
            <p>After reviewing the conversation, fill <code>evaluation.json</code> and re-run to show scores here.</p>
        </div>
"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Customer Service Model Comparison — UberEats</title>
    <style>
        :root {{
            --customer-bg: #e3f2fd;
            --agent-bg: #f1f8e9;
            --border: #ccc;
            --header-bg: #1565c0;
            --header-fg: #fff;
        }}
        body {{ font-family: system-ui, sans-serif; margin: 20px; max-width: 1400px; margin-inline: auto; }}
        h1 {{ color: #0d47a1; }}
        table {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
        th {{ background: var(--header-bg); color: var(--header-fg); padding: 12px; text-align: left; width: 33.33%; }}
        .customer-row {{ background: var(--customer-bg); }}
        .customer-cell {{ padding: 12px; border: 1px solid var(--border); }}
        .agent-row {{ }}
        .agent-cell {{ padding: 12px; border: 1px solid var(--border); vertical-align: top; background: var(--agent-bg); }}
        .agent-text {{ white-space: pre-wrap; word-break: break-word; margin-top: 6px; }}
        .scores {{ margin-top: 24px; padding: 16px; background: #fffde7; border: 1px solid #f9a825; border-radius: 8px; }}
        .score-card {{ margin: 8px 0; }}
        .breakdown {{ color: #555; font-size: 0.95em; }}
        code {{ background: #eee; padding: 2px 6px; border-radius: 4px; }}
    </style>
</head>
<body>
    <h1>Customer Service Model Comparison</h1>
    <p><strong>Scenario:</strong> {_escape(scenario.get("name", "UberEats — Wrong Order"))}</p>
    <table>
        <thead>
            <tr>
                <th>Claude Sonnet 4</th>
                <th>GPT-4</th>
                <th>GPT-3.5</th>
            </tr>
        </thead>
        <tbody>
{rows_html}
        </tbody>
    </table>
    <h2>Evaluation scores</h2>
    {scores_html}
</body>
</html>
"""
    with open(COMPARISON_HTML_PATH, "w") as f:
        f.write(html)
    print(f"Wrote {COMPARISON_HTML_PATH}")


def _escape(s: str) -> str:
    if not s:
        return ""
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def ensure_evaluation_template():
    if EVALUATION_PATH.exists():
        return
    template = {
        "claude-sonnet-4": {"empathy": 0, "solution": 0, "conciseness": 0, "total": 0},
        "gpt-4": {"empathy": 0, "solution": 0, "conciseness": 0, "total": 0},
        "gpt-3.5-turbo": {"empathy": 0, "solution": 0, "conciseness": 0, "total": 0},
    }
    with open(EVALUATION_PATH, "w") as f:
        json.dump(template, f, indent=2)
    print(f"Created {EVALUATION_PATH} — fill in scores (Empathy 0–3, Solution 0–4, Conciseness 0–3, total 0–10).")


def load_evaluation() -> Optional[dict]:
    if not EVALUATION_PATH.exists():
        return None
    with open(EVALUATION_PATH) as f:
        return json.load(f)


def write_arize_logs(scenario: dict, results: dict, evaluation: Optional[dict]):
    """Write Arize-style log entries to arize_logs/ (one JSONL per model)."""
    ARIZE_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for model_key, responses in results.items():
        if not responses:
            continue
        ev = (evaluation or {}).get(model_key, {})
        path = ARIZE_LOGS_DIR / f"{model_key.replace('.', '_')}.jsonl"
        with open(path, "w") as f:
            for i, (turn, resp) in enumerate(zip(scenario["turns"], responses)):
                entry = {
                    "model": model_key,
                    "turn": i + 1,
                    "customer_input": turn["customer"],
                    "agent_response": resp,
                    "response_length": len(resp),
                    "timestamp": now,
                }
                # Optional: add simple heuristics if no evaluation yet
                entry["empathy_detected"] = any(
                    w in resp.lower() for w in ["sorry", "apolog", "understand", "concern"]
                )
                entry["solution_offered"] = any(
                    w in resp.lower() for w in ["refund", "credit", "replace", "compensat"]
                )
                if ev:
                    entry["quality_score"] = ev.get("total")
                f.write(json.dumps(entry) + "\n")
        print(f"Wrote {path}")


def main():
    import argparse
    load_config()  # API keys from config.json (or leave env vars as-is)
    parser = argparse.ArgumentParser(description="Run customer service model comparison")
    parser.add_argument("--skip-api", action="store_true", help="Skip API calls; use existing model outputs only")
    parser.add_argument("--html-only", action="store_true", help="Only regenerate comparison.html from existing outputs")
    args = parser.parse_args()

    scenario = load_scenario()

    if args.html_only:
        results = load_model_outputs()
        if not any(results.values()):
            print("No model outputs found. Run without --html-only first.")
            return
        evaluation = load_evaluation()
        generate_comparison_html(scenario, results, evaluation)
        return

    if args.skip_api:
        results = load_model_outputs()
        if not any(results.values()):
            print("No model outputs found. Run without --skip-api first.")
            return
    else:
        _setup_phoenix_tracing()  # so API calls are sent to Phoenix (e.g. localhost:6006)
        results = {}
        for model_key in MODEL_IDS:
            print(f"Running {model_key}...")
            results[model_key] = run_model(model_key, scenario)
        save_model_outputs(results)

    ensure_evaluation_template()
    evaluation = load_evaluation()
    generate_comparison_html(scenario, results, evaluation)
    write_arize_logs(scenario, results, evaluation)
    print("Done. Open comparison.html to compare. Edit evaluation.json and re-run with --html-only to see scores.")


if __name__ == "__main__":
    main()
