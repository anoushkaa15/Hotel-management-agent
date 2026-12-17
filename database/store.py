import os
from uuid import uuid4

from sqlalchemy import (
    URL,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    create_engine,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base

from config import now, services

Base = declarative_base()


class Record(Base):
    __abstract__ = True
    id = Column(String(36), primary_key=True)
    created = Column(DateTime, server_default=func.now())
    updated = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Hotel(Record):
    __tablename__ = "hotels"
    name = Column(String(100), nullable=False)
    timezone = Column(String(64), nullable=False)


class Guest(Record):
    __tablename__ = "guests"
    name = Column(String(80), nullable=False)


class Service(Record):
    __tablename__ = "services"
    hotel = Column(ForeignKey("hotels.id"), nullable=False)
    opens = Column(Integer, nullable=False)
    closes = Column(Integer, nullable=False)
    __table_args__ = (
        CheckConstraint("opens >= 0 and closes <= 24 and opens < closes"),
    )


class Booking(Record):
    __tablename__ = "bookings"
    guest = Column(ForeignKey("guests.id"), index=True, nullable=False)
    status = Column(String(12), nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    __table_args__ = (CheckConstraint("status in ('Confirmed','Cancelled')"),)


class Appointment(Record):
    __tablename__ = "appointments"
    id = Column(ForeignKey("bookings.id"), primary_key=True)
    service = Column(ForeignKey("services.id"), nullable=False)
    start = Column(DateTime, index=True, nullable=False)


class Slot(Base):
    """Sparse availability calendar. Only occupied hours have rows."""

    __tablename__ = "availability"
    service = Column(ForeignKey("services.id"), primary_key=True)
    start = Column(DateTime, primary_key=True)
    appointment = Column(ForeignKey("appointments.id"), unique=True, nullable=False)
    created = Column(DateTime, server_default=func.now())


def connect():
    if os.getenv("LOCAL_SQLITE") == "1":
        return create_engine("sqlite:///local.db")
    socket = os.getenv("MYSQL_SOCKET")
    return create_engine(
        URL.create(
            "mysql+pymysql",
            username=os.environ["MYSQL_USER"],
            password=os.getenv("MYSQL_PASSWORD"),
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            database=os.environ["MYSQL_DATABASE"],
            query={"unix_socket": socket} if socket else {},
        ),
        pool_pre_ping=True,
        hide_parameters=True,
    )


def init(db):
    from config import zone

    Base.metadata.create_all(db)
    with Session(db) as s, s.begin():
        if not s.get(Hotel, "The Imperial Garden Delhi"):
            s.add(Hotel(id="The Imperial Garden Delhi", name="The Imperial Garden Delhi", timezone=str(zone)))
            s.flush()
        for name, (a, b) in services.items():
            if not s.get(Service, name):
                s.add(Service(id=name, hotel="The Imperial Garden Delhi", opens=a, closes=b))


def history(db, guest):
    with Session(db) as s:
        rows = s.execute(
            select(
                Booking.id,
                Booking.status,
                Booking.revision,
                Appointment.service,
                Appointment.start,
                Guest.name,
            )
            .join(Appointment, Booking.id == Appointment.id)
            .join(Guest, Guest.id == Booking.guest)
            .where(Booking.guest == guest)
            .order_by(Appointment.start.desc())
        )
        return [dict(r) for r in rows.mappings()]


def check(s, service, start):
    item = s.get(Service, service)
    if (
        not item
        or start <= now()
        or start.minute
        or start.second
        or start.microsecond
        or not item.opens <= start.hour < item.closes
    ):
        raise ValueError("Choose a future full hour during service hours.")
    if s.get(Slot, (service, start)):
        raise ValueError("That hour is taken. Please choose another time.")


def commit(db, guest, p):
    action = p["action"]
    try:
        with Session(db) as s, s.begin():
            if action == "book":
                if not 1 <= len(p["name"].strip()) <= 80:
                    raise ValueError("Please provide your name.")
                if not s.get(Guest, guest):
                    s.add(Guest(id=guest, name=p["name"]))
                    s.flush()
                b = Booking(id=str(uuid4()), guest=guest, status="Confirmed")
                s.add(b)
                s.flush()
                a = Appointment(id=b.id)
                s.add(a)
            elif action in ("cancel", "move"):
                b = s.scalar(
                    select(Booking)
                    .where(Booking.id == p["id"], Booking.guest == guest)
                    .with_for_update()
                )
                if not b or b.status != "Confirmed" or b.revision != p["revision"]:
                    raise ValueError(
                        "Booking unavailable or changed. Check your history."
                    )
                a = s.get(Appointment, b.id)
                if a.start <= now():
                    raise ValueError("This appointment has already started.")
                s.delete(s.get(Slot, (a.service, a.start)))
                b.revision += 1
                s.flush()
                if action == "cancel":
                    b.status = "Cancelled"
                    return b.id
            else:
                raise ValueError("Unknown booking operation.")
            with s.no_autoflush:
                check(s, p["service"], p["start"])
            a.service, a.start = p["service"], p["start"]
            s.flush()
            s.add(Slot(service=a.service, start=a.start, appointment=b.id))
            return b.id
    except IntegrityError as exc:
        raise ValueError(
            "Reservation conflict. Check your history and try another hour."
        ) from exc


if __name__ == "__main__":
    init(connect())
    print("Hotel and services initialized.")
