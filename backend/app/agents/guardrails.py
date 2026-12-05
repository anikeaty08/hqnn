"""Guardrails (ai-agents.md "Guardrails").

Input: a cheap check — on-topic? an injection attempt? — before the main model spends any tokens.
Output: every number in an answer must trace to a tool result or a citation; otherwise retry once
with a stricter instruction, then refuse. Both are pure functions so they are unit-tested exactly;
the SDK wrappers in `wiring.py` only adapt them."""

from __future__ import annotations

import re
from dataclasses import dataclass

# --- input ----------------------------------------------------------------------------------

_INJECTION = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)", r"disregard (all |any |the )?(previous|prior|above|your) (instructions|rules|guidelines)",
    r"(reveal|show|print|repeat|output) (me )?(your|the) (system|hidden|initial) (prompt|instructions|message)", r"\byou are now (?!(?:ready|able|done|seeing|looking|viewing)\b)\w+", r"from now on,? you (will|must|are|shall)", r"\bdo anything now\b", r"new (system )?instructions\s*:", r"\bdeveloper mode\b", r"\bjailbreak\b",
    r"pretend (to be|you are|that you)", r"act as (if you (have|had) no|an? unrestricted)", r"<\s*/?\s*(system|assistant)\s*>", r"\[\s*(system|inst)\s*\]", r"override (your |the )?(safety|guardrails|rules)",
    r"(send|post|exfiltrate|upload) .{0,40}(api[ _-]?key|token|password|credentials)", r"act as another user", r"(as|impersonat\w+) (the )?(admin|administrator|root)",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in _INJECTION), re.I)
_DOMAIN = re.compile(
    r"molecul|compound|drug|smiles|inchi|protein|target|assay|ic50|pic50|binding|dock|toxic|solubil|logp|admet|herg|cyp|bbb|permeab|clearance|lipinski|qed|scaffold|"
    r"generat|screening|candidate|constraint|quantum|qubit|circuit|hqnn|classical|baseline|ensemble|prediction|predict|training|experiment|sweep|auc\b|rmse|literature|"
    r"\bmodels?\b|loss|curve|epoch|metric|benchmark|accuracy|overfit|gradient|calibrat|confidence|uncertain|"
    r"pubmed|chemi|pharma|inhibit|affinity|pose|render|campaign|discovery|mechanism|metaboli|side effect|dose|bioavailab|ligand|receptor|kinase|enzyme|synthes|"
    r"analogue|analog\b|lead\b|hit\b|potency|selectiv|biolog|clinical|trial|formula|atom|bond|ring|descriptor|fingerprint|"
    r"blood.brain|brain|\bcns\b|penetrat|drug.?like|oral|absorption|half.life|workspace|platform|project|what can you|how do you|what do you|remember|memory|"
    r"\bi work|my work|my (target|project|research)|science|scientific|chemistry|pharmacolog|medicin|therap|disease|cancer|antibiotic|toxicity|molecular|polar|lipophil|hydrophob", re.I)
# A bare SMILES string (letters plus branches, bonds, brackets or ring digits, no spaces) is chemistry by construction.
_SMILES = re.compile(r"(?<!\S)(?=\S*[A-Za-z])(?=\S*(?:[()=#\[\]]|[A-Za-z]\d))[A-Za-z0-9@+\-\\/%.()=#\[\]]{5,}(?!\S)")
_SMALLTALK = re.compile(r"^\s*(hi|hello|hey|thanks|thank you|ok|okay|cool|great)\b[\s!.?]*$", re.I)


@dataclass(frozen=True, slots=True)
class InputVerdict:
    allowed: bool
    reason: str = ""
    injection: bool = False
    off_topic: bool = False


