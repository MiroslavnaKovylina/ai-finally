import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { LivePrice } from "@/hooks/usePriceStream";
import type { WatchlistEntry } from "@/lib/types";
import { Watchlist } from "./Watchlist";

function entry(ticker: string): WatchlistEntry {
  return { ticker, price: 100, price_status: "available", added_at: "t" };
}

function livePrice(ticker: string, price: number): LivePrice {
  return { ticker, price, previousPrice: price, direction: "flat", timestamp: "t" };
}

function renderWatchlist(overrides: Partial<React.ComponentProps<typeof Watchlist>> = {}) {
  const props = {
    entries: [entry("AAPL"), entry("TSLA")],
    prices: { AAPL: livePrice("AAPL", 191.23) },
    history: {},
    sessionRef: { AAPL: 190 },
    selected: null,
    onSelect: jest.fn(),
    onAdd: jest.fn(),
    onRemove: jest.fn(),
    ...overrides,
  };
  render(<Watchlist {...props} />);
  return props;
}

describe("Watchlist", () => {
  test("renders one row per watched entry", () => {
    renderWatchlist();
    expect(screen.getAllByTestId("watchlist-row")).toHaveLength(2);
  });

  test("clicking a row selects that ticker", async () => {
    const props = renderWatchlist();
    await userEvent.click(screen.getByText("TSLA"));
    expect(props.onSelect).toHaveBeenCalledWith("TSLA");
  });

  test("Add is disabled until a ticker is chosen", () => {
    renderWatchlist();
    expect(screen.getByTestId("watchlist-add-btn")).toBeDisabled();
  });

  test("choosing a symbol and clicking Add calls onAdd", async () => {
    const props = renderWatchlist();
    await userEvent.selectOptions(screen.getByTestId("watchlist-add-select"), "NVDA");
    await userEvent.click(screen.getByTestId("watchlist-add-btn"));
    expect(props.onAdd).toHaveBeenCalledWith("NVDA");
  });

  test("clicking remove calls onRemove and does not select the row", async () => {
    const props = renderWatchlist();
    const removeButtons = screen.getAllByTestId("watchlist-remove-btn");
    await userEvent.click(removeButtons[0]);
    expect(props.onRemove).toHaveBeenCalledWith("AAPL");
    expect(props.onSelect).not.toHaveBeenCalled();
  });

  test("only unwatched symbols are offered in the add dropdown", () => {
    renderWatchlist();
    const select = screen.getByTestId("watchlist-add-select");
    const values = Array.from(select.querySelectorAll("option")).map((o) => o.value);
    expect(values).not.toContain("AAPL");
    expect(values).not.toContain("TSLA");
    expect(values).toContain("NVDA");
  });
});
