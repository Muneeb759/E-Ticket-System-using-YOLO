# database/db.py
# SQL Server database — schema, session factory, and all CRUD helpers
# Connection: localhost\SQLEXPRESS with Windows Authentication

from datetime import datetime
from sqlalchemy import (
    create_engine, Column, Integer, String, Float, DateTime, text, event
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from contextlib import contextmanager

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import DATABASE_URL, MASTER_DATABASE_URL, DATABASE_NAME


# ── Auto-create database on SQL Server ─────────────────────────────────────
def _ensure_database_exists():
    """Connect to 'master' and create the application database if missing."""
    try:
        master_engine = create_engine(MASTER_DATABASE_URL, isolation_level="AUTOCOMMIT")
        with master_engine.connect() as conn:
            result = conn.execute(
                text(f"SELECT db_id('{DATABASE_NAME}')")
            ).scalar()
            if result is None:
                conn.execute(text(f"CREATE DATABASE [{DATABASE_NAME}]"))
                print(f"  [OK] Created database: {DATABASE_NAME}")
            else:
                pass  # database already exists
        master_engine.dispose()
    except Exception as e:
        print(f"  [WARN] Could not auto-create database: {e}")
        print(f"    Please create '{DATABASE_NAME}' manually in SSMS.")
        raise


# Ensure DB exists before creating engine
_ensure_database_exists()


# ── Engine & Session ───────────────────────────────────────────────────────
engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,          # reconnect on stale connections
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


# ── ORM Models ─────────────────────────────────────────────────────────────

class VehicleEvent(Base):
    """
    One row per vehicle that crosses the virtual line.
    """
    __tablename__ = "vehicle_events"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_type = Column(String(20),  nullable=False)          # car / truck / bus / motorcycle
    plate_number = Column(String(20),  nullable=True, default="UNKNOWN")
    timestamp    = Column(DateTime,    default=datetime.utcnow, nullable=False)
    track_id     = Column(Integer,     nullable=True)           # ByteTrack ID
    confidence   = Column(Float,       nullable=True)           # detection confidence
    video_source = Column(String(255), nullable=True)           # which file triggered it

    def __repr__(self):
        return (
            f"<VehicleEvent id={self.id} type={self.vehicle_type} "
            f"plate={self.plate_number} time={self.timestamp}>"
        )


class AppLog(Base):
    """
    Application-level log entries — errors, warnings, info messages.
    """
    __tablename__ = "app_logs"

    id        = Column(Integer, primary_key=True, autoincrement=True)
    level     = Column(String(20),  nullable=False, default="INFO")       # INFO / WARNING / ERROR
    message   = Column(String(500), nullable=False)
    source    = Column(String(100), nullable=True)                        # module name
    timestamp = Column(DateTime,    default=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<AppLog [{self.level}] {self.message[:40]}>"


class LicensePlate(Base):
    """
    Deduplicated license plate records — tracks how often each plate is seen.
    """
    __tablename__ = "license_plates"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    plate_number     = Column(String(20),  nullable=False, unique=True, index=True)
    vehicle_type     = Column(String(20),  nullable=True)
    first_seen       = Column(DateTime,    default=datetime.utcnow, nullable=False)
    last_seen        = Column(DateTime,    default=datetime.utcnow, nullable=False)
    occurrence_count = Column(Integer,     default=1, nullable=False)
    video_source     = Column(String(255), nullable=True)

    def __repr__(self):
        return f"<LicensePlate {self.plate_number} seen={self.occurrence_count}>"


# ── Init ───────────────────────────────────────────────────────────────────
def init_db():
    """Create tables if they don't exist."""
    Base.metadata.create_all(bind=engine)


# ── Context manager ────────────────────────────────────────────────────────
@contextmanager
def get_db():
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ══════════════════════════════════════════════════════════════════════════
# CRUD — Vehicle Events
# ══════════════════════════════════════════════════════════════════════════

def insert_event(
    vehicle_type: str,
    plate_number: str = "UNKNOWN",
    track_id: int = None,
    confidence: float = None,
    video_source: str = None,
) -> VehicleEvent:
    with get_db() as db:
        event = VehicleEvent(
            vehicle_type=vehicle_type,
            plate_number=plate_number,
            timestamp=datetime.utcnow(),
            track_id=track_id,
            confidence=confidence,
            video_source=video_source,
        )
        db.add(event)
        db.flush()          # get auto id before commit
        db.refresh(event)
        db.expunge(event)
        return event


def get_all_events(limit: int = 500) -> list[dict]:
    with get_db() as db:
        rows = (
            db.query(VehicleEvent)
            .order_by(VehicleEvent.timestamp.desc())
            .limit(limit)
            .all()
        )
        return [_event_to_dict(r) for r in rows]


def get_counts_by_type() -> dict:
    with get_db() as db:
        rows = db.execute(
            text(
                "SELECT vehicle_type, COUNT(*) as cnt "
                "FROM vehicle_events GROUP BY vehicle_type"
            )
        ).fetchall()
        return {r[0]: r[1] for r in rows}


def get_hourly_counts() -> list[dict]:
    """Hourly traffic volume — uses SQL Server FORMAT() instead of SQLite strftime()."""
    with get_db() as db:
        rows = db.execute(
            text(
                "SELECT FORMAT(timestamp, 'yyyy-MM-dd HH:00') as hour, "
                "COUNT(*) as cnt "
                "FROM vehicle_events "
                "GROUP BY FORMAT(timestamp, 'yyyy-MM-dd HH:00') "
                "ORDER BY hour"
            )
        ).fetchall()
        return [{"hour": r[0], "count": r[1]} for r in rows]


def clear_all_events():
    with get_db() as db:
        db.execute(text("DELETE FROM vehicle_events"))


def _event_to_dict(row: VehicleEvent) -> dict:
    return {
        "id":           row.id,
        "vehicle_type": row.vehicle_type,
        "plate_number": row.plate_number,
        "timestamp":    row.timestamp.strftime("%Y-%m-%d %H:%M:%S") if row.timestamp else "",
        "track_id":     row.track_id,
        "confidence":   round(row.confidence, 2) if row.confidence else None,
        "video_source": row.video_source,
    }


# ══════════════════════════════════════════════════════════════════════════
# CRUD — Application Logs
# ══════════════════════════════════════════════════════════════════════════

def insert_log(
    level: str = "INFO",
    message: str = "",
    source: str = None,
) -> AppLog:
    with get_db() as db:
        log = AppLog(
            level=level.upper(),
            message=message[:500],     # truncate to column size
            source=source,
            timestamp=datetime.utcnow(),
        )
        db.add(log)
        db.flush()
        db.refresh(log)
        db.expunge(log)
        return log


def get_logs(limit: int = 200, level: str = None) -> list[dict]:
    with get_db() as db:
        q = db.query(AppLog).order_by(AppLog.timestamp.desc())
        if level:
            q = q.filter(AppLog.level == level.upper())
        rows = q.limit(limit).all()
        return [_log_to_dict(r) for r in rows]


def clear_logs():
    with get_db() as db:
        db.execute(text("DELETE FROM app_logs"))


def _log_to_dict(row: AppLog) -> dict:
    return {
        "id":        row.id,
        "level":     row.level,
        "message":   row.message,
        "source":    row.source,
        "timestamp": row.timestamp.strftime("%Y-%m-%d %H:%M:%S") if row.timestamp else "",
    }


# ══════════════════════════════════════════════════════════════════════════
# CRUD — License Plates
# ══════════════════════════════════════════════════════════════════════════

def insert_or_update_plate(
    plate_number: str,
    vehicle_type: str = None,
    video_source: str = None,
) -> LicensePlate:
    """Insert a new plate or increment occurrence_count if it already exists."""
    if not plate_number or plate_number == "UNKNOWN":
        return None

    with get_db() as db:
        existing = (
            db.query(LicensePlate)
            .filter(LicensePlate.plate_number == plate_number)
            .first()
        )
        if existing:
            existing.last_seen = datetime.utcnow()
            existing.occurrence_count += 1
            if video_source:
                existing.video_source = video_source
            db.flush()
            db.refresh(existing)
            db.expunge(existing)
            return existing
        else:
            plate = LicensePlate(
                plate_number=plate_number,
                vehicle_type=vehicle_type,
                first_seen=datetime.utcnow(),
                last_seen=datetime.utcnow(),
                occurrence_count=1,
                video_source=video_source,
            )
            db.add(plate)
            db.flush()
            db.refresh(plate)
            db.expunge(plate)
            return plate


def get_all_plates(limit: int = 500) -> list[dict]:
    with get_db() as db:
        rows = (
            db.query(LicensePlate)
            .order_by(LicensePlate.last_seen.desc())
            .limit(limit)
            .all()
        )
        return [_plate_to_dict(r) for r in rows]


def search_plates(query: str, limit: int = 100) -> list[dict]:
    with get_db() as db:
        rows = (
            db.query(LicensePlate)
            .filter(LicensePlate.plate_number.contains(query.upper()))
            .order_by(LicensePlate.last_seen.desc())
            .limit(limit)
            .all()
        )
        return [_plate_to_dict(r) for r in rows]


def clear_plates():
    with get_db() as db:
        db.execute(text("DELETE FROM license_plates"))


def _plate_to_dict(row: LicensePlate) -> dict:
    return {
        "id":               row.id,
        "plate_number":     row.plate_number,
        "vehicle_type":     row.vehicle_type,
        "first_seen":       row.first_seen.strftime("%Y-%m-%d %H:%M:%S") if row.first_seen else "",
        "last_seen":        row.last_seen.strftime("%Y-%m-%d %H:%M:%S") if row.last_seen else "",
        "occurrence_count": row.occurrence_count,
        "video_source":     row.video_source,
    }


# ── Run directly to initialise ─────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print(f"Database initialised: {DATABASE_NAME} on SQL Server")
    print(f"Connection: {DATABASE_URL}")
