"""Bundle assembly, verification, and replay helpers."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from . import __version__
from .contracts import (
    BUNDLE_SCHEMA_FAMILY,
    BUNDLE_SCHEMA_VERSION,
    COMPLETENESS_REASON_CODES,
    COMPARABILITY_REASON_CODES,
    METRIC_NAMES,
    REQUIRED_FILE_ROLES,
    REQUIRED_MANIFEST_FIELDS,
    TOOLKIT_NAME,
)


class BundleError(RuntimeError):
    """Raised for invalid bundle operations."""


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: str | Path) -> dict[str, object]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: str | Path, payload: dict[str, object] | list[object]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metric_summary(values: list[float]) -> dict[str, float]:
    return {
        "latest": values[-1],
        "min": min(values),
        "max": max(values),
        "mean": round(mean(values), 6),
    }


def regenerate_summary_from_raw(raw_benchmark: dict[str, object], sample_window: dict[str, object]) -> dict[str, object]:
    observations = raw_benchmark.get("observations", [])
    if not isinstance(observations, list) or not observations:
        raise BundleError("Raw benchmark capture has no observations.")

    metric_samples: dict[str, list[float]] = {name: [] for name in METRIC_NAMES}
    for observation in observations:
        metrics = observation.get("metrics", {})
        for metric_name in METRIC_NAMES:
            value = metrics.get(metric_name)
            if value is None:
                raise BundleError(f"Observation is missing metric {metric_name}.")
            metric_samples[metric_name].append(float(value))

    return {
        "schema_family": "pft.validator_benchmark_summary",
        "schema_version": "1.0",
        "generated_at": iso_now(),
        "capture_id": raw_benchmark.get("capture_id"),
        "sample_count": len(observations),
        "sample_window": {
            "window_id": sample_window.get("window_id"),
            "started_at": sample_window.get("started_at"),
            "ended_at": sample_window.get("ended_at"),
            "cadence_seconds": sample_window.get("cadence_seconds"),
        },
        "metrics": {metric_name: _metric_summary(values) for metric_name, values in metric_samples.items()},
    }


def _reference_value(bundle: dict[str, object], path: tuple[str, ...]) -> object:
    current = bundle
    for segment in path:
        if not isinstance(current, dict):
            return None
        current = current.get(segment)
    return current


def evaluate_comparability(bundle_manifest: dict[str, object]) -> dict[str, object]:
    reference = bundle_manifest.get("comparability_reference")
    if not isinstance(reference, dict):
        return {
            "status": "not_evaluated",
            "comparable": False,
            "reason_codes": ["REFERENCE_CONTEXT_MISSING"],
        }

    reasons: list[str] = []
    actual = bundle_manifest.get("metadata_snapshot", {})
    checks = (
        ("validator.network", ("validator_manifest", "network"), "VALIDATOR_NETWORK_MISMATCH"),
        ("validator.client_name", ("validator_manifest", "client", "name"), "VALIDATOR_CLIENT_MISMATCH"),
        ("validator.environment_fingerprint", ("validator_manifest", "host", "environment_fingerprint"), "ENVIRONMENT_FINGERPRINT_MISMATCH"),
        ("collector.collector_name", ("collector_version", "collector_name"), "COLLECTOR_NAME_MISMATCH"),
        ("collector.collector_version", ("collector_version", "collector_version"), "COLLECTOR_VERSION_MISMATCH"),
        ("sample_window.strategy", ("sample_window", "strategy"), "SAMPLE_WINDOW_STRATEGY_MISMATCH"),
    )
    compared_fields: dict[str, dict[str, object]] = {}
    for ref_key, actual_path, reason_code in checks:
        reference_value = _reference_value(reference, tuple(ref_key.split(".")))
        actual_value = _reference_value(actual, actual_path)
        compared_fields[ref_key] = {"reference": reference_value, "actual": actual_value}
        if reference_value != actual_value:
            reasons.append(reason_code)

    return {
        "status": "comparable" if not reasons else "warning",
        "comparable": not reasons,
        "reason_codes": reasons,
        "compared_fields": compared_fields,
    }


def _check_required_fields(role: str, payload: dict[str, object]) -> list[str]:
    missing = []
    for field_name in REQUIRED_MANIFEST_FIELDS[role]:
        if payload.get(field_name) in (None, "", []):
            missing.append(field_name)
    return missing


def assemble_bundle(
    bundle_id: str,
    raw_benchmark_path: str | Path,
    validator_manifest_path: str | Path,
    collector_version_path: str | Path,
    sample_window_path: str | Path,
    output_dir: str | Path,
    comparability_reference_path: str | Path | None = None,
    source_label: str = "assembled_local",
) -> Path:
    output_root = Path(output_dir) / bundle_id
    sources_dir = output_root / "sources"
    output_root.mkdir(parents=True, exist_ok=True)
    sources_dir.mkdir(parents=True, exist_ok=True)

    source_map = {
        "raw_benchmark": Path(raw_benchmark_path),
        "validator_manifest": Path(validator_manifest_path),
        "collector_version": Path(collector_version_path),
        "sample_window": Path(sample_window_path),
    }

    files = []
    payloads = {}
    for role, source_path in source_map.items():
        destination = sources_dir / f"{role}.json"
        shutil.copyfile(source_path, destination)
        payload = read_json(destination)
        payloads[role] = payload
        files.append(
            {
                "role": role,
                "path": str(destination.relative_to(output_root)).replace("\\", "/"),
                "sha256": sha256_file(destination),
                "required": role in REQUIRED_FILE_ROLES,
            }
        )

    normalized_summary = regenerate_summary_from_raw(payloads["raw_benchmark"], payloads["sample_window"])

    bundle_manifest = {
        "schema_family": BUNDLE_SCHEMA_FAMILY,
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "bundle_id": bundle_id,
        "created_at": iso_now(),
        "provenance": {
            "toolkit_name": TOOLKIT_NAME,
            "toolkit_version": __version__,
            "assembly_source": source_label,
            "observational_only": True,
            "mutation_actions_performed": [],
        },
        "files": files,
        "metadata_snapshot": payloads,
        "normalized_summary": normalized_summary,
    }
    if comparability_reference_path:
        bundle_manifest["comparability_reference"] = read_json(comparability_reference_path)

    bundle_manifest["comparability"] = evaluate_comparability(bundle_manifest)
    write_json(output_root / "bundle_manifest.json", bundle_manifest)
    return output_root


def load_bundle(bundle_dir: str | Path) -> tuple[Path, dict[str, object]]:
    root = Path(bundle_dir)
    manifest_path = root / "bundle_manifest.json"
    if not manifest_path.exists():
        raise BundleError(f"Bundle manifest not found: {manifest_path}")
    return root, read_json(manifest_path)


def verify_bundle(bundle_dir: str | Path) -> dict[str, object]:
    root, bundle_manifest = load_bundle(bundle_dir)
    reasons: list[dict[str, object]] = []
    file_entries = bundle_manifest.get("files", [])
    file_by_role = {entry["role"]: entry for entry in file_entries}

    payloads: dict[str, dict[str, object]] = {}
    for role in REQUIRED_FILE_ROLES:
        entry = file_by_role.get(role)
        if not entry:
            reasons.append({"code": "MISSING_REQUIRED_FILE", "role": role})
            continue
        file_path = root / entry["path"]
        if not file_path.exists():
            reasons.append({"code": "MISSING_REQUIRED_FILE", "role": role, "path": entry["path"]})
            continue
        actual_hash = sha256_file(file_path)
        if actual_hash != entry["sha256"]:
            reasons.append({"code": "FILE_HASH_MISMATCH", "role": role, "path": entry["path"]})
            continue
        payload = read_json(file_path)
        payloads[role] = payload
        for missing_field in _check_required_fields(role, payload):
            reasons.append({"code": "MISSING_REQUIRED_FIELD", "role": role, "field": missing_field})

    if "raw_benchmark" in payloads and not payloads["raw_benchmark"].get("observations"):
        reasons.append({"code": "RAW_BENCHMARK_EMPTY", "role": "raw_benchmark"})

    summary = None
    if "raw_benchmark" in payloads and "sample_window" in payloads:
        summary = regenerate_summary_from_raw(payloads["raw_benchmark"], payloads["sample_window"])
        declared_summary = bundle_manifest.get("normalized_summary", {})
        declared_metrics = declared_summary.get("metrics", {})
        regenerated_metrics = summary.get("metrics", {})
        if declared_metrics != regenerated_metrics:
            reasons.append({"code": "SUMMARY_REGENERATION_MISMATCH"})

    comparability = evaluate_comparability(bundle_manifest)
    return {
        "schema_family": "pft.validator_benchmark_bundle_verification",
        "schema_version": "1.0",
        "bundle_id": bundle_manifest.get("bundle_id"),
        "checked_at": iso_now(),
        "completeness_status": "complete" if not reasons else "warning",
        "reason_codes": [entry["code"] for entry in reasons],
        "findings": reasons,
        "comparability": comparability,
        "summary_regenerated": summary is not None,
    }


def downstream_replay(bundle_dir: str | Path) -> dict[str, object]:
    verification = verify_bundle(bundle_dir)
    _, bundle_manifest = load_bundle(bundle_dir)
    regenerated_summary = regenerate_summary_from_raw(
        bundle_manifest["metadata_snapshot"]["raw_benchmark"],
        bundle_manifest["metadata_snapshot"]["sample_window"],
    )
    return {
        "schema_family": "pft.validator_benchmark_replay_result",
        "schema_version": "1.0",
        "bundle_id": bundle_manifest.get("bundle_id"),
        "verification": verification,
        "regenerated_summary": regenerated_summary,
        "downstream_contract": {
            "bundle_manifest_path": "bundle_manifest.json",
            "consumes_sources": [entry["role"] for entry in bundle_manifest.get("files", [])],
        },
    }
