import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { LivePosition } from "@/lib/derive";
import { PositionsTable } from "./PositionsTable";

function position(overrides: Partial<LivePosition>): LivePosition {
  return {
    ticker: "AAPL",
    quantity: 10,
    avg_cost: 100,
    current_price: 110,
    unrealized_pnl: 100,
    pct_change: 10,
    weight: 1,
    ...overrides,
  };
}

describe("PositionsTable", () => {
  test("shows an empty state with no positions", () => {
    render(<PositionsTable positions={[]} onSelect={jest.fn()} />);
    expect(screen.getByText("No open positions")).toBeInTheDocument();
    expect(screen.queryAllByTestId("position-row")).toHaveLength(0);
  });

  test("renders gains and losses with the matching color class", () => {
    render(
      <PositionsTable
        positions={[
          position({ ticker: "AAPL", unrealized_pnl: 100, pct_change: 10 }),
          position({
            ticker: "TSLA",
            quantity: 5,
            avg_cost: 200,
            current_price: 190,
            unrealized_pnl: -50,
            pct_change: -5,
          }),
        ]}
        onSelect={jest.fn()}
      />,
    );
    expect(screen.getAllByTestId("position-row")).toHaveLength(2);

    const gain = screen.getByText("+$100.00");
    expect(gain.className).toContain("text-up");

    const loss = screen.getByText("-$50.00");
    expect(loss.className).toContain("text-down");
  });

  test("clicking a row selects that ticker", async () => {
    const onSelect = jest.fn();
    render(<PositionsTable positions={[position({ ticker: "AAPL" })]} onSelect={onSelect} />);
    await userEvent.click(screen.getByText("AAPL"));
    expect(onSelect).toHaveBeenCalledWith("AAPL");
  });
});
