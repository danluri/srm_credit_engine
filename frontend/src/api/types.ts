// API response types — keep amounts as strings to preserve Decimal precision
// (the backend ships them as JSON strings via orjson's OPT_PASSTHROUGH_DECIMAL).

export interface ReceivableType {
  code: string;
  name: string;
  monthly_spread: string;
  description: string;
}

export interface Assignor {
  id: string;
  legal_name: string;
  tax_id: string;
  country: string;
  is_active: boolean;
}

export interface PricingResponse {
  present_value_amount: string;
  present_value_currency: string;
  discount_amount: string;
  discount_currency: string;
  effective_monthly_rate: string;
  applied_exchange_rate: string | null;
}

export interface TransactionLineRequest {
  receivable_type_code: string;
  face_value_amount: string;
  face_value_currency: string;
  issue_date: string;
  maturity_date: string;
  external_reference?: string;
}

export interface CreateTransactionRequest {
  assignor_id: string;
  settlement_currency: string;
  base_monthly_rate: string;
  lines: TransactionLineRequest[];
}

export interface TransactionLineView {
  receivable_id: string;
  face_value_amount: string;
  face_value_currency: string;
  present_value_amount: string;
  present_value_currency: string;
  discount_amount: string;
  effective_monthly_rate: string;
  applied_exchange_rate: string | null;
}

export interface TransactionResponse {
  id: string;
  assignor_id: string;
  settlement_currency: string;
  status: "PENDING" | "SETTLED" | "CANCELLED";
  total_present_value: string;
  total_face_value: string;
  total_discount: string;
  version: number;
  lines: TransactionLineView[];
}

export interface SettlementRow {
  transaction_id: string;
  assignor_id: string;
  assignor_name: string;
  settlement_currency: string;
  total_face_value: string;
  total_present_value: string;
  total_discount: string;
  status: string;
  requested_at: string;
  settled_at: string | null;
}

export interface SettlementPage {
  rows: SettlementRow[];
  total: number;
  limit: number;
  offset: number;
}

export interface RiskExplanationResponse {
  explanation: string;
  confidence: string;
}

export interface ApiError {
  code: string;
  message: string;
  details?: unknown;
}
