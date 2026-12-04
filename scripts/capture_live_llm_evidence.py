"""Run one live LinkedIn generation and save its successful HTTP response."""

import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    os.environ["MOCK_LLM"] = "false"
    sys.path.insert(0, str(ROOT / "microservice"))
    from main import app

    sample = json.loads((ROOT / "microservice" / "sample_request.json").read_text(encoding="utf-8"))
    with TestClient(app) as client:
        health = client.get("/health").json()
        if health["mock_llm"] or not health["openai_key_configured"]:
            print("Live generation requires an OpenAI API key in microservice/.env.", file=sys.stderr)
            return 1
        response = client.post("/linkedin", json=sample)
    if response.status_code != 200:
        code = response.json()["error"]["code"]
        print(f"Live generation failed: HTTP {response.status_code} ({code}).", file=sys.stderr)
        return 1

    result = response.json()
    if result["meta"]["model"] == "mock" or not result["draft"]:
        print("Response did not contain a live draft.", file=sys.stderr)
        return 1
    evidence = ROOT / "docs" / "screenshots" / "live_llm_generation.json"
    evidence.write_text(
        json.dumps(
            {"health": health, "http_status": response.status_code, "request": sample, "response": result},
            indent=2, ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"HTTP 200. Saved live generation evidence to {evidence.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
