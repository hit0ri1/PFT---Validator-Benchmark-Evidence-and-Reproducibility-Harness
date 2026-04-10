"""CLI for assembling and auditing benchmark evidence bundles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .bundle import assemble_bundle, downstream_replay, read_json, regenerate_summary_from_raw, verify_bundle, write_json
from .capture import capture_observations


def _print_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, indent=2))


def command_assemble(args: argparse.Namespace) -> int:
    bundle_dir = assemble_bundle(
        bundle_id=args.bundle_id,
        raw_benchmark_path=args.raw_benchmark,
        validator_manifest_path=args.validator_manifest,
        collector_version_path=args.collector_version,
        sample_window_path=args.sample_window,
        output_dir=args.output_dir,
        comparability_reference_path=args.comparability_reference,
        source_label=args.source_label,
    )
    _print_json({"bundle_dir": str(bundle_dir), "bundle_id": args.bundle_id})
    return 0


def command_verify(args: argparse.Namespace) -> int:
    _print_json(verify_bundle(args.bundle_dir))
    return 0


def command_regenerate(args: argparse.Namespace) -> int:
    verification = verify_bundle(args.bundle_dir)
    bundle_manifest = read_json(Path(args.bundle_dir) / "bundle_manifest.json")
    summary = regenerate_summary_from_raw(
        bundle_manifest["metadata_snapshot"]["raw_benchmark"],
        bundle_manifest["metadata_snapshot"]["sample_window"],
    )
    _print_json(
        {
            "bundle_id": bundle_manifest["bundle_id"],
            "verification_status": verification["completeness_status"],
            "comparability_status": verification["comparability"]["status"],
            "normalized_summary": summary,
        }
    )
    return 0


def command_replay(args: argparse.Namespace) -> int:
    _print_json(downstream_replay(args.bundle_dir))
    return 0


def command_observe(args: argparse.Namespace) -> int:
    capture = capture_observations(
        endpoint_url=args.endpoint,
        capture_id=args.capture_id,
        sample_count=args.sample_count,
        cadence_seconds=args.cadence_seconds,
        timeout_seconds=args.timeout_seconds,
    )
    write_json(args.output, capture)
    _print_json({"output": str(Path(args.output)), "capture_id": args.capture_id, "sample_count": args.sample_count})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pft-benchmark-evidence")
    subparsers = parser.add_subparsers(dest="command", required=True)

    assemble_parser = subparsers.add_parser("assemble", help="Assemble a versioned evidence bundle from source files.")
    assemble_parser.add_argument("bundle_id")
    assemble_parser.add_argument("raw_benchmark")
    assemble_parser.add_argument("validator_manifest")
    assemble_parser.add_argument("collector_version")
    assemble_parser.add_argument("sample_window")
    assemble_parser.add_argument("output_dir")
    assemble_parser.add_argument("--comparability-reference")
    assemble_parser.add_argument("--source-label", default="assembled_local")
    assemble_parser.set_defaults(func=command_assemble)

    verify_parser = subparsers.add_parser("verify", help="Verify bundle completeness, hashes, and summary reproducibility.")
    verify_parser.add_argument("bundle_dir")
    verify_parser.set_defaults(func=command_verify)

    regenerate_parser = subparsers.add_parser("regenerate-summary", help="Regenerate the normalized summary from source files.")
    regenerate_parser.add_argument("bundle_dir")
    regenerate_parser.set_defaults(func=command_regenerate)

    replay_parser = subparsers.add_parser("replay", help="Replay a bundle through the downstream harness contract.")
    replay_parser.add_argument("bundle_dir")
    replay_parser.set_defaults(func=command_replay)

    observe_parser = subparsers.add_parser("observe", help="Capture live benchmark observations without mutating the validator.")
    observe_parser.add_argument("endpoint")
    observe_parser.add_argument("capture_id")
    observe_parser.add_argument("output")
    observe_parser.add_argument("--sample-count", type=int, default=3)
    observe_parser.add_argument("--cadence-seconds", type=float, default=1.0)
    observe_parser.add_argument("--timeout-seconds", type=float, default=5.0)
    observe_parser.set_defaults(func=command_observe)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
