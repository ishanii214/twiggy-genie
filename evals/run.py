"""Resumable CLI runner for the 40-intent evaluation set.

Usage:
    python -m evals.run --resume
    python -m evals.run --base-url http://127.0.0.1:8000 --limit 5
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx2

from evals.checks import evaluate_intent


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
            elif etype == "error":
                error_message = str(event.get("message") or "Unknown error")

    checks = evaluate_intent(
        intent,
        trace=trace,
        assistant_text=assistant_text,
        dishes_by_id=dishes_by_id,
    )
    all_passed = error_message is None and all(c.passed for c in checks)
    return {
        "id": intent["id"],
        "text": intent["text"],
        "passed": all_passed,
        "error": error_message,
        "assistant_text": assistant_text,
        "checks": [
            {"name": c.name, "passed": c.passed, "reason": c.reason} for c in checks
        ],
        "tool_calls": [c.get("name") for c in trace],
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
    total = len(rows)
    passed = sum(1 for r in rows if r.get("passed"))
    print(f"Summary: {passed}/{total} intents passed")
    by_check: dict[str, list[bool]] = {}
    for row in rows:
        for check in row.get("checks", []):
            by_check.setdefault(check["name"], []).append(bool(check["passed"]))
    for name in sorted(by_check):
        flags = by_check[name]
        print(f"  {name}: {sum(flags)}/{len(flags)}")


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
