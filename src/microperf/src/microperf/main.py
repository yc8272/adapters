#!/usr/bin/env python3
"""CLI: uv run microperf --output-dir datasets/microperf [--split parity]"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from microperf.adapter import SYSTEMS, MicroPerfAdapter
else:
    from .adapter import SYSTEMS, MicroPerfAdapter

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

MICROPERF_REPO_URL = "https://github.com/zyzcjnb/microperf.git"
# Pin the upstream revision used for the adapter / parity runs.
# TODO: replace with the exact commit you validate against.
MICROPERF_COMMIT = "main"
DEFAULT_OUTPUT_DIR = Path("datasets/microperf")


def clone(dest: Path, commit: str) -> Path:
    path = dest / "microperf"
    logger.info("Cloning %s (this repo is large: ~47k files)", MICROPERF_REPO_URL)
    subprocess.run(["git", "clone", MICROPERF_REPO_URL, str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "checkout", commit], check=True)
    return path


def resolve_commit(root: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
        ).stdout.strip()
    except Exception:
        return "unknown"


def main() -> int:
    p = argparse.ArgumentParser(description="Generate Harbor tasks from MicroPerf-Bench")
    p.add_argument("--microperf-root", type=Path, help="Existing microperf checkout (default: clone)")
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--split", choices=["full", "parity"], default="full")
    p.add_argument("--systems", nargs="+", choices=sorted(SYSTEMS), help="Restrict to these upstream systems")
    p.add_argument("--task-ids", nargs="+", help="Task ids (microperf-hotel-c2) or upstream variant names")
    p.add_argument("--limit", type=int, help="Generate at most N tasks")
    p.add_argument("--overwrite", action="store_true", help="Overwrite existing task directories")
    args = p.parse_args()

    tmp = None
    root = args.microperf_root
    if root is None:
        tmp = tempfile.TemporaryDirectory()
        root = clone(Path(tmp.name), MICROPERF_COMMIT)

    try:
        adapter = MicroPerfAdapter(
            root,
            args.output_dir,
            systems=args.systems,
            task_ids=args.task_ids,
            split=args.split,
            limit=args.limit,
            overwrite=args.overwrite,
            upstream_commit=resolve_commit(root),
        )
        written = adapter.run()
        logger.info("Generated %d task(s) in %s", len(written), args.output_dir)
        return 0
    finally:
        if tmp is not None:
            tmp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
