from __future__ import annotations

from .conftest import Api


async def test_health(api: Api) -> None:
    response = await api.client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["market_data"] == "ready"
    assert body["llm"] == "mock"


async def test_get_portfolio_shape(api: Api) -> None:
    response = await api.client.get("/api/portfolio")
    assert response.status_code == 200
    body = response.json()
    assert body == {"cash_balance": 10000.0, "positions": [], "total_value": 10000.0}


async def test_buy_trade_and_refetch(api: Api) -> None:
    trade = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "AAPL", "quantity": 5, "side": "buy"},
    )
    assert trade.status_code == 200
    body = trade.json()
    assert body["ticker"] == "AAPL"
    assert body["side"] == "buy"
    assert body["price"] == 190.0
    assert body["cash_balance"] == 9050.0

    portfolio = (await api.client.get("/api/portfolio")).json()
    assert portfolio["cash_balance"] == 9050.0
    (position,) = portfolio["positions"]
    assert position["ticker"] == "AAPL"
    assert position["quantity"] == 5.0


async def test_history_shape(api: Api) -> None:
    response = await api.client.get("/api/portfolio/history")
    assert response.status_code == 200
    snapshots = response.json()["snapshots"]
    assert len(snapshots) == 1
    assert snapshots[0]["total_value"] == 10000.0
    assert "recorded_at" in snapshots[0]


async def test_get_watchlist_shape(api: Api) -> None:
    response = await api.client.get("/api/watchlist")
    assert response.status_code == 200
    tickers = response.json()["tickers"]
    assert len(tickers) == 10
    entry = tickers[0]
    assert set(entry) == {"ticker", "price", "price_status", "added_at"}


async def test_watchlist_add_new_returns_201(api: Api) -> None:
    await api.client.delete("/api/watchlist/AAPL")
    response = await api.client.post("/api/watchlist", json={"ticker": "aapl"})
    assert response.status_code == 201
    assert response.json()["ticker"] == "AAPL"


async def test_watchlist_add_existing_returns_200(api: Api) -> None:
    response = await api.client.post("/api/watchlist", json={"ticker": "AAPL"})
    assert response.status_code == 200


async def test_watchlist_delete_returns_204(api: Api) -> None:
    response = await api.client.delete("/api/watchlist/AAPL")
    assert response.status_code == 204
    assert response.content == b""


async def test_watchlist_delete_missing_returns_204(api: Api) -> None:
    await api.client.delete("/api/watchlist/AAPL")
    response = await api.client.delete("/api/watchlist/AAPL")
    assert response.status_code == 204


async def test_unsupported_symbol_envelope(api: Api) -> None:
    response = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "FAKE", "quantity": 1, "side": "buy"},
    )
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "UNSUPPORTED_SYMBOL",
            "message": "Symbol FAKE is not supported",
        }
    }


async def test_insufficient_cash_envelope(api: Api) -> None:
    response = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "NFLX", "quantity": 1000, "side": "buy"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_CASH"


async def test_insufficient_shares_envelope(api: Api) -> None:
    response = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "MSFT", "quantity": 1, "side": "sell"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_SHARES"


async def test_pydantic_validation_reshaped_to_envelope(api: Api) -> None:
    response = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "AAPL", "quantity": -3, "side": "buy"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "quantity" in body["error"]["message"]


async def test_bad_side_is_validation_error(api: Api) -> None:
    response = await api.client.post(
        "/api/portfolio/trade",
        json={"ticker": "AAPL", "quantity": 1, "side": "hold"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
