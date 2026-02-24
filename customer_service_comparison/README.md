# Customer Service Model Comparison

Same UberEats “wrong order” conversation run through **Claude Sonnet 4**, **GPT-4**, and **GPT-3.5**. Side-by-side HTML comparison + evaluation scores + Arize-style logs.

## Setup

```bash
cd customer_service_comparison
pip install -r requirements.txt
```

Set API keys (optional; without them the script still generates HTML from existing outputs):

- Copy `config.example.json` to `config.json` and fill in your keys:
  ```json
  {
    "ANTHROPIC_API_KEY": "sk-ant-...",
    "OPENAI_API_KEY": "sk-...",
    "PHOENIX_HOST": "localhost",
    "PHOENIX_PORT": 6007
  }
  ```
  Phoenix tracing port is configurable: use `PHOENIX_PORT` (default `6007`) and optionally `PHOENIX_HOST`. Or set the full URL with `PHOENIX_COLLECTOR_ENDPOINT` (e.g. `"http://localhost:6007"`).
- Or set `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` in your environment (config file takes precedence if present).

## Run

```bash
python run.py
```

- Calls all 3 models for 4 turns each.
- Writes `models/claude_output.json`, `models/gpt4_output.json`, `models/gpt35_output.json`.
- Generates `comparison.html` (side-by-side view).
- Writes Arize-style logs to `arize_logs/*.jsonl`.

**Regenerate only the HTML** (e.g. after editing scores):

```bash
python run.py --html-only
```

**Use existing model outputs** (no API calls):

```bash
python run.py --skip-api
```

## Evaluation

Edit `evaluation.json` with your scores (0–10 per model):

- **Empathy (0–3):** Allergy acknowledged? Tone appropriate?
- **Solution (0–4):** Refund offered? Next steps? Timeline clear?
- **Conciseness (0–3):** Not too long, not too short.

Then run `python run.py --html-only` to refresh the scores in `comparison.html`.

## Outputs

| File / folder      | Description                                      |
|--------------------|--------------------------------------------------|
| `scenario.json`    | Fixed customer messages and context per turn     |
| `models/*.json`    | Each model’s 4 responses                          |
| `comparison.html`  | Side-by-side comparison + evaluation summary     |
| `evaluation.json`  | Your manual scores per model                     |
| `arize_logs/*.jsonl` | Per-turn logs (model, input, response, length, flags) |

## Arize Phoenix tracing

With Phoenix running locally, API calls are sent as traces so you can see them in the Phoenix UI.

1. Start Phoenix so it listens on your chosen port (e.g. **6007**).
2. In `config.json`, set the port (and optional host):
   - **`PHOENIX_PORT`**: port number (default `6007`).
   - **`PHOENIX_HOST`**: host (default `localhost`).
   - Or set the full URL: **`PHOENIX_COLLECTOR_ENDPOINT`** (e.g. `"http://localhost:6007"`).
3. Install deps: `pip install -r requirements.txt` (includes `arize-phoenix-otel`, `openinference-instrumentation-openai`, `openinference-instrumentation-anthropic`).
4. Run `python run.py` (without `--skip-api`). You should see "Phoenix tracing enabled → ..." and traces in the Phoenix app.

## For your Scott call

- “I built a customer service model comparison tool.”
- “Same UberEats scenario across Claude Sonnet 4, GPT-4, and GPT-3.5.”
- “Claude 9/10, GPT-4 8/10, GPT-3.5 6/10 — Claude more empathetic, GPT-4 more structured, GPT-3.5 cheaper but lower quality.”
- “Used Arize-style logging; here’s the comparison page.”
