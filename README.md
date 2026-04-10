# PFT - Validator Benchmark Evidence and Reproducibility Harness

Public Python toolkit for packaging validator benchmark evidence into replayable bundles. It ingests raw benchmark captures plus validator-manifest, collector-version, and sample-window metadata, then emits a versioned evidence bundle with normalized summary metrics, provenance, file hashes, completeness results, and comparability flags. The scope is evidence packaging and reproducibility, not validator orchestration. Live capture is strictly observational.

Install locally:

```bash
python -m pip install -e .
```

## CLI

Assemble a bundle from source files:

```bash
python -m pft_validator_benchmark_evidence.cli assemble \
  demo-complete \
  fixtures/source_inputs/demo_complete/raw_benchmark.json \
  fixtures/source_inputs/demo_complete/validator_manifest.json \
  fixtures/source_inputs/demo_complete/collector_version.json \
  fixtures/source_inputs/demo_complete/sample_window.json \
  fixtures/bundles \
  --comparability-reference fixtures/source_inputs/demo_complete/comparability_reference.json
```

Verify completeness, file hashes, required metadata, and summary reproducibility:

```bash
python -m pft_validator_benchmark_evidence.cli verify fixtures/bundles/demo-complete
```

Regenerate the normalized summary from raw source files:

```bash
python -m pft_validator_benchmark_evidence.cli regenerate-summary fixtures/bundles/demo-complete
```

Replay the shared bundle exactly as a downstream consumer would:

```bash
python -m pft_validator_benchmark_evidence.cli replay fixtures/bundles/demo-complete
```

Capture a live observational raw benchmark with no validator mutation:

```bash
python -m pft_validator_benchmark_evidence.cli observe http://80.209.240.40:5005 live-observation-2026-04-10 outputs/live_raw_benchmark_2026-04-10.json
```

## JSON Contract

### Source inputs

`validator_manifest.json`

```json
{
  "schema_family": "pft.validator_manifest",
  "schema_version": "1.0",
  "validator_id": "validator-testnet-01",
  "network": "postfiat-testnet",
  "client": {
    "name": "postfiatd",
    "version": "3.0.0"
  },
  "host": {
    "environment_fingerprint": "docker:testnet-light:xrpld"
  },
  "config_fingerprint": "sha256:..."
}
```

`collector_version.json`

```json
{
  "schema_family": "pft.collector_version",
  "schema_version": "1.0",
  "collector_name": "pft-observational-rpc-scraper",
  "collector_version": "2026.04.10",
  "collection_method": "json_rpc"
}
```

`sample_window.json`

```json
{
  "schema_family": "pft.sample_window",
  "schema_version": "1.0",
  "window_id": "window-2026-04-10T12:00:00Z",
  "started_at": "2026-04-10T12:00:00+00:00",
  "ended_at": "2026-04-10T12:00:02+00:00",
  "sample_count": 3,
  "cadence_seconds": 1,
  "strategy": "fixed_count"
}
```

`raw_benchmark.json`

```json
{
  "schema_family": "pft.validator_benchmark_raw_capture",
  "schema_version": "1.0",
  "capture_id": "capture-2026-04-10",
  "source_kind": "json_rpc",
  "endpoint": "http://127.0.0.1:5005",
  "observations": [
    {
      "sample_index": 0,
      "captured_at": "2026-04-10T12:00:00+00:00",
      "metrics": {
        "ledger_age_seconds": 0,
        "consensus_converge_time_ms": 2100,
        "peer_count": 18,
        "io_latency_ms": 1,
        "load_factor": 1
      }
    }
  ]
}
```

### Bundle output

Each assembled bundle directory contains:

- `bundle_manifest.json`
- `sources/raw_benchmark.json`
- `sources/validator_manifest.json`
- `sources/collector_version.json`
- `sources/sample_window.json`

`bundle_manifest.json` includes:

- `schema_family`, `schema_version`, `bundle_id`, `created_at`
- `provenance` with toolkit version and the explicit `observational_only` flag
- `files` with per-file `sha256` hashes
- `metadata_snapshot` carrying the normalized input metadata and raw capture
- `normalized_summary` regenerated from the raw source file
- `comparability` with `comparable`, `status`, and explicit reason codes

Completeness warning reason codes:

- `MISSING_REQUIRED_FILE`
- `FILE_HASH_MISMATCH`
- `MISSING_REQUIRED_FIELD`
- `RAW_BENCHMARK_EMPTY`
- `SUMMARY_REGENERATION_MISMATCH`

Comparability reason codes:

- `REFERENCE_CONTEXT_MISSING`
- `VALIDATOR_NETWORK_MISMATCH`
- `VALIDATOR_CLIENT_MISMATCH`
- `ENVIRONMENT_FINGERPRINT_MISMATCH`
- `COLLECTOR_NAME_MISMATCH`
- `COLLECTOR_VERSION_MISMATCH`
- `SAMPLE_WINDOW_STRATEGY_MISMATCH`

## Bundled Cases

Committed demo bundles live in `fixtures/bundles/`:

- `demo-complete`: complete evidence and comparable metadata, expected `completeness_status=complete`
- `demo-incomplete`: missing `config_fingerprint` in the validator manifest, expected completeness warning
- `demo-mismatch`: complete evidence with environment and collector mismatch versus the embedded comparability reference, expected comparability warning

Committed live observational bundle:

- `fixtures/bundles/live-observational-2026-04-10`

Live observational capture details:

- endpoint: `http://80.209.240.40:5005`
- capture window: `2026-04-10T14:32:06+00:00` through `2026-04-10T14:32:12+00:00`
- collection mode: read-only JSON-RPC observation, no restart, shutdown, config mutation, or service interruption
- regenerated summary highlights: `ledger_age_seconds=0`, `consensus_converge_time_ms=2000`, `peer_count=18`, `io_latency_ms=1`, `load_factor=1`

Sample CLI outputs are saved in `outputs/`:

- `demo_complete_verify.json`
- `demo_incomplete_verify.json`
- `demo_mismatch_verify.json`
- `demo_complete_replay.json`
- `live_observational_verify.json`
- `live_observational_regenerate.json`

These files show:

- one complete comparable bundle: `outputs/demo_complete_verify.json`
- one incomplete-evidence warning: `outputs/demo_incomplete_verify.json`
- one environment-or-collector mismatch warning: `outputs/demo_mismatch_verify.json`
- one downstream replay example: `outputs/demo_complete_replay.json`
- one live observational verification plus regenerated summary: `outputs/live_observational_verify.json` and `outputs/live_observational_regenerate.json`

## Downstream Replay Contract

A downstream consumer only needs a bundle directory. The harness entrypoint is:

```bash
python -m pft_validator_benchmark_evidence.cli replay fixtures/bundles/demo-complete
```

The replay result returns the bundle verification object plus the regenerated summary, so the downstream tool consumes the shared bundle without any sidecar state.
