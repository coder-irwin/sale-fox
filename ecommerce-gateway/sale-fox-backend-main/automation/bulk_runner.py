"""Bulk purchasing (PRD 3.3): buy N units as a sequence of separate orders, persisted in SQLite.

Example: 100 units, 10 per order ("sets of 10"), profiles 1-3 rotating -> 10 orders, placed one after another.
Every order goes through the normal single-order checkout (including the approval pause for its final
click) and is written to the order log with a batch tag ("B-1a2b3c 3/10").

Per-unit state machine (bulk_items.status):
    PENDING -> PREPARING -> AWAITING_APPROVAL -> APPROVED -> SUBMITTED -> CONFIRMED
    failure states: FAILED (before submission; may be retried), CANCELLED, REQUIRES_REVIEW (outcome unknown)

Rules:
* Fail-closed: the batch stops as soon as an order is not cleanly confirmed (never queues orders behind it).
* Retries: only FAILED items that never reached the final click AND failed for a recoverable reason
  (lost window, timeout, store not reachable) are retried, up to MAX_RETRIES with backoff. An order whose final
  click was approved/clicked but not confirmed is REQUIRES_REVIEW and is NEVER retried automatically.
* Duplicates: each unit has an idempotency key (bulk_items.idempotency_key = "<job>:<idx>"); before running a unit
  the order log is checked for a confirmed order with the same batch tag (reconciliation).
* Pause / resume / cancel: pause takes effect between orders (an order waiting for approval can be stopped;
  it returns to PENDING because nothing was submitted). Cancel stops the running order and cancels the rest.
* Restart recovery: jobs that were running when the app stopped are marked paused; their in-flight units are
  reconciled (PENDING if nothing was submitted, REQUIRES_REVIEW if the final click may have happened).
* Concurrency: one checkout at a time per store (one browser engine per store); different stores can run in
  parallel. The bot never switches accounts to get around a store's purchase limits.
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

MAX_TOTAL_UNITS = 500
MAX_PAUSE_SECONDS = 120
MAX_RETRIES = 2
RETRY_BACKOFF = (10.0, 30.0)
RECOVERABLE = re.compile(r"window was closed|lost|timed? ?out|not reachable|temporar|connection|chrome not reachable|"
                         r"stopped responding|network problem", re.I)
FINAL_STATES = {"CONFIRMED", "CANCELLED", "REQUIRES_REVIEW", "REHEARSED"}
_Thread = threading.Thread  # captured at import: the approval watcher must stay a real thread


def plan_orders(total_units: int, units_per_order: int, accounts: List[int]) -> List[Dict[str, int]]:
    """Split total_units into orders of units_per_order (last one takes the remainder), rotating accounts."""
    orders = []
    count = math.ceil(total_units / units_per_order)
    remaining = total_units
    for index in range(count):
        quantity = min(units_per_order, remaining)
        orders.append({"index": index + 1, "account": accounts[index % len(accounts)], "quantity": quantity})
        remaining -= quantity
    return orders


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------

def _db():
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    import db
    return db


def _save_job(batch: Dict[str, Any]) -> None:
    db = _db()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO bulk_jobs (id, store, product_name, product_url, request_json, total_units, units_per_order,"
            " accounts_json, payment_method, pause_seconds, status, message, created_at, updated_at, finished_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,"
            " message=excluded.message, updated_at=excluded.updated_at, finished_at=excluded.finished_at",
            (batch["id"], batch["store"], batch["product_name"], batch.get("product_url", ""),
             json.dumps(batch.get("_request") or {}, default=str), batch["total_units"], batch["units_per_order"],
             json.dumps(batch["accounts"]), batch["payment_method"], batch["pause_seconds"], batch["status"],
             batch.get("message", ""), batch["started_at"], _now(), batch.get("finished_at")))


def _ensure_items(batch: Dict[str, Any], order_reqs: List[Dict[str, Any]]) -> None:
    db = _db()
    with db.transaction() as conn:
        for req in order_reqs:
            conn.execute("INSERT OR IGNORE INTO bulk_items (job_id, idx, account, quantity, status, idempotency_key, updated_at)"
                         " VALUES (?,?,?,?,?,?,?)",
                         (batch["id"], req["_index"], req["account"], req["quantity"], "PENDING",
                          f"{batch['id']}:{req['_index']}", _now()))


def _set_item(job_id: str, idx: int, **fields) -> None:
    db = _db()
    fields["updated_at"] = _now()
    with db.transaction() as conn:
        conn.execute(f"UPDATE bulk_items SET {', '.join(f'{k} = ?' for k in fields)} WHERE job_id = ? AND idx = ?",
                     list(fields.values()) + [job_id, idx])


def items(job_id: str) -> List[Dict[str, Any]]:
    with _db().connection() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM bulk_items WHERE job_id = ? ORDER BY idx", (job_id,))]


def _item(job_id: str, idx: int) -> Optional[Dict[str, Any]]:
    with _db().connection() as conn:
        r = conn.execute("SELECT * FROM bulk_items WHERE job_id = ? AND idx = ?", (job_id, idx)).fetchone()
    return dict(r) if r else None


def _confirmed_in_order_log(tag: str) -> Optional[Dict[str, Any]]:
    with _db().connection() as conn:
        r = conn.execute("SELECT recorded_at, order_id FROM orders WHERE batch = ? AND status = 'Confirmed' ORDER BY id DESC LIMIT 1",
                         (tag,)).fetchone()
    return dict(r) if r else None


def list_jobs(store: str, limit: int = 20) -> List[Dict[str, Any]]:
    with _db().connection() as conn:
        rows = conn.execute("SELECT id, store, product_name, total_units, units_per_order, payment_method, status, message,"
                            " created_at, finished_at FROM bulk_jobs WHERE store = ? ORDER BY created_at DESC LIMIT ?",
                            (store, limit)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# execution
# ---------------------------------------------------------------------------

def run_one_order(engine, brand_key: str, req: Dict[str, Any], batch_tag: str) -> str:
    """Run one real checkout synchronously and return the engine's final status."""
    from unified_automation import begin_run, pipeline_call

    if not begin_run(engine, req, batch=batch_tag):
        return "busy"
    target_fn, args = pipeline_call(engine, brand_key, req)
    target_fn(*args)  # pipelines finish via finish_flow / handle_pipeline_error
    with engine.lock:
        return engine.state.get("status", "error")


