from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import DateTime, ForeignKey, Integer, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.storage import Base


def timestamp():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(100), unique=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="open")
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=timestamp)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=timestamp)


def raise_alert(db, key, room_id, kind, severity, message):
    alert = db.scalar(select(Alert).where(Alert.dedupe_key == key))
    if alert is None:
        db.add(Alert(dedupe_key=key, classroom_id=room_id, kind=kind,
                     severity=severity, message=message))
    elif alert.status == "resolved":
        alert.status = "open"
        alert.occurrences += 1
        alert.updated_at = timestamp()


def check_capacity(db, room):
    key = f"capacity:{room.id}"
    if room.occupancy > room.capacity:
        raise_alert(db, key, room.id, "over_capacity", "warning",
                    f"Estimated occupancy exceeds capacity ({room.capacity}).")
    else:
        alert = db.scalar(select(Alert).where(Alert.dedupe_key == key))
        if alert and alert.status != "resolved":
            alert.status = "resolved"
            alert.updated_at = timestamp()


class AlertUpdate(BaseModel):
    status: Literal["acknowledged", "resolved"]


def view(alert):
    return {"id": alert.id, "classroom_id": alert.classroom_id, "kind": alert.kind,
            "severity": alert.severity, "message": alert.message, "status": alert.status,
            "occurrences": alert.occurrences,
            "created_at": alert.created_at.isoformat() + "Z",
            "updated_at": alert.updated_at.isoformat() + "Z"}


def install_alerts(api, get_db):
    @api.get("/api/v1/alerts")
    def list_alerts(classroom_id: int | None = None, status: str | None = None,
                    db: Session = Depends(get_db)):
        query = select(Alert).order_by(Alert.updated_at.desc(), Alert.id.desc())
        if classroom_id is not None:
            query = query.where(Alert.classroom_id == classroom_id)
        if status is not None:
            if status not in ("open", "acknowledged", "resolved"):
                raise HTTPException(422, "Unknown alert status")
            query = query.where(Alert.status == status)
        return [view(a) for a in db.scalars(query.limit(200))]

    @api.patch("/api/v1/alerts/{alert_id}")
    def update_alert(alert_id: int, data: AlertUpdate, db: Session = Depends(get_db)):
        alert = db.get(Alert, alert_id)
        if not alert:
            raise HTTPException(404, "Alert not found")
        if alert.status == "resolved" and data.status == "acknowledged":
            raise HTTPException(409, "Resolved alerts cannot be acknowledged")
        alert.status = data.status
        alert.updated_at = timestamp()
        db.commit()
        return view(alert)
