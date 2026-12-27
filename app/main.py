import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, create_engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from app.automation import install_automation, on_occupancy_change, tick


def utc_now():
    return datetime.now(timezone.utc)


from app.storage import Base


class Classroom(Base):
    __tablename__ = "classrooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    capacity: Mapped[int] = mapped_column(Integer)
    occupancy: Mapped[int] = mapped_column(Integer, default=0)


class SensorEvent(Base):
    __tablename__ = "sensor_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(100), unique=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    event_type: Mapped[str] = mapped_column(String(20))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ClassroomCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    capacity: int = Field(gt=0)


class ClassroomView(ClassroomCreate):
    id: int
    occupancy: int
    model_config = {"from_attributes": True}


class EventCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=100)
    classroom_id: int = Field(gt=0)
    event_type: Literal["entry", "exit", "motion"]


def create_app(database_url="sqlite:///./campussense.db"):
    options = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=options)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    def run_tick():
        with sessions() as db:
            tick(db, Classroom)

    @asynccontextmanager
    async def lifespan(api):
        async def scheduler():
            while True:
                await asyncio.to_thread(run_tick)
                await asyncio.sleep(1)

        task = asyncio.create_task(scheduler())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    api = FastAPI(title="CampusSense MVP", version="0.2.0", lifespan=lifespan)
    api.state.engine = engine

    def get_db():
        with sessions() as db:
            yield db

    install_automation(api, get_db, Classroom)

    @api.get("/api/v1/system/health")
    def health():
        return {"status": "ok"}

    @api.post("/api/v1/classrooms", response_model=ClassroomView, status_code=201)
    def create_classroom(data: ClassroomCreate, db: Session = Depends(get_db)):
        room = Classroom(**data.model_dump())
        db.add(room)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Classroom code already exists")
        return room

    @api.get("/api/v1/classrooms", response_model=list[ClassroomView])
    def list_classrooms(db: Session = Depends(get_db)):
        return db.scalars(select(Classroom).order_by(Classroom.id)).all()

    @api.get("/api/v1/classrooms/{room_id}", response_model=ClassroomView)
    def get_classroom(room_id: int, db: Session = Depends(get_db)):
        room = db.get(Classroom, room_id)
        if room is None:
            raise HTTPException(404, "Classroom not found")
        return room

    @api.post("/api/v1/sensors/events")
    def ingest_event(data: EventCreate, db: Session = Depends(get_db)):
        room = db.get(Classroom, data.classroom_id)
        if room is None:
            raise HTTPException(404, "Classroom not found")
        existing = db.scalar(select(SensorEvent).where(SensorEvent.event_id == data.event_id))
        if existing:
            if existing.classroom_id != data.classroom_id or existing.event_type != data.event_type:
                raise HTTPException(409, "Event ID already used for different data")
            return {"duplicate": True, "occupancy": room.occupancy}
        db.add(SensorEvent(**data.model_dump()))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Concurrent duplicate event; retry")
        old_count = room.occupancy
        if data.event_type == "entry":
            db.execute(update(Classroom).where(Classroom.id == room.id).values(occupancy=Classroom.occupancy + 1))
        elif data.event_type == "exit":
            db.execute(update(Classroom).where(Classroom.id == room.id, Classroom.occupancy > 0).values(occupancy=Classroom.occupancy - 1))
        db.refresh(room)
        on_occupancy_change(db, room.id, old_count, room.occupancy)
        db.commit()
        db.refresh(room)
        return {"duplicate": False, "occupancy": room.occupancy}

    return api


app = create_app()