def _watch_approval(engine, job_id: str, idx: int, done: threading.Event, rehearse: Optional[Dict[str, Any]] = None) -> None:
    """While one order runs: mirror its approval stages into the unit's state. In a rehearsal the order is stopped at
    its final step (never approved), so the batch can go on to the next order / account without placing anything."""
    seen_pending = False
    while not done.wait(0.5):
        with engine.lock:
            pending = engine.state.get("final_pending")
        if pending and not seen_pending:
            seen_pending = True
            _set_item(job_id, idx, status="AWAITING_APPROVAL", detail=f"{pending.get('label', '')} · {pending.get('total', '')}")
            if rehearse is not None and not getattr(engine, "final_approved", False):
                rehearse["seen"] = {"label": pending.get("label", ""), "total": pending.get("total", "")}
                rehearse["evidence"] = _save_evidence(engine, job_id, idx)
                engine.log(f"Rehearsal: order reached '{pending.get('label', '')[:40]}' ({pending.get('total', '')}); "
                           "stopping it here, nothing is submitted.", "ACTION")
                engine.cancel_event.set()  # the approval guard raises: the final click never happens
                return
        if seen_pending and not pending and getattr(engine, "final_approved", False):
            _set_item(job_id, idx, status="APPROVED")
            return


EVIDENCE_ROOT = Path(__file__).resolve().parents[3] / "analysis" / "evidence"


