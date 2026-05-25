"use client";

import { useMemo, useRef, useState } from "react";

import { ChatMessageBubble } from "./ChatMessageBubble";
import type { ChatMessage } from "./chatTypes";

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";

type StreamEvent =
  | { type: "chunk"; content: string }
  | { type: "done"; answer: string; sources: ChatMessage["citations"] };

function newId() {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }

  return `msg-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function updateAssistantMessage(
  messages: ChatMessage[],
  messageId: string,
  updater: (message: ChatMessage) => ChatMessage,
) {
  return messages.map((message) => (message.id === messageId ? updater(message) : message));
}

function parseSseEvent(rawEvent: string): StreamEvent | null {
  const dataLine = rawEvent
    .split("\n")
    .map((line) => line.trim())
    .find((line) => line.startsWith("data:"));

  if (!dataLine) {
    return null;
  }

  try {
    return JSON.parse(dataLine.replace(/^data:\s*/, "")) as StreamEvent;
  } catch {
    return null;
  }
}

export function ChatInterface() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuestion, setLastQuestion] = useState<string>("");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const hasMessages = messages.length > 0;
  const displayedPrompt = useMemo(() => {
    if (error) {
      return error;
    }

    if (isStreaming) {
      return "Streaming response from the backend...";
    }

    return "Ask about the statute and the assistant will cite page-level evidence.";
  }, [error, isStreaming]);

  const scrollToBottom = () => {
    scrollRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  };

  const appendUserMessage = (content: string) => {
    setMessages((current) => [
      ...current,
      {
        id: newId(),
        role: "user",
        content,
        citations: [],
      },
    ]);
  };

  const appendAssistantPlaceholder = () => {
    const messageId = newId();
    setMessages((current) => [
      ...current,
      {
        id: messageId,
        role: "assistant",
        content: "",
        citations: [],
      },
    ]);
    return messageId;
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const trimmed = input.trim();
    if (!trimmed || isStreaming) {
      return;
    }

    setError(null);
    setInput("");
    setLastQuestion(trimmed);
    appendUserMessage(trimmed);
    const assistantId = appendAssistantPlaceholder();
    setIsStreaming(true);

    try {
      const response = await fetch(`${BACKEND_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify({ query: trimmed }),
      });

      if (!response.ok || !response.body) {
        throw new Error(`Backend request failed with status ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          break;
        }

        buffer += decoder.decode(value, { stream: true });

        let splitIndex = buffer.indexOf("\n\n");
        while (splitIndex !== -1) {
          const rawEvent = buffer.slice(0, splitIndex).trim();
          buffer = buffer.slice(splitIndex + 2);

          if (rawEvent) {
            const parsed = parseSseEvent(rawEvent);
            if (parsed?.type === "chunk") {
              setMessages((current) =>
                updateAssistantMessage(current, assistantId, (message) => ({
                  ...message,
                  content: `${message.content}${parsed.content}`,
                })),
              );
            } else if (parsed?.type === "done") {
              setMessages((current) =>
                updateAssistantMessage(current, assistantId, (message) => ({
                  ...message,
                  content: parsed.answer || message.content,
                  citations: parsed.sources,
                })),
              );
            }
          }

          splitIndex = buffer.indexOf("\n\n");
        }
      }

      if (buffer.trim()) {
        const parsed = parseSseEvent(buffer.trim());
        if (parsed?.type === "done") {
          setMessages((current) =>
            updateAssistantMessage(current, assistantId, (message) => ({
              ...message,
              content: parsed.answer || message.content,
              citations: parsed.sources,
            })),
          );
        }
      }

      scrollToBottom();
    } catch (streamError) {
      const message = streamError instanceof Error ? streamError.message : "Unable to reach the backend.";
      setError(message);
      setMessages((current) =>
        updateAssistantMessage(current, assistantId, (assistant) => ({
          ...assistant,
          content: `Request failed: ${message}`,
        })),
      );
    } finally {
      setIsStreaming(false);
    }
  };

  return (
    <div className="chat-shell">
      <aside className="chat-aside">
        <div className="eyebrow">Legal RAG workspace</div>
        <h2>Fast answers with evidence from the statute.</h2>
        <p>
          This interface streams responses from the FastAPI backend and surfaces page / paragraph citations
          directly in the conversation.
        </p>

        <div className="metric-grid">
          <div className="metric-card">
            <span>Retrieval</span>
            <strong>FAISS</strong>
          </div>
          <div className="metric-card">
            <span>Embeddings</span>
            <strong>Cloudflare</strong>
          </div>
          <div className="metric-card">
            <span>Chat model</span>
            <strong>Groq Llama</strong>
          </div>
        </div>

        <div className="note-card">
          <div className="note-title">Current focus</div>
          <p>{lastQuestion || "No question asked yet."}</p>
        </div>
      </aside>

      <section className="chat-panel-inner">
        <div className="chat-log">
          {messages.length > 0 ? (
            messages.map((message) => <ChatMessageBubble key={message.id} message={message} />)
          ) : (
            <div className="empty-state">
              <div className="empty-state-kicker">Start a conversation</div>
              <h3>Ask a clause, definition, or legal concept.</h3>
              <p>{displayedPrompt}</p>
            </div>
          )}
          <div ref={scrollRef} />
        </div>

        <form className="chat-form" onSubmit={handleSubmit}>
          <div className="input-shell">
            <textarea
              className="field"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Ask a question about the legal PDF..."
              rows={3}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void handleSubmit(event as unknown as React.FormEvent<HTMLFormElement>);
                }
              }}
            />
            <div className="status-line">{displayedPrompt}</div>
          </div>

          <div className="form-actions">
            <button className="send-button" type="submit" disabled={isStreaming || !input.trim()}>
              {isStreaming ? "Working..." : "Send question"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
