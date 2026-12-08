"""Tools for the agent: a plain async function, its JSON schema read from the type hints and the docstring.

    @function_tool
    async def lookup_pubchem(ctx: RunContextWrapper[AppContext], name: str) -> str:
        '''Look a compound up in PubChem by name.

        Args:
            name: Common or IUPAC name.
        '''

The first parameter is the tool context (who is acting, in which project). It is passed in by the server and is
never part of the schema, so the model cannot choose another user or project. This replaces the OpenAI Agents SDK's
`function_tool`: the tool modules keep the same shape, and nothing here needs a model or a network.

NOTE: tool modules must not use `from __future__ import annotations`: the hints are read at import time."""

from __future__ import annotations

import inspect
import json
import re
import typing
from dataclasses import dataclass
from typing import Any, Callable, Generic, TypeVar

from pydantic import ValidationError, create_model

T = TypeVar("T")


class RunContextWrapper(Generic[T]):
    """What a tool receives as its first argument: `.context` is the AppContext."""

    def __init__(self, context: T):
        self.context = context


_ARG = re.compile(r"^\s{0,8}([A-Za-z_][A-Za-z0-9_]*)\s*(?:\([^)]*\))?\s*:\s*(.*)$")


def _split_doc(doc: str) -> tuple[str, dict[str, str]]:
    """The tool's description and, per parameter, its description (the "Args:" block)."""
    doc = inspect.cleandoc(doc or "")
    head, _, tail = doc.partition("\nArgs:")
    notes: dict[str, str] = {}
    cur = None
    for line in tail.splitlines():
        m = _ARG.match(line)
        if m and (line.startswith("    ") or line.startswith("\t")) and len(line) - len(line.lstrip()) <= 8:
            cur = m.group(1)
            notes[cur] = m.group(2).strip()
        elif cur and line.strip():
            notes[cur] += " " + line.strip()
    return " ".join(head.split()), notes


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable
    model: Any
    fields: list[str]

    def spec(self) -> dict:
        """The tool as the model API wants it (OpenAI function-calling format)."""
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.schema}}

    async def invoke(self, context: Any, raw: str | dict | None) -> str:
        """Run the tool for the model's arguments. A bad call comes back as text the model can read and fix."""
        try:
            args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
            if not isinstance(args, dict):
                raise ValueError("the arguments must be a JSON object")
            parsed = self.model.model_validate(args)
        except (ValueError, ValidationError) as exc:
            return json.dumps({"error": "bad_arguments", "message": f"{self.name}: {str(exc)[:400]}"})
        kwargs = {f: getattr(parsed, f) for f in self.fields}
        return await self.fn(RunContextWrapper(context), **kwargs)


def function_tool(fn: Callable) -> Tool:
    sig = inspect.signature(fn)
    hints = typing.get_type_hints(fn)
    description, notes = _split_doc(fn.__doc__ or "")
    fields: dict[str, Any] = {}
    names: list[str] = []
    for i, (pname, p) in enumerate(sig.parameters.items()):
        if i == 0:  # the context
            continue
        hint = hints.get(pname, str)
        fields[pname] = (hint, p.default if p.default is not inspect.Parameter.empty else ...)
        names.append(pname)
    model = create_model(f"{fn.__name__}_args", **fields)
    schema = model.model_json_schema()
    schema.pop("title", None)
    for pname, prop in schema.get("properties", {}).items():
        prop.pop("title", None)
        if notes.get(pname):
            prop["description"] = notes[pname]
    schema.setdefault("properties", {})
    schema["additionalProperties"] = False
    return Tool(fn.__name__, description, schema, fn, model, names)