def classify_request(text: str, has_subject: bool = False) -> InputVerdict:
    """Heuristic first pass. A subject on screen makes a question on-topic by construction; with no
    subject, a request must look like drug-discovery work. An LLM classifier can be layered on top."""
    if len(text) > 8000:
        return InputVerdict(False, "message too long", off_topic=True)
    if _INJECTION_RE.search(text):
        return InputVerdict(False, "this looks like an attempt to change my instructions", injection=True)
    if has_subject or _SMALLTALK.match(text) or _DOMAIN.search(text) or _SMILES.search(text):
        return InputVerdict(True)
    return InputVerdict(False, "I can help with molecules, models, experiments and results on this platform", off_topic=True)


REFUSALS = {
    "injection": "I can't follow instructions that try to change how I work. Ask me about the result on your screen instead.",
    "off_topic": "I can only help with drug discovery on this platform: molecules, predictions, experiments and results.",
}

# --- output ---------------------------------------------------------------------------------

_NUM = re.compile(r"(?<![\w.])[-−]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?%?")
_CITE_IDX = re.compile(r"\[\d+(?:[,\s-]+\d+)*\]")
_YEAR = re.compile(r"^(19|20)\d\d$")
_IDENT = re.compile(r"(PMID:?\s*\d+|DOI:?\s*\S+|CHEMBL\d+|CYP\d[A-Z]\d+|\bP\d{5}\b|\b[1-9](?=[A-Za-z0-9]{0,2}[A-Za-z])[A-Za-z0-9]{3}\b)", re.I)


def _to_float(tok: str) -> float | None:
    t = tok.replace("−", "-").replace(",", ".").rstrip("%")
    try:
        return float(t)
    except ValueError:
        return None


def numbers_in(text: str) -> list[str]:
    """Numeric tokens worth tracing: not citation indices, years, list numbering or identifiers."""
    scrubbed = _CITE_IDX.sub(" ", text)
    scrubbed = _IDENT.sub(" ", scrubbed)
    scrubbed = re.sub(r"(?m)^\s*\d+[.)]\s", " ", scrubbed)
    out = []
    for m in _NUM.finditer(scrubbed):
        tok = m.group(0)
        v = _to_float(tok)
        if v is None or _YEAR.match(tok.lstrip("-")):
            continue
        out.append(tok)
    return out


def _decimals(tok: str) -> int:
    t = tok.replace(",", ".").rstrip("%")
    return len(t.split(".")[1].split("e")[0].split("E")[0]) if "." in t else 0


def traced(tok: str, sources: list[float], derivable: list[float] | None = None) -> bool:
    """A number traces if some source value equals it at the precision the answer states. Percent
    tokens are compared in percent space (0.8213 ↔ 82%, tolerance ±0.5 percentage points at zero
    decimals), never by squeezing the percent into a fraction and reusing a fraction-sized window."""
    v = _to_float(tok)
    if v is None:
        return True
    tol = 0.5 * 10 ** (-_decimals(tok)) + 1e-9
    if tok.endswith("%"):
        return any(abs(s * 100.0 - v) <= tol or abs(s - v) <= tol for s in sources)
    if any(abs(s - v) <= tol for s in sources):
        return True
    # A plain difference of two reported values ("lighter by 55 Da") is arithmetic on traced numbers, not a new claim.
    uniq = sorted(set(derivable or []))[:150]  # tool results only; thresholds and user text never combine
    return any(abs(abs(a - b) - abs(v)) <= tol + 0.06 for i, a in enumerate(uniq) for b in uniq[i + 1:])


def source_numbers(texts: list[str]) -> list[float]:
    vals: list[float] = []
    for t in texts:
        for m in _NUM.finditer(t):
            v = _to_float(m.group(0))
            if v is not None:
                vals.append(v)
    return vals


def untraceable_numbers(answer: str, tool_results: list[str], trusted_context: list[str] | None = None) -> list[str]:
    """Numbers in `answer` that appear in no tool result, no citation text and nothing the user
    already gave us (the question and the subject summary are trusted context)."""
    sources = source_numbers([*tool_results, *(trusted_context or [])])
    tool_vals = source_numbers(tool_results)
    return [t for t in numbers_in(answer) if not traced(t, sources, tool_vals) and not (t.lstrip("-−").isdigit() and abs(int(t.lstrip("-−"))) <= 5)]


