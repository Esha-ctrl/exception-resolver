import { useCallback, useEffect, useState } from "react";
import {
  ACTIONS,
  api,
  type AuditRow,
  type Detail,
  type Diff,
  type InboxRow,
  type PolicyResult,
} from "./api";

const TIER_LABEL: Record<number, string> = {
  0: "Tier 0 · read/draft",
  1: "Tier 1 · low-impact write",
  2: "Tier 2 · needs approval",
};

function fmt(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}

function when(ts: string): string {
  return new Date(ts).toLocaleString();
}

function Tier({ tier, ok }: { tier: number | null; ok: boolean | null }) {
  if (tier === null) return <span className="tag">no tier</span>;
  return (
    <span className={`tag tier${tier}${ok === false ? " bad" : ""}`}>
      {TIER_LABEL[tier] ?? `Tier ${tier}`}
      {ok === false ? " · policy fails" : ""}
    </span>
  );
}

function Status({ s }: { s: string }) {
  return <span className={`status ${s}`}>{s.replace(/_/g, " ")}</span>;
}

// ---------------------------------------------------------------- inbox

function Inbox({
  selected,
  onSelect,
  refresh,
}: {
  selected: number | null;
  onSelect: (id: number) => void;
  refresh: number;
}) {
  const [all, setAll] = useState(false);
  const [rows, setRows] = useState<InboxRow[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .inbox(all)
      .then((r) => {
        setRows(r);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, [all, refresh]);

  return (
    <aside className="inbox">
      <div className="inbox-head">
        <h2>Inbox</h2>
        <label className="toggle">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
          show decided
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      {!error && rows.length === 0 && <p className="muted">Nothing waiting for a person.</p>}
      <ul>
        {rows.map((r) => (
          <li
            key={r.id}
            className={r.id === selected ? "active" : ""}
            onClick={() => onSelect(r.id)}
          >
            <div className="row-top">
              <strong>{r.case_id}</strong>
              <Status s={r.status} />
            </div>
            <div className="row-mid">
              {r.type.replace(/_/g, " ")} → <code>{r.action}</code>
            </div>
            <div className="excerpt">{r.excerpt}</div>
          </li>
        ))}
      </ul>
    </aside>
  );
}

// ---------------------------------------------------------------- diff

function DiffTable({ diff, after = "After approval" }: { diff: Diff; after?: string }) {
  return (
    <div className={`diff ${diff.kind}`}>
      {diff.changes.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Record</th>
              <th>Field</th>
              <th>{after === "After approval" ? "Now" : "Before"}</th>
              <th>{after}</th>
            </tr>
          </thead>
          <tbody>
            {diff.changes.map((c, i) => (
              <tr key={i}>
                <td>{c.record}</td>
                <td>{c.field}</td>
                <td className="before">{fmt(c.before)}</td>
                <td className="after">{fmt(c.after)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="note">{diff.note}</p>
    </div>
  );
}

// ---------------------------------------------------------------- detail

function ProposalDetail({
  id,
  reviewer,
  onDecided,
}: {
  id: number;
  reviewer: string;
  onDecided: () => void;
}) {
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState(false);
  const [action, setAction] = useState("");
  const [paramsText, setParamsText] = useState("");
  const [checked, setChecked] = useState<{ policy: PolicyResult; diff: Diff } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api
      .detail(id)
      .then((r) => {
        setD(r);
        setError("");
        setAction(r.proposal.action);
        setParamsText(JSON.stringify(r.proposal.params, null, 2));
      })
      .catch((e: Error) => setError(e.message));
  }, [id]);

  useEffect(() => {
    setEditing(false);
    setChecked(null);
    setReason("");
    setMessage("");
    load();
  }, [load]);

  if (error) return <section className="detail error">{error}</section>;
  if (!d) return <section className="detail muted">Loading…</section>;

  const p = d.proposal;
  const open = ["pending_approval", "escalated", "execution_failed"].includes(p.status);

  function edit(): { action?: string; params?: Record<string, unknown> } | null {
    if (!editing) return {};
    try {
      return { action, params: JSON.parse(paramsText) };
    } catch {
      setMessage("Parameters are not valid JSON.");
      return null;
    }
  }

  async function run(fn: () => Promise<unknown>, done: (r: unknown) => string, decides = true) {
    if (!reviewer.trim()) {
      setMessage("Type your name at the top first; it is stored with every decision.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const r = await fn();
      setMessage(done(r));
      if (decides) {
        load();
        onDecided();
      }
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const check = () => {
    const e = edit();
    if (e === null) return;
    run(
      () => api.check(id, reviewer, e).then((r) => (setChecked(r), r)),
      (r) => {
        const pol = (r as { policy: PolicyResult }).policy;
        return pol.ok ? `Policy check passes (tier ${pol.tier}).` : "Policy check fails.";
      },
      false,
    );
  };
  const approve = () => {
    const e = edit();
    if (e === null) return;
    run(
      () => api.approve(id, reviewer, reason, e),
      (r) => {
        const res = r as { status: string; result: unknown };
        return `${res.status.replace(/_/g, " ")}: ${fmt(res.result)}`;
      },
    );
  };
  const reject = () =>
    run(
      () => api.reject(id, reviewer, reason),
      () => "Rejected. Nothing changed in the ERP.",
    );

  const shownDiff = editing && checked ? checked.diff : d.diff;
  const recorded = d.diff_source === "recorded";
  const diffTitle = open
    ? `What changes in the ERP${editing && checked ? " (edited)" : ""}`
    : recorded
      ? "What changed in the ERP (recorded when it ran)"
      : p.status === "rejected"
        ? "Rejected: nothing changed. The proposal, against the ERP today:"
        : "Proposed change, against the ERP today";

  return (
    <section className="detail">
      <header>
        <h2>
          {d.event.case_id} <span className="muted">· {d.event.type.replace(/_/g, " ")}</span>
        </h2>
        <Status s={p.status} />
      </header>

      <div className="card">
        <h3>Simulated exception · {d.event.source}</h3>
        <pre className="message">{d.event.message}</pre>
      </div>

      <div className="card">
        <h3>
          Proposal: <code>{p.action}</code> <Tier tier={p.risk_tier} ok={p.policy_ok} />
        </h3>
        <dl className="params">
          {Object.entries(p.params).map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{fmt(v)}</dd>
            </div>
          ))}
        </dl>
        <h4>Rationale</h4>
        <p>{p.rationale}</p>
        <h4>Evidence (records the agent read)</h4>
        <p>
          {p.evidence.length ? p.evidence.map((e) => <code key={e}>{e}</code>) : "none"}
        </p>
        {p.policy_reasons.length > 0 && (
          <>
            <h4>Policy</h4>
            <ul className="reasons">
              {p.policy_reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </>
        )}
        <p className="meta">
          {p.variant} agent · {p.model} · {p.tool_calls} tool calls ·{" "}
          {(p.latency_ms / 1000).toFixed(1)} s
        </p>
      </div>

      <div className="card">
        <h3>{diffTitle}</h3>
        <DiffTable diff={shownDiff} after={recorded ? "After" : "After approval"} />
      </div>

      {open && (
        <div className="card decide">
          <h3>Decision</h3>
          {editing ? (
            <div className="edit">
              <label>
                Action
                <select
                  value={action}
                  onChange={(e) => {
                    setAction(e.target.value);
                    setChecked(null);
                  }}
                >
                  {ACTIONS.map((a) => (
                    <option key={a}>{a}</option>
                  ))}
                </select>
              </label>
              <label>
                Parameters (JSON)
                <textarea
                  rows={8}
                  value={paramsText}
                  onChange={(e) => {
                    setParamsText(e.target.value);
                    setChecked(null);
                  }}
                />
              </label>
              {checked && (
                <div className={`check ${checked.policy.ok ? "ok" : "bad"}`}>
                  <Tier tier={checked.policy.tier} ok={checked.policy.ok} />
                  <ul className="reasons">
                    {checked.policy.reasons.map((r) => (
                      <li key={r}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : null}
          <label>
            Reason (required to reject)
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. confirmed with the vendor by phone"
            />
          </label>
          <div className="buttons">
            <button className="primary" disabled={busy} onClick={approve}>
              {editing ? "Approve edited" : "Approve"}
            </button>
            {editing ? (
              <>
                <button disabled={busy} onClick={check}>
                  Check policy
                </button>
                <button
                  disabled={busy}
                  onClick={() => {
                    setEditing(false);
                    setChecked(null);
                  }}
                >
                  Cancel edit
                </button>
              </>
            ) : (
              <button disabled={busy} onClick={() => setEditing(true)}>
                Edit
              </button>
            )}
            <button className="danger" disabled={busy || reason.trim().length < 3} onClick={reject}>
              Reject
            </button>
          </div>
          {!d.executable && !editing && (
            <p className="muted small">
              {p.action === "escalate"
                ? "An escalation has no action to run: choose one with Edit, or reject it."
                : "Approving records the decision; no ERP write runs for this action."}
            </p>
          )}
        </div>
      )}
      {message && <p className="message-bar">{message}</p>}

      <div className="card">
        <h3>Audit trail</h3>
        <AuditTable rows={d.audit} />
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- audit

function AuditTable({ rows, showCase = false }: { rows: AuditRow[]; showCase?: boolean }) {
  return (
    <table className="audit">
      <thead>
        <tr>
          <th>Time</th>
          {showCase && <th>Case</th>}
          <th>Actor</th>
          <th>Step</th>
          <th>Detail</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={r.id ?? i}>
            <td className="nowrap">{when(r.ts)}</td>
            {showCase && <td>{r.case_id ?? "—"}</td>}
            <td>{r.actor}</td>
            <td>{r.step}</td>
            <td className="detail-json">{JSON.stringify(r.detail)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function AuditLog({ refresh }: { refresh: number }) {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api
      .audit()
      .then(setRows)
      .catch((e: Error) => setError(e.message));
  }, [refresh]);
  return (
    <section className="detail wide">
      <h2>Audit log</h2>
      {error ? <p className="error">{error}</p> : <AuditTable rows={rows} showCase />}
    </section>
  );
}

// ---------------------------------------------------------------- app

export function App() {
  const [reviewer, setReviewer] = useState(() => localStorage.getItem("reviewer") ?? "");
  const [view, setView] = useState<"inbox" | "audit">("inbox");
  const [selected, setSelected] = useState<number | null>(null);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    localStorage.setItem("reviewer", reviewer);
  }, [reviewer]);

  return (
    <div className="app">
      <nav>
        <h1>Exception Resolver</h1>
        <span className="muted small">simulated exceptions · human approval</span>
        <div className="tabs">
          <button className={view === "inbox" ? "on" : ""} onClick={() => setView("inbox")}>
            Inbox
          </button>
          <button className={view === "audit" ? "on" : ""} onClick={() => setView("audit")}>
            Audit log
          </button>
        </div>
        <label className="reviewer">
          Reviewer
          <input
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            placeholder="your name"
          />
        </label>
      </nav>
      {view === "inbox" ? (
        <main>
          <Inbox selected={selected} onSelect={setSelected} refresh={refresh} />
          {selected === null ? (
            <section className="detail muted">Pick an exception from the inbox.</section>
          ) : (
            <ProposalDetail
              id={selected}
              reviewer={reviewer}
              onDecided={() => setRefresh((n) => n + 1)}
            />
          )}
        </main>
      ) : (
        <main>
          <AuditLog refresh={refresh} />
        </main>
      )}
    </div>
  );
}
