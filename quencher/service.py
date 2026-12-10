"""Service layer: validation, offline runs and the live process, independent of transport.

The REST API (api.py) and the CLI (cli.py) are thin shells over Service; neither knows
which systems exist or what their parameters are, they read it from Service.systems().
"""

import os
import re
import signal
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from . import __version__
from .audio import FS, envelope_db, write_wav16
from .systems import System
from .systems.base import LEVEL_WINDOW_MS

LEVEL_HISTORY = 10_000 // LEVEL_WINDOW_MS  # 10 s of level windows kept for the waveform

DEFAULT_OUT = Path(os.environ.get("QUENCHER_OUT") or Path(__file__).resolve().parents[1] / "var" / "out")
KEY_RE = re.compile(r"[A-Za-z0-9_.-]+")


class Service:
    def __init__(self, systems: dict, out: Path = DEFAULT_OUT):
        self._systems = systems
        self.out = Path(out)
        self._offline_lock = threading.Lock()  # systems share scratch files in `out`
        self.live = LiveRunner()

    # --- catalogue ---------------------------------------------------------------------
    def info(self):
        return {"name": "quencher", "version": __version__, "sample_rate": FS}

    def systems(self):
        return [s.describe() for s in self._systems.values()]

    def system(self, sid) -> System:
        if sid not in self._systems:
            raise ValueError(f"system must be one of {list(self._systems)}")
        return self._systems[sid]

    def devices(self):
        """Audio devices, listed by the first system that can run live."""
        for s in self._systems.values():
            if s.live_ready():
                return s.devices()
        raise RuntimeError("no live engine is built")

    # --- offline -----------------------------------------------------------------------
    def offline(self, system, source, releases):
        s = self.system(system)
        allowed = s.releases()
        if not isinstance(releases, list) or not releases or any(r not in allowed for r in releases):
            raise ValueError(f"releases must be a non-empty subset of {allowed}")
        if len(set(releases)) != len(releases):
            raise ValueError("releases must not repeat")
        if source not in s.sources():
            raise ValueError("unknown source")
        self.out.mkdir(parents=True, exist_ok=True)
        with self._offline_lock:
            r = s.offline(source, releases, self.out)
            stamp = time.time_ns()
            tracks = []
            for t in r.tracks:
                if not KEY_RE.fullmatch(t.key):
                    raise RuntimeError(f"bad track key {t.key!r}")
                name = f"{s.id}_{t.key}.wav"
                write_wav16(self.out / name, t.audio)
                tracks.append({"key": t.key, "label": t.label, "file": name, "url": f"/files/{name}?v={stamp}",
                               "seconds": round(len(t.audio) / FS, 3), "envelope_db": envelope_db(t.audio),
                               "envelope_ms": 20, "stats": t.stats})
        return {"system": s.id, "source": source, "note": r.note, "marker_s": r.marker_s, "tracks": tracks}

    def output_file(self, name):
        """Path of a rendered WAV, or None. Only plain names written by offline()."""
        if not KEY_RE.fullmatch(name) or not name.endswith(".wav"):
            return None
        p = self.out / name
        return p if p.is_file() else None

    # --- live --------------------------------------------------------------------------
    def live_start(self, system, release, params=None):
        s = self.system(system)
        if release not in s.releases():
            raise ValueError("unknown release")
        if not s.live_ready():
            raise RuntimeError(f"live engine for {s.id} is not built (rt-audio: make live)")
        params = params or {}
        if not isinstance(params, dict):
            raise ValueError("params must be an object")
        spec = {p.key: p for p in s.live_params(release)}
        unknown = set(params) - set(spec)
        if unknown:
            raise ValueError(f"unknown params {sorted(unknown)}; allowed {sorted(spec)}")
        values = {}
        for key, p in spec.items():
            v = p.coerce(params.get(key))
            if v is None:
                v = p.default
            if v is not None:
                values[key] = v
        return self.live.start(s, release, values)

    def live_stop(self):
        return self.live.stop()

    def live_status(self):
        return self.live.status()


class LiveRunner:
    """At most one live engine process: output tail plus latest parsed stats."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.system = None
        self._reset({})

    def _reset(self, meta):
        self.meta, self.lines, self.stats, self.started = meta, deque(maxlen=60), None, time.time()
        self.levels, self.level_count = deque(maxlen=LEVEL_HISTORY), 0

    def start(self, system, release, values):
        argv = system.live_command(release, values)  # may build; outside the lock
        with self.lock:
            if self.proc and self.proc.poll() is None:
                raise RuntimeError("已有即時執行中，請先停止")
            self.system = system
            self._reset({"system": system.id, "release": release, "params": values})
            self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, text=True, bufsize=1)
            threading.Thread(target=self._pump, args=(self.proc, system), daemon=True).start()
        return self.status()

    def _pump(self, proc, system):
        with proc.stdout:
            self._read(proc, system)

    def _read(self, proc, system):
        for line in proc.stdout:
            line = line.rstrip("\n")
            level = system.parse_level(line)
            stats = None if level else system.parse_stats(line)
            with self.lock:
                if proc is not self.proc:
                    return
                if level:
                    self.levels.append(level)
                    self.level_count += 1
                elif stats is not None:
                    stats |= system.derive(stats)
                    stats["t"] = round(time.time() - self.started, 2)
                    self.stats = stats
                else:
                    self.lines.append(line)

    def stop(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.send_signal(signal.SIGINT)  # engines join their worker and print final stats
        return self.status()

    def wait(self, timeout=None):
        p = self.proc
        if p:
            p.wait(timeout)
            time.sleep(0.05)  # let the pump thread take the final stats line

    def status(self):
        with self.lock:
            code = self.proc.poll() if self.proc else None
            return {"running": bool(self.proc) and code is None, "exit_code": code, "meta": self.meta,
                    "stats": self.stats, "log": list(self.lines),
                    "elapsed_s": round(time.time() - self.started, 1),
                    "levels": {"window_ms": LEVEL_WINDOW_MS, "count": self.level_count,
                               "input": [a for a, _ in self.levels], "output": [b for _, b in self.levels]}}
