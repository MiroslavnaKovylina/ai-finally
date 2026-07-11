import { render, screen } from "@testing-library/react";
import { PriceCell } from "./PriceCell";

describe("PriceCell", () => {
  test("renders the formatted price without a flash initially", () => {
    render(<PriceCell price={100} testId="pc" />);
    const el = screen.getByTestId("pc");
    expect(el).toHaveTextContent("100.00");
    expect(el.className).not.toMatch(/flash-/);
  });

  test("flashes up (green) on an uptick", () => {
    const { rerender } = render(<PriceCell price={100} testId="pc" />);
    rerender(<PriceCell price={101} testId="pc" />);
    expect(screen.getByTestId("pc").className).toContain("flash-up");
  });

  test("flashes down (red) on a downtick", () => {
    const { rerender } = render(<PriceCell price={100} testId="pc" />);
    rerender(<PriceCell price={99} testId="pc" />);
    expect(screen.getByTestId("pc").className).toContain("flash-down");
  });

  test("renders a placeholder for a null price", () => {
    render(<PriceCell price={null} testId="pc" />);
    expect(screen.getByTestId("pc")).toHaveTextContent("--");
  });
});
