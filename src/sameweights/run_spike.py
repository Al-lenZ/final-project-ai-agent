"""Pilot run: provider x protocol x decoding x model on the same TextCraft tasks.

Tasks are the same in every cell (paired) and the execution order is shuffled so that
time-of-day drift is not confounded with a condition. Finished episodes are skipped on
rerun. Infra and budget stops are retried on rerun.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import random
from pathlib import Path

from dotenv import load_dotenv

from sameweights.agent import Cell, run_episode
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS
from sameweights.textcraft.types import Task, load_tasks

SPIKE_DIR = Path("results/spike")
RETRY_STATUSES = {"infra", "budget"}


def select_tasks(medium: list[Task], hard: list[Task], n_medium: int, n_hard: int, seed: int) -> list[Task]:
    rng = random.Random(seed)
    return rng.sample(medium, n_medium) + rng.sample(hard, n_hard)


def build_jobs(
    providers: list[str], models: list[str], tasks: list[Task], reps: int, seed: int
) -> list[tuple[Cell, Task, int]]:
    jobs = [
        (Cell(p, m, protocol, decoding), task, rep)
        for p, m, protocol, decoding, task, rep in itertools.product(
            providers, models, ["native", "xml"], ["default", "pinned"], tasks, range(reps)
        )
    ]
    random.Random(seed).shuffle(jobs)
    return jobs


def episode_path(root: Path, cell: Cell, task: Task, rep: int) -> Path:
    safe_task = task.id.replace("/", "_")
    return root / "episodes" / cell.key / f"{safe_task}__r{rep}.json"


def already_done(path: Path) -> bool:
    if not path.exists():
        return False
    return json.loads(path.read_text(encoding="utf-8"))["result"]["status"] not in RETRY_STATUSES


async def main_async(args: argparse.Namespace) -> None:
    root = Path(args.out)
    medium = load_tasks("data/textcraft_val.jsonl")
    hard = load_tasks("data/textcraft_val_hard.jsonl")
    tasks = select_tasks(medium, hard, args.n_medium, args.n_hard, args.seed)
    jobs = build_jobs(args.providers, args.models, tasks, args.reps, args.seed)
    print(f"{len(jobs)} episodes over {len(tasks)} tasks: {[t.id for t in tasks]}")
    if args.dry_run:
        return

    missing = [PROVIDERS[p].key_env for p in args.providers if not PROVIDERS[p].api_key]
    if missing:
        raise SystemExit(f"Missing API keys: {missing}. Put them in .env.")

    ledger = BudgetLedger(
        root / "ledger.jsonl", {"sail": args.budget_sail, "fireworks": args.budget_fireworks}
    )
    llms = {p: make_llm(PROVIDERS[p], ledger, args.concurrency) for p in args.providers}
    finished = {"n": 0}

    async def worker(cell: Cell, task: Task, rep: int) -> None:
        path = episode_path(root, cell, task, rep)
        if already_done(path):
            return
        result, messages = await run_episode(llms[cell.provider], task, cell, rep, args.max_tokens)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"result": result.to_dict(), "messages": messages}, ensure_ascii=False),
            encoding="utf-8",
        )
        finished["n"] += 1
        print(
            f"[{finished['n']}] {cell.key} {task.id} r{rep}: {result.status} steps={result.steps} "
            f"${result.cost:.4f} | spent sail=${ledger.spent.get('sail', 0):.3f} "
            f"fireworks=${ledger.spent.get('fireworks', 0):.3f}",
            flush=True,
        )

    await asyncio.gather(*(worker(*job) for job in jobs))


def main() -> None:
    load_dotenv(".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--providers", nargs="+", default=list(PROVIDERS))
    parser.add_argument("--models", nargs="+", default=["deepseek-flash", "glm-flash"])
    parser.add_argument("--n-medium", type=int, default=3)
    parser.add_argument("--n-hard", type=int, default=2)
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--seed", type=int, default=11768)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--budget-sail", type=float, default=3.0)
    parser.add_argument("--budget-fireworks", type=float, default=3.0)
    parser.add_argument("--out", default=str(SPIKE_DIR))
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
