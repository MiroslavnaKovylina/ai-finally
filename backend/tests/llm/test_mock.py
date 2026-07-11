from __future__ import annotations

from app.llm.mock import PROSE_ACTIONS, PROSE_ONLY, mock_output


def test_buy_is_parsed_into_a_trade() -> None:
    out = mock_output("buy 2 AAPL")
    assert len(out.trades) == 1
    trade = out.trades[0]
    assert trade.side == "buy"
    assert trade.ticker == "AAPL"
    assert trade.quantity == 2
    assert out.watchlist_changes == []
    assert out.message == PROSE_ACTIONS


def test_sell_supports_fractional_and_lowercase() -> None:
    out = mock_output("sell 1.5 tsla")
    trade = out.trades[0]
    assert trade.side == "sell"
    assert trade.ticker == "TSLA"
    assert trade.quantity == 1.5


def test_add_and_remove_watchlist() -> None:
    added = mock_output("add NVDA")
    assert added.watchlist_changes[0].action == "add"
    assert added.watchlist_changes[0].ticker == "NVDA"

    removed = mock_output("remove nvda")
    assert removed.watchlist_changes[0].action == "remove"
    assert removed.watchlist_changes[0].ticker == "NVDA"


def test_prose_only_when_no_command() -> None:
    out = mock_output("how is my portfolio doing today?")
    assert out.trades == []
    assert out.watchlist_changes == []
    assert out.message == PROSE_ONLY


def test_buy_does_not_register_a_watchlist_change() -> None:
    out = mock_output("buy 2 AAPL")
    assert out.watchlist_changes == []


def test_multiple_actions_in_one_message() -> None:
    out = mock_output("buy 2 AAPL and add NVDA and sell 1 TSLA")
    assert {(t.side, t.ticker) for t in out.trades} == {
        ("buy", "AAPL"),
        ("sell", "TSLA"),
    }
    assert len(out.watchlist_changes) == 1
    assert out.watchlist_changes[0].ticker == "NVDA"
