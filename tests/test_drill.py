"""Self-tests for the toy-service instrumentation (Drill 11)."""

import re
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient


def _fresh_client():
    try:
        from prometheus_client import REGISTRY
        for collector in list(REGISTRY._collector_to_names.keys()):
            try:
                REGISTRY.unregister(collector)
            except Exception:
                pass
    except ImportError:
        pass

    if "app" in sys.modules:
        del sys.modules["app"]

    from app import app as fastapi_app
    return TestClient(fastapi_app)


def test_metrics_endpoint_returns_200_after_traffic():
    """GET /metrics returns 200 after 3 calls to /echo and 2 calls to /sum."""
    client = _fresh_client()
    for _ in range(3):
        client.post("/echo", json={"message": "hello"})
    for _ in range(2):
        client.get("/sum", params={"a": 1, "b": 2})
    resp = client.get("/metrics")
    assert resp.status_code == 200


def test_metrics_body_contains_three_metric_families():
    """The /metrics body contains all three metric names."""
    client = _fresh_client()
    body = client.get("/metrics").text
    for name in ("requests_total", "request_latency_seconds", "inflight_requests"):
        assert name in body, f"'{name}' not found in /metrics"


def test_echo_counter_has_expected_value():
    """After 3 POST /echo calls, requests_total{path="/echo",status="200"} >= 3."""
    client = _fresh_client()
    for _ in range(3):
        client.post("/echo", json={"message": "test"})
    body = client.get("/metrics").text
    pattern = re.compile(
        r'^requests_total\{(?=[^}]*path="/echo")(?=[^}]*status="200")[^}]*\}\s+([0-9.eE+-]+)',
        re.MULTILINE,
    )
    match = pattern.search(body)
    assert match, 'No requests_total{path="/echo",status="200"} line found'
    assert float(match.group(1)) >= 3


def test_x_request_id_header_set_on_every_non_metrics_response():
    """Every non-/metrics response has a non-empty X-Request-ID header."""
    client = _fresh_client()
    resp_echo = client.post("/echo", json={"message": "hi"})
    resp_sum = client.get("/sum", params={"a": 1, "b": 2})
    for resp, label in [(resp_echo, "POST /echo"), (resp_sum, "GET /sum")]:
        header = resp.headers.get("x-request-id") or resp.headers.get("X-Request-ID")
        assert header, f"{label} missing X-Request-ID header"
        assert len(header) > 0