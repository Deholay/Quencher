"""The interface a processing system implements to plug into Quencher.

A *system* is one audio product (e.g. P2 howling suppression, P3 key-click suppression)
with interchangeable *releases* (algorithm versions, plus "passthrough"). The service,
the REST API, the web UI and the CLI only talk to this interface; nothing above it knows
about C++ binaries, file layouts or a specific algorithm. See docs/ALGORITHM_INTERFACE.md.
"""

import math
import re
from dataclasses import asdict, dataclass, field

import numpy as np


@dataclass
class Track:
    """One rendered signal of an offline run: mono float32 at 48 kHz."""
    key: str                     # file-safe id, unique within the run: [A-Za-z0-9_.-]+
    label: str                   # shown to the user
    audio: np.ndarray
    stats: dict = field(default_factory=dict)  # name -> number | str | None, shown as chips


@dataclass
class OfflineResult:
    tracks: list
    note: str = ""               # one line describing the scenario
    marker_s: float | None = None  # optional event time drawn on every waveform


@dataclass(frozen=True)
class Param:
    """One adjustable live parameter. Drives validation, the web form and CLI flags."""
    key: str
    label: str
    kind: str                    # "device_in" | "device_out" | "int" | "float"
    lo: float | None = None
    hi: float | None = None
    default: float | None = None  # None = engine default (left out of the command)
    step: float | None = None
    help: str = ""

    def to_json(self):
        return {k: v for k, v in asdict(self).items() if v not in (None, "")}

    def coerce(self, value):
        """User value -> int/float within [lo, hi]; None/"" -> None. Raises ValueError."""
        if value is None or value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"{self.key} must be a number")
        try:
            v = float(value)
        except OverflowError:
            raise ValueError(f"{self.key} is out of range")
        if not math.isfinite(v):  # NaN compares false against lo/hi and would slip through
            raise ValueError(f"{self.key} must be a finite number")
        if (self.lo is not None and v < self.lo) or (self.hi is not None and v > self.hi):
            raise ValueError(f"{self.key} must be in [{self.lo}, {self.hi}]")
        if self.kind in ("int", "device_in", "device_out"):
            if v != int(v):
                raise ValueError(f"{self.key} must be an integer")
            return int(v)
        return v


@dataclass(frozen=True)
class Metric:
    """One live statistic shown as a card. tone: warn/bad colour the card when > 0, good always."""
    key: str
    label: str
    tone: str = ""
    unit: str = ""
    rate: bool = True            # show the per-second rate next to the value

    def to_json(self):
        return {k: v for k, v in asdict(self).items() if v not in ("",)}


STATS_RE = re.compile(r"(\w+)=(-?\d+(?:\.\d+)?)")
LEVEL_WINDOW_MS = 20  # one "level" line per window (rt-audio *_live --levels)
LEVEL_MIN_DB, LEVEL_MAX_DB = -100.0, 100.0  # meter range; the engines print >= -100 dBFS


class System:
    """Base class. Subclasses set id/title/description and implement the methods below."""

    id = ""
    title = ""
    description = ""

    # --- catalogue -------------------------------------------------------------------
    def releases(self) -> list:
        """Release names; "passthrough" first, then oldest to newest."""
        raise NotImplementedError

    def sources(self) -> list:
        """Names of the offline input cases."""
        raise NotImplementedError

    # --- offline ---------------------------------------------------------------------
    def offline(self, source: str, releases: list, workdir) -> OfflineResult:
        """Process `source` with each release (already validated). workdir: scratch dir."""
        raise NotImplementedError

    # --- live ------------------------------------------------------------------------
    def live_ready(self) -> bool:
        return False

    def devices(self) -> list:
        """[{index, name, inputs, outputs, rate, default_input, default_output}]"""
        return []

    def live_params(self, release: str) -> list:
        """Params accepted for `release` (limits may differ per release)."""
        return []

    def live_command(self, release: str, values: dict) -> list:
        """argv for a live run; values are validated {key: number} without None entries.
        The process must print stats lines (see parse_stats) and stop cleanly on SIGINT."""
        raise NotImplementedError

    def metrics(self) -> list:
        return []

    def parse_stats(self, line: str):
        """Return {name: number} if `line` is a statistics line, else None.
        Default format: 'callbacks=123 frames=456 ...' (rt-audio *_live)."""
        if not line.startswith("callbacks="):
            return None
        # Engine output becomes API JSON: drop the line if a value is not a finite number
        # (float overflow -> inf would serialise as non-standard `Infinity`; int() refuses
        # more than 4300 digits) instead of letting it reach the browser or kill the reader.
        stats = {}
        for k, v in STATS_RE.findall(line):
            try:
                x = float(v) if "." in v else int(v)
            except ValueError:
                return None
            if not math.isfinite(x):
                return None
            stats[k] = x
        return stats

    def parse_level(self, line: str):
        """Return (input_dbfs, output_dbfs) if `line` is a level line, else None.
        Default format: 'level -23.1 -40.5', one per LEVEL_WINDOW_MS (rt-audio *_live --levels)."""
        if not line.startswith("level "):
            return None
        try:
            a, b = (float(x) for x in line.split()[1:3])
        except ValueError:
            return None
        if not (math.isfinite(a) and math.isfinite(b)):  # NaN/inf: not valid JSON for the console
            return None
        return min(max(a, LEVEL_MIN_DB), LEVEL_MAX_DB), min(max(b, LEVEL_MIN_DB), LEVEL_MAX_DB)

    def derive(self, stats: dict) -> dict:
        """Extra computed stats (e.g. ratios) merged into each stats update."""
        return {}

    # --- description for API/UI/CLI ---------------------------------------------------
    def describe(self) -> dict:
        rels = self.releases()
        return {"id": self.id, "title": self.title, "description": self.description,
                "releases": rels, "sources": self.sources(), "live_ready": self.live_ready(),
                "live_params": {r: [p.to_json() for p in self.live_params(r)] for r in rels},
                "metrics": [m.to_json() for m in self.metrics()]}
