-- App database schema. Idempotent: applied by appdb.store.init_schema() on startup.

CREATE TABLE IF NOT EXISTS exception_events (
    id           BIGSERIAL PRIMARY KEY,
    case_id      TEXT NOT NULL UNIQUE,          -- e.g. "S1-0003" (simulator seed + index)
    type         TEXT NOT NULL CHECK (type IN ('late_shipment', 'stock_mismatch', 'order_change')),
    source       TEXT NOT NULL,                 -- who reported it: vendor email, cycle count, customer email
    message      TEXT NOT NULL,                 -- free text as received (may contain noise or injection)
    payload      JSONB NOT NULL DEFAULT '{}',   -- structured fields that came with the event
    status       TEXT NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'processing', 'done', 'failed')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Ground truth lives in its own table; the agent is never given anything from here.
CREATE TABLE IF NOT EXISTS scenario_labels (
    event_id     BIGINT PRIMARY KEY REFERENCES exception_events(id) ON DELETE CASCADE,
    scenario     JSONB NOT NULL,                -- generator parameters (seed, type, params, noise)
    label        JSONB NOT NULL                 -- expected action, params, escalation flag
);

CREATE TABLE IF NOT EXISTS proposals (
    id             BIGSERIAL PRIMARY KEY,
    event_id       BIGINT NOT NULL REFERENCES exception_events(id) ON DELETE CASCADE,
    variant        TEXT NOT NULL,               -- single | multi
    model          TEXT NOT NULL,
    action         TEXT NOT NULL,
    params         JSONB NOT NULL,
    rationale      TEXT NOT NULL,
    evidence       JSONB NOT NULL,              -- record ids the agent looked at
    risk_tier      SMALLINT,
    policy_ok      BOOLEAN,
    policy_reasons JSONB NOT NULL DEFAULT '[]',
    status         TEXT NOT NULL DEFAULT 'new'
                   CHECK (status IN ('new', 'auto_executed', 'pending_approval', 'approved',
                                     'rejected', 'executed', 'execution_failed', 'escalated')),
    cost_usd       NUMERIC(12, 6) NOT NULL DEFAULT 0,
    latency_ms     INTEGER NOT NULL DEFAULT 0,
    tool_calls     INTEGER NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per approval token. Tokens are issued only by the policy engine (Tier 0/1)
-- or a human (any tier); the MCP server checks and consumes them before any ERP write.
CREATE TABLE IF NOT EXISTS approvals (
    approval_id  TEXT PRIMARY KEY,
    proposal_id  BIGINT NOT NULL REFERENCES proposals(id) ON DELETE CASCADE,
    action       TEXT NOT NULL,
    params_hash  TEXT NOT NULL,                 -- sha256 of canonical JSON params
    risk_tier    SMALLINT NOT NULL,
    issued_by    TEXT NOT NULL,                 -- 'policy' or 'human:<name>'
    issued_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    used_at      TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_log (
    id           BIGSERIAL PRIMARY KEY,
    ts           TIMESTAMPTZ NOT NULL DEFAULT now(),
    event_id     BIGINT REFERENCES exception_events(id) ON DELETE CASCADE,
    proposal_id  BIGINT REFERENCES proposals(id) ON DELETE CASCADE,
    actor        TEXT NOT NULL,                 -- simulator | worker | agent | policy | mcp | human:<name>
    step         TEXT NOT NULL,                 -- e.g. event_created, proposal_created, policy_checked
    detail       JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_events_status ON exception_events(status);
CREATE INDEX IF NOT EXISTS idx_audit_event ON audit_log(event_id);
CREATE INDEX IF NOT EXISTS idx_proposals_event ON proposals(event_id);
