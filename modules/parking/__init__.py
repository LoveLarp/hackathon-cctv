"""Smart Parking module (spaces, sessions, gates, tariff)."""
from __future__ import annotations

from .module import ParkingModule


def create_module() -> ParkingModule:
    return ParkingModule()


__all__ = ["create_module", "ParkingModule"]
