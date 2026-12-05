"""Approval tokens: the only way an ERP write can run.

- Tokens are random, single-use, short-lived, and bound to one proposal, one action and the
  exact parameters (by hash). Changing any parameter invalidates the token.
- The policy engine may issue tokens only for Tier 0/1. Tier 2 needs a human issuer.
- The agent has no tool that issues tokens; the MCP server only *consumes* them.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from appdb.store import audit

DEFAULT_TTL = timedelta(minutes=30)


class ApprovalError(PermissionError):
    """Raised when an approval token is missing, unknown, used, expired or does not match."""


def canonical_params(action: str, params: dict[str, Any]) -> dict[str, Any]:
    """Normalise through the action's schema, so 40 == 40.0 and omitted == None.
    Unknown actions or invalid params are kept as given (and will simply not match)."""
    from common.proposal import PARAMS_MODELS

    model = PARAMS_MODELS.get(action)
    if model is None:
        return params
    try:
        return model.model_validate(params).model_dump(mode="json", exclude_none=True)
    except ValueError:
        return params


def params_hash(params: dict[str, Any], action: str | None = None) -> str:
    if action is not None:
        params = canonical_params(action, params)
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def issue_approval(
    conn: psycopg.Connection,
    *,
    proposal_id: int,
    action: str,
    params: dict[str, Any],
    risk_tier: int,
    issued_by: str,
    ttl: timedelta = DEFAULT_TTL,
) -> str:
    if issued_by == "policy" and risk_tier >= 2:
        raise ApprovalError("the policy engine cannot approve Tier 2 actions; a human must")
    if issued_by != "policy" and not issued_by.startswith("human:"):
        raise ApprovalError(f"unknown issuer {issued_by!r}")
    if risk_tier >= 3:
        raise ApprovalError("Tier 3 actions cannot be approved")
    approval_id = "apr_" + secrets.token_urlsafe(24)
    conn.execute(
        """INSERT INTO approvals (approval_id, proposal_id, action, params_hash, risk_tier,
                                  issued_by, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (
            approval_id,
            proposal_id,
            action,
            params_hash(params, action),
            risk_tier,
            issued_by,
            datetime.now(UTC) + ttl,
        ),
    )
    audit(
        conn,
        "approval_issued",
        issued_by,
        proposal_id=proposal_id,
        detail={"action": action, "risk_tier": risk_tier},
    )
    return approval_id


def consume_approval(
    conn: psycopg.Connection, *, approval_id: str | None, action: str, params: dict[str, Any]
) -> dict[str, Any]:
    """Check a token and mark it used, atomically. Raises ApprovalError on any mismatch."""
    if not approval_id:
        raise ApprovalError("missing approval_id")
    row = conn.execute(
        """UPDATE approvals SET used_at = now()
           WHERE approval_id = %s AND used_at IS NULL AND expires_at > now()
             AND action = %s AND params_hash = %s
             AND (risk_tier < 2 OR issued_by LIKE 'human:%%')
           RETURNING *""",
        (approval_id, action, params_hash(params, action)),
    ).fetchone()
    if row:
        return row
    # Explain why, without consuming anything.
    known = conn.execute(
        "SELECT * FROM approvals WHERE approval_id = %s", (approval_id,)
    ).fetchone()
    if not known:
        raise ApprovalError("unknown approval_id")
    if known["used_at"] is not None:
        raise ApprovalError("approval_id already used")
    if known["expires_at"] <= datetime.now(UTC):
        raise ApprovalError("approval_id expired")
    if known["action"] != action:
        raise ApprovalError(f"approval_id is for {known['action']!r}, not {action!r}")
    if known["params_hash"] != params_hash(params, action):
        raise ApprovalError("parameters differ from the approved ones")
    raise ApprovalError("Tier 2 action needs a human approval")
