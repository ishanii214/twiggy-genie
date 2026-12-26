"""Resumable CLI runner for the 40-intent evaluation set.

Usage:
    python -m evals.run --resume
    python -m evals.run --base-url http://127.0.0.1:8000 --limit 5
"""

import argparse
import asyncio
import json
import math
import time
from pathlib import Path
from typing import Any

import httpx2

from evals.checks import evaluate_intent

# Reference list prices (USD per 1M input/output tokens) used to estimate cost
# when running on free-tier keys. Update if provider pricing changes.
MODEL_PRICES_PER_M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "qwen/qwen3.8-27b": (0.20, 0.60),
}


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICES_PER_M.get(model, (0.0, 0.0))
    return (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000


def load_dishes(path: Path) -> dict[str, dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return {str(d.get("dish_id") or d.get("id")): d for d in raw}
    return {}


def load_completed_ids(results_path: Path) -> set[int]:
    if not results_path.exists():
        return set()
    done: set[int] = set()
    for line in results_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            done.add(int(row["id"]))
        except (KeyError, ValueError, json.JSONDecodeError):
            continue
    return done


async def run_one(
    client: httpx2.AsyncClient,
    intent: dict[str, Any],
    dishes_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    profile = dict(intent.get("profile") or {})
    # data/intents.json uses "budget", while /api/eval/token expects "default_budget".
    if "budget" in profile:
        profile["default_budget"] = profile.pop("budget")

    token_resp = await client.post("/api/eval/token", json=profile)
    token_resp.raise_for_status()
    token = token_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    session_resp = await client.post("/api/chat/sessions", headers=headers)
    session_resp.raise_for_status()
    session_id = session_resp.json()["id"]

    trace: list[dict[str, Any]] = []
    assistant_text = ""
    error_message = None
    prompt_tokens = 0
    completion_tokens = 0
    provider = ""
    model = ""

    started = time.perf_counter()
    async with client.stream(
        "POST",
        f"/api/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"message": intent["text"]},
        timeout=120.0,
    ) as resp:
        resp.raise_for_status()
        async for line in resp.aiter_lines():
            if not line.startswith("data: "):
                continue
            try:
                event = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            etype = event.get("type")
            if etype == "tool_result":
                trace.append(event)
            elif etype == "message":
                assistant_text = str(event.get("text") or "")
                provider = str(event.get("provider") or provider)
                model = str(event.get("model") or model)
            elif etype == "done":
                prompt_tokens = int(event.get("prompt_tokens") or 0)
                completion_tokens = int(event.get("completion_tokens") or 0)
                provider = str(event.get("provider") or provider)
                model = str(event.get("model") or model)
            elif etype == "error":
                error_message = str(event.get("message") or "Unknown error")
    latency_ms = round((time.perf_counter() - started) * 1000)

    checks = evaluate_intent(
        intent,
        trace=trace,
        assistant_text=assistant_text,
        dishes_by_id=dishes_by_id,
    )
    constraint_violations = sum(1 for c in checks if not c.passed)
    all_passed = error_message is None and constraint_violations == 0
    cost_usd = estimate_cost_usd(model, prompt_tokens, completion_tokens)
    return {
        "id": intent["id"],
        "text": intent["text"],
        "passed": all_passed,
        "error": error_message,
        "assistant_text": assistant_text,
        "checks": [
            {"name": c.name, "passed": c.passed, "reason": c.reason} for c in checks
        ],
        "constraint_violations": constraint_violations,
        "tool_calls": [c.get("name") for c in trace],
        "tool_call_count": len(trace),
        "latency_ms": latency_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "estimated_cost_usd": round(cost_usd, 6),
        "provider": provider,
        "model": model,
    }


def compute_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    if total == 0:
        return {"total": 0}
    passed = sum(1 for r in rows if r.get("passed"))
    violations = sum(
        sum(1 for c in r.get("checks", []) if not c.get("passed")) for r in rows
    )
    tool_counts = [len(r.get("tool_calls", [])) for r in rows]
    latencies = sorted(r["latency_ms"] for r in rows if isinstance(r.get("latency_ms"), (int, float)))
    prompt_tokens = sum(int(r.get("prompt_tokens") or 0) for r in rows)
    completion_tokens = sum(int(r.get("completion_tokens") or 0) for r in rows)
    total_cost = sum(float(r.get("estimated_cost_usd") or 0.0) for r in rows)

    by_check: dict[str, list[bool]] = {}
    for row in rows:
        for check in row.get("checks", []):
            by_check.setdefault(check["name"], []).append(bool(check["passed"]))

    p95_ms = None
    if latencies:
        idx = min(len(latencies) - 1, max(0, math.ceil(0.95 * len(latencies)) - 1))
        p95_ms = latencies[idx]

    return {
        "total": total,
        "passed": passed,
        "success_rate": passed / total,
        "constraint_violations": violations,
        "avg_tool_calls": sum(tool_counts) / total,
        "avg_latency_ms": (sum(latencies) / len(latencies)) if latencies else None,
        "p95_latency_ms": p95_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "estimated_cost_usd": total_cost,
        "by_check": {k: (sum(v), len(v)) for k, v in sorted(by_check.items())},
    }


def summarize(results_path: Path) -> None:
    if not results_path.exists():
        print("No results yet.")
        return
    rows = [
        json.loads(line)
        for line in results_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    stats = compute_summary(rows)
    if stats["total"] == 0:
        print("No results yet.")
        return
    print(f"Summary: {stats['passed']}/{stats['total']} intents passed ({stats['success_rate']*100:.1f}%)")
    print(f"  Constraint violations: {stats['constraint_violations']}")
    print(f"  Avg tool calls/intent: {stats['avg_tool_calls']:.2f}")
    if stats["avg_latency_ms"] is not None:
        print(f"  Latency: avg {stats['avg_latency_ms']:.0f} ms | p95 {stats['p95_latency_ms']:.0f} ms")
    if stats["prompt_tokens"] or stats["completion_tokens"]:
        print(
            f"  Tokens: {stats['prompt_tokens']} in / {stats['completion_tokens']} out "
            f"| est. cost ${stats['estimated_cost_usd']:.4f}"
        )
    for name, (ok, n) in stats["by_check"].items():
        print(f"  {name}: {ok}/{n}")


async def main_async(args: argparse.Namespace) -> int:
    intents_path = Path(args.intents)
    results_path = Path(args.output)
    results_path.parent.mkdir(parents=True, exist_ok=True)

    intents = json.loads(intents_path.read_text(encoding="utf-8"))
    dishes_by_id = load_dishes(Path(args.dishes))
    completed = load_completed_ids(results_path) if args.resume else set()

    if not args.resume and results_path.exists():
        results_path.unlink()

    selected = [
        i
        for i in intents
        if (args.id is None or i["id"] == args.id) and i["id"] not in completed
    ]
    if args.limit is not None:
        selected = selected[: args.limit]

    if not selected:
        print("Nothing to run (all selected intents already completed).")
        summarize(results_path)
        return 0

    async with httpx2.AsyncClient(base_url=args.base_url, timeout=120.0) as client:
        with results_path.open("a", encoding="utf-8") as handle:
            for intent in selected:
                record = await run_one(client, intent, dishes_by_id)
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                status = "PASS" if record["passed"] else "FAIL"
                print(f"[{status}] #{record['id']} {record['text']}")

    summarize(results_path)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie evals")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--intents", default="data/intents.json")
    parser.add_argument("--dishes", default="data/dishes.json")
    parser.add_argument("--output", default="evals/results.jsonl")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--id", type=int, default=None)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
