import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { AiRiskPage } from "@/pages/AiRiskPage";
import { OperatorPanel } from "@/pages/OperatorPanel";
import { StatementPage } from "@/pages/StatementPage";

export function App() {
  return (
    <div className="app-shell">
      <header>
        <div className="brand-lockup" aria-label="SRM Credit Engine">
          <span className="brand-mark">SRM</span>
          <span className="brand-subtitle">Credit Engine</span>
        </div>
        <nav>
          <NavLink to="/operator" className={({ isActive }) => (isActive ? "active" : "")}>
            Operator Panel
          </NavLink>
          <NavLink to="/statement" className={({ isActive }) => (isActive ? "active" : "")}>
            Settlement Statement
          </NavLink>
          <NavLink to="/risk" className={({ isActive }) => (isActive ? "active" : "")}>
            AI Risk
          </NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Navigate to="/operator" replace />} />
          <Route path="/operator" element={<OperatorPanel />} />
          <Route path="/statement" element={<StatementPage />} />
          <Route path="/risk" element={<AiRiskPage />} />
          <Route path="*" element={<Navigate to="/operator" replace />} />
        </Routes>
      </main>
      <footer>
        <small>FIDC receivables pricing | multi-currency | ACID settlement | v1.0</small>
      </footer>
    </div>
  );
}
