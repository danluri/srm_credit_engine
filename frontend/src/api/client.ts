import type {
  Assignor,
  CreateTransactionRequest,
  PricingResponse,
  ReceivableType,
  RiskExplanationResponse,
  SettlementPage,
  TransactionResponse,
} from "@/api/types";

const API_BASE = import.meta.env.DEV ? "" : import.meta.env.VITE_API_URL ?? "";
const API_KEY = import.meta.env.VITE_API_KEY ?? "dev-local-key";

async function request<T>(
  path: string,
  init: RequestInit = {},
  { auth = false }: { auth?: boolean } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    ...((init.headers as Record<string, string>) ?? {}),
  };
  if (auth) headers["X-API-Key"] = API_KEY;

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let message = resp.statusText;
    try {
      const body = await resp.json();
      message = body.message ?? message;
    } catch {
      /* swallow — body wasn't JSON */
    }
    throw new Error(message || `HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export const api = {
  receivableTypes: () => request<ReceivableType[]>("/api/v1/catalog/receivable-types"),
  assignors: () => request<Assignor[]>("/api/v1/catalog/assignors"),
  simulatePricing: (body: {
    receivable_type_code: string;
    face_value_amount: string;
    face_value_currency: string;
    settlement_currency: string;
    issue_date: string;
    maturity_date: string;
    base_monthly_rate: string;
  }) =>
    request<PricingResponse>("/api/v1/pricing/simulate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  createTransaction: (body: CreateTransactionRequest) =>
    request<TransactionResponse>(
      "/api/v1/transactions",
      { method: "POST", body: JSON.stringify(body) },
      { auth: true },
    ),
  settlementStatement: (params: {
    start_date: string;
    end_date: string;
    limit: number;
    offset: number;
    assignor_id?: string;
    currency?: string;
  }) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<SettlementPage>(
      `/api/v1/reports/settlement-statement?${qs.toString()}`,
      {},
      { auth: true },
    );
  },
  riskExplanation: (body: {
    receivable_type_code: string;
    face_value_amount: number;
    face_value_currency: string;
    effective_monthly_rate: number;
    term_in_days: number;
    settlement_currency: string;
  }) =>
    request<RiskExplanationResponse>("/api/v1/ai/risk-explanation", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