def _save_evidence(engine, job_id: str, idx: int) -> str:
    """Screenshot of the store's own final-step page (what a person would approve), kept locally as proof."""
    try:
        driver = getattr(engine, "driver", None)
        if driver is None:
            return ""
        folder = EVIDENCE_ROOT / time.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        account = engine.state.get("account")
        name = f"{time.strftime('%H%M%S')}_{engine.brand.lower().replace(' ', '-')}_{job_id}_order{idx}_profile{account}.png"
        driver.save_screenshot(str(folder / name))
        return str(folder / name)
    except Exception:
        return ""


def _classify(engine, status: str, stop_requested: bool, paused: bool) -> str:
    approved = bool(getattr(engine, "final_approved", False))
    if status == "completed":
        return "CONFIRMED"
    if status in ("awaiting_upi_qr", "awaiting_bank"):
        return "SUBMITTED"  # payment step handed to the person; confirmation comes from tracking
    if status in ("cancelled", "stopped") or stop_requested:
        if approved:
            return "REQUIRES_REVIEW"
        return "PENDING" if paused and not stop_requested else "CANCELLED"
    if approved or status == "awaiting_confirmation":
        return "REQUIRES_REVIEW"  # final click may have happened: never retry automatically
    return "FAILED"


def run_batch(
    engine,
    brand_key: str,
    batch: Dict[str, Any],
    order_reqs: List[Dict[str, Any]],
    run_order: Callable[..., str] = run_one_order,
    sleep: Callable[[float], None] = time.sleep,
) -> Dict[str, Any]:
    """Execute the planned orders one by one. Mutates and returns `batch` (the shared status dict)."""
    stop_event: threading.Event = batch["_stop"]
    pause_event: threading.Event = batch.setdefault("_pause", threading.Event())
    try:
        _save_job(batch)  # parent row first (bulk_items.job_id is a foreign key)
        _ensure_items(batch, order_reqs)
        for position, req in enumerate(order_reqs):
            idx = req["_index"]
            tag = f"{batch['id']} {idx}/{batch['orders_planned']}"
            existing = _item(batch["id"], idx)
            if existing and existing["status"] in FINAL_STATES | {"SUBMITTED"}:
                if existing["status"] == "CONFIRMED":
                    batch["orders_done"] += 1
                    batch["units_done"] += req["quantity"]
                continue  # idempotency: a unit that already reached a final state is never placed again
            done_before = _confirmed_in_order_log(tag)
            if done_before:  # reconciliation: the order log already has this unit confirmed
                _set_item(batch["id"], idx, status="CONFIRMED", order_recorded_at=done_before["recorded_at"],
                          order_id=done_before.get("order_id") or "", detail="found confirmed in the order log")
                batch["orders_done"] += 1
                batch["units_done"] += req["quantity"]
                continue
            while pause_event.is_set() and not stop_event.is_set():
                batch.update(status="paused", message=f"Paused before order {idx}. Resume to continue.")
                sleep(0.5)
            if stop_event.is_set():
                batch.update(status="stopped", message="Stopped by user before the next order.")
                _cancel_rest(batch, order_reqs[position:])
                return batch
            batch["status"] = "running"
            attempts = (existing or {}).get("attempts", 0)
            while True:
                attempts += 1
                batch["current"] = {"index": idx, "account": req["account"], "quantity": req["quantity"], "attempt": attempts}
                batch["message"] = f"Placing order {idx} of {batch['orders_planned']} (profile {req['account']}, qty {req['quantity']})."
                _set_item(batch["id"], idx, status="PREPARING", attempts=attempts)
                engine.final_approved = False
                done = threading.Event()
                rehearse = {} if batch.get("rehearsal") else None
                watcher = _Thread(target=_watch_approval, args=(engine, batch["id"], idx, done, rehearse), daemon=True)
                watcher.start()
                try:
                    status = run_order(engine, brand_key, {**{k: v for k, v in req.items() if not k.startswith("_")},
                                                           "rehearsal": bool(batch.get("rehearsal"))}, tag)
                finally:
                    done.set()
                notification = engine.state.get("notification") or {}
                detail = notification.get("reason") or engine.state.get("error") or ""
                state = _classify(engine, status, stop_event.is_set(), pause_event.is_set())
                if rehearse is not None and rehearse.get("seen") and not getattr(engine, "final_approved", False):
                    seen = rehearse["seen"]
                    state = "REHEARSED"
                    detail = (f"Rehearsal: profile {req['account']} reached '{seen['label']}' ({seen['total']}); "
                              "stopped there, nothing was ordered."
                              + (f" Evidence: {Path(rehearse['evidence']).name}" if rehearse.get("evidence") else ""))
                if notification.get("status") == "Card check passed" and status == "cancelled":
                    # 10 Dec 2026: card checks stopped the batch after order 1 ("ended as 'cancelled'"): reaching the card
                    # form IS this mode's final step, so it counts like a rehearsed order and the next profile runs.
                    state = "REHEARSED"
                    detail = (f"Card check: profile {req['account']} reached the store's card form; nothing was typed "
                              "or ordered.")
                if state == "FAILED" and attempts <= MAX_RETRIES and RECOVERABLE.search(detail or "") and not stop_event.is_set():
                    wait = RETRY_BACKOFF[min(attempts - 1, len(RETRY_BACKOFF) - 1)]
                    _set_item(batch["id"], idx, status="PENDING", detail=f"retry in {wait:.0f}s after: {detail[:200]}")
                    batch["message"] = f"Order {idx}: recoverable error, retrying in {wait:.0f}s (attempt {attempts + 1})."
                    waited = 0.0
                    while waited < wait and not stop_event.is_set():
                        sleep(0.5)
                        waited += 0.5
                    continue
                break
            confirmed = _confirmed_in_order_log(tag) if state == "CONFIRMED" else None
            _set_item(batch["id"], idx, status=state, detail=detail[:500],
                      order_recorded_at=(confirmed or {}).get("recorded_at"), order_id=(confirmed or {}).get("order_id"))
            batch["results"].append({"index": idx, "account": req["account"], "quantity": req["quantity"],
                                     "status": status, "state": state, "detail": detail, "time": _now()})
            batch["current"] = None
            if state == "PENDING" and pause_event.is_set():  # stopped while paused before submission: redo later
                batch.update(status="paused", message=f"Paused; order {idx} was not submitted and will run on resume.")
                _save_job(batch)
                while pause_event.is_set() and not stop_event.is_set():
                    sleep(0.5)
                if stop_event.is_set():
                    batch.update(status="stopped", message="Stopped by user.")
                    _cancel_rest(batch, order_reqs[position:])
                    return batch
                return run_batch(engine, brand_key, batch, order_reqs[position:], run_order, sleep)
            if state == "SUBMITTED" and not stop_event.is_set() and (engine.state.get("upi") or {}).get("state") == "waiting":
                # UPI QR: the QR is shown in our window and the store page is watched (upi_watch). Paid -> CONFIRMED and
                # the batch goes on by itself; not paid -> the unit is FAILED (nothing ordered) and the batch pauses.
                _set_item(batch["id"], idx, status="SUBMITTED", detail="UPI QR on screen: waiting for the payment.")
                batch["message"] = f"Order {idx}: scan the UPI QR in this window and pay ({req['quantity']} unit(s))."
                _save_job(batch)
                while not stop_event.is_set() and (engine.state.get("upi") or {}).get("state") == "waiting":
                    sleep(0.5)
                upi = engine.state.get("upi") or {}
                if upi.get("state") == "paid":
                    _set_item(batch["id"], idx, status="CONFIRMED", detail=upi.get("detail", "UPI paid.")[:500],
                              order_id=upi.get("order_id") or None)
                    batch["orders_done"] += 1
                    batch["units_done"] += req["quantity"]
                    batch["message"] = f"Order {idx} paid{' · ' + upi['order_id'] if upi.get('order_id') else ''}; next order."
                    _save_job(batch)
                    continue
                if not stop_event.is_set():
                    _set_item(batch["id"], idx, status="FAILED", detail=upi.get("detail", "UPI payment not completed.")[:500])
                    pause_event.set()
                    batch.update(status="paused", message=(f"Order {idx} was not paid ({upi.get('detail', '')[:140]}). "
                                                           "Resume to go on with the next order, or Cancel bulk."))
                    _save_job(batch)
                    while pause_event.is_set() and not stop_event.is_set():
                        sleep(0.5)
                if stop_event.is_set():
                    batch.update(status="stopped", message=f"Stopped by user at order {idx} (UPI payment step).")
                    _cancel_rest(batch, order_reqs[position + 1:])
                    return batch
                batch.update(status="running", message=f"Resumed after order {idx}.")
                _save_job(batch)
                continue
            if state == "SUBMITTED" and not stop_event.is_set():
                # UPI / bank: the store's QR or bank page is on screen; a person pays it. Bulk waits here instead of
                # ending as "failed" (it did on 8 Dec 2026), and goes on with the next order when the person resumes.
                batch["orders_done"] += 1
                batch["units_done"] += req["quantity"]
                pause_event.set()
                batch.update(status="paused", message=(
                    f"Order {idx} is at the payment step ({detail[:120]}). Pay it (scan the QR in the live view), "
                    "then press Resume for the next order, or Cancel bulk."))
                _save_job(batch)
                engine.log(f"Bulk {batch['id']}: order {idx} waits for payment. Press Resume after paying.", "HANDOFF")
                while pause_event.is_set() and not stop_event.is_set():
                    sleep(0.5)
                if stop_event.is_set():
                    batch.update(status="stopped", message=f"Stopped by user after order {idx} (payment step).")
                    _cancel_rest(batch, order_reqs[position + 1:])
                    return batch
                batch.update(status="running", message=f"Resumed after order {idx}.")
                _save_job(batch)
                continue
            if state == "REHEARSED":
                batch["rehearsed"] = batch.get("rehearsed", 0) + 1
                batch["message"] = f"Rehearsal: {batch['rehearsed']} of {batch['orders_planned']} orders reached their final step."
                _save_job(batch)
                if stop_event.is_set():
                    batch.update(status="stopped", message=f"Stopped by user after rehearsing order {idx}.")
                    _cancel_rest(batch, order_reqs[position + 1:])
                    return batch
                continue
            if state != "CONFIRMED":
                if stop_event.is_set():
                    batch.update(status="stopped", message=f"Stopped by user during order {idx}.")
                    _cancel_rest(batch, order_reqs[position + 1:])
                elif state == "REQUIRES_REVIEW":
                    batch.update(status="requires_review",
                                 message=(f"Order {idx} may have been submitted but was not confirmed. Check the store's "
                                          "My Orders, then mark it on the Bulk panel. No further orders were placed."))
                else:
                    batch.update(status="failed", message=(f"Stopped after order {idx}: it ended as '{status}', not confirmed. "
                                                           "No further orders were placed. Check the browser and the Orders page."))
                return batch
            batch["orders_done"] += 1
            batch["units_done"] += req["quantity"]
            _save_job(batch)
            if position < len(order_reqs) - 1 and batch["pause_seconds"]:
                waited = 0.0
                while waited < batch["pause_seconds"] and not stop_event.is_set():
                    sleep(0.5)
                    waited += 0.5
        if batch.get("rehearsal"):
            batch.update(status="rehearsed", message=(f"Rehearsal done: {batch.get('rehearsed', 0)} of {batch['orders_planned']} "
                                                      "orders reached their final step on their profiles; nothing was ordered."))
            return batch
        batch.update(status="completed", message=f"All {batch['orders_done']} orders confirmed ({batch['units_done']} units).")
        return batch
    except Exception as exc:  # never leave a batch "running" forever
        batch.update(status="failed", message=f"Bulk runner error: {exc}", current=None)
        return batch
    finally:
        batch["finished_at"] = _now() if batch["status"] not in ("paused", "running") else batch.get("finished_at")
        try:
            _save_job(batch)
        except Exception:
            pass


