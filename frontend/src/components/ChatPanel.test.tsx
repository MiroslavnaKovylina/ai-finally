import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useChat } from "@/hooks/useChat";
import type { ChatMessage } from "@/lib/types";
import { ChatPanel } from "./ChatPanel";

jest.mock("@/hooks/useChat");
const mockUseChat = useChat as jest.MockedFunction<typeof useChat>;

function mockChat(messages: ChatMessage[], pending: boolean, send = jest.fn()) {
  mockUseChat.mockReturnValue({ messages, pending, send });
  return send;
}

afterEach(() => jest.clearAllMocks());

describe("ChatPanel", () => {
  test("renders conversation messages and a trade action chip", () => {
    mockChat(
      [
        { role: "user", content: "buy 5 AAPL" },
        {
          role: "assistant",
          content: "On it.",
          actions: [
            {
              type: "trade",
              status: "success",
              ticker: "AAPL",
              side: "buy",
              quantity: 5,
              price: 191.23,
            },
          ],
        },
      ],
      false,
    );
    render(<ChatPanel onActions={jest.fn()} />);
    expect(screen.getByText("buy 5 AAPL")).toBeInTheDocument();
    expect(screen.getByText("On it.")).toBeInTheDocument();
    expect(screen.getByTestId("chat-action")).toHaveTextContent("BUY 5 AAPL");
  });

  test("shows the loading indicator and disables input while pending", () => {
    mockChat([], true);
    render(<ChatPanel onActions={jest.fn()} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-input")).toBeDisabled();
    expect(screen.getByTestId("chat-send")).toBeDisabled();
  });

  test("submitting a message calls send with the trimmed text", async () => {
    const send = mockChat([], false);
    render(<ChatPanel onActions={jest.fn()} />);
    await userEvent.type(screen.getByTestId("chat-input"), "hello");
    await userEvent.click(screen.getByTestId("chat-send"));
    expect(send).toHaveBeenCalledWith("hello");
  });

  test("collapses to a rail and reopens", async () => {
    mockChat([], false);
    render(<ChatPanel onActions={jest.fn()} />);
    await userEvent.click(screen.getByTestId("chat-collapse"));
    expect(screen.getByTestId("chat-open")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("chat-open"));
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
  });
});
