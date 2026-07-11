"use client";

import { useEffect, useRef, useState } from "react";
import { useChat } from "@/hooks/useChat";
import type { ChatAction } from "@/lib/types";

function ActionChip({ action }: { action: ChatAction }) {
  const ok = action.status === "success";
  const label =
    action.type === "trade"
      ? `${action.side?.toUpperCase()} ${action.quantity} ${action.ticker}${
          action.price ? ` @ ${action.price.toFixed(2)}` : ""
        }`
      : `${action.action?.toUpperCase()} ${action.ticker}`;
  return (
    <div
      data-testid="chat-action"
      className={`tabnum mt-1 rounded border px-2 py-1 text-xs ${
        ok
          ? "border-up/40 bg-up/10 text-up"
          : "border-down/40 bg-down/10 text-down"
      }`}
    >
      <span className="font-semibold">{ok ? "✓" : "✕"}</span> {label}
      {!ok && action.message ? <span className="opacity-80"> — {action.message}</span> : null}
    </div>
  );
}

export function ChatPanel({ onActions }: { onActions: () => void }) {
  const { messages, pending, send } = useChat(onActions);
  const [open, setOpen] = useState(true);
  const [draft, setDraft] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, pending]);

  if (!open) {
    return (
      <button
        type="button"
        data-testid="chat-open"
        onClick={() => setOpen(true)}
        className="flex h-full w-10 flex-col items-center justify-center gap-2 border-l border-border bg-panel-2 text-xs text-muted hover:text-accent"
      >
        <span className="[writing-mode:vertical-rl]">AI Assistant</span>
      </button>
    );
  }

  return (
    <aside
      className="panel flex h-full w-full flex-col border-l"
      data-testid="chat-panel"
    >
      <div className="flex items-center justify-between border-b border-border px-3 py-2">
        <h2 className="panel-header text-accent">FinAlly Assistant</h2>
        <button
          type="button"
          data-testid="chat-collapse"
          onClick={() => setOpen(false)}
          className="text-xs text-faint hover:text-text"
          title="Collapse"
        >
          ⟩
        </button>
      </div>

      <div
        ref={scrollRef}
        className="flex-1 space-y-3 overflow-y-auto px-3 py-3"
        data-testid="chat-messages"
      >
        {messages.length === 0 && (
          <p className="text-xs text-faint">
            Ask about your portfolio, request analysis, or say “Buy 5 AAPL”.
          </p>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            data-testid="chat-message"
            data-role={m.role}
            className={m.role === "user" ? "text-right" : "text-left"}
          >
            <div
              className={`inline-block max-w-[92%] rounded-lg px-3 py-2 text-sm ${
                m.role === "user"
                  ? "bg-blue/15 text-text"
                  : "bg-panel-2 text-text"
              }`}
            >
              <span className="whitespace-pre-wrap">{m.content}</span>
            </div>
            {m.actions?.map((a, j) => (
              <div key={j} className="text-left">
                <ActionChip action={a} />
              </div>
            ))}
          </div>
        ))}
        {pending && (
          <div data-testid="chat-loading" className="text-left text-xs text-muted">
            <span className="inline-flex gap-1">
              <span className="animate-pulse">FinAlly is thinking…</span>
            </span>
          </div>
        )}
      </div>

      <form
        className="flex items-center gap-2 border-t border-border px-3 py-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(draft);
          setDraft("");
        }}
      >
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={pending}
          data-testid="chat-input"
          placeholder={pending ? "Waiting for reply…" : "Message FinAlly…"}
          className="flex-1 rounded border border-border bg-panel-2 px-2 py-1.5 text-sm text-text outline-none focus:border-blue disabled:opacity-50"
        />
        <button
          type="submit"
          data-testid="chat-send"
          disabled={pending || !draft.trim()}
          className="rounded bg-purple px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-40"
        >
          Send
        </button>
      </form>
    </aside>
  );
}
