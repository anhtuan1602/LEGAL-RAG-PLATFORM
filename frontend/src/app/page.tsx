import { ChatInterface } from "@/components/chat/ChatInterface";

export default function Page() {
  return (
    <main className="app-shell">
      <section className="hero panel">
        <div className="hero-copy-stack">
          <p className="eyebrow">Naive RAG console</p>
          <h1>Search the statute like a conversation, not a form.</h1>
          <p className="hero-copy">
            A focused legal assistant with streaming answers, citation badges, and a visual layout designed
            to feel more like a product than a notebook export.
          </p>
        </div>

        <div className="hero-badges">
          <span>FAISS retrieval</span>
          <span>Cloudflare embeddings</span>
          <span>Groq generation</span>
        </div>
      </section>

      <section className="panel chat-panel">
        <ChatInterface />
      </section>
    </main>
  );
}
