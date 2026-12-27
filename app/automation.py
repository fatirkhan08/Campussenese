import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.storage import Base
from app.alerts import raise_alert


def now():
    # SQLite stores these UTC timestamps without timezone information.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))
    power_w: Mapped[float] = mapped_column(Float)
    reported_on: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class AutomationState(Base):
    __tablename__ = "automation_state"
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), primary_key=True)
    delay_seconds: Mapped[int] = mapped_column(Integer, default=15)
    off_due: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Command(Base):
    __tablename__ = "device_commands"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    desired_on: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class StateReport(Base):
    __tablename__ = "state_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    is_on: Mapped[bool] = mapped_column(Boolean)
    power_w: Mapped[float] = mapped_column(Float)
    reported_at: Mapped[datetime] = mapped_column(DateTime, default=now)


def queue_commands(db, room_id, desired):
    for channel in db.scalars(select(Channel).where(Channel.classroom_id == room_id)):
        active = db.scalars(select(Command).where(
            Command.channel_id == channel.id,
            Command.status.in_(["queued", "sent", "acknowledged"])
        )).all()
        for command in active:
            command.status = "cancelled"
        if channel.reported_on is desired and not active:
            continue
        db.add(Command(id=str(uuid.uuid4()), channel_id=channel.id, desired_on=desired,
                       status="queued", expires_at=now() + timedelta(seconds=60)))


def on_occupancy_change(db, room_id, old_count, new_count):
    if old_count == new_count:
        return
    state = db.get(AutomationState, room_id)
    if state is None:
        state = AutomationState(classroom_id=room_id, delay_seconds=15)
        db.add(state)
    if new_count > 0:
        state.off_due = None
        if old_count == 0:
            queue_commands(db, room_id, True)
    elif old_count > 0:
        state.off_due = now() + timedelta(seconds=state.delay_seconds)


def tick(db, classroom_model):
    for state in db.scalars(select(AutomationState).where(AutomationState.off_due <= now())):
        room = db.get(classroom_model, state.classroom_id)
        if room and room.occupancy == 0:
            queue_commands(db, room.id, False)
        state.off_due = None
    for command in db.scalars(select(Command).where(
        Command.status.in_(["queued", "sent", "acknowledged"]), Command.expires_at <= now()
    )):
        command.status = "expired"
        channel = db.get(Channel, command.channel_id)
        if channel:
            raise_alert(db, f"command:{command.id}", channel.classroom_id, "command_timeout",
                        "warning", f"Command for {channel.name} expired without confirmation.")
    db.commit()


class ChannelCreate(BaseModel):
    classroom_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["light", "fan"]
    power_w: float = Field(gt=0, le=100000)


class DelaySettings(BaseModel):
    delay_seconds: int = Field(ge=1, le=3600)


class ReportInput(BaseModel):
    is_on: bool
    command_id: str | None = None


def command_view(command):
    return {key: getattr(command, key) for key in (
        "id", "channel_id", "desired_on", "status", "created_at", "expires_at"
    )}


