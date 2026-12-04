"""Summarize probes and pilot episodes into results/spike/report.md with go/no-go checks."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

# Episode counts per provider in the main plan, used to project the budget.
MAIN_PLAN = {"deepseek-flash": 800, "glm-flash": 800}
MODEL_FAILURE_STATUSES = {"success", "failed", "out_of_steps", "env_exception"}


def load_episodes(root: Path) -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))["result"]
        for path in sorted((root / "episodes").glob("*/*.json"))
    ]


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def summarize(episodes: list[dict]) -> dict:
    valid = [e for e in episodes if e["status"] in MODEL_FAILURE_STATUSES]
    turns = sum(e["llm_calls"] for e in valid)
    return {
        "n": len(episodes),
        "infra": sum(e["status"] == "infra" for e in episodes),
        "budget": sum(e["status"] == "budget" for e in episodes),
        "success": mean([float(e["status"] == "success") for e in valid]),
        "steps": mean([e["steps"] for e in valid]),
        "invalid_per_turn": (
            sum(e["no_tool_call"] + e["malformed_native"] for e in valid) / turns if turns else 0.0
        ),
        "rejected_per_turn": sum(e["env_rejected"] for e in valid) / turns if turns else 0.0,
        "cache_share": (
            sum(e["cached_tokens"] for e in valid) / max(1, sum(e["input_tokens"] for e in valid))
        ),
        "cost": mean([e["cost"] for e in valid]),
        "latency": mean([e["latency_s"] / max(1, e["llm_calls"]) for e in valid]),
    }


def checks(probes: dict, episodes: list[dict]) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    sail, fireworks = probes.get("sail", {}), probes.get("fireworks", {})

    def reachable(section: dict) -> set[str]:
        return {
            model
            for model, data in section.get("models", {}).items()
            if data.get("ping", {}).get("ok")
        }

    paired = sorted(reachable(sail) & reachable(fireworks))
    probed = bool(sail.get("models")) and bool(fireworks.get("models"))
    rows.append((
        "G1 at least 2 model pairs reachable on both",
        "PENDING" if not probed else ("PASS" if len(paired) >= 2 else "FAIL"),
        ", ".join(paired) or "none",
    ))

    def parameter_gaps() -> list[str]:
        gaps = []
        for name, section in (("sail", sail), ("fireworks", fireworks)):
            for model in paired:
                case = section["models"][model].get("parameters", {}).get("temperature_top_p", {})
                if not case.get("ok"):
                    gaps.append(f"{name}/{model}")
        return gaps

    gaps = parameter_gaps()
    rows.append((
        "G2 both accept temperature and top_p",
        "PENDING" if not paired else ("PASS" if not gaps else "FAIL"),
        ", ".join(gaps) or ("no gaps" if paired else "no probes"),
    ))

    tool_rates = []
    for name, section in (("sail", sail), ("fireworks", fireworks)):
        for model in paired:
            data = section["models"][model].get("tool_calls", {})
            if data.get("trials"):
                tool_rates.append((f"{name}/{model}", data["valid"] / data["trials"]))
    rows.append((
        "G3 native tool calls usable (at least 60% valid in probe)",
        "PENDING" if not tool_rates else ("PASS" if all(r >= 0.6 for _, r in tool_rates) else "FAIL"),
        ", ".join(f"{k}={r:.0%}" for k, r in tool_rates),
    ))

    no_cache = [
        name
        for name, section in (("sail", sail), ("fireworks", fireworks))
        if section.get("models")
        and not any(
            round_.get("cached", 0) > 0
            for data in section["models"].values()
            for round_ in data.get("cache", [])
        )
    ]
    rows.append((
        "G4 cached tokens are reported by both",
        "PENDING" if not probed else ("PASS" if not no_cache else "FAIL"),
        ("missing: " + ", ".join(no_cache)) if no_cache else ("both report" if probed else "no probes"),
    ))

    if not episodes:
        for label in (
            "G5 infra failures under 10%",
            "G6 success rate has room to move (15% to 85% in some model)",
            "G7 projected main-run spend fits (Fireworks at most $100 for these models)",
        ):
            rows.append((label, "PENDING", "no pilot episodes"))
        return rows

    infra_rate = mean([float(e["status"] == "infra") for e in episodes])
    rows.append(("G5 infra failures under 10%", "PASS" if infra_rate < 0.10 else "FAIL", f"{infra_rate:.0%}"))

    rates = {}
    for model in {e["model"] for e in episodes}:
        rates[model] = summarize([e for e in episodes if e["model"] == model])["success"]
    rows.append((
        "G6 success rate has room to move (15% to 85% in some model)",
        "PASS" if any(0.15 <= r <= 0.85 for r in rates.values()) else "FAIL",
        ", ".join(f"{m}={r:.0%}" for m, r in sorted(rates.items())),
    ))

    projected = 0.0
    for model, count in MAIN_PLAN.items():
        subset = [e for e in episodes if e["provider"] == "fireworks" and e["model"] == model]
        projected += summarize(subset)["cost"] * count
    rows.append((
        "G7 projected main-run spend fits (Fireworks at most $100 for these models)",
        "PASS" if projected <= 100 else "FAIL",
        f"${projected:.2f}",
    ))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="results/spike")
    args = parser.parse_args()
    root = Path(args.root)
    probes_path = root / "probes.json"
    probes = json.loads(probes_path.read_text(encoding="utf-8")) if probes_path.exists() else {}
    episodes = load_episodes(root) if (root / "episodes").exists() else []

    lines = ["# Feasibility spike report", "", "## Go / no-go checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    for label, verdict, detail in checks(probes, episodes):
        lines.append(f"| {label} | {verdict} | {detail} |")

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for episode in episodes:
        groups[(episode["model"], episode["provider"], episode["protocol"], episode["decoding"])].append(episode)
    if groups:
        lines += [
            "", "## Pilot by cell (n is tiny: use this for plumbing checks, not for conclusions)", "",
            "| Model | Provider | Protocol | Decoding | n | Infra | Success | Steps | Invalid/turn | Rejected/turn | Cache share | $/episode | s/turn |",
            "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for key in sorted(groups):
            s = summarize(groups[key])
            lines.append(
                f"| {' | '.join(key)} | {s['n']} | {s['infra']} | {s['success']:.0%} | {s['steps']:.1f} | "
                f"{s['invalid_per_turn']:.1%} | {s['rejected_per_turn']:.1%} | {s['cache_share']:.0%} | "
                f"${s['cost']:.4f} | {s['latency']:.1f} |"
            )

    for name in ("sail", "fireworks"):
        section = probes.get(name)
        if not section or "models" not in section:
            continue
        lines += ["", f"## {name} probes", "", "| Model | Ping | Tool valid | Rejected parameters | Roundtrip | Cached (3 rounds) |", "|---|---|---|---|---|---|"]
        for model, data in section["models"].items():
            rejected = [k for k, v in data.get("parameters", {}).items() if not v.get("ok")]
            tools = data.get("tool_calls", {})
            cache = [str(r.get("cached", "err")) for r in data.get("cache", [])]
            lines.append(
                f"| {model} | {data.get('ping', {}).get('ok')} | "
                f"{tools.get('valid', '-')}/{tools.get('trials', '-')} | {', '.join(rejected) or 'none'} | "
                f"{data.get('reasoning_roundtrip', {}).get('ok')} | {'/'.join(cache)} |"
            )

    spent = probes.get("spent")
    ledger_path = root / "ledger.jsonl"
    if ledger_path.exists():
        spent = defaultdict(float)
        for line in ledger_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                spent[row["provider"]] += row["cost"]
    if spent:
        lines += ["", "## Spend (computed from reported usage)", ""]
        lines += [f"- {k}: ${v:.4f}" for k, v in spent.items()]
        lines.append("- Check these against both dashboards. A gap means the price table is wrong.")

    output = "\n".join(lines) + "\n"
    root.mkdir(parents=True, exist_ok=True)
    (root / "report.md").write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
