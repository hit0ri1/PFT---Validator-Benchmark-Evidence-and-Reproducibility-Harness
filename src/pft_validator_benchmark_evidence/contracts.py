"""Static contract metadata for the evidence harness."""

from __future__ import annotations

BUNDLE_SCHEMA_FAMILY = "pft.validator_benchmark_evidence_bundle"
BUNDLE_SCHEMA_VERSION = "1.0"
RAW_BENCHMARK_SCHEMA_FAMILY = "pft.validator_benchmark_raw_capture"
METADATA_SCHEMA_VERSION = "1.0"
TOOLKIT_NAME = "pft-validator-benchmark-evidence-harness"

REQUIRED_FILE_ROLES = (
    "raw_benchmark",
    "validator_manifest",
    "collector_version",
    "sample_window",
)

REQUIRED_MANIFEST_FIELDS = {
    "validator_manifest": (
        "schema_family",
        "schema_version",
        "validator_id",
        "network",
        "client",
        "host",
        "config_fingerprint",
    ),
    "collector_version": (
        "schema_family",
        "schema_version",
        "collector_name",
        "collector_version",
        "collection_method",
    ),
    "sample_window": (
        "schema_family",
        "schema_version",
        "window_id",
        "started_at",
        "ended_at",
        "sample_count",
        "cadence_seconds",
    ),
    "raw_benchmark": (
        "schema_family",
        "schema_version",
        "capture_id",
        "source_kind",
        "endpoint",
        "observations",
    ),
}

METRIC_NAMES = (
    "ledger_age_seconds",
    "consensus_converge_time_ms",
    "peer_count",
    "io_latency_ms",
    "load_factor",
)

COMPLETENESS_REASON_CODES = {
    "MISSING_REQUIRED_FILE",
    "FILE_HASH_MISMATCH",
    "MISSING_REQUIRED_FIELD",
    "RAW_BENCHMARK_EMPTY",
    "SUMMARY_REGENERATION_MISMATCH",
}

COMPARABILITY_REASON_CODES = {
    "REFERENCE_CONTEXT_MISSING",
    "VALIDATOR_NETWORK_MISMATCH",
    "VALIDATOR_CLIENT_MISMATCH",
    "ENVIRONMENT_FINGERPRINT_MISMATCH",
    "COLLECTOR_VERSION_MISMATCH",
    "COLLECTOR_NAME_MISMATCH",
    "SAMPLE_WINDOW_STRATEGY_MISMATCH",
}
