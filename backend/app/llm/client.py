from __future__ import annotations

import asyncio
import os
from typing import Any, cast

from litellm import acompletion

from .schema import LlmOutput

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
DEFAULT_TIMEOUT_MS = 10000


def _timeout_seconds() -> float:
    raw = os.environ.get("LLM_TIMEOUT_MS")
    return (int(raw) if raw else DEFAULT_TIMEOUT_MS) / 1000


async def call_model(messages: list[dict[str, str]]) -> LlmOutput:
    """Call the model once with structured output, bounded by LLM_TIMEOUT_MS.

    Raises on timeout, transport error, or output that violates the schema
    bounds in :mod:`schema` -- the orchestrator maps any failure to
    LLM_UNAVAILABLE and executes nothing.
    """
    response = await asyncio.wait_for(
        acompletion(
            model=MODEL,
            messages=messages,
            response_format=LlmOutput,
            reasoning_effort="low",
            extra_body=EXTRA_BODY,
        ),
        timeout=_timeout_seconds(),
    )
    content = cast(Any, response).choices[0].message.content
    return LlmOutput.model_validate_json(content)
