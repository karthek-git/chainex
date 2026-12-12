export type ReplyType = "proposal" | "question" | "data_gap" | "decline";

export interface Reply { type: ReplyType; text: string; }

export interface PlanLine {
  supplier_id: number; supplier: string; product_id: number; product: string;
  warehouse_id: number; warehouse: string; week: number; quantity: number;
  before?: number; price?: number | null; spend?: number | null; arrival_week?: number | null;
}

export interface Diff {
  cost_before: number; cost_after: number; delta: number;
  parts: { name: string; label: string; before: number; after: number }[];
  lost_before: number; lost_after: number;
  counts: { added: number; removed: number; changed: number };
  added: PlanLine[]; removed: PlanLine[]; changed: PlanLine[];
  by_supplier: { supplier_id: number; supplier: string; before: number; after: number }[];
}

export interface RuleView {
  id: string; name: string; description?: string; summary: string;
  assumptions?: string[]; evidence?: { file_name?: string; quote: string; note?: string }[];
}

export interface Pending {
  text: string; message: string; explanation: string; cost: number; diff: Diff;
  rules_after: { id: string; summary: string }[];
}

export interface ChatEntry { role: "planner" | "assistant"; text: string; type?: string; }
export interface CostStep { step: number; label: string; cost: number; }
export interface DataIssue { kind: string; message: string; }

export interface AppState {
  ready: boolean;
  busy: { kind: string; seconds: number } | null;
  rules: RuleView[]; pending: Pending | null;
  cost: number; cost_parts: Record<string, number>; basic_cost: number; order_lines: number;
  conversation: ChatEntry[]; cost_history: CostStep[]; history_count: number;
  data_issues: DataIssue[]; persistent: boolean;
}

export interface HistoryEntry {
  id: string; at: string; operation: "add" | "replace" | "remove"; rule_ids: string[];
  message: string; summary: string; explanation: string; cost_before: number; cost_after: number;
}

export interface PlanSummary {
  cost: number; cost_parts: Record<string, number>; lost_sales: number; basic_cost: number; lines: PlanLine[];
}

export interface Attachment { name: string; content_base64: string; }

// --- the bonus tracks ---------------------------------------------------------------------------------------

export type PlanStatus = "open" | "reviewing" | "active";

/** Track A: something found in the planners' log. */
export interface PatternView {
  id: string; kind: string; status: "proposed" | "not_proposed"; title: string; summary: string;
  support: number; against: number; confidence: "high" | "medium" | "low" | "";
  sample_ids: number[]; in_horizon: boolean; reason: string; notes: string[];
  rule: unknown | null; rule_summary?: string; status_in_plan: PlanStatus | null;
}

export type Risk = "high" | "medium" | "low" | "none";
export interface NewsView {
  file_name: string; title: string; source: string; date: string; risk: Risk; why: string; topic: string;
  products: string[]; suppliers: { id: number; name: string }[]; ask_supplier_ids: number[];
}
export interface InquiryView {
  id: string; supplier_id: number; supplier_name: string; to: string; news_file: string; topic: string;
  subject: string; body: string; purpose: string; sent: boolean;
}
export interface CandidateView {
  id: string; title: string; quote: string; certainty: "clear" | "assumed"; name: string; summary: string;
  assumptions: string[]; problems: string[]; status_in_plan: PlanStatus;
}
export interface ReplyView {
  supplier_id: number; supplier_name: string; file_name: string; text: string; useful: boolean; summary: string;
  no_effect: string[]; candidates: CandidateView[];
}
export interface BonusState {
  ready: boolean; busy: string | null; patterns: PatternView[];
  log: { rows: number; accepted: number; changed: number; rejected: number; first: string; last: string } | null;
  news: NewsView[] | null; inquiries: InquiryView[] | null; replies: ReplyView[] | null;
}
