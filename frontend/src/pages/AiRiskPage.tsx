import { useState } from "react";
import { useMutation } from "@tanstack/react-query";

import { api } from "@/api/client";
import { useReceivableTypes } from "@/hooks/useCatalog";

export function AiRiskPage() {
  const types = useReceivableTypes();
  const [form, setForm] = useState({
    receivable_type_code: "DUPLICATA_MERCANTIL",
    face_value_amount: 10_000,
    face_value_currency: "BRL",
    effective_monthly_rate: 0.025,
    term_in_days: 30,
    settlement_currency: "BRL",
  });

  const mutation = useMutation({ mutationFn: api.riskExplanation });

  const update = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  return (
    <div>
      <div className="card">
        <h2>AI Risk Explanation</h2>
        <p>
          Natural-language narrative for the currently-open receivable. Falls
          back to a deterministic rule-based explainer when no LLM key is set.
        </p>
        <div className="row">
          <label>
            Type
            <select
              value={form.receivable_type_code}
              onChange={(e) => update("receivable_type_code", e.target.value)}
            >
              {types.data?.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Face value
            <input
              type="number"
              value={form.face_value_amount}
              onChange={(e) =>
                update("face_value_amount", Number.parseFloat(e.target.value))
              }
            />
          </label>
          <label>
            Face currency
            <select
              value={form.face_value_currency}
              onChange={(e) => update("face_value_currency", e.target.value)}
            >
              <option>BRL</option>
              <option>USD</option>
              <option>EUR</option>
            </select>
          </label>
          <label>
            Settlement currency
            <select
              value={form.settlement_currency}
              onChange={(e) => update("settlement_currency", e.target.value)}
            >
              <option>BRL</option>
              <option>USD</option>
              <option>EUR</option>
            </select>
          </label>
          <label>
            Effective monthly rate
            <input
              type="number"
              step="0.001"
              value={form.effective_monthly_rate}
              onChange={(e) =>
                update("effective_monthly_rate", Number.parseFloat(e.target.value))
              }
            />
          </label>
          <label>
            Term (days)
            <input
              type="number"
              min="1"
              value={form.term_in_days}
              onChange={(e) => update("term_in_days", Number.parseInt(e.target.value, 10))}
            />
          </label>
        </div>
        <button
          type="button"
          style={{ marginTop: "1rem" }}
          onClick={() => mutation.mutate(form)}
          disabled={mutation.isPending}
        >
          {mutation.isPending ? "Analyzing…" : "Explain"}
        </button>
        {mutation.isError && (
          <div className="error">{(mutation.error as Error).message}</div>
        )}
      </div>

      {mutation.data && (
        <div className="card">
          <h3>Explanation ({mutation.data.confidence})</h3>
          <pre className="explanation">{mutation.data.explanation}</pre>
        </div>
      )}
    </div>
  );
}
