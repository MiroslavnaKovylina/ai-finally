from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.llm.schema import (
    MAX_MESSAGE_LEN,
    MAX_QUANTITY,
    MAX_TRADES,
    MAX_WATCHLIST_CHANGES,
    LlmOutput,
    LlmTrade,
)


def test_valid_output_parses() -> None:
    out = LlmOutput.model_validate(
        {
            "message": "Here is your analysis.",
            "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 5}],
            "watchlist_changes": [{"ticker": "NVDA", "action": "add"}],
        }
    )
    assert out.trades[0].ticker == "AAPL"
    assert out.watchlist_changes[0].action == "add"


def test_defaults_to_empty_action_lists() -> None:
    out = LlmOutput.model_validate({"message": "hi"})
    assert out.trades == []
    assert out.watchlist_changes == []


def test_empty_message_rejected() -> None:
    with pytest.raises(ValidationError):
        LlmOutput.model_validate({"message": ""})


def test_overlong_message_rejected() -> None:
    with pytest.raises(ValidationError):
        LlmOutput.model_validate({"message": "x" * (MAX_MESSAGE_LEN + 1)})


def test_trades_over_cap_rejected() -> None:
    trades = [{"ticker": "AAPL", "side": "buy", "quantity": 1}] * (MAX_TRADES + 1)
    with pytest.raises(ValidationError):
        LlmOutput.model_validate({"message": "m", "trades": trades})


def test_watchlist_changes_over_cap_rejected() -> None:
    changes = [{"ticker": "AAPL", "action": "add"}] * (MAX_WATCHLIST_CHANGES + 1)
    with pytest.raises(ValidationError):
        LlmOutput.model_validate({"message": "m", "watchlist_changes": changes})


@pytest.mark.parametrize("quantity", [0, -1, MAX_QUANTITY + 1])
def test_trade_quantity_bounds(quantity: float) -> None:
    with pytest.raises(ValidationError):
        LlmTrade.model_validate(
            {"ticker": "AAPL", "side": "buy", "quantity": quantity}
        )


def test_invalid_side_rejected() -> None:
    with pytest.raises(ValidationError):
        LlmTrade.model_validate({"ticker": "AAPL", "side": "hold", "quantity": 1})


def test_valid_json_string_parses() -> None:
    out = LlmOutput.model_validate_json('{"message": "ok"}')
    assert out.message == "ok"


def test_malformed_json_rejected() -> None:
    with pytest.raises(ValidationError):
        LlmOutput.model_validate_json("{not valid json")
