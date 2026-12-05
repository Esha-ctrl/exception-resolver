// Typed client for the approval API (api/app.py). All calls go to /api, proxied by Vite.

export type Params = Record<string, unknown>;

export interface InboxRow {
  id: number;
  action: string;
  risk_tier: number | null;
  policy_ok: boolean | null;
  status: string;
  variant: string;
  model: string;
  created_at: string;
  case_id: string;
  type: string;
  source: string;
  excerpt: string;
}

export interface Change {
  record: string;
  field: string;
  before: unknown;
  after: unknown;
}

export interface Diff {
  kind: "write" | "draft" | "manual" | "none";
  changes: Change[];
  note: string;
}

export interface AuditRow {
  id?: number;
  ts: string;
  actor: string;
  step: string;
  detail: Record<string, unknown>;
  proposal_id?: number | null;
  case_id?: string | null;
}

export interface Detail {
  proposal: {
    id: number;
    event_id: number;
    action: string;
    params: Params;
    rationale: string;
    evidence: string[];
    risk_tier: number | null;
    policy_ok: boolean | null;
    policy_reasons: string[];
    status: string;
    variant: string;
    model: string;
    cost_usd: string;
    latency_ms: number;
    tool_calls: number;
  };
  event: {
    case_id: string;
    type: string;
    source: string;
    message: string;
    payload: Record<string, unknown>;
  };
  diff: Diff;
  diff_source: "live" | "recorded";
  executable: boolean;
  audit: AuditRow[];
}

export interface PolicyResult {
  tier: number;
  ok: boolean;
  reasons: string[];
  value_eur: number;
  auto_execute: boolean;
}

export interface Edit {
  action?: string;
  params?: Params;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: unknown }).detail ?? body;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body as T;
}

export const api = {
  inbox: (all: boolean) => call<InboxRow[]>(`/inbox${all ? "?all=true" : ""}`),
  detail: (id: number) => call<Detail>(`/proposals/${id}`),
  check: (id: number, reviewer: string, edit: Edit) =>
    call<{ policy: PolicyResult; diff: Diff }>(`/proposals/${id}/check`, {
      method: "POST",
      body: JSON.stringify({ reviewer, ...edit }),
    }),
  approve: (id: number, reviewer: string, reason: string, edit: Edit) =>
    call<{ status: string; result: unknown; policy: PolicyResult }>(`/proposals/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ reviewer, reason, ...edit }),
    }),
  reject: (id: number, reviewer: string, reason: string) =>
    call<{ status: string }>(`/proposals/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reviewer, reason }),
    }),
  audit: () => call<AuditRow[]>(`/audit`),
};

export const ACTIONS = [
  "update_receipt_date",
  "draft_customer_notice",
  "create_rfq",
  "reallocate_stock",
  "post_inventory_adjustment",
  "request_recount",
  "update_sales_order",
  "split_delivery",
  "draft_decline",
  "escalate",
] as const;
