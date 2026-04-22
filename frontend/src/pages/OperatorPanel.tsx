import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";

import { api } from "@/api/client";
import type {
  PricingResponse,
  TransactionLineRequest,
  TransactionResponse,
} from "@/api/types";
import { useAssignors, useReceivableTypes } from "@/hooks/useCatalog";
import { formatMoney, formatPercent } from "@/lib/format";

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
  const selectedAssignor = assignors.data?.find((a) => a.id === assignorId);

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
      lines.reduce((acc, line) => {
        return acc + Number.parseFloat(line.face_value_amount || "0");
      }, 0),
    [lines],
  );

  const canSettle = Boolean(assignorId && lines.length > 0 && !create.isPending);
  const missingSetup = [
    !assignorId ? "select an assignor" : null,
    lines.length === 0 ? "add at least one receivable" : null,
  ].filter(Boolean);

  const handleAddLine = () => {
    setLines((prev) => [...prev, defaultLine(prev.length + 1, defaultCode)]);
  };

  const updateLine = (localId: number, patch: Partial<LineDraft>) => {
    setLines((prev) =>
      prev.map((line) => (line.localId === localId ? { ...line, ...patch } : line)),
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
    if (!canSettle) return;
    create.mutate({
      assignor_id: assignorId,
      settlement_currency: settlementCurrency,
      base_monthly_rate: baseRate,
      lines: lines.map(({ localId: _localId, ...rest }) => rest),
    });
  };

  return (
    <div className="operator-workspace">
      <section className="page-heading">
        <div>
          <p className="eyebrow">Operator console</p>
          <h2>Build, simulate and settle receivables</h2>
        </div>
        <span className="status-pill">ACID settlement</span>
      </section>

      <section className="summary-bar" aria-label="Operation summary">
        <div className="summary-item">
          <span>Assignor</span>
          <strong>{selectedAssignor?.legal_name ?? "Not selected"}</strong>
        </div>
        <div className="summary-item">
          <span>Lines</span>
          <strong>{lines.length}</strong>
        </div>
        <div className="summary-item">
          <span>Total face</span>
          <strong>{formatMoney(totalFace.toFixed(2), settlementCurrency)}</strong>
        </div>
        <div className="summary-item">
          <span>Settlement</span>
          <strong>{settlementCurrency}</strong>
        </div>
      </section>

      <section className="card">
        <div className="section-title">
          <span className="step-number">1</span>
          <div>
            <p className="eyebrow">Operation setup</p>
            <h2>Counterparty and settlement terms</h2>
          </div>
        </div>
        <div className="row">
          <label>
            Assignor
            <select value={assignorId} onChange={(e) => setAssignorId(e.target.value)}>
              <option value="">Select...</option>
              {assignors.data?.map((assignor) => (
                <option key={assignor.id} value={assignor.id}>
                  {assignor.legal_name}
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
              {CURRENCIES.map((currency) => (
                <option key={currency}>{currency}</option>
              ))}
            </select>
          </label>
          <label>
            Base monthly rate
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
      </section>

      <section className="card">
        <div className="section-title with-action">
          <span className="step-number">2</span>
          <div>
            <p className="eyebrow">Receivables</p>
            <h2>Build the settlement batch</h2>
          </div>
          <button type="button" onClick={handleAddLine}>
            + Add line
          </button>
        </div>

        {lines.length === 0 && (
          <div className="empty-state">
            <strong>No receivables in this batch</strong>
            <span>Add the first receivable to unlock simulation and settlement.</span>
            <button type="button" onClick={handleAddLine}>
              Add first receivable
            </button>
          </div>
        )}

        {lines.map((line) => (
          <div key={line.localId} className="line-panel">
            <div className="line-heading">
              <strong>Receivable #{line.localId}</strong>
              <span>
                {line.face_value_currency} {line.face_value_amount || "0.00"}
              </span>
            </div>
            <div className="row">
              <label>
                Type
                <select
                  value={line.receivable_type_code}
                  onChange={(e) =>
                    updateLine(line.localId, { receivable_type_code: e.target.value })
                  }
                >
                  {types.data?.map((type) => (
                    <option key={type.code} value={type.code}>
                      {type.name} ({formatPercent(type.monthly_spread)})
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
                  onChange={(e) =>
                    updateLine(line.localId, { face_value_amount: e.target.value })
                  }
                />
              </label>
              <label>
                Currency
                <select
                  value={line.face_value_currency}
                  onChange={(e) =>
                    updateLine(line.localId, { face_value_currency: e.target.value })
                  }
                >
                  {CURRENCIES.map((currency) => (
                    <option key={currency}>{currency}</option>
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
                  onChange={(e) =>
                    updateLine(line.localId, { maturity_date: e.target.value })
                  }
                />
              </label>
            </div>
            <div className="button-row">
              <button type="button" onClick={() => handleSimulate(line)}>
                Simulate line
              </button>
              <button
                type="button"
                className="secondary-button"
                onClick={() =>
                  setLines((prev) => prev.filter((item) => item.localId !== line.localId))
                }
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </section>

      {simulate.isError && (
        <div className="card error">Simulation failed: {(simulate.error as Error).message}</div>
      )}

      {simulation && (
        <section className="card">
          <div className="section-title">
            <span className="step-number">3</span>
            <div>
              <p className="eyebrow">Simulation</p>
              <h2>Latest pricing result</h2>
            </div>
          </div>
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
        </section>
      )}

      <section className="card">
        <div className="section-title">
          <span className="step-number">4</span>
          <div>
            <p className="eyebrow">Settlement</p>
            <h2>Review and submit</h2>
          </div>
        </div>
        <div className="stats">
          <div className="stat">
            <div className="label">Lines</div>
            <div className="value">{lines.length}</div>
          </div>
          <div className="stat">
            <div className="label">Sum of face values</div>
            <div className="value">{formatMoney(totalFace.toFixed(2), settlementCurrency)}</div>
          </div>
        </div>
        {!canSettle && (
          <div className="notice">Required before settlement: {missingSetup.join(", ")}.</div>
        )}
        <button type="button" onClick={handleCreate} disabled={!canSettle}>
          {create.isPending ? "Settling..." : "Create & Settle Transaction"}
        </button>
        {create.isError && <div className="error">Failed: {(create.error as Error).message}</div>}
      </section>

      {submitted && (
        <section className="card">
          <div className="section-title">
            <span className="step-number success">OK</span>
            <div>
              <p className="eyebrow">Completed</p>
              <h2>Settled transaction</h2>
            </div>
          </div>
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
        </section>
      )}
    </div>
  );
}
