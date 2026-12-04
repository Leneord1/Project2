"""Execute exported n8n nodes and workflow branches in an isolated CLI instance."""

import copy
import csv
import io
import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main


EXPORT = Path(__file__).resolve().parents[1] / "n8n" / "linkedin_content_workflow.json"
LOG_FIELDS = "timestamp route status confidence min_confidence dry_run model draft".split()


@pytest.fixture
def workflow():
    return json.loads(EXPORT.read_text(encoding="utf-8"))


def node(workflow, name):
    return next(entry for entry in workflow["nodes"] if entry["name"] == name)


@pytest.fixture
def run_workflow(tmp_path):
    executable = shutil.which("n8n.cmd" if os.name == "nt" else "n8n")
    if executable is None:
        pytest.skip("Install n8n and put it on PATH to run workflow tests.")
    env = {
        **{key: os.environ[key] for key in (
            "PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "HOME",
            "USERPROFILE", "APPDATA", "LOCALAPPDATA",
        ) if key in os.environ},
        "N8N_USER_FOLDER": str(tmp_path),
        "N8N_RESTRICT_FILE_ACCESS_TO": str(tmp_path),
        "N8N_RUNNERS_ENABLED": "false",
        "N8N_DIAGNOSTICS_ENABLED": "false",
        "N8N_VERSION_NOTIFICATIONS_ENABLED": "false",
    }

    def run(definition):
        path = tmp_path / "workflow.json"
        workflow_id = "linkedin-test"
        path.write_text(json.dumps([{**definition, "id": workflow_id}]), encoding="utf-8")

        def cli(*args):
            result = subprocess.run(
                [executable, *args], cwd=tmp_path, env=env, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=90,
            )
            assert result.returncode == 0, result.stdout + result.stderr
            return result.stdout

        cli("import:workflow", "--input=workflow.json")
        stdout = cli("execute", f"--id={workflow_id}", "--rawOutput")
        # n8n can print startup messages before its raw execution JSON.
        json_start = next((i for i, line in enumerate(stdout.splitlines()) if line.startswith("{")), None)
        assert json_start is not None, stdout
        execution, _ = json.JSONDecoder().raw_decode("\n".join(stdout.splitlines()[json_start:]))
        assert execution["status"] == "success", execution["data"]["resultData"]
        return execution["data"]["resultData"]["runData"]

    return run


def output(run_data, name, branch=0):
    return [item["json"] for item in run_data[name][0]["data"]["main"][branch]]


def isolated(workflow, *names, fixture=None, fixture_name="Fixture Input"):
    """Copy only selected nodes and connect them to a manual trigger and optional input."""
    nodes = [node(workflow, "Manual Trigger")]
    if fixture is not None:
        nodes.append({
            "id": "fixture-input",
            "name": fixture_name,
            "type": "n8n-nodes-base.set",
            "typeVersion": 3.4,
            "position": [100, 0],
            "parameters": {"mode": "raw", "jsonOutput": json.dumps(fixture)},
        })
    nodes.extend(node(workflow, name) for name in names)
    connections = {
        source["name"]: {"main": [[{"node": target["name"], "type": "main", "index": 0}]]}
        for source, target in zip(nodes, nodes[1:])
    }
    return {**workflow, "nodes": nodes, "connections": connections}


def test_brand_config_node(workflow, run_workflow):
    result = run_workflow(isolated(workflow, "Brand Config"))
    config, = output(result, "Brand Config")
    assert config["brandName"] == "FinEdge Mumbai"
    assert "stock tips" in config["forbiddenTopics"]
    assert isinstance(config["forbiddenTopics"], list)
    assert isinstance(config["topicHints"], list)
    assert config["ideaCount"] == 3
    assert config["dryRun"] is True
    assert config["minConfidence"] == 0.7


def test_approval_gate_node_accepts_threshold_equality(workflow, run_workflow):
    draft = {"confidence": 0.7, "minConfidence": 0.7, "dryRun": False}
    result = run_workflow(isolated(workflow, "Approval Gate", fixture=draft))
    assert output(result, "Approval Gate") == [draft]
    assert output(result, "Approval Gate", branch=1) == []


def test_compose_final_node(workflow, run_workflow):
    upstream = {
        "draft": "Payment trends",
        "hashtags": ["#UPI", "#Payments"],
        "ideas": ["UPI growth", "Fraud prevention"],
        "confidence": 0.82,
        "minConfidence": 0.7,
        "dryRun": True,
        "slackWebhookUrl": "http://127.0.0.1/slack",
        "meta": {"model": "mock", "finished_at": "2026-01-01T00:00:00Z"},
    }
    result = run_workflow(isolated(
        workflow, "Compose Final", fixture=upstream, fixture_name="Brand Config",
    ))
    composed, = output(result, "Compose Final")
    assert composed["finalText"] == "Payment trends\n\n#UPI #Payments"
    assert composed["ideasSummary"] == "1. UPI growth\n2. Fraud prevention"
    assert composed["model"] == "mock"
    assert composed["generatedAt"] == upstream["meta"]["finished_at"]
    for field in ("confidence", "minConfidence", "dryRun", "slackWebhookUrl"):
        assert composed[field] == upstream[field]