def _cancel_rest(batch: Dict[str, Any], reqs: List[Dict[str, Any]]) -> None:
    for req in reqs:
        it = _item(batch["id"], req["_index"])
        if it and it["status"] in ("PENDING", "PREPARING", "AWAITING_APPROVAL"):
            _set_item(batch["id"], req["_index"], status="CANCELLED", detail="cancelled by user")


def new_batch(brand: str, product_name: str, total_units: int, units_per_order: int,
              accounts: List[int], payment_method: str, pause_seconds: float, orders_planned: int,
              request: Optional[Dict[str, Any]] = None, product_url: str = "") -> Dict[str, Any]:
    return {
        "id": "B-" + uuid.uuid4().hex[:6],
        "status": "running",
        "store": brand,
        "product_name": product_name,
        "product_url": product_url,
        "total_units": total_units,
        "units_per_order": units_per_order,
        "accounts": accounts,
        "payment_method": payment_method,
        "pause_seconds": pause_seconds,
        "orders_planned": orders_planned,
        "orders_done": 0,
        "units_done": 0,
        "current": None,
        "results": [],
        "message": "Starting…",
        "started_at": _now(),
        "finished_at": None,
        "_stop": threading.Event(),
        "_pause": threading.Event(),
        "_request": request or {},
    }