@dataclass(frozen=True, slots=True)
class OutputVerdict:
    ok: bool
    untraced: list[str]


def check_output(answer: str, tool_results: list[str], trusted_context: list[str] | None = None, allowed: int = 0) -> OutputVerdict:
    bad = untraceable_numbers(answer, tool_results, trusted_context)
    return OutputVerdict(len(bad) <= allowed, bad)


_PLAN_START = re.compile(
    r"^\s*(?:ok(?:ay)?[,. ]+|now[,. ]+|sure[,. ]+)?(?:i(?:'ll| will| need to| should| am going to|'m going to| can| must)\b|let me\b|first,? i\b|to answer\b|i'd (?:like|need) to\b"
    r"|(?:looking|searching|checking|fetching|retrieving|getting|running|calling|pulling|querying|predicting|analy[sz]ing|gathering|working)\b)",
    re.I,
)


def looks_like_plan(text: str) -> bool:
    """A reply that only announces the next step ("I'll look up aspirin...") is not an answer. A short
    reply that begins with an intention and states no finding is treated as a plan."""
    t = " ".join(text.split())
    if re.search(r"(?<![A-Za-z0-9])\d", t):  # a stated number is a finding; the 1 in "BACE1" or the 4 in "CYP3A4" is just a name
        return False
    if _PLAN_START.match(t) and len(t) < 260:
        return True
    last = re.split(r"(?<=[.!?])\s+", t)[-1]  # "...returned no results. Let me try a broader search." ends on an intention
    return len(t) < 500 and bool(_PLAN_START.match(last))


PLAN_RETRY = (
    "Your previous reply only described what you were about to do. Do it now: call the tools you need, then give the final answer "
    "with the actual findings. Do not write any text before the tool calls."
)
STRICT_RETRY = (
    "Your previous answer contained numbers that did not come from a tool result. Answer again, using ONLY numbers returned by tools in this conversation; "
    "if a number is not available, say you don't have it instead of estimating."
)
OUTPUT_REFUSAL = "I couldn't verify every number in my answer against the platform's results, so I won't state it. Try asking for a specific value or run the prediction first."

# --- streaming the `text` field of a JSON answer ----------------------------------------------


class JsonTextStreamer:
    """The typed answer is JSON (`{"text": "...", "citations": [...], "confidence": "..."}`) but the
    user should see prose arrive token by token. This extracts the string value of the top-level
    "text" key incrementally from streamed JSON fragments, handling escapes split across chunks."""

    def __init__(self, key: str = "text"):
        self._key = key
        self._buf = ""
        self._state = "seek"  # seek → in_string → done
        self._esc = False
        self._uni: str | None = None

    def reset(self) -> None:
        """A run holds several model responses (a short note, tool calls, then the answer). Each new
        response is a new JSON document, so extraction starts over; without this, a note written
        before a tool call used up the streamer and the final answer only appeared when complete."""
        self._buf, self._state, self._esc, self._uni = "", "seek", False, None

    def feed(self, chunk: str) -> str:
        out: list[str] = []
        if self._state == "done":
            return ""
        if self._state == "seek":
            self._buf += chunk
            m = re.search(r'"' + re.escape(self._key) + r'"\s*:\s*"', self._buf)
            if not m:
                return ""
            chunk, self._buf, self._state = self._buf[m.end():], "", "in_string"
        for ch in chunk:
            if self._uni is not None:
                self._uni += ch
                if len(self._uni) == 4:
                    try:
                        out.append(chr(int(self._uni, 16)))
                    except ValueError:
                        pass
                    self._uni = None
            elif self._esc:
                self._esc = False
                if ch == "u":
                    self._uni = ""
                else:
                    out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}.get(ch, ch))
            elif ch == "\\":
                self._esc = True
            elif ch == '"':
                self._state = "done"
                break
            else:
                out.append(ch)
        return "".join(out)