def install_automation(api, get_db, classroom_model):
    @api.post("/api/v1/channels", status_code=201)
    def create_channel(data: ChannelCreate, db: Session = Depends(get_db)):
        if not db.get(classroom_model, data.classroom_id):
            raise HTTPException(404, "Classroom not found")
        channel = Channel(**data.model_dump())
        db.add(channel)
        db.commit()
        return {"id": channel.id, **data.model_dump(), "reported_on": None}

    @api.get("/api/v1/classrooms/{room_id}/channels")
    def list_channels(room_id: int, db: Session = Depends(get_db)):
        return [{k: getattr(c, k) for k in ("id", "name", "kind", "power_w", "reported_on")}
                for c in db.scalars(select(Channel).where(Channel.classroom_id == room_id))]

    @api.get("/api/v1/classrooms/{room_id}/automation")
    def get_configuration(room_id: int, db: Session = Depends(get_db)):
        if not db.get(classroom_model, room_id):
            raise HTTPException(404, "Classroom not found")
        state = db.get(AutomationState, room_id)
        return {"delay_seconds": state.delay_seconds if state else 15,
                "off_due": state.off_due if state else None}

    @api.put("/api/v1/classrooms/{room_id}/automation")
    def configure(room_id: int, data: DelaySettings, db: Session = Depends(get_db)):
        if not db.get(classroom_model, room_id):
            raise HTTPException(404, "Classroom not found")
        state = db.get(AutomationState, room_id)
        if state is None:
            state = AutomationState(classroom_id=room_id)
            db.add(state)
        state.delay_seconds = data.delay_seconds
        db.commit()
        return data

    @api.get("/api/v1/classrooms/{room_id}/commands")
    def commands(room_id: int, db: Session = Depends(get_db)):
        rows = db.scalars(select(Command).join(Channel, Command.channel_id == Channel.id)
                          .where(Channel.classroom_id == room_id).order_by(Command.created_at))
        return [command_view(c) for c in rows]

    @api.post("/api/v1/classrooms/{room_id}/commands/poll")
    def poll(room_id: int, db: Session = Depends(get_db)):
        tick(db, classroom_model)
        rows = db.scalars(select(Command).join(Channel, Command.channel_id == Channel.id)
                          .where(Channel.classroom_id == room_id,
                                 Command.status.in_(["queued", "sent"]))).all()
        for c in rows:
            c.status = "sent"
        db.commit()
        return [command_view(c) for c in rows]

    @api.post("/api/v1/commands/{command_id}/ack")
    def acknowledge(command_id: str, db: Session = Depends(get_db)):
        command = db.get(Command, command_id)
        if not command:
            raise HTTPException(404, "Command not found")
        if command.status not in ("sent", "acknowledged") or command.expires_at <= now():
            raise HTTPException(409, "Command is not active")
        command.status = "acknowledged"
        db.commit()
        return command_view(command)

    @api.post("/api/v1/channels/{channel_id}/state-reports")
    def report(channel_id: int, data: ReportInput, db: Session = Depends(get_db)):
        channel = db.get(Channel, channel_id)
        if not channel:
            raise HTTPException(404, "Channel not found")
        command = db.get(Command, data.command_id) if data.command_id else None
        if data.command_id and (not command or command.channel_id != channel_id):
            raise HTTPException(409, "Command does not match channel")
        if channel.reported_on is not data.is_on:
            db.add(StateReport(channel_id=channel_id, is_on=data.is_on, power_w=channel.power_w))
            channel.reported_on = data.is_on
        if command and command.status in ("sent", "acknowledged") and command.expires_at > now():
            command.status = "executed" if command.desired_on == data.is_on else "failed"
            if command.status == "failed":
                raise_alert(db, f"command:{command.id}", channel.classroom_id, "command_failed",
                            "warning", f"Reported state for {channel.name} differed from the command.")
        db.commit()
        return {"channel_id": channel_id, "reported_on": channel.reported_on}

    @api.get("/api/v1/classrooms/{room_id}/energy")
    def energy(room_id: int, db: Session = Depends(get_db)):
        if not db.get(classroom_model, room_id):
            raise HTTPException(404, "Classroom not found")
        total = 0.0
        channels = []
        end = now()
        for channel in db.scalars(select(Channel).where(Channel.classroom_id == room_id)):
            reports = db.scalars(select(StateReport).where(StateReport.channel_id == channel.id)
                                 .order_by(StateReport.reported_at, StateReport.id)).all()
            kwh = 0.0
            for i, item in enumerate(reports):
                stop = reports[i + 1].reported_at if i + 1 < len(reports) else end
                if item.is_on:
                    kwh += item.power_w * max(0, (stop - item.reported_at).total_seconds()) / 3600000
            total += kwh
            channels.append({"channel_id": channel.id, "energy_kwh": round(kwh, 6),
                             "has_reports": bool(reports)})
        return {"classroom_id": room_id, "energy_kwh": round(total, 6),
                "calculation_type": "estimated", "channels": channels}
