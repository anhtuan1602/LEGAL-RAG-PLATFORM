export type Citation = {
  source?: string | null;
  page?: number | null;
  paragraph?: number | null;
  chunk_id?: number | null;
  score?: number | null;
  excerpt?: string | null;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
};
