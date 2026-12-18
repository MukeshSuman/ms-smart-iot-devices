"""Database setup and first-run defaults."""

from pathlib import Path

from sqlalchemy import Engine, inspect, text
from sqlmodel import Session, SQLModel, create_engine, select

from app.config import Settings
from app.db.models import Channel, Device, SafetyProfile, Setting, Site
from app.safety.policy import profile_for, validate_limits


def open_db(path: Path | None) -> Engine:
    """Open the SQLite file, or an in-memory database when path is None (tests)."""
    if path is None:
        from sqlalchemy.pool import StaticPool

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)
    _shorter_heater_rest(engine)
    return engine


def _shorter_heater_rest(engine: Engine) -> None:
    """Heaters saved with the old 10 min rest get the new 1 min lock, once."""
    marker = "migrated:heater_rest_1min"
    with Session(engine) as db:
        if db.get(Setting, marker):
            return
        heaters = db.exec(
            select(Channel).where(
                Channel.safety_profile == SafetyProfile.HEATER, Channel.min_off_minutes == 10
            )
        )
        for channel in heaters:
            channel.min_off_minutes = 1
        db.add(Setting(key=marker, value="done"))
        db.commit()


def _add_missing_columns(engine: Engine) -> None:
    """Bring an older database up to date. Only nullable columns may be added this way."""
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    kind = column.type.compile(engine.dialect)
                    connection.execute(
                        text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}')
                    )


def seed(engine: Engine, settings: Settings, simulated: bool | None = None) -> None:
    """Create the sites, plus one device for the simulator. Real devices are added from the
    dashboard, so nothing is guessed about them here."""
    with Session(engine) as db:
        if db.exec(select(Site)).first() is not None:
            return
        home = Site(slug="home-1", name="Home 1")
        db.add(home)
        db.flush()
        db.add(Site(slug="home-2", name="Home 2"))
        if settings.driver == "sim" if simulated is None else simulated:
            device = Device(
                site_id=home.id, name="Simulator", driver="sim", tuya_device_id="sim-1"
            )
            db.add(device)
            db.flush()
            for index, kind in enumerate(("heater", "charger", "router", "other"), start=1):
                channel = Channel(
                    device_id=device.id,
                    index=index,
                    name=f"Switch {index}",
                    appliance_type=kind,
                    safety_profile=profile_for(kind),
                )
                validate_limits(channel)
                db.add(channel)
        db.commit()
