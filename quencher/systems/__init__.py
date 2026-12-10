"""Registered processing systems. To add one, implement base.System and list it here."""

from .base import Metric, OfflineResult, Param, System, Track
from .rtaudio import P2, P3


def load():
    """{id: System} in display order."""
    return {s.id: s for s in (P2(), P3())}


__all__ = ["Metric", "OfflineResult", "Param", "System", "Track", "load"]
