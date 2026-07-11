"use client";

import { useCallback, useEffect, useState } from "react";
import { getChatHistory, sendChat } from "@/lib/api";
import { ApiRequestError } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

/**
 * Chat history plus a single in-flight send. The input stays disabled while
 * `pending` is true to prevent duplicate submissions.
 */
export function useChat(onActions: () => void) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    getChatHistory()
      .then((r) => setMessages(r.messages ?? []))
      .catch(() => undefined);
  }, []);

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || pending) return;
      setPending(true);
      setMessages((m) => [...m, { role: "user", content: trimmed }]);
      try {
        const res = await sendChat(trimmed);
        setMessages((m) => [
          ...m,
          { role: "assistant", content: res.message, actions: res.actions },
        ]);
        if (res.actions?.some((a) => a.status === "success")) onActions();
      } catch (err) {
        const message =
          err instanceof ApiRequestError
            ? err.message
            : "Chat is unavailable right now.";
        setMessages((m) => [
          ...m,
          { role: "assistant", content: message, actions: [] },
        ]);
      } finally {
        setPending(false);
      }
    },
    [pending, onActions],
  );

  return { messages, pending, send };
}
