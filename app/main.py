import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, create_engine, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from app.automation import install_automation, on_occupancy_change, tick
from app.doorway import install_doorway
from app.alerts import check_capacity, install_alerts

logger = logging.getLogger(__name__)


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


class OccupancyCorrection(Base):
    __tablename__ = "occupancy_corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    previous_count: Mapped[int] = mapped_column(Integer)
    corrected_count: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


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


class CorrectionInput(BaseModel):
    occupancy: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=300)


def process_event(db, data):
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
    check_capacity(db, room)
    return {"duplicate": False, "occupancy": room.occupancy}


def create_app(database_url="sqlite:///./campussense.db", frontend_dist=None):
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
                try:
                    await asyncio.to_thread(run_tick)
                except SQLAlchemyError:
                    logger.exception("Automation scheduler database operation failed")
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
    install_doorway(api, get_db, Classroom, process_event, EventCreate)
    install_alerts(api, get_db)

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
        result = process_event(db, data)
        db.commit()
        return result

    @api.get("/api/v1/classrooms/{room_id}/sensor-events")
    def sensor_history(room_id: int, limit: int = 50, db: Session = Depends(get_db)):
        if not 1 <= limit <= 200:
            raise HTTPException(422, "Limit must be between 1 and 200")
        if not db.get(Classroom, room_id):
            raise HTTPException(404, "Classroom not found")
        events = db.scalars(select(SensorEvent).where(SensorEvent.classroom_id == room_id)
                            .order_by(SensorEvent.id.desc()).limit(limit))
        return [{"event_id": e.event_id, "event_type": e.event_type,
                 "received_at": e.received_at} for e in events]

    @api.post("/api/v1/classrooms/{room_id}/occupancy/corrections", status_code=201)
    def correct_occupancy(room_id: int, data: CorrectionInput, db: Session = Depends(get_db)):
        room = db.get(Classroom, room_id)
        if not room:
            raise HTTPException(404, "Classroom not found")
        previous = room.occupancy
        db.add(OccupancyCorrection(classroom_id=room_id, previous_count=previous,
                                   corrected_count=data.occupancy, reason=data.reason))
        room.occupancy = data.occupancy
        on_occupancy_change(db, room_id, previous, data.occupancy)
        check_capacity(db, room)
        db.commit()
        return {"previous_count": previous, "occupancy": room.occupancy}

    # Serve a completed Vite build on the same origin as the API.
    dist = Path(frontend_dist) if frontend_dist is not None else (
        Path(__file__).resolve().parent.parent / "frontend" / "dist"
    )
    if (dist / "index.html").is_file():
        if (dist / "assets").is_dir():
            api.mount("/assets", StaticFiles(directory=dist / "assets"), name="frontend-assets")

        @api.get("/", include_in_schema=False)
        @api.get("/login-preview", include_in_schema=False)
        def frontend_page():
            return FileResponse(dist / "index.html", media_type="text/html")

    return api


app = create_app()
