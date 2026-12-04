"""Subtask ledger: a record of every subtask that the harness (not the model) keeps and shows
to the agent at the top of every observation.

Three mechanisms, each switchable for ablations:

- Tab binding (`bind`): every browser action names the ledger row it works on (`item`). A row is
  bound to the tab of its first action. An action in a tab bound to another unfinished row is
  refused before it runs. Targets wrong-tab actions and cross-tab mix-ups.
- Completion gate (`gate`): submit_answer is refused while any row is not `done` or
  `impossible`. Targets dropped subtasks and confident-but-incomplete answers.
- Write guard (`guard`): a second write (for example Add to Cart or Post) for a row that already
  has one is refused unless the agent sets `confirm_repeat`. Targets duplicate writes.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

FINAL = {"done", "impossible"}
STATUSES = {"not started", "in progress", "done", "impossible"}
# Accessible names of controls that change site state.
WRITE_CONTROL = re.compile(
    r"\b(add to cart|add to wish ?list|add to compare|post|reply|comment|submit|create|upvote|downvote|subscribe|save)\b",
    re.IGNORECASE,
)


@dataclass
class Row:
    item: int
    label: str
    status: str = "not started"
    tab: str | None = None
    result: str = ""
    writes: int = 0


@dataclass
class LedgerStats:
    updates: int = 0
    bind_blocks: int = 0
    gate_blocks: int = 0
    guard_blocks: int = 0
    writes: int = 0


@dataclass
class Ledger:
    labels: list[str]
    bind: bool = True
    gate: bool = True
    guard: bool = True
    rows: list[Row] = field(init=False)
    stats: LedgerStats = field(default_factory=LedgerStats)

    def __post_init__(self) -> None:
        self.rows = [Row(i, label) for i, label in enumerate(self.labels, 1)]

    @classmethod
    def from_condition(cls, labels: list[str], condition: str) -> "Ledger":
        """`..._ledger` is the full ledger; `..._ledger_nobind` etc. remove one mechanism."""
        return cls(
            labels, bind=not condition.endswith("_nobind"), gate=not condition.endswith("_nogate"),
            guard=not condition.endswith("_noguard"),
        )

    # --------------------------------------------------------------------- display --
    def render(self) -> str:
        lines = ["Subtask ledger (kept by the harness):", "| # | Subtask | Tab | Status | Result |", "|---|---|---|---|---|"]
        for r in self.rows:
            result = r.result.replace("\n", " ")[:80] or "-"
            lines.append(f"| {r.item} | {r.label} | {r.tab or '-'} | {r.status} | {result} |")
        return "\n".join(lines)

    def summary(self) -> dict:
        return {"rows": [asdict(r) for r in self.rows], "stats": asdict(self.stats),
                "mechanisms": {"bind": self.bind, "gate": self.gate, "guard": self.guard}}

    # --------------------------------------------------------------------- updates --
    def row(self, item) -> Row | None:
        try:
            index = int(item)
        except (TypeError, ValueError):
            return None
        return self.rows[index - 1] if 1 <= index <= len(self.rows) else None

    def update(self, item, status: str | None = None, tab: str | None = None, result: str | None = None) -> str:
        row = self.row(item)
        if row is None:
            return f"Error: no ledger row {item!r}. Rows are 1 to {len(self.rows)}."
        if status is not None:
            status = str(status).strip().lower().replace("_", " ")
            if status not in STATUSES:
                return f"Error: status must be one of {sorted(STATUSES)}."
            if status == "impossible" and not (result or row.result):
                return "Error: give a reason in `result` when marking a row impossible."
            row.status = status
        if tab is not None:
            row.tab = str(tab)
        if result is not None:
            row.result = str(result)
        self.stats.updates += 1
        return f"Ledger row {row.item} updated: status={row.status}, tab={row.tab or '-'}."

    # ------------------------------------------------------------------ mechanisms --
    def check_action(self, item, tab: str) -> str | None:
        """Tab binding. Returns a refusal message, or None if the action may run."""
        row = self.row(item)
        if not self.bind:
            if row is not None and row.tab is None:
                row.tab = tab
                if row.status == "not started":
                    row.status = "in progress"
            return None
        if row is None:
            self.stats.bind_blocks += 1
            return f"Refused: every browser action needs `item`, the ledger row (1 to {len(self.rows)}) it works on."
        owner = next((r for r in self.rows if r.tab == tab and r.item != row.item and r.status not in FINAL), None)
        if owner is not None:
            self.stats.bind_blocks += 1
            return (
                f"Refused: {tab} is bound to row {owner.item} ({owner.label}), which is not finished. Use another "
                f"tab for row {row.item}, or finish row {owner.item} first."
            )
        row.tab = tab  # Moving a row to another free tab is allowed; the binding follows it.
        if row.status == "not started":
            row.status = "in progress"
        return None

    def check_submit(self) -> str | None:
        """Completion gate."""
        if not self.gate:
            return None
        open_rows = [r for r in self.rows if r.status not in FINAL]
        if not open_rows:
            return None
        self.stats.gate_blocks += 1
        listed = ", ".join(f"{r.item} ({r.status})" for r in open_rows)
        return (
            f"Refused: rows {listed} are not done. Finish them and mark them done with ledger_update, or mark them "
            "impossible with a reason, then submit."
        )

    def check_write(self, item, confirm: bool) -> str | None:
        """Write guard, called before a click on a state-changing control."""
        row = self.row(item)
        if not self.guard or row is None or row.writes == 0 or confirm:
            return None
        self.stats.guard_blocks += 1
        return (
            f"Refused: row {row.item} already has {row.writes} write action(s). Check the current state (for "
            "example the cart) first. If another write is really needed, repeat the call with confirm_repeat=true."
        )

    def record_write(self, item) -> None:
        row = self.row(item)
        if row is not None:
            row.writes += 1
            self.stats.writes += 1
