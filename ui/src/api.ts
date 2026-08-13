import type {
  BBox,
  ChatResponse,
  HealthResponse,
  MonitoringSummary,
  NdviResponse,
  SceneSearchResponse,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string | Array<{ msg: string }> };
      if (typeof body.detail === "string") message = body.detail;
      if (Array.isArray(body.detail)) message = body.detail.map((item) => item.msg).join("; ");
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/api/v1/health"),

  chat: (question: string, conversationId?: string) =>
    request<ChatResponse>("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify({
        question,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      }),
    }),

  feedback: (responseId: string, rating: -1 | 1) =>
    request<{ feedback_id: string }>("/api/v1/feedback", {
      method: "POST",
      body: JSON.stringify({ response_id: responseId, rating }),
    }),

  monitoring: (days = 14) =>
    request<MonitoringSummary>(`/api/v1/monitoring/summary?days=${days}`),

  searchScenes: (input: {
    bbox: BBox;
    start_date: string;
    end_date: string;
    max_cloud_cover: number;
    limit: number;
  }) =>
    request<SceneSearchResponse>("/api/v1/scenes/search", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  analyzeNdvi: (input: {
    item_id: string;
    bbox: BBox;
    mask: { exclude_water: boolean; exclude_cirrus: boolean };
  }) =>
    request<NdviResponse>("/api/v1/analysis/ndvi", {
      method: "POST",
      body: JSON.stringify(input),
    }),
};
