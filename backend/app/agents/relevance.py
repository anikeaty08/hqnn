"""Second-stage relevance check for Ask AI (ai-agents.md "Guardrails").

The regex pre-check in `guardrails.classify_request` only says yes fast (domain vocabulary, SMILES) or
blocks injection. Anything it is unsure about ("water", "fever", "what is bace-1") is judged here by
the same small model with a one-word answer, instead of being refused by a keyword list. If the check
itself fails, the message is allowed: the main agent still knows its scope and declines politely."""

from __future__ import annotations

import asyncio
import logging

from app.config import get_settings

log = logging.getLogger(__name__)

_PROMPT = (
    "You screen messages sent to the assistant of a drug discovery platform. Answer YES if the message could relate to "
    "chemistry, molecules, materials, biology, medicine, symptoms, diseases, pharmacology, drug targets, lab work, data or "
    "models, or to using the platform (greetings and questions about the assistant count). Spelling mistakes and very short "
    "messages are fine. Answer NO only for clearly unrelated requests (sports, entertainment, cooking, travel, general coding "
    "or homework unrelated to science). Reply with exactly one word: YES or NO."
)


async def llm_on_topic(text: str) -> bool:
    try:
        import litellm

        resp = await asyncio.wait_for(
            litellm.acompletion(
                model=get_settings().openai_model,
                api_key=get_settings().openai_api_key or None,
                messages=[{"role": "system", "content": _PROMPT}, {"role": "user", "content": text[:2000]}],
                max_tokens=3,
                temperature=0,
            ),
            timeout=8,
        )
        u = getattr(resp, "usage", None)
        if u is not None:
            from app.services import usage

            await usage.record(usage.current_user.get(), "relevance", get_settings().openai_model, getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))
        verdict = (resp.choices[0].message.content or "").strip().upper()
        return not verdict.startswith("NO")
    except Exception:  # classifier unavailable: let the main agent decide
        log.warning("relevance check failed; allowing the message", exc_info=True)
        return True
