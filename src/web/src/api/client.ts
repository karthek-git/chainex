import type { AppState, Attachment, BonusState, HistoryEntry, CostStep, PlanSummary, Reply } from "./types";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError((data as { error?: string }).error ?? response.statusText, response.status);
  return data as T;
}

export const api = {
  state: () => call<AppState>("GET", "/api/state"),
  planSummary: () => call<PlanSummary>("GET", "/api/plan/summary"),
  history: () => call<{ history: HistoryEntry[]; cost_history: CostStep[] }>("GET", "/api/history"),
  message: (text: string, files: Attachment[]) => call<Reply>("POST", "/message", { text, files }),
  approve: () => call<unknown>("POST", "/approve", {}),
  reject: () => call<{ status: string }>("POST", "/api/reject", {}),
  reset: () => call<{ status: string }>("POST", "/reset", {}),
  bonusState: () => call<BonusState>("GET", "/api/bonus/state"),
  bonusNews: () => call<unknown>("POST", "/api/bonus/news", {}),
  bonusInquiries: (supplierIds: number[] = []) => call<unknown>("POST", "/api/bonus/inquiries", { supplier_ids: supplierIds }),
  bonusReplies: () => call<unknown>("POST", "/api/bonus/replies", {}),
  bonusReview: (id: string) => call<Reply>("POST", "/api/bonus/review", { id }),
};

export function readFile(file: File): Promise<Attachment> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const url = String(reader.result);
      resolve({ name: file.name, content_base64: url.slice(url.indexOf(",") + 1) });
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
