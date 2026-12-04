# AI-Powered LinkedIn Content Automation

FinEdge Mumbai course-end project. n8n workflow plus FastAPI AutoGen-style microservice.

Run the FastAPI service and n8n directly on Windows with PowerShell. 

## 1. Introduction

### 1.1 Purpose
System drafts on-brand LinkedIn posts on a schedule. Humans keep oversight through Slack review. Confident posts publish to LinkedIn when live mode is enabled.

### 1.2 Scope
In scope: `/linkedin` endpoint, n8n workflow, Slack dry run, LinkedIn live path, CSV run log. Out of scope: full AutoGen orchestration, multi-tenant brands, production auth.

### 1.3 Abbreviations
| Term | Meaning |
|------|---------|
| API | Application Programming Interface |
| CTA | Call to action |
| LLM | Large language model |

## 2. Architecture

Fig. 1. Workflow data flow.

```mermaid
flowchart LR
  schedule[Schedule Trigger] --> brand[Brand Config]
  manual[Manual Trigger] --> brand
  brand --> http[AutoGen Microservice]
  http -->|success| compose[Compose Final]
  http -->|error| errslack[Slack Error Alert]
  http -->|error| errlog[Log Fields Error]
  compose --> gate{Approval Gate}
  gate -->|live and confident| linkedin[LinkedIn Post]
  gate -->|dry run or low confidence| slack[Slack Review]
  linkedin --> log[Format Log Row]
  slack --> log
  errlog --> log
  log --> file[Append Log File]
```

### 2.1 Microservice agents
Four sequential OpenAI calls run inside one request. Each agent returns JSON.

TABLE I. Agent roles

| Order | Agent | Output |
|-------|-------|--------|
| 1 | Ideation | `ideas` list |
| 2 | Drafting | `draft` text |
| 3 | Hashtags | `hashtags` list |
| 4 | Critic | `confidence` score, reason |

Guardrail: draft containing a forbidden topic caps confidence at 0.30.

### 2.2 n8n nodes

TABLE II. Workflow nodes

| Node | Type | Role |
|------|------|------|
| Schedule Trigger | Schedule | Weekdays 09:00 IST |
| Manual Trigger | Manual | Start an on-demand run from the editor |
| Brand Config | Set | Brand, context, `dryRun`, `minConfidence`, Slack URL |
| AutoGen Microservice | HTTP Request | POST `/linkedin`; retry twice; error output |
| Compose Final | Set | Join draft and hashtags |
| Approval Gate | IF | Confidence at or above minimum AND `dryRun` false |
| LinkedIn Post | LinkedIn | Live publish (true branch) |
| Slack Review | HTTP Request | Webhook message (false branch) |
| Slack Error Alert | HTTP Request | Failure notice |
| Log Fields (3 nodes) | Set | One row per run: route, status |
| Format CSV Row | Set | Escape values and terminate the CSV record |
| Convert Log Row to File | Convert to File | Encode the record as UTF-8 |
| Append Log File | Read/Write Files | Append `linkedin_run_log.csv` |

## 3. Repository Layout

```
microservice/
  main.py
  requirements.txt
  .env.example
  sample_request.json
n8n/
  linkedin_content_workflow.json
docs/
  reflection.md
  screenshots/
README.md
```

## 4. Environment Variables

TABLE III. Microservice configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENAI_API_KEY` | none (required unless mock) | OpenAI credential |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model name |
| `OPENAI_TIMEOUT_SECONDS` | `45` | Per-call timeout |
| `MOCK_LLM` | `false` | Deterministic agents for local smoke tests |

Copy `.env.example` to `.env`. Never commit `.env`. For grader demos without billing, set `MOCK_LLM=true`.

## 5. Windows Setup

Prerequisites are Windows PowerShell, Python 3.13, and Node.js 24 with npm. Run commands from the project root.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
```

The script creates the virtual environment, installs Python dependencies and n8n if needed, and creates the local configuration if it is missing.

Start FastAPI in one PowerShell window. Mock mode lets you test with no credentials.

```powershell
$env:MOCK_LLM = 'true'
.\microservice\.venv\Scripts\python.exe -m uvicorn main:app --app-dir microservice --host 127.0.0.1 --port 8000
```

To use OpenAI, add your key to microservice/.env, remove the PowerShell mock override with Remove-Item Env:MOCK_LLM, and restart FastAPI with MOCK_LLM=false in the env file.

