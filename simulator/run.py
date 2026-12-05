"""Generate simulated exceptions and queue them for the worker.

Usage: python -m simulator.run --n 10 --seed 1 [--erp odoo|memory]   (or `make simulate`)
"""

from __future__ import annotations

import argparse
import sys

from appdb import store
from common.env import load_env
from common.erp_factory import get_erp
from simulator.scenarios import generate


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--erp", default=None, help="odoo (default) or memory")
    args = ap.parse_args(argv)

    erp = get_erp(args.erp)
    conn = store.connect()
    store.init_schema(conn)
    created = skipped = 0
    for s in generate(erp, args.n, args.seed):
        exists = conn.execute(
            "SELECT 1 FROM exception_events WHERE case_id = %s", (s.case_id,)
        ).fetchone()
        if exists:
            skipped += 1
            continue
        event_id = store.insert_event(
            conn,
            case_id=s.case_id,
            type=s.type,
            source=s.source,
            message=s.message,
            payload=s.payload,
        )
        store.insert_label(conn, event_id, s.scenario_record(), s.label)
        store.audit(
            conn,
            "event_created",
            "simulator",
            event_id=event_id,
            detail={"case_id": s.case_id, "type": s.type},
        )
        created += 1
    print(
        f"simulated exceptions: {created} queued, {skipped} already existed "
        f"(seed {args.seed}, ERP {type(erp).__name__})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
