#!/usr/bin/env python3
"""Read-only measurement helper for the 6-step optimization loop.

Supports benchmarking CLI commands (with baseline save/compare & keep-or-revert
verdicts) and profiling Python scripts via cProfile. Pure Python 3.8+ stdlib.
"""

from __future__ import annotations

import argparse
import contextlib
import cProfile
import io
import json
import math
import os
import pstats
import runpy
import shlex
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    """Compute linear-interpolated percentile from a non-empty sorted sequence."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (len(sorted_vals) - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_vals[low]
    weight = rank - low
    return sorted_vals[low] * (1.0 - weight) + sorted_vals[high] * weight


def compute_timing_stats(samples_ms: Sequence[float]) -> Dict[str, Any]:
    """Summarize latency samples in milliseconds."""
    ordered = sorted(samples_ms)
    return {
        "runs": len(ordered),
        "min_ms": round(ordered[0], 3),
        "median_ms": round(statistics.median(ordered), 3),
        "mean_ms": round(statistics.mean(ordered), 3),
        "p95_ms": round(_percentile(ordered, 95.0), 3),
        "max_ms": round(ordered[-1], 3),
    }


def evaluate_comparison(
    baseline_median_ms: float,
    current_median_ms: float,
    min_gain_pct: float = 10.0,
) -> Dict[str, Any]:
    """Compare current median latency against baseline and assign keep/revert verdict."""
    delta_ms = current_median_ms - baseline_median_ms
    if baseline_median_ms > 0.0:
        speedup_pct = ((baseline_median_ms - current_median_ms) / baseline_median_ms) * 100.0
    else:
        speedup_pct = 0.0

    speedup_factor = (
        round(baseline_median_ms / current_median_ms, 3)
        if current_median_ms > 0.0
        else None
    )

    if speedup_pct >= min_gain_pct:
        verdict = "IMPROVED"
        advice = "Gain meets threshold; keep if tests pass and readability remains acceptable."
    elif speedup_pct >= 0.0:
        verdict = "MARGINAL"
        advice = (
            f"Gain below {min_gain_pct:.1f}% threshold; revert if optimization added complexity."
        )
    else:
        verdict = "REGRESSION"
        advice = "Measured latency regressed; revert immediately."

    return {
        "baseline_median_ms": round(baseline_median_ms, 3),
        "current_median_ms": round(current_median_ms, 3),
        "delta_ms": round(delta_ms, 3),
        "speedup_pct": round(speedup_pct, 2),
        "speedup_factor": speedup_factor,
        "min_gain_pct": min_gain_pct,
        "verdict": verdict,
        "advice": advice,
    }


def _split_command(cmd_text: str) -> List[str]:
    """Split a command string cross-platform while preserving Windows backslashes."""
    if os.name == "nt":
        tokens = shlex.split(cmd_text, posix=False)
        return [
            tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'") else tok
            for tok in tokens
        ]
    return shlex.split(cmd_text)


def _run_command_once(cmd_spec: Any, use_shell: bool, cwd: Optional[str]) -> Tuple[float, int, str]:
    """Run target command once and return (elapsed_ms, returncode, stderr)."""
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd_spec,
            shell=use_shell,
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except OSError as exc:
        return 0.0, 127, str(exc)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return elapsed_ms, proc.returncode, proc.stderr


def run_benchmark(args: argparse.Namespace) -> int:
    """Execute warmup + measured runs, optionally saving or comparing baseline."""
    if args.runs < 1 or args.warmup < 0:
        print("Error: --runs must be >= 1 and --warmup must be >= 0.", file=sys.stderr)
        return 2

    cmd_spec: Any = args.cmd if args.shell else _split_command(args.cmd)
    if not cmd_spec:
        print("Error: --cmd cannot be empty.", file=sys.stderr)
        return 2

    for idx in range(args.warmup):
        _, rc, err = _run_command_once(cmd_spec, args.shell, args.cwd)
        if rc != 0:
            print(f"Error: warmup run {idx + 1} failed (exit {rc}): {err.strip()}", file=sys.stderr)
            return 1

    samples_ms: List[float] = []
    for idx in range(args.runs):
        elapsed_ms, rc, err = _run_command_once(cmd_spec, args.shell, args.cwd)
        if rc != 0:
            print(f"Error: measured run {idx + 1} failed (exit {rc}): {err.strip()}", file=sys.stderr)
            return 1
        samples_ms.append(elapsed_ms)

    stats = compute_timing_stats(samples_ms)
    payload: Dict[str, Any] = {
        "command": args.cmd,
        "warmup": args.warmup,
        "stats": stats,
    }

    if args.compare:
        base_path = Path(args.compare)
        if not base_path.is_file():
            print(f"Error: baseline file not found: {base_path}", file=sys.stderr)
            return 2
        base_data = json.loads(base_path.read_text(encoding="utf-8"))
        base_stats = base_data.get("stats", base_data)
        base_median = float(base_stats["median_ms"])
        payload["comparison"] = evaluate_comparison(
            baseline_median_ms=base_median,
            current_median_ms=stats["median_ms"],
            min_gain_pct=args.min_gain_pct,
        )

    if args.save:
        save_path = Path(args.save)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(format_bench_markdown(payload), end="")
    return 0


def format_bench_markdown(payload: Dict[str, Any]) -> str:
    """Render benchmark metrics and optional baseline comparison as Markdown."""
    s = payload["stats"]
    lines: List[str] = [
        "# Benchmark Report",
        "",
        f"- **Command**: `{payload['command']}`",
        f"- **Runs**: {s['runs']} (warmup: {payload['warmup']})",
        "",
        "| Metric | Value (ms) |",
        "| :--- | ---: |",
        f"| Min | {s['min_ms']:.3f} |",
        f"| Median | {s['median_ms']:.3f} |",
        f"| Mean | {s['mean_ms']:.3f} |",
        f"| P95 | {s['p95_ms']:.3f} |",
        f"| Max | {s['max_ms']:.3f} |",
    ]

    cmp_data = payload.get("comparison")
    if cmp_data:
        factor = f"{cmp_data['speedup_factor']}x" if cmp_data["speedup_factor"] is not None else "n/a"
        lines.extend(
            [
                "",
                "## Baseline Comparison",
                "",
                f"- **Verdict**: `{cmp_data['verdict']}` ({cmp_data['advice']})",
                "",
                "| Metric | Before | After | Delta | Speedup |",
                "| :--- | ---: | ---: | ---: | ---: |",
                f"| Median (ms) | {cmp_data['baseline_median_ms']:.3f} | "
                f"{cmp_data['current_median_ms']:.3f} | "
                f"{cmp_data['delta_ms']:+.3f} | "
                f"{cmp_data['speedup_pct']:+.2f}% ({factor}) |",
            ]
        )

    return "\n".join(lines) + "\n"


def _extract_profile_hotspots(
    profiler: cProfile.Profile,
    sort_by: str,
    top: int,
) -> Tuple[float, List[Dict[str, Any]]]:
    """Convert cProfile stats into sorted hotspot entries."""
    ps = pstats.Stats(profiler)
    total_sec = ps.total_tt or 0.0
    total_ms = total_sec * 1000.0

    rows: List[Dict[str, Any]] = []
    for (filename, lineno, func_name), (cc, nc, tt, ct, _callers) in ps.stats.items():
        if (
            filename.endswith("runpy.py")
            or filename == "<frozen runpy>"
            or (filename == "~" and "disable" in func_name)
        ):
            continue
        self_pct = (tt / total_sec * 100.0) if total_sec > 0.0 else 0.0
        cum_pct = (ct / total_sec * 100.0) if total_sec > 0.0 else 0.0
        rows.append(
            {
                "file": filename,
                "line": lineno,
                "function": func_name,
                "calls": nc if nc == cc else f"{nc}/{cc}",
                "tottime_ms": round(tt * 1000.0, 3),
                "self_pct": round(self_pct, 2),
                "cumtime_ms": round(ct * 1000.0, 3),
                "cum_pct": round(cum_pct, 2),
            }
        )

    sort_key = "cumtime_ms" if sort_by == "cumtime" else "tottime_ms"
    rows.sort(key=lambda item: item[sort_key], reverse=True)
    if top > 0:
        rows = rows[:top]
    return round(total_ms, 3), rows


def _execute_python_target(
    script_path: Path,
    script_args: Sequence[str],
    on_before: Optional[Callable[[], None]] = None,
    on_after: Optional[Callable[[], None]] = None,
) -> int:
    """Run a Python script with isolated stdout/argv/sys.path and optional hooks."""
    forwarded = list(script_args)
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]

    saved_argv = sys.argv[:]
    saved_path = sys.path[:]
    exit_code = 0
    retained_ns: Optional[Dict[str, Any]] = None

    try:
        sys.argv = [str(script_path), *forwarded]
        sys.path.insert(0, str(script_path.parent))
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            if on_before is not None:
                on_before()
            try:
                retained_ns = runpy.run_path(str(script_path), run_name="__main__")
            except SystemExit as exc:
                if exc.code not in (None, 0):
                    exit_code = 1
                    print(f"Error: target script exited with status {exc.code}", file=sys.stderr)
            finally:
                if on_after is not None:
                    on_after()
                del retained_ns
    finally:
        sys.argv = saved_argv
        sys.path = saved_path

    return exit_code


def run_py_profile(args: argparse.Namespace) -> int:
    """Profile a Python script via cProfile and report top hotspots."""
    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        print(f"Error: Python script not found: {script_path}", file=sys.stderr)
        return 2

    profiler = cProfile.Profile()
    exit_code = _execute_python_target(
        script_path=script_path,
        script_args=args.script_args,
        on_before=profiler.enable,
        on_after=profiler.disable,
    )
    if exit_code != 0:
        return exit_code

    total_ms, hotspots = _extract_profile_hotspots(profiler, args.sort, args.top)
    payload = {
        "script": str(script_path),
        "sort": args.sort,
        "total_time_ms": total_ms,
        "hotspots": hotspots,
    }

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(format_profile_markdown(payload), end="")
    return 0


def _extract_mem_allocations(
    snapshot: tracemalloc.Snapshot,
    current_bytes: int,
    top: int,
) -> List[Dict[str, Any]]:
    """Extract top live allocation sites from a tracemalloc snapshot."""
    filters: List[tracemalloc.Filter] = [
        tracemalloc.Filter(False, "<frozen *"),
        tracemalloc.Filter(False, "*runpy.py"),
        tracemalloc.Filter(False, str(Path(__file__).resolve())),
    ]
    if tracemalloc.__file__:
        filters.append(tracemalloc.Filter(False, tracemalloc.__file__))

    filtered = snapshot.filter_traces(filters)
    stats = filtered.statistics("lineno")
    if top > 0:
        stats = stats[:top]

    entries: List[Dict[str, Any]] = []
    for stat in stats:
        frame = stat.traceback[0]
        pct = (stat.size / current_bytes * 100.0) if current_bytes > 0 else 0.0
        entries.append(
            {
                "file": frame.filename,
                "line": frame.lineno,
                "size_kb": round(stat.size / 1024.0, 2),
                "count": stat.count,
                "pct_of_current": round(pct, 2),
            }
        )
    return entries


def run_py_mem(args: argparse.Namespace) -> int:
    """Profile a Python script's live and peak memory using tracemalloc."""
    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        print(f"Error: Python script not found: {script_path}", file=sys.stderr)
        return 2

    mem_state: Dict[str, Any] = {}

    def capture_mem() -> None:
        if tracemalloc.is_tracing():
            current_b, peak_b = tracemalloc.get_traced_memory()
            snap = tracemalloc.take_snapshot()
            mem_state["current_b"] = current_b
            mem_state["peak_b"] = peak_b
            mem_state["allocations"] = _extract_mem_allocations(snap, current_b, args.top)
            tracemalloc.stop()

    try:
        exit_code = _execute_python_target(
            script_path=script_path,
            script_args=args.script_args,
            on_before=lambda: tracemalloc.start(5),
            on_after=capture_mem,
        )
    finally:
        if tracemalloc.is_tracing():
            tracemalloc.stop()

    if exit_code != 0:
        return exit_code

    payload = {
        "script": str(script_path),
        "current_kb": round(mem_state.get("current_b", 0) / 1024.0, 2),
        "peak_kb": round(mem_state.get("peak_b", 0) / 1024.0, 2),
        "top_allocations": mem_state.get("allocations", []),
    }

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(format_mem_markdown(payload), end="")
    return 0


