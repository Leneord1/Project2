# AI-Powered LinkedIn Content Automation

FinEdge Mumbai course-end project. n8n workflow plus FastAPI AutoGen-style microservice.

Run FastAPI and n8n on an Ubuntu VM. PowerShell launchers are also available for Windows development.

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

## 5. Ubuntu VM Setup

Use Ubuntu 24.04 LTS. Copy or clone the project to the VM, then run these commands from the project root as a user with sudo access.

```bash
bash scripts/install_ubuntu_prerequisites.sh
bash scripts/setup_ubuntu.sh
bash scripts/check_ubuntu_environment.sh
```

The prerequisite installer uses apt for Python, venv support, curl, and build tools. It reuses Node.js 24 and npm if available. Otherwise, it downloads and verifies the official Node.js archive for AMD64 or ARM64 and installs Node.js and npm under `.n8n/node-runtime`.

Setup installs Python dependencies in `microservice/.venv` and pins n8n to 2.48.7 in the project's `.n8n` directory. It creates `microservice/.env` if missing.

The environment check verifies the required commands, Python dependencies, project-local n8n, a readable `microservice/.env`, and write access for the workflow CSV log. Run it as the same VM user that will start n8n.

Start FastAPI in one VM terminal.

```bash
MOCK_LLM=true microservice/.venv/bin/python -m uvicorn main:app \
  --app-dir microservice --host 127.0.0.1 --port 8000
```

For live OpenAI calls, set `OPENAI_API_KEY` and `MOCK_LLM=false` in `microservice/.env`, then restart FastAPI without the inline `MOCK_LLM=true` override.

Start n8n in a second VM terminal.

```bash
bash scripts/start_n8n.sh
```

Open `http://localhost:5678` in a browser inside the VM. For a headless VM, run the following from your workstation, substituting the VM login and address. Then open the same URL on your workstation.

```bash
ssh -N -L 5678:127.0.0.1:5678 vm-user@vm-address
```

Create a local n8n owner account if prompted. The imported workflow calls FastAPI over the VM's loopback interface at `http://127.0.0.1:8000/linkedin`.

### 5.1 Windows development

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

Open http://localhost:5678 and create a local owner account if prompted.

## 6. Microservice API

### 6.1 Health check
```bash
curl -i http://127.0.0.1:8000/health
```
```json
{"status": "ok", "model": "gpt-4o-mini", "openai_key_configured": false, "mock_llm": true}
```

### 6.2 Generate post
```bash
curl -i http://127.0.0.1:8000/linkedin -H "Content-Type: application/json" \
  --data-binary "@microservice/sample_request.json"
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
4. The launcher initializes the CSV header and grants n8n file access to the project directory. Open the root-level `linkedin_run_log.csv` to inspect the run history.
5. LinkedIn (live mode only): create LinkedIn developer app. Add products *Share on LinkedIn* and *Sign In with LinkedIn using OpenID Connect*. Use the OAuth callback URL shown by n8n when registering the LinkedIn app. On this local setup it is typically `http://localhost:5678/rest/oauth2-credential/callback`. Create n8n LinkedIn OAuth2 credential. Put member ID in **LinkedIn Post** `person`.
6. Set `dryRun` false only after a successful Slack dry run.

## 8. Testing Procedure

With the microservice and development dependencies installed and n8n on `PATH`, run the automated n8n tests from the project root.

```bash
python -m pytest -q tests/test_n8n_workflow.py
```

`npm test` runs both the microservice and n8n suites. Pytest skips the n8n suite if the CLI is missing. The tests create a temporary n8n instance, run the FastAPI app in mock mode over a loopback endpoint, and capture delivery requests locally. They require no Slack, LinkedIn, or OpenAI credentials.

On Ubuntu, run both suites with the Python and n8n installed by the setup script.

```bash
bash scripts/check_ubuntu_environment.sh
PATH="$PWD/.n8n/node-runtime/bin:$PWD/.n8n/node_modules/.bin:$PATH" microservice/.venv/bin/python -m pytest -q
```

### 8.1 Microservice

With FastAPI running in mock mode, open a third VM terminal in the project root. The smoke test records the actual curl status codes and response bodies from the VM.

```bash
set -o pipefail
bash scripts/smoke_test_ubuntu.sh | tee docs/screenshots/ubuntu_curl_output.txt
microservice/.venv/bin/python -m pytest -q tests/test_microservice.py
```

1. `GET /health` returns `ok` (includes `mock_llm` flag).
2. `POST /linkedin` with `sample_request.json` returns all five fields.
3. Send `{}`. Expect HTTP 400.
4. With `MOCK_LLM=false` and blank API key, expect HTTP 500 `config_error`.
5. Optional helper: `microservice/.venv/bin/python scripts/e2e_dry_run_sim.py` writes gate/log artifacts under `docs/screenshots/`.

For live LLM evidence, configure a valid `OPENAI_API_KEY` in `microservice/.env` and run `python scripts/capture_live_llm_evidence.py` with the project virtual environment active. It runs the sample request against FastAPI with mock mode disabled and writes `docs/screenshots/live_llm_generation.json` after a successful response. The sample makes real OpenAI calls and can incur API charges.

### 8.2 Individual nodes

Automated node checks cover both triggers, brand configuration, the microservice request, draft formatting, approval routing, Slack review and error messages, route-specific log fields, and CSV formatting and file append. The LinkedIn node is executed without credentials to verify its error output. The LinkedIn delivery route is exercised with a local HTTP receiver.

For interactive inspection, use **Execute Node** in order: Brand Config, AutoGen Microservice, Compose Final, Approval Gate, Slack Review. Inspect output after each.

### 8.3 Full workflow

Automated tests execute the exported workflow from the Manual Trigger through CSV logging. They cover a Slack dry run, low-confidence review, the LinkedIn route with a local delivery stub, and upstream failure with retries and a Slack alert. Each test checks delivery routing and the appended CSV row.

The schedule test checks the exported weekday 9 a.m. Asia/Kolkata configuration, then publishes a temporary copy with a three-second interval. It waits for n8n to record a successful trigger execution and verifies the Slack request and CSV log.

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
| 502 `upstream_llm_error` | Bad key, quota, network | Check key and billing. Check the FastAPI terminal. |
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
