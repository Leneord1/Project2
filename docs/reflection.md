# Reflection: LinkedIn Content Automation

## 1. Design Decisions

**Sequential agents.** Four prompts run in one request, with a separate role for each prompt. This keeps the Windows deployment simple and skips agent debate and tool use.

**Critic agent owns confidence.** Separate scoring avoids self-grading bias. Temperature is low for stable scores.

**Deterministic forbidden-topic check.** Code scans the draft after the critic runs. Matches cap confidence at 0.30. A model alone could miss a banned topic.

**JSON mode for every agent.** Structured output keeps parsing simple. Service validates each reply and returns 502 on bad JSON.

**Dry run by default.** `dryRun` starts true. No post reaches LinkedIn until a human flips the flag.

**Approval Gate logic.** Live posting needs both confidence at or above threshold and `dryRun` false. Everything else goes to Slack.

**CSV log.** No external credentials needed. Every route writes one row, including errors.

**Windows runtime.** Node.js, n8n, and FastAPI run directly on Windows. The HTTP node targets `http://127.0.0.1:8000/linkedin`.

## 2. Challenges

- LLM output shape varies. Validation and clamping handle it.
- Confidence scores drift by model and prompt. Threshold needs tuning from logged runs.
- LinkedIn OAuth needs developer app approval. Live path stays prepared but untested until credentials exist.
- Set node cannot avoid expressions entirely. Hashtag join uses one small expression.
- Slack requires a configured incoming webhook. Local validation used a loopback HTTP receiver.

## 3. Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| `gpt-4o-mini` | Low cost, fast | Lower writing quality |
| Sequential calls | Simple, debuggable | Four round trips, slower |
| Slack webhook | Easy setup | No interactive approve button |
| CSV log | Zero setup | No querying, no concurrency safety |
| No service auth | Faster build | Must stay on private network |

## 4. Windows validation

- The Windows virtual environment passed all four API tests, covering health, request validation, mock response structure, and the forbidden-topic confidence cap.
- HTTP smoke checks captured `/health` and `/linkedin` responses with deterministic mock output.
- The n8n CSV converter emitted a BOM per record and omitted the trailing line break. The workflow now escapes CSV fields and writes each record as UTF-8 text terminated by CRLF.
- See [Windows run evidence](screenshots/README.md) for the workflow executions and screenshots.
