from __future__ import annotations

import re

from .schema import LlmOutput, LlmTrade, LlmWatchlistChange

# Deterministic mock for LLM_MOCK=true (E2E / offline dev). It parses the user
# message into bounded actions with simple, documented patterns. The resulting
# LlmOutput flows through the exact same orchestrator path as a real model
# response, so trades and watchlist changes execute through the authoritative
# services.
#
# Input -> action mapping (case-insensitive, all matches in the message count):
#   "buy <qty> <TICKER>"    -> trade  {side: buy}    e.g. "buy 2 AAPL"
#   "sell <qty> <TICKER>"   -> trade  {side: sell}   e.g. "sell 1.5 TSLA"
#   "add <TICKER>"          -> watchlist add         e.g. "add NVDA"
#   "remove <TICKER>"       -> watchlist remove      e.g. "remove NVDA"
#   anything else           -> prose only, no actions
# Ticker is 1-5 letters. "add"/"remove" only match when NOT preceded by a
# quantity (so "buy 2 AAPL" does not also register as an add).

_TRADE_RE = re.compile(r"\b(buy|sell)\s+(\d+(?:\.\d+)?)\s+([A-Za-z]{1,5})\b", re.I)
_WATCH_RE = re.compile(r"\b(add|remove)\s+([A-Za-z]{1,5})\b", re.I)

PROSE_ONLY = "Here is a mock analysis of your portfolio."
PROSE_ACTIONS = "On it -- applying the requested changes now."


def mock_output(user_message: str) -> LlmOutput:
    """Parse a user message into a deterministic bounded LlmOutput."""
    trades = [
        LlmTrade(
            ticker=m.group(3).upper(),
            side="buy" if m.group(1).lower() == "buy" else "sell",
            quantity=float(m.group(2)),
        )
        for m in _TRADE_RE.finditer(user_message)
    ]
    changes = [
        LlmWatchlistChange(
            ticker=m.group(2).upper(),
            action="add" if m.group(1).lower() == "add" else "remove",
        )
        for m in _WATCH_RE.finditer(user_message)
    ]
    has_actions = bool(trades or changes)
    return LlmOutput(
        message=PROSE_ACTIONS if has_actions else PROSE_ONLY,
        trades=trades,
        watchlist_changes=changes,
    )
