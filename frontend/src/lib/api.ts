export type Status = "queued" | "processing" | "done" | "failed";
export type Sentiment = "Positive" | "Negative" | "Neutral";

export interface TranscriptSummary {
  id: string;
  title: string;
  filename: string;
  created_at: string;
  status: Status;
  progress: number;
  stage: string | null;
  error: string | null;
  analyzed_at: string | null;
  statement_count: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  net_sentiment: number | null;
}

export interface Statement {
  id: number;
  position: number;
  speaker: string;
  role: string;
  text: string;
  sentiment: Sentiment | null;
  confidence: number | null;
  score: number | null;
  emotion: string | null;
  focus_areas: string[] | null;
}

/** A statement once analysis has finished: every model field is filled in. */
export type AnalyzedStatement = Statement & {
  sentiment: Sentiment;
  confidence: number;
  score: number;
  emotion: string;
  focus_areas: string[];
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

// Requests go to this app's own /api route, which forwards them to FastAPI.
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError("Couldn't reach the server. Check your connection and try again.", 0);
  }

  if (!response.ok) {
    let message = `Something went wrong (HTTP ${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // Not JSON; keep the generic message.
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  listTranscripts: () => request<TranscriptSummary[]>("/transcripts"),

  getTranscript: (id: string) => request<TranscriptSummary>(`/transcripts/${id}`),

  getStatements: (id: string) => request<Statement[]>(`/transcripts/${id}/statements`),

  uploadTranscript: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<TranscriptSummary>("/transcripts", { method: "POST", body });
  },

  analyzeSample: () => request<TranscriptSummary>("/transcripts/sample", { method: "POST" }),

  retry: (id: string) => request<TranscriptSummary>(`/transcripts/${id}/retry`, { method: "POST" }),

  deleteTranscript: (id: string) => request<void>(`/transcripts/${id}`, { method: "DELETE" }),

  exportUrl: (id: string) => `/api/transcripts/${id}/export.csv`,

  sampleUrl: "/api/sample.docx",
};

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong.";
}

export function isAnalyzed(statements: Statement[]): statements is AnalyzedStatement[] {
  return statements.every((s) => s.sentiment !== null && s.score !== null);
}
