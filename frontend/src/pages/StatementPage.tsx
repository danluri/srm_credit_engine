import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { useAssignors } from "@/hooks/useCatalog";
import { formatMoney } from "@/lib/format";

const PAGE_SIZE = 25;

function todayIso(offsetDays = 0): string {
  return new Date(Date.now() + offsetDays * 86_400_000).toISOString().slice(0, 10);
}

export function StatementPage() {
  const [startDate, setStartDate] = useState(todayIso(-30));
  const [endDate, setEndDate] = useState(todayIso(1));
  const [assignorId, setAssignorId] = useState("");
  const [currency, setCurrency] = useState("");
  const [offset, setOffset] = useState(0);
  const assignors = useAssignors();

  const query = useQuery({
    queryKey: ["statement", startDate, endDate, assignorId, currency, offset],
    queryFn: () =>
      api.settlementStatement({
        start_date: startDate,
        end_date: endDate,
        limit: PAGE_SIZE,
        offset,
        assignor_id: assignorId || undefined,
        currency: currency || undefined,
      }),
    placeholderData: (prev) => prev,
  });

  const data = query.data;
  const total = data?.total ?? 0;
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <div className="card">
        <h2>Settlement Statement</h2>
        <div className="row">
          <label>
            From
            <input type="date" value={startDate} onChange={(e) => { setStartDate(e.target.value); setOffset(0); }} />
          </label>
          <label>
            To
            <input type="date" value={endDate} onChange={(e) => { setEndDate(e.target.value); setOffset(0); }} />
          </label>
          <label>
            Assignor
            <select value={assignorId} onChange={(e) => { setAssignorId(e.target.value); setOffset(0); }}>
              <option value="">All</option>
              {assignors.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.legal_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Currency
            <select value={currency} onChange={(e) => { setCurrency(e.target.value); setOffset(0); }}>
              <option value="">All</option>
              <option value="BRL">BRL</option>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
            </select>
          </label>
        </div>
      </div>

      {query.isError && <div className="card error">{(query.error as Error).message}</div>}

      <div className="card">
        <div className="stats">
          <div className="stat">
            <div className="label">Total rows</div>
            <div className="value">{total}</div>
          </div>
          <div className="stat">
            <div className="label">Page</div>
            <div className="value">
              {page} / {pages}
            </div>
          </div>
        </div>
        <table>
          <thead>
            <tr>
              <th>Assignor</th>
              <th>Currency</th>
              <th>Face</th>
              <th>Present</th>
              <th>Discount</th>
              <th>Status</th>
              <th>Settled</th>
            </tr>
          </thead>
          <tbody>
            {data?.rows.map((r) => (
              <tr key={r.transaction_id}>
                <td>{r.assignor_name}</td>
                <td>{r.settlement_currency}</td>
                <td>{formatMoney(r.total_face_value, r.settlement_currency)}</td>
                <td>{formatMoney(r.total_present_value, r.settlement_currency)}</td>
                <td>{formatMoney(r.total_discount, r.settlement_currency)}</td>
                <td>
                  <span className={`status ${r.status}`}>{r.status}</span>
                </td>
                <td>{r.settled_at ?? "—"}</td>
              </tr>
            ))}
            {!query.isLoading && (data?.rows.length ?? 0) === 0 && (
              <tr>
                <td colSpan={7} style={{ textAlign: "center", color: "var(--muted)" }}>
                  No settlements in this range.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <div className="pagination">
          <button
            type="button"
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            disabled={offset === 0 || query.isFetching}
          >
            ← Prev
          </button>
          <button
            type="button"
            onClick={() => setOffset(offset + PAGE_SIZE)}
            disabled={offset + PAGE_SIZE >= total || query.isFetching}
          >
            Next →
          </button>
          {query.isFetching && <span style={{ color: "var(--muted)" }}>Loading…</span>}
        </div>
      </div>
    </div>
  );
}
