export interface Source {
  n: number;
  title: string;
  source: string;
  score: number;
  rerank_score: number | null;
}

export interface AskResponse {
  answer: string;
  sources: Source[];
  cited: number[];
  timings_ms: { retrieval: number; generation: number };
  generation: "llm" | "extractive" | "extractive_fallback" | "extractive_guard" | "none";
}

export async function ask(question: string): Promise<AskResponse> {
  const response = await fetch("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
