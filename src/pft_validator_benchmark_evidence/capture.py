"""Read-only observational benchmark capture helpers."""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.parse import urlparse

from .contracts import METRIC_NAMES, RAW_BENCHMARK_SCHEMA_FAMILY, METADATA_SCHEMA_VERSION

PROM_METRIC_MAP = {
    "pft_ledger_age_seconds": "ledger_age_seconds",
    "pft_consensus_converge_time_ms": "consensus_converge_time_ms",
    "pft_peer_count": "peer_count",
    "pft_io_latency_ms": "io_latency_ms",
    "pft_load_factor": "load_factor",
}


class CaptureError(RuntimeError):
    """Raised when live metric capture fails."""


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_rpc_request(rpc_url: str, method: str, timeout_seconds: float = 5.0) -> dict[str, object]:
    payload = json.dumps({"method": method, "params": [{}]}).encode("utf-8")
    request = urllib.request.Request(
        rpc_url,
        data=payload,
        headers={
            "User-Agent": "pft-validator-benchmark-evidence/0.1.0",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
    except URLError as exc:
        raise CaptureError(f"Unable to fetch JSON-RPC method {method} from {rpc_url}: {exc.reason}") from exc
    parsed = json.loads(body)
    result = parsed.get("result", {})
    if result.get("status") != "success":
        raise CaptureError(f"JSON-RPC method {method} returned non-success status from {rpc_url}")
    return result


def fetch_json_rpc_metrics(rpc_url: str, timeout_seconds: float = 5.0) -> dict[str, float]:
    server_info = _json_rpc_request(rpc_url, "server_info", timeout_seconds).get("info", {})
    server_state = _json_rpc_request(rpc_url, "server_state", timeout_seconds).get("state", {})

    load_base = float(server_state.get("load_base", 0) or 0)
    load_factor_raw = float(server_state.get("load_factor", 0) or 0)
    if load_base > 0 and load_factor_raw > 0:
        load_factor = load_factor_raw / load_base
    else:
        load_factor = float(server_info.get("load_factor", 0) or 0)

    last_close_state = server_state.get("last_close", {})
    last_close_info = server_info.get("last_close", {})
    converge_time_ms = float(last_close_state.get("converge_time", last_close_info.get("converge_time_s", 0)) or 0)
    if "converge_time" not in last_close_state:
        converge_time_ms *= 1000.0

    return {
        "ledger_age_seconds": float(server_info.get("validated_ledger", {}).get("age", 0) or 0),
        "consensus_converge_time_ms": converge_time_ms,
        "peer_count": float(server_info.get("peers", 0) or 0),
        "io_latency_ms": float(server_info.get("io_latency_ms", 0) or 0),
        "load_factor": load_factor,
    }


def fetch_prometheus_metrics(metrics_url: str, timeout_seconds: float = 5.0) -> dict[str, float]:
    request = urllib.request.Request(metrics_url, headers={"User-Agent": "pft-validator-benchmark-evidence/0.1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
    except URLError as exc:
        raise CaptureError(f"Unable to fetch metrics from {metrics_url}: {exc.reason}") from exc

    captured: dict[str, float] = {}
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) != 2:
            continue
        raw_name, raw_value = parts
        metric_name = raw_name.split("{", 1)[0]
        if metric_name in PROM_METRIC_MAP:
            captured[PROM_METRIC_MAP[metric_name]] = float(raw_value)

    missing = [metric for metric in METRIC_NAMES if metric not in captured]
    if missing:
        raise CaptureError(f"Metrics endpoint {metrics_url} is missing required metrics: {', '.join(missing)}")
    return captured


def fetch_live_metrics(endpoint_url: str, timeout_seconds: float = 5.0) -> dict[str, float]:
    parsed = urlparse(endpoint_url)
    if parsed.path.endswith("/metrics"):
        return fetch_prometheus_metrics(endpoint_url, timeout_seconds)
    return fetch_json_rpc_metrics(endpoint_url, timeout_seconds)


def capture_observations(
    endpoint_url: str,
    capture_id: str,
    sample_count: int,
    cadence_seconds: float,
    timeout_seconds: float,
) -> dict[str, object]:
    observations = []
    started_at = iso_now()
    for index in range(sample_count):
        observations.append(
            {
                "sample_index": index,
                "captured_at": iso_now(),
                "metrics": fetch_live_metrics(endpoint_url, timeout_seconds),
            }
        )
        if index + 1 < sample_count and cadence_seconds > 0:
            time.sleep(cadence_seconds)
    ended_at = iso_now()

    return {
        "schema_family": RAW_BENCHMARK_SCHEMA_FAMILY,
        "schema_version": METADATA_SCHEMA_VERSION,
        "capture_id": capture_id,
        "source_kind": "prometheus" if endpoint_url.endswith("/metrics") else "json_rpc",
        "endpoint": endpoint_url,
        "started_at": started_at,
        "ended_at": ended_at,
        "observations": observations,
    }
