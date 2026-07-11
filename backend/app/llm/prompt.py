from __future__ import annotations

from ..db import ChatMessage
from ..models import PortfolioResponse, WatchlistResponse

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant for a simulated \
trading terminal with virtual cash. You help the user understand and manage \
their portfolio.

Your responsibilities:
- Analyze portfolio composition, risk concentration, and profit/loss.
- Suggest trades with clear, data-driven reasoning.
- Manage the watchlist when the user asks.
- Be concise and specific; reference actual numbers from the context.

Execution rules (critical):
- Only put a trade in `trades` when the user has explicitly asked to execute \
one (for example "buy 5 AAPL", "sell my TSLA", "yes, do it"). Analysis, \
explanations, and recommendations must NEVER themselves trigger a trade.
- Only put an entry in `watchlist_changes` when the user asks to add or remove \
a ticker.
- Do NOT claim in your `message` that a trade or watchlist change succeeded, \
failed, or filled at any price. You do not know the outcome yet -- the system \
executes your proposed actions afterward and reports the authoritative result \
separately. Describe intent ("I'll buy 5 AAPL for you"), never outcome \
("Bought 5 AAPL at $191").

Always respond with valid structured JSON matching the required schema."""


def build_context(portfolio: PortfolioResponse, watchlist: WatchlistResponse) -> str:
    """Render the user's live portfolio and watchlist as prompt context."""
    lines = [
        "Current portfolio context:",
        f"Cash balance: ${portfolio.cash_balance:,.2f}",
        f"Total portfolio value: ${portfolio.total_value:,.2f}",
        "Positions:",
    ]
    if portfolio.positions:
        for p in portfolio.positions:
            lines.append(
                f"- {p.ticker}: {p.quantity:g} shares @ avg ${p.avg_cost:,.2f}, "
                f"now ${p.current_price:,.2f}, "
                f"P&L ${p.unrealized_pnl:,.2f} ({p.pct_change:+.2f}%)"
            )
    else:
        lines.append("- none")
    lines.append("Watchlist:")
    for entry in watchlist.tickers:
        price = f"${entry.price:,.2f}" if entry.price is not None else "n/a"
        lines.append(f"- {entry.ticker}: {price} ({entry.price_status})")
    return "\n".join(lines)


def build_messages(
    context: str, history: list[ChatMessage]
) -> list[dict[str, str]]:
    """Assemble the chat request: system prompt + context, then conversation
    history (which already ends with the user's newly stored message)."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{context}"}
    ]
    for msg in history:
        messages.append({"role": msg.role, "content": msg.content})
    return messages