def test_format_csv_node_preserves_special_characters(workflow, run_workflow):
    values = ["2026-01-01", "slack_review", "ok", 0, 0.7, False, "", 'A "quote",\nnew line']
    draft = dict(zip(LOG_FIELDS, values))
    result = run_workflow(isolated(workflow, "Format CSV Row", fixture=draft))
    row, = output(result, "Format CSV Row")
    assert list(csv.reader(io.StringIO(row["csvRow"]))) == [
        ["2026-01-01", "slack_review", "ok", "0", "0.7", "false", "", draft["draft"]]
    ]


@pytest.fixture
def local_endpoints(monkeypatch):
    monkeypatch.setattr(main, "MOCK_LLM", True)
    requests = []

    with TestClient(main.app) as client:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, body))
                if self.path == "/linkedin":
                    response = client.post("/linkedin", json=body)
                    status, payload = response.status_code, response.json()
                else:
                    status, payload = {
                        "/upstream-error": (503, {"error": "upstream unavailable"}),
                        "/slack": (200, {"ok": True}),
                        "/linkedin-post": (201, {"id": "test-post"}),
                    }.get(self.path, (404, {"error": "unexpected endpoint"}))
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}", requests
            finally:
                server.shutdown()
                thread.join()


@pytest.mark.parametrize(
    "dry_run,threshold,upstream,route",
    [
        (True, 0.7, "/linkedin", "slack_review"),
        (False, 0.99, "/linkedin", "slack_review"),
        (False, 0.7, "/linkedin", "linkedin_live"),
        (True, 0.7, "/upstream-error", "error"),
    ],
    ids=["dry-run", "low-confidence", "linkedin-route", "upstream-error"],
)
def test_end_to_end_workflow(
    workflow, run_workflow, local_endpoints, tmp_path, dry_run, threshold, upstream, route
):
    url, requests = local_endpoints
    config = node(workflow, "Brand Config")["parameters"]["assignments"]["assignments"]
    overrides = {"dryRun": dry_run, "minConfidence": threshold, "slackWebhookUrl": url + "/slack"}
    for assignment in config:
        if assignment["name"] in overrides:
            assignment["value"] = overrides[assignment["name"]]
    node(workflow, "AutoGen Microservice")["parameters"]["url"] = url + upstream

    # Preserve the LinkedIn node's text expression and downstream wiring.
    linkedin = node(workflow, "LinkedIn Post")
    text_expression = linkedin["parameters"]["text"].removeprefix("={{ ").removesuffix(" }}")
    http_node = node(workflow, "Slack Review")
    linkedin["type"] = http_node["type"]
    linkedin["typeVersion"] = http_node["typeVersion"]
    linkedin["parameters"] = copy.deepcopy(http_node["parameters"])
    linkedin["parameters"].update(
        url=url + "/linkedin-post",
        jsonBody="={{ JSON.stringify({ text: " + text_expression + " }) }}",
    )

    log_path = tmp_path / "linkedin_run_log.csv"
    log_path.write_text(",".join(LOG_FIELDS) + "\n", encoding="utf-8")
    result = run_workflow(workflow)
    destination = "/linkedin-post" if route == "linkedin_live" else "/slack"
    attempts = node(workflow, "AutoGen Microservice")["maxTries"] if route == "error" else 1
    assert [path for path, _ in requests] == [upstream] * attempts + [destination]
    request = requests[0][1]
    assert request["brand"]["name"] == "FinEdge Mumbai"
    assert "stock tips" in request["brand"]["forbidden_topics"]
    assert request["options"] == {"idea_count": 3, "min_confidence": threshold}
    with log_path.open(encoding="utf-8", newline="") as log:
        row, = csv.DictReader(log)
    assert row["timestamp"]
    assert row["route"] == route
    assert float(row["min_confidence"]) == threshold
    assert row["dry_run"] == str(dry_run).lower()
    message = requests[-1][1]["text"]
    if route == "error":
        assert "LinkedIn automation failed" in message
        assert "503" in message and "503" in row["status"]
        assert row["confidence"] == row["model"] == row["draft"] == ""
        assert "Compose Final" not in result
    else:
        generated, = output(result, "AutoGen Microservice")
        assert row["draft"] == generated["draft"] + "\n\n" + " ".join(generated["hashtags"])
        assert float(row["confidence"]) == generated["confidence"]
        assert row["model"] == "mock"
        assert row["status"] == "ok"
        if route == "linkedin_live":
            assert message == row["draft"]
        else:
            assert "LinkedIn draft for review" in message
            assert row["draft"] in message
            assert "\n".join(f"{i}. {idea}" for i, idea in enumerate(generated["ideas"], 1)) in message
