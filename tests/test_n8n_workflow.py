"""Execute exported n8n nodes and workflow branches in an isolated CLI instance."""

import copy
import csv
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main


EXPORT = Path(__file__).resolve().parents[1] / "n8n" / "linkedin_content_workflow.json"
LOG_FIELDS = "timestamp route status confidence min_confidence dry_run model draft".split()
WORKFLOW_ID = "linkedin-test"


@pytest.fixture
def workflow():
    return json.loads(EXPORT.read_text(encoding="utf-8"))


def node(workflow, name):
    return next(entry for entry in workflow["nodes"] if entry["name"] == name)


@pytest.fixture
def n8n_cli(tmp_path):
    executable = shutil.which("n8n.cmd" if os.name == "nt" else "n8n")
    if executable is None:
        pytest.skip("Install n8n and put it on PATH to run workflow tests.")
    with socket.create_server(("127.0.0.1", 0)) as broker_socket:
        broker_port = broker_socket.getsockname()[1]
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
        "N8N_LISTEN_ADDRESS": "127.0.0.1",
        "N8N_PORT": "0",
        "N8N_RUNNERS_BROKER_PORT": str(broker_port),
    }

    def cli(*args):
        result = subprocess.run(
            [executable, *args], cwd=tmp_path, env=env, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=90,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def import_workflow(definition):
        path = tmp_path / "workflow.json"
        path.write_text(json.dumps([{**definition, "id": WORKFLOW_ID}]), encoding="utf-8")
        cli("import:workflow", "--input=workflow.json")

    return executable, env, cli, import_workflow


@pytest.fixture
def run_workflow(n8n_cli):
    _, _, cli, import_workflow = n8n_cli

    def run(definition):
        import_workflow(definition)
        stdout = cli("execute", f"--id={WORKFLOW_ID}", "--rawOutput")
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


def configure_local_endpoints(workflow, url, upstream="/linkedin", dry_run=True, threshold=0.7):
    config = node(workflow, "Brand Config")["parameters"]["assignments"]["assignments"]
    overrides = {"dryRun": dry_run, "minConfidence": threshold, "slackWebhookUrl": url + "/slack"}
    for assignment in config:
        if assignment["name"] in overrides:
            assignment["value"] = overrides[assignment["name"]]
    node(workflow, "AutoGen Microservice")["parameters"]["url"] = url + upstream


def stub_linkedin_delivery(workflow, url):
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


def test_manual_trigger_node(workflow, run_workflow):
    result = run_workflow(isolated(workflow))
    assert output(result, "Manual Trigger") == [{}]


def test_microservice_node(workflow, run_workflow, local_endpoints):
    url, requests = local_endpoints
    configure_local_endpoints(workflow, url)
    result = run_workflow(isolated(workflow, "Brand Config", "AutoGen Microservice"))
    generated, = output(result, "AutoGen Microservice")
    assert [path for path, _ in requests] == ["/linkedin"]
    assert requests[0][1]["brand"]["name"] == "FinEdge Mumbai"
    assert generated["draft"] and generated["hashtags"]
    assert generated["meta"]["model"] == "mock"


def test_slack_review_node(workflow, run_workflow, local_endpoints):
    url, requests = local_endpoints
    result = run_workflow(isolated(workflow, "Slack Review", fixture={
        "slackWebhookUrl": url + "/slack", "confidence": 0.82, "minConfidence": 0.7,
        "dryRun": True, "finalText": "Review this draft", "ideasSummary": "1. UPI growth",
    }))
    assert output(result, "Slack Review") == [{"ok": True}]
    assert requests == [("/slack", {"text": (
        ":memo: *LinkedIn draft for review*\nConfidence: 0.82 (min 0.7) | Dry run: true"
        "\n\nReview this draft\n\n*Ideas considered*\n1. UPI growth"
    )})]


def test_slack_error_alert_node(workflow, run_workflow, local_endpoints):
    url, requests = local_endpoints
    result = run_workflow(isolated(workflow, "Slack Error Alert", fixture_name="Brand Config", fixture={
        "slackWebhookUrl": url + "/slack", "error": {"status": 503},
    }))
    assert output(result, "Slack Error Alert") == [{"ok": True}]
    assert requests == [("/slack", {
        "text": ':rotating_light: *LinkedIn automation failed*\n{"status":503}',
    })]


def test_linkedin_node_without_credentials(workflow, run_workflow):
    result = run_workflow(isolated(workflow, "LinkedIn Post", fixture={"finalText": "Draft"}))
    failed, = output(result, "LinkedIn Post")
    assert "credential" in json.dumps(failed["error"]).lower()


@pytest.mark.parametrize("name,source,route,status", [
    ("Log Fields LinkedIn", "Compose Final", "linkedin_live", "ok"),
    ("Log Fields Slack", "Compose Final", "slack_review", "ok"),
    ("Log Fields Error", "Brand Config", "error", '{"status":503}'),
])
def test_log_fields_nodes(workflow, run_workflow, name, source, route, status):
    data = {"minConfidence": 0.7, "dryRun": True}
    if route == "error":
        data["error"] = {"status": 503}
    else:
        data.update(confidence=0.82, model="mock", finalText="Draft")
    result = run_workflow(isolated(workflow, name, fixture=data, fixture_name=source))
    row, = output(result, name)
    assert set(row) == set(LOG_FIELDS)
    assert row["timestamp"]
    assert row["route"] == route
    assert row["status"] == status
    assert row["min_confidence"] == data["minConfidence"]
    assert row["dry_run"] is True
    assert row["confidence"] == data.get("confidence", "")
    assert row["model"] == data.get("model", "")
    assert row["draft"] == data.get("finalText", "")


def test_csv_file_nodes(workflow, run_workflow, tmp_path):
    existing = b'"existing row"\r\n'
    row = '"test row"\r\n'
    path = tmp_path / "linkedin_run_log.csv"
    path.write_bytes(existing)
    result = run_workflow(isolated(
        workflow, "Convert Log Row to File", "Append Log File", fixture={"csvRow": row},
    ))
    binary, = result["Convert Log Row to File"][0]["data"]["main"][0]
    assert binary["binary"]["data"]["fileName"] == path.name
    assert "Append Log File" in result
    assert path.read_bytes() == existing + row.encode()


def test_schedule_trigger_runs_published_workflow(workflow, n8n_cli, local_endpoints, tmp_path):
    url, requests = local_endpoints
    configure_local_endpoints(workflow, url)
    # n8n validates every node's credentials when publishing, including inactive branches.
    stub_linkedin_delivery(workflow, url)
    trigger = node(workflow, "Schedule Trigger")
    schedule = trigger["parameters"]["rule"]["interval"][0]
    assert schedule == {"field": "cronExpression", "expression": "0 9 * * 1-5"}
    assert workflow["settings"]["timezone"] == "Asia/Kolkata"
    schedule["expression"] = "*/3 * * * * *"

    executable, env, cli, import_workflow = n8n_cli
    import_workflow(workflow)
    cli("publish:workflow", f"--id={WORKFLOW_ID}")
    log_path = tmp_path / "linkedin_run_log.csv"
    log_path.write_text(",".join(LOG_FIELDS) + "\n", encoding="utf-8")
    server_log = tmp_path / "scheduler.log"
    command = [executable, "start"]
    if os.name == "nt":
        # Launch Node directly so the process handle belongs to n8n, not its cmd shim.
        shim_dir = Path(executable).parent
        modules = shim_dir.parent if shim_dir.name == ".bin" else shim_dir / "node_modules"
        command = ["node", str(modules / "n8n" / "bin" / "n8n"), "start"]
    with server_log.open("wb") as output_file:
        process = subprocess.Popen(
            command, cwd=tmp_path, env=env, stdout=output_file,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 90
            db_path = tmp_path / ".n8n" / "database.sqlite"
            with closing(sqlite3.connect(db_path)) as db:
                while time.monotonic() < deadline and process.poll() is None:
                    execution = db.execute(
                        'SELECT mode, status FROM execution_entity WHERE "workflowId" = ? AND status = ?',
                        (WORKFLOW_ID, "success"),
                    ).fetchone()
                    if execution:
                        break
                    time.sleep(0.25)
                else:
                    pytest.fail(server_log.read_text(encoding="utf-8", errors="replace"))
            assert execution == ("trigger", "success")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    assert [path for path, _ in requests[:2]] == ["/linkedin", "/slack"]
    with log_path.open(encoding="utf-8", newline="") as log:
        row = next(csv.DictReader(log))
    assert row["route"] == "slack_review"
    assert row["status"] == "ok"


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
    configure_local_endpoints(workflow, url, upstream, dry_run, threshold)

    # Preserve the LinkedIn node's text expression and downstream wiring.
    stub_linkedin_delivery(workflow, url)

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
