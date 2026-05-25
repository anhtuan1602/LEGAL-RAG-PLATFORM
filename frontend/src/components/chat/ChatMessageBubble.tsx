"use client";

import type { ChatMessage } from "./chatTypes";

interface ChatMessageBubbleProps {
  message: ChatMessage;
}

export function ChatMessageBubble({ message }: ChatMessageBubbleProps) {
  const citationId = (index: number) => `citation-${message.id}-${index}`;

  return (
    <article className={`message-row ${message.role}`}>
      <div className={`bubble ${message.role}`}>
        <div className="bubble-header">
          <span>{message.role === "assistant" ? "Assistant" : "You"}</span>
          <span>{message.role === "assistant" ? "Retrieved answer" : "Prompt"}</span>
        </div>

        <div className="bubble-content">{message.content || (message.role === "assistant" ? "Thinking..." : "")}</div>

        {message.role === "assistant" && message.citations.length > 0 ? (
          <div className="bubble-meta">
            <div className="citation-strip">
              {message.citations.map((citation, index) => (
                <a key={citationId(index)} href={`#${citationId(index)}`} className="citation-badge">
                  <span>p. {citation.page ?? "?"}</span>
                  <span>§{citation.paragraph ?? "?"}</span>
                </a>
              ))}
            </div>

            {message.citations.map((citation, index) => (
              <section key={`${citationId(index)}-detail`} id={citationId(index)} className="citation-detail">
                <strong>
                  Source {index + 1}
                  {citation.source ? ` · ${citation.source}` : ""}
                </strong>
                <div className="citation-detail-meta">
                  Page {citation.page ?? "?"} · Paragraph {citation.paragraph ?? "?"} · Chunk {citation.chunk_id ?? "?"}
                </div>
                {citation.excerpt ? <p>{citation.excerpt}</p> : null}
              </section>
            ))}
          </div>
        ) : null}
      </div>
    </article>
  );
}
