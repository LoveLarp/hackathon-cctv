from __future__ import annotations

from sqlmodel import Field, SQLModel


class PKSession(SQLModel, table=True):
    __tablename__ = "pk_session"

    id: int | None = Field(default=None, primary_key=True)
    plate: str = Field(default="NA", index=True)
    plate_conf: float = 0.0
    plate_manual: bool = False
    vehicle_cls: str = "car"
    body: str = "unknown"
    colour: str = "unknown"
    space_zone_id: int | None = None
    space_label: str = ""
    camera_id: int = Field(index=True)
    track_id: int | None = None
    entry_ts: float = Field(index=True)
    exit_ts: float | None = Field(default=None, index=True)
    amount_kzt: int = 0                     # final amount once closed
    category: str | None = None
    entry_snapshot_id: int | None = None
    exit_snapshot_id: int | None = None
    space_snapshot_id: int | None = None    # the space photo when the entry photo came from a gate
    global_id: str | None = None
    gate_in_ts: float | None = None
    closed_by: str | None = None            # space | gate | manual | zone_removed


class PKConfig(SQLModel, table=True):
    __tablename__ = "pk_config"

    key: str = Field(primary_key=True)
    value: str