Start n8n in a second PowerShell window.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_n8n.ps1
```

Open http://localhost:5678 and create a local owner account if prompted. The workflow reaches FastAPI at http://127.0.0.1:8000/linkedin. Run `npm.cmd run lint` from the project root to compile the Python sources and validate the workflow JSON.

## 6. Microservice API

### 6.1 Health check
```powershell
curl.exe http://127.0.0.1:8000/health
```
```json
{"status": "ok", "model": "gpt-4o-mini", "openai_key_configured": true}
```

### 6.2 Generate post
```powershell
curl.exe -X POST http://127.0.0.1:8000/linkedin -H "Content-Type: application/json" --data-binary "@microservice/sample_request.json"
```

Expected response shape (values vary per run):
```json
{
  "ideas": ["Idea one", "Idea two", "Idea three"],
  "draft": "Post text with hook, body, soft CTA.",
  "confidence": 0.82,
  "hashtags": ["#Fintech", "#DigitalPayments", "#FraudPrevention"],
  "meta": {
    "model": "gpt-4o-mini",
    "started_at": "2026-11-22T09:00:00+00:00",
    "finished_at": "2026-11-22T09:00:07+00:00",
    "duration_ms": 7000,
    "agents": ["ideation", "drafting", "hashtags", "critic"],
    "critic_reason": "Strong hook, on brand, no compliance risk.",
    "flags": [],
    "meets_threshold": true
  }
}
```

### 6.3 Error responses

TABLE IV. Error contract

| Status | Code | Cause |
|--------|------|-------|
| 400 | `validation_error` | Missing or invalid body field |
| 500 | `config_error` | `OPENAI_API_KEY` unset |
| 500 | `internal_error` | Unexpected failure |
| 502 | `upstream_llm_error` | OpenAI call failed |
| 502 | `upstream_bad_json` | Model returned unusable JSON |

Body format: `{"error": {"code": "...", "message": "...", "details": [...]}}`.

## 7. n8n Configuration

1. Open n8n. Choose **Workflows**, then **Import from File**. Select `n8n/linkedin_content_workflow.json`. Or paste raw JSON onto the canvas.
2. Open **Brand Config**. Set `slackWebhookUrl`. Adjust brand fields. Keep `dryRun` true until LinkedIn works.
3. Create Slack webhook: Slack app, **Incoming Webhooks**, activate, add to channel, copy URL.
4. The Windows launcher initializes the CSV header and grants n8n file access to the project directory. Open the root-level CSV in Excel or import it with `Import-Csv .\linkedin_run_log.csv`.
5. LinkedIn (live mode only): create LinkedIn developer app. Add products *Share on LinkedIn* and *Sign In with LinkedIn using OpenID Connect*. Use the OAuth callback URL shown by n8n when registering the LinkedIn app. On this local setup it is typically `http://localhost:5678/rest/oauth2-credential/callback`. Create n8n LinkedIn OAuth2 credential. Put member ID in **LinkedIn Post** `person`.
6. Set `dryRun` false only after a successful Slack dry run.

## 8. Testing Procedure (Windows)

### 8.1 Microservice

```powershell
.\microservice\.venv\Scripts\python.exe -m pytest -q
```

1. `GET /health` returns `ok` (includes `mock_llm` flag).
2. `POST /linkedin` with `sample_request.json` returns all five fields.
3. Send `{}`. Expect HTTP 400.
4. With `MOCK_LLM=false` and blank API key, expect HTTP 500 `config_error`.
5. Optional helper: `.\microservice\.venv\Scripts\python.exe .\scripts\e2e_dry_run_sim.py` writes gate/log artifacts under `docs/screenshots/`.

### 8.2 Individual nodes
Use **Execute Node** in order: Brand Config, AutoGen Microservice, Compose Final, Approval Gate, Slack Review. Inspect output after each.

### 8.3 Full workflow
Use **Execute Workflow** with the Manual Trigger to run locally. Publish the workflow in n8n to enable the weekday schedule when you are ready.

1. Dry run: `dryRun` true. Expect Slack message and CSV row with route `slack_review`. Delivery failures appear in the status column.
2. Low confidence: set `minConfidence` to 0.99. Expect Slack route.
3. Failure: stop uvicorn. Expect Slack alert and row with route `error`.
4. Live: `dryRun` false, `minConfidence` 0.7. Expect LinkedIn post and route `linkedin_live`.

### 8.4 Threshold tuning
Review the CSV after several runs. Raise `minConfidence` if weak drafts reach LinkedIn. Lower it if good drafts always need review.



## 10. Debugging Notes

TABLE V. Common failures

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| HTTP node `ECONNREFUSED` | Service down or wrong host | Start uvicorn. Check URL. |
| HTTP node timeout | Slow model | Raise node timeout and `OPENAI_TIMEOUT_SECONDS`. |
| 400 from service | Body shape wrong | Compare with `sample_request.json`. |
| 502 `upstream_llm_error` | Bad key, quota, network | Check key and billing. Check the FastAPI PowerShell window. |
| Slack node fails | Placeholder webhook | Set real URL. |
| Gate always goes to Slack | `dryRun` true or low score | Check Compose Final output. |
| CSV not written | File access blocked | See Section 7, step 4. |

## 11. Design Decisions and Trade-offs

See `docs/reflection.md`.

## 12. References

[1] FastAPI documentation, https://fastapi.tiangolo.com
[2] n8n documentation, https://docs.n8n.io
[3] OpenAI API reference, https://platform.openai.com/docs/api-reference
[4] Microsoft AutoGen, https://microsoft.github.io/autogen
[5] Slack Incoming Webhooks, https://api.slack.com/messaging/webhooks
