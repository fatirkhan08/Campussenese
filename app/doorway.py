import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.storage import Base

WINDOW_SECONDS = 1.5


class DoorwayState(Base):
    __tablename__ = "doorway_state"
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), primary_key=True)
    first_beam: Mapped[str | None] = mapped_column(String(1), nullable=True)
    first_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class BeamEvent(Base):
    __tablename__ = "beam_events"
    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    beam: Mapped[str] = mapped_column(String(1))
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    result: Mapped[str] = mapped_column(String(20))


class BeamInput(BaseModel):
    event_id: str = Field(min_length=1, max_length=100)
    classroom_id: int = Field(gt=0)
    beam: Literal["A", "B"]
    occurred_at: AwareDatetime


def install_doorway(api, get_db, classroom_model, process_event, event_model):
    @api.post("/api/v1/sensors/doorway")
    def beam_event(data: BeamInput, db: Session = Depends(get_db)):
        if not db.get(classroom_model, data.classroom_id):
            raise HTTPException(404, "Classroom not found")
        timestamp = data.occurred_at.astimezone(timezone.utc).replace(tzinfo=None)
        existing = db.get(BeamEvent, data.event_id)
        if existing:
            if (existing.classroom_id, existing.beam, existing.occurred_at) != (
                data.classroom_id, data.beam, timestamp
            ):
                raise HTTPException(409, "Beam event ID already used")
            return {"duplicate": True, "result": existing.result}
        state = db.get(DoorwayState, data.classroom_id)
        if state is None:
            state = DoorwayState(classroom_id=data.classroom_id)
            db.add(state)
        result = "waiting"
        if state.last_at and timestamp < state.last_at:
            result = "out_of_order"
        else:
            elapsed = (timestamp - state.first_at).total_seconds() if state.first_at else None
            if state.first_beam is None or elapsed is None or elapsed > WINDOW_SECONDS:
                state.first_beam, state.first_at = data.beam, timestamp
            elif state.first_beam == data.beam:
                result = "repeated_beam"
            elif timestamp == state.first_at:
                result = "ambiguous"
                state.first_beam, state.first_at = None, None
            else:
                result = "entry" if state.first_beam == "A" else "exit"
                state.first_beam, state.first_at = None, None
                crossing_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "campussense:beam:" + data.event_id))
                process_event(db, event_model(event_id=crossing_id,
                    classroom_id=data.classroom_id, event_type=result))
            state.last_at = timestamp
        db.add(BeamEvent(event_id=data.event_id, classroom_id=data.classroom_id,
                         beam=data.beam, occurred_at=timestamp, result=result))
        db.commit()
        room = db.get(classroom_model, data.classroom_id)
        return {"duplicate": False, "result": result, "occupancy": room.occupancy}