def public_view(batch) -> Dict[str, Any]:
    if not batch:
        return {"status": "idle"}
    view = {k: v for k, v in batch.items() if not k.startswith("_")}
    try:
        view["items"] = items(batch["id"])
    except Exception:
        view["items"] = []
    return view


def recover_interrupted() -> int:
    """At startup: jobs left running/paused by a stopped app become 'paused'; in-flight units are reconciled."""
    db = _db()
    count = 0
    with db.transaction() as conn:
        jobs = conn.execute("SELECT id, orders FROM (SELECT id, total_units AS orders FROM bulk_jobs WHERE status IN ('running', 'paused'))").fetchall()
        for job in jobs:
            for it in conn.execute("SELECT * FROM bulk_items WHERE job_id = ? AND status IN ('PREPARING','AWAITING_APPROVAL','APPROVED','SUBMITTED')",
                                   (job["id"],)).fetchall():
                new = "PENDING" if it["status"] in ("PREPARING", "AWAITING_APPROVAL") else "REQUIRES_REVIEW"
                conn.execute("UPDATE bulk_items SET status = ?, detail = ?, updated_at = ? WHERE id = ?",
                             (new, f"app restarted while {it['status']}", _now(), it["id"]))
            conn.execute("UPDATE bulk_jobs SET status = 'paused', message = ?, updated_at = ? WHERE id = ?",
                         ("Interrupted by an app restart. Check units marked REQUIRES_REVIEW, then resume.", _now(), job["id"]))
            count += 1
    return count


def load_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _db().connection() as conn:
        r = conn.execute("SELECT * FROM bulk_jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(r) if r else None


def review_item(job_id: str, idx: int, resolution: str, order_id: str = "") -> Dict[str, Any]:
    """A person checked the store for a REQUIRES_REVIEW / SUBMITTED unit: 'confirmed' or 'not_placed'."""
    it = _item(job_id, idx)
    if not it:
        raise KeyError("No such bulk unit.")
    if it["status"] not in ("REQUIRES_REVIEW", "SUBMITTED"):
        raise ValueError(f"Unit {idx} is {it['status']}; only units needing review can be resolved.")
    if resolution not in ("confirmed", "not_placed"):
        raise ValueError("resolution must be 'confirmed' or 'not_placed'.")
    _set_item(job_id, idx, status="CONFIRMED" if resolution == "confirmed" else "PENDING",
              order_id=order_id or it.get("order_id") or "",
              detail=f"reviewed by a person: {resolution}" + (f" ({order_id})" if order_id else ""))
    _db().audit("bulk_review", f"{job_id}:{idx}", resolution)
    return _item(job_id, idx)
