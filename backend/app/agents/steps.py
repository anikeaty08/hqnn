"""The "Thinking" record of one Ask turn, stored with the answer so history shows it too.

The browser draws the same steps live from the stream; this builds them on the server from the same
events, so a reload, another tab or another device sees exactly what the asker saw. Each tool step
also gets a short line about what it looked up and what came back, taken from the tool call itself."""

from __future__ import annotations

import time
from collections import defaultdict, deque

MAX_STEPS = 60
MAX_NOTE = 2000
MAX_DETAIL = 90

# argument names worth showing, most telling first
_ARG_KEYS = ("query", "name", "smiles", "smiles_list", "molecule", "molecule_id", "target", "job_id", "property", "properties", "filters")


def arg_summary(args: dict) -> str | None:
    for k in _ARG_KEYS:
        v = args.get(k)
        if v in (None, "", [], {}):
            continue
        if isinstance(v, list | tuple):
            shown = ", ".join(str(x) for x in v[:3]) + (f" +{len(v) - 3}" if len(v) > 3 else "")
        elif isinstance(v, dict):
            shown = ", ".join(f"{a}={b}" for a, b in list(v.items())[:3])
        else:
            shown = str(v)
        return shown if len(shown) <= MAX_DETAIL else shown[: MAX_DETAIL - 1] + "…"
    return None


def result_summary(res: object) -> str | None:
    if not isinstance(res, dict):
        return None
    if res.get("error"):
        return "error: " + str(res.get("message") or res["error"])[:MAX_DETAIL]
    for k in ("results", "hits", "molecules", "rows", "items", "similar"):
        if isinstance(res.get(k), list):
            n = len(res[k])
            return "no matches" if n == 0 else f"{n} result{'s' if n != 1 else ''}"
    return "done"


class StepRecorder:
    def __init__(self) -> None:
        self.steps: list[dict] = []
        self._text = ""
        self._t0 = time.monotonic()

    def token(self, text: str) -> None:
        self._text += text

    def tool(self, name: str) -> None:
        self._flush()  # text written before a tool call is the model narrating its work
        self._add({"kind": "tool", "tool": name})

    def plan(self, items: list[dict]) -> None:
        """The agent's task list: one step, updated in place as items are checked off."""
        step = {"kind": "plan", "items": items}
        for i, s in enumerate(self.steps):
            if s["kind"] == "plan":
                self.steps[i] = step
                return
        self._flush()
        self._add(step)

    def reset(self, reason: str) -> None:
        if reason == "unverified":  # a draft that failed the number check: say so, drop its text
            self._text = ""
            self._add({"kind": "check"})
        elif reason == "retry":  # the model connection dropped: the draft is discarded and the turn re-run
            self._text = ""
            self._add({"kind": "retry"})
        else:  # a plan instead of an answer: keep it as a note, the model is told to act on it
            self._flush()

    def finish(self, tool_log: list[dict]) -> tuple[list[dict], int]:
        """→ (steps, thinking time in ms). Text still pending is the answer itself, not a step."""
        self._text = ""
        queues: dict[str, deque] = defaultdict(deque)
        for entry in tool_log:
            queues[entry["tool"]].append(entry)
        for s in self.steps:
            if s["kind"] == "tool" and queues[s["tool"]]:
                e = queues[s["tool"]].popleft()
                s.update({k: e[k] for k in ("detail", "result", "ms") if e.get(k) is not None})
        return self.steps, int((time.monotonic() - self._t0) * 1000)

    def _flush(self) -> None:
        t = self._text.strip()
        self._text = ""
        if t:
            self._add({"kind": "note", "text": t[:MAX_NOTE]})

    def _add(self, step: dict) -> None:
        if len(self.steps) < MAX_STEPS:
            self.steps.append(step)
