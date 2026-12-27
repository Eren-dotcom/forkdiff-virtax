"""Trace runner: replay one fixed request trace, record canonical responses."""
import json
import threading
import urllib.request
from pathlib import Path

from .cart import make_server


def load_trace(path):
    trace = json.loads(Path(path).read_text())
    if not isinstance(trace.get("steps"), list) or not trace["steps"]:
        raise ValueError("trace must have a non-empty 'steps' list")
    return trace


def run_trace(base_url, trace):
    """Replay steps against a running service. Returns a JSON-able run record."""
    records = []
    for i, step in enumerate(trace["steps"]):
        body = step.get("body")
        req = urllib.request.Request(
            base_url.rstrip("/") + step["path"],
            method=step["method"],
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                status, payload = resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            status, payload = e.code, json.loads(e.read())
        records.append({
            "step": i, "name": step["name"],
            "request": {"method": step["method"], "path": step["path"], "body": body},
            "response": {"status": status, "body": payload},
        })
    return {"trace": trace["name"], "steps": records}


def run_local(version, trace):
    """Fresh in-process service on an ephemeral port, replay, shut down.

    LOCAL MODE ONLY: proves trace/comparator logic, NOT Virtax forking.
    """
    server = make_server(version)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        return run_trace(f"http://127.0.0.1:{server.server_address[1]}", trace)
    finally:
        server.shutdown()
        server.server_close()
