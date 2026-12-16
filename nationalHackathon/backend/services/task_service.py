"""
task_service.py — Maintenance Task generation and correlation with predictive telemetry.
Bridges Stage 3 (Risk & Delay Predictions) to Stage 5 (CP-SAT Scheduling).
"""

import logging
from sqlalchemy.orm import Session
from models import MaintenanceTask, RawIngestionRecord, RiskPrediction

log = logging.getLogger("railsetu.tasks")

DEPT_MAP = {
    "TMS":  "Civil",
    "SMMS": "Signalling",
    "TDMS": "Electrical",
    "COA":  "Civil",
}


def auto_generate_tasks_from_risk(
    db: Session,
    min_prob: float = 0.65,
) -> list[MaintenanceTask]:
    """
    Scans predictive telemetry across all three maintenance departments
    (Civil, Electrical, and Signalling) and auto-queues MaintenanceTask rows:
      - Civil (TMS): high/critical probability sections from RiskPrediction
      - Electrical (TDMS): high OHE contact wire wear (>= 3.0mm) or tension loss
      - Signalling (SMMS): high delay stations (>= 3.0 min) or occupied axle counters
    Clusters by ~100m chainage and department to avoid duplicate demands.
    """
    existing_tasks = db.query(MaintenanceTask).all()
    existing_keys = {(round(t.chainage_km, 1), t.department) for t in existing_tasks}
    created_tasks: list[MaintenanceTask] = []
    seen = set(existing_keys)

    # ── 1. Civil Department (TMS) — from XGBoost Track Risk Predictions ───────
    high_risks = (
        db.query(RiskPrediction)
        .filter(RiskPrediction.probability >= min_prob)
        .order_by(RiskPrediction.probability.desc())
        .all()
    )
    if high_risks:
        rec_ids = [hr.record_id for hr in high_risks]
        records = {
            r.id: r
            for r in db.query(RawIngestionRecord).filter(RawIngestionRecord.id.in_(rec_ids)).all()
        }
        for hr in high_risks:
            rec = records.get(hr.record_id)
            if not rec or rec.chainage_km is None:
                continue
            key = (round(rec.chainage_km, 1), "Civil")
            if key in seen:
                continue
            seen.add(key)

            task = MaintenanceTask(
                chainage_km=round(rec.chainage_km, 2),
                department="Civil",
                estimated_duration_minutes=60,
                priority_weight=round(float(hr.probability), 2),
                status="pending",
            )
            db.add(task)
            created_tasks.append(task)

    # ── 2. Electrical Department (TDMS) — from OHE Traction Telemetry ─────────
    tdms_records = (
        db.query(RawIngestionRecord)
        .filter(
            RawIngestionRecord.source_system == "TDMS",
            RawIngestionRecord.chainage_km.isnot(None),
        )
        .order_by(RawIngestionRecord.id.desc())
        .all()
    )
    for rec in tdms_records:
        payload = rec.payload or {}
        try:
            wear_mm = float(payload.get("contact_wire_wear_mm") or 0.0)
            tension = float(payload.get("catenary_tension_kg") or 1000.0)
        except (ValueError, TypeError):
            continue

        cond = str(payload.get("track_condition") or "")
        defect = str(payload.get("defect_type") or "")

        # High wear (>= 3.0mm), tension loss (<= 950kg), or explicit maintenance need
        if wear_mm >= 3.0 or tension <= 950.0 or "Maintenance" in cond or "Wear" in defect:
            key = (round(rec.chainage_km, 1), "Electrical")
            if key in seen:
                continue
            seen.add(key)

            priority = min(0.95, round(wear_mm / 4.0, 2)) if wear_mm > 0 else 0.75
            task = MaintenanceTask(
                chainage_km=round(rec.chainage_km, 2),
                department="Electrical",
                estimated_duration_minutes=50,
                priority_weight=priority,
                status="pending",
            )
            db.add(task)
            created_tasks.append(task)

    # ── 3. Signalling Department (SMMS) — from Interlocking & Delay Telemetry ─
    smms_records = (
        db.query(RawIngestionRecord)
        .filter(
            RawIngestionRecord.source_system == "SMMS",
            RawIngestionRecord.chainage_km.isnot(None),
        )
        .order_by(RawIngestionRecord.id.desc())
        .all()
    )
    for rec in smms_records:
        payload = rec.payload or {}
        try:
            delay = float(payload.get("delay_minutes") or 0.0)
        except (ValueError, TypeError):
            delay = 0.0

        axle = str(payload.get("axle_counter_status") or "")

        # High delay (>= 3.0 min) or block section occupancy fault
        if delay >= 3.0 or axle == "OCCUPIED":
            key = (round(rec.chainage_km, 1), "Signalling")
            if key in seen:
                continue
            seen.add(key)

            priority = min(0.95, round(delay / 5.0, 2)) if delay > 0 else 0.70
            task = MaintenanceTask(
                chainage_km=round(rec.chainage_km, 2),
                department="Signalling",
                estimated_duration_minutes=45,
                priority_weight=priority,
                status="pending",
            )
            db.add(task)
            created_tasks.append(task)

    if created_tasks:
        try:
            db.commit()
            for t in created_tasks:
                db.refresh(t)
            log.info(
                "Auto-generated %d maintenance tasks across Civil, Electrical, and Signalling departments",
                len(created_tasks),
            )
        except Exception as exc:
            db.rollback()
            log.error("Failed to commit auto-generated tasks: %s", exc)
            return []

    return created_tasks
