import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";

import { api } from "@/api/client";
import { useAssignors, useReceivableTypes } from "@/hooks/useCatalog";
import { formatMoney, formatPercent } from "@/lib/format";
import type {
  PricingResponse,
  TransactionLineRequest,
  TransactionResponse,
} from "@/api/types";

interface LineDraft extends TransactionLineRequest {
  localId: number;
}

const CURRENCIES = ["BRL", "USD", "EUR"];

function defaultLine(nextId: number, defaultCode: string): LineDraft {
  const today = new Date();
  const iso = today.toISOString().slice(0, 10);
  const maturity = new Date(today.getTime() + 30 * 86_400_000)
    .toISOString()
    .slice(0, 10);
  return {
    localId: nextId,
    receivable_type_code: defaultCode,
    face_value_amount: "1000.00",
    face_value_currency: "BRL",
    issue_date: iso,
    maturity_date: maturity,
    external_reference: "",
  };
}

export function OperatorPanel() {
  const types = useReceivableTypes();
  const assignors = useAssignors();

  const [assignorId, setAssignorId] = useState<string>("");
  const [settlementCurrency, setSettlementCurrency] = useState("BRL");
  const [baseRate, setBaseRate] = useState("0.01");
  const [lines, setLines] = useState<LineDraft[]>([]);
  const [simulation, setSimulation] = useState<PricingResponse | null>(null);
  const [submitted, setSubmitted] = useState<TransactionResponse | null>(null);

  const defaultCode = types.data?.[0]?.code ?? "DUPLICATA_MERCANTIL";

  const simulate = useMutation({
    mutationFn: api.simulatePricing,
    onSuccess: (data) => setSimulation(data),
  });

  const create = useMutation({
    mutationFn: api.createTransaction,
    onSuccess: (data) => {
      setSubmitted(data);
      setLines([]);
    },
  });

  const totalFace = useMemo(
    () =>
      lines.reduce((acc, l) => acc + Number.parseFloat(l.face_value_amount || "0"), 0),
    [lines],
  );

  const handleAddLine = () => {
    setLines((prev) => [...prev, defaultLine(prev.length + 1, defaultCode)]);
  };

  const updateLine = (localId: number, patch: Partial<LineDraft>) => {
    setLines((prev) =>
      prev.map((l) => (l.localId === localId ? { ...l, ...patch } : l)),
    );
  };

  const handleSimulate = (line: LineDraft) => {
    setSimulation(null);
    simulate.mutate({
      receivable_type_code: line.receivable_type_code,
      face_value_amount: line.face_value_amount,
      face_value_currency: line.face_value_currency,
      settlement_currency: settlementCurrency,
      issue_date: line.issue_date,
      maturity_date: line.maturity_date,
      base_monthly_rate: baseRate,
    });
  };

  const handleCreate = () => {
    if (!assignorId || lines.length === 0) return;
    create.mutate({
      assignor_id: assignorId,
      settlement_currency: settlementCurrency,
      base_monthly_rate: baseRate,
      lines: lines.map(({ localId: _lid, ...rest }) => rest),
    });
  };

  return (
    <div>
      <div className="card">
        <h2>Transaction Builder</h2>
        <div className="row">
          <label>
            Assignor
            <select
              value={assignorId}
              onChange={(e) => setAssignorId(e.target.value)}
            >
              <option value="">Select…</option>
              {assignors.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.legal_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Settlement currency
            <select
              value={settlementCurrency}
              onChange={(e) => setSettlementCurrency(e.target.value)}
            >
              {CURRENCIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Base monthly rate (decimal)
            <input
              type="number"
              step="0.001"
              min="0"
              max="0.999"
              value={baseRate}
              onChange={(e) => setBaseRate(e.target.value)}
            />
          </label>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>Receivables</h2>
          <button type="button" onClick={handleAddLine}>
            + Add line
          </button>
        </div>
        {lines.length === 0 && <p>No receivables yet — add at least one to settle.</p>}
        {lines.map((line) => (
          <div key={line.localId} className="card" style={{ marginTop: "1rem" }}>
            <div className="row">
              <label>
                Type
                <select
                  value={line.receivable_type_code}
                  onChange={(e) => updateLine(line.localId, { receivable_type_code: e.target.value })}
                >
                  {types.data?.map((t) => (
                    <option key={t.code} value={t.code}>
                      {t.name} ({formatPercent(t.monthly_spread)})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Face value
                <input
                  type="number"
                  step="0.01"
                  value={line.face_value_amount}
                  onChange={(e) => updateLine(line.localId, { face_value_amount: e.target.value })}
                />
              </label>
              <label>
                Currency
                <select
                  value={line.face_value_currency}
                  onChange={(e) => updateLine(line.localId, { face_value_currency: e.target.value })}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label>
                Issue date
                <input
                  type="date"
                  value={line.issue_date}
                  onChange={(e) => updateLine(line.localId, { issue_date: e.target.value })}
                />
              </label>
              <label>
                Maturity
                <input
                  type="date"
                  value={line.maturity_date}
                  onChange={(e) => updateLine(line.localId, { maturity_date: e.target.value })}
                />
              </label>
            </div>
            <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem" }}>
              <button type="button" onClick={() => handleSimulate(line)}>
                Simulate
              </button>
              <button
                type="button"
                onClick={() =>
                  setLines((prev) => prev.filter((l) => l.localId !== line.localId))
                }
                style={{ background: "#374151", color: "#e5e7eb" }}
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </div>

      {simulate.isError && (
        <div className="card error">Simulation failed: {(simulate.error as Error).message}</div>
      )}

      {simulation && (
        <div className="card">
          <h3>Simulation result</h3>
          <div className="stats">
            <div className="stat">
              <div className="label">Present value</div>
              <div className="value">
                {formatMoney(simulation.present_value_amount, simulation.present_value_currency)}
              </div>
            </div>
            <div className="stat">
              <div className="label">Discount</div>
              <div className="value">
                {formatMoney(simulation.discount_amount, simulation.discount_currency)}
              </div>
            </div>
            <div className="stat">
              <div className="label">Effective monthly rate</div>
              <div className="value">{formatPercent(simulation.effective_monthly_rate)}</div>
            </div>
            {simulation.applied_exchange_rate && (
              <div className="stat">
                <div className="label">Applied FX</div>
                <div className="value">{simulation.applied_exchange_rate}</div>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="card">
        <div className="stats">
          <div className="stat">
            <div className="label">Lines</div>
            <div className="value">{lines.length}</div>
          </div>
          <div className="stat">
            <div className="label">Sum of face values (raw)</div>
            <div className="value">{totalFace.toFixed(2)}</div>
          </div>
        </div>
        <button
          type="button"
          onClick={handleCreate}
          disabled={!assignorId || lines.length === 0 || create.isPending}
        >
          {create.isPending ? "Settling…" : "Create & Settle Transaction"}
        </button>
        {create.isError && (
          <div className="error">Failed: {(create.error as Error).message}</div>
        )}
      </div>

      {submitted && (
        <div className="card">
          <h3>Settled transaction</h3>
          <p>
            <span className={`status ${submitted.status}`}>{submitted.status}</span>
            <span style={{ marginLeft: "1rem", color: "var(--muted)" }}>
              id: {submitted.id}
            </span>
          </p>
          <div className="stats">
            <div className="stat">
              <div className="label">Total face</div>
              <div className="value">
                {formatMoney(submitted.total_face_value, submitted.settlement_currency)}
              </div>
            </div>
            <div className="stat">
              <div className="label">Total present</div>
              <div className="value">
                {formatMoney(submitted.total_present_value, submitted.settlement_currency)}
              </div>
            </div>
            <div className="stat">
              <div className="label">Total discount</div>
              <div className="value">
                {formatMoney(submitted.total_discount, submitted.settlement_currency)}
              </div>
            </div>
            <div className="stat">
              <div className="label">Version</div>
              <div className="value">{submitted.version}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