def format_mem_markdown(payload: Dict[str, Any]) -> str:
    """Render tracemalloc live/peak memory report as Markdown."""
    lines: List[str] = [
        "# Python Memory Profile (tracemalloc)",
        "",
        f"- **Script**: `{payload['script']}`",
        f"- **Current live retained**: {payload['current_kb']:.2f} KB",
        f"- **Peak allocated**: {payload['peak_kb']:.2f} KB",
        "",
        "| Location | Live Size (KB) | Objects | Share of Current |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for item in payload["top_allocations"]:
        loc = f"{Path(item['file']).name}:{item['line']}"
        lines.append(
            f"| `{loc}` | {item['size_kb']:.2f} | {item['count']} | {item['pct_of_current']:.1f}% |"
        )
    if not payload["top_allocations"]:
        lines.append("| (none) | 0.00 | 0 | 0.0% |")
    return "\n".join(lines) + "\n"


def format_profile_markdown(payload: Dict[str, Any]) -> str:
    """Render cProfile hotspots as a Markdown table."""
    lines: List[str] = [
        "# Python cProfile Hotspots",
        "",
        f"- **Script**: `{payload['script']}`",
        f"- **Total profiled time**: {payload['total_time_ms']:.3f} ms (sorted by `{payload['sort']}`)",
        "",
        "| Function | Location | Calls | Self (ms) | Self % | Cum (ms) | Cum % |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in payload["hotspots"]:
        loc = f"{Path(item['file']).name}:{item['line']}"
        fn = str(item["function"]).replace("|", "\\|")
        lines.append(
            f"| `{fn}` | `{loc}` | {item['calls']} | "
            f"{item['tottime_ms']:.3f} | {item['self_pct']:.1f}% | "
            f"{item['cumtime_ms']:.3f} | {item['cum_pct']:.1f}% |"
        )
    if not payload["hotspots"]:
        lines.append("| (none) | - | 0 | 0.000 | 0.0% | 0.000 | 0.0% |")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser with bench and py-profile subcommands."""
    parser = argparse.ArgumentParser(
        description="Measurement and profiling helper for the 6-step code optimization loop."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    bench = sub.add_parser("bench", help="Benchmark a command and optionally compare against baseline.")
    bench.add_argument("--cmd", required=True, help="Command to execute.")
    bench.add_argument("--runs", type=int, default=5, help="Number of measured runs (default: 5).")
    bench.add_argument("--warmup", type=int, default=1, help="Number of warmup runs (default: 1).")
    bench.add_argument("--cwd", default=None, help="Working directory for the command.")
    bench.add_argument("--shell", action="store_true", help="Run command via shell (for pipelines).")
    bench.add_argument("--save", default=None, help="Save benchmark JSON payload to this path.")
    bench.add_argument("--compare", default=None, help="Compare against a saved baseline JSON file.")
    bench.add_argument(
        "--min-gain-pct",
        type=float,
        default=10.0,
        help="Minimum median speedup %% for IMPROVED verdict (default: 10.0).",
    )
    bench.add_argument("--format", choices=("markdown", "json"), default="markdown")

    py_prof = sub.add_parser("py-profile", help="Profile a Python script using cProfile.")
    py_prof.add_argument("script", help="Path to target Python script.")
    py_prof.add_argument("--top", type=int, default=15, help="Top hotspots to show (default: 15).")
    py_prof.add_argument("--sort", choices=("cumtime", "tottime"), default="cumtime")
    py_prof.add_argument("--format", choices=("markdown", "json"), default="markdown")
    py_prof.add_argument("script_args", nargs="*", help="Arguments after -- for script.")

    py_mem = sub.add_parser("py-mem", help="Profile a Python script's memory via tracemalloc.")
    py_mem.add_argument("script", help="Path to target Python script.")
    py_mem.add_argument("--top", type=int, default=15, help="Top allocation lines to show (default: 15).")
    py_mem.add_argument("--format", choices=("markdown", "json"), default="markdown")
    py_mem.add_argument("script_args", nargs="*", help="Arguments after -- for script.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    forwarded: List[str] = []
    if "--" in raw_args:
        split_idx = raw_args.index("--")
        forwarded = raw_args[split_idx + 1 :]
        raw_args = raw_args[:split_idx]

    parser = build_parser()
    args = parser.parse_args(raw_args)
    if args.subcommand == "bench":
        return run_benchmark(args)
    args.script_args = forwarded + list(args.script_args)
    if args.subcommand == "py-profile":
        return run_py_profile(args)
    return run_py_mem(args)


if __name__ == "__main__":
    sys.exit(main())
