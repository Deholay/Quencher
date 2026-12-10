"""rt-audio adapter: P2 (AHS howling) and P3 (KCS key-click) on the real C++ engine.

Everything rt-audio specific lives here: where the checkout is, how its binaries are
built, and the command-line contracts of notebook/ahs_bridge, notebook/kcs_bridge,
build/project2_live and build/project3_live. All audio processing is the C++; Python
only spawns it and moves float32 files.

Locations (override with environment variables):
  QUENCHER_RT_AUDIO     rt-audio tree                (default: rt-audio/ in this repo)
  QUENCHER_P2_SOURCES   folder of P2 input WAVs      (default: data/p2 in this repo)
  QUENCHER_P3_SOURCES   KCS demo folder               (default: data/p3 in this repo)
"""

import importlib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

from ..audio import FS, read_wav48, rms_dbfs
from .base import Metric, OfflineResult, Param, System, Track

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("QUENCHER_RT_AUDIO") or REPO / "rt-audio")
BUILD = ROOT / "build"
P2_SOURCES = Path(os.environ.get("QUENCHER_P2_SOURCES") or REPO / "data" / "p2")
P3_SOURCES = Path(os.environ.get("QUENCHER_P3_SOURCES") or REPO / "data" / "p3")

_build_lock = threading.Lock()  # one make/compile at a time


def _make(*targets):
    """The rt-audio Makefile tracks header deps: a no-op when everything is current."""
    r = subprocess.run(["make", "-C", str(ROOT), *targets], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError(f"make {' '.join(targets)} failed:\n{r.stderr.strip()[-2000:]}")


def _glue(name):
    """rt-audio's notebook glue (ahs_rt / kcs_rt): owns the bridge compile flags."""
    nb = str(ROOT / "notebook")
    if nb not in sys.path:
        sys.path.insert(0, nb)
    sys.dont_write_bytecode = True  # keep rt-audio/notebook free of __pycache__
    return importlib.import_module(name)


def _ensure_bridge(glue_name, libs):
    """Bridges are built outside the Makefile: rebuild when older than their .cpp or libs."""
    with _build_lock:
        _make("component")
        mod = _glue(glue_name)
        deps = [ROOT / "notebook" / f"{mod.BRIDGE.name}.cpp", *(BUILD / lib for lib in libs)]
        if not mod.BRIDGE.exists() or mod.BRIDGE.stat().st_mtime < max(d.stat().st_mtime for d in deps):
            mod.build()
        return mod.BRIDGE


def _bridge(bridge, *args, timeout=600):
    r = subprocess.run([str(bridge), *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or f"{bridge.name} failed ({r.returncode})")
    return json.loads(r.stdout.strip().splitlines()[-1])


DEVICE_RE = re.compile(r"^(\d+): (.*) \[(.*)\] input=(\d+) output=(\d+) default_rate=(\S+)(.*)$")

COMMON_PARAMS = (
    Param("input", "輸入裝置", "device_in", 0, 255, help="PortAudio device index"),
    Param("output", "輸出裝置", "device_out", 0, 255, help="PortAudio device index"),
    Param("seconds", "秒數", "float", 0, 86400, 0, 1, "0 = 一直執行，直到按停止"),
)


class _RtAudio(System):
    live_binary = ""      # build/<name>
    release_glob = ""     # release folders under rt-audio, e.g. release/ahs/ahs-*
    release_prefix = ""   # folder-name prefix stripped to get the name the CLIs accept

    @property
    def live_path(self):
        return BUILD / self.live_binary

    def releases(self):
        dirs = sorted(p.name for p in ROOT.glob(self.release_glob) if p.is_dir())
        return ["passthrough"] + [d[len(self.release_prefix):] for d in dirs]

    def live_ready(self):
        return self.live_path.exists()

    def devices(self):
        r = subprocess.run([str(self.live_path), "--list-devices"], capture_output=True, text=True, timeout=20)
        if r.returncode:
            raise RuntimeError(r.stderr.strip() or "device listing failed")
        out = []
        for line in r.stdout.splitlines():
            m = DEVICE_RE.match(line)
            if m:
                out.append({"index": int(m[1]), "name": m[2], "host_api": m[3], "inputs": int(m[4]),
                            "outputs": int(m[5]), "rate": float(m[6]),
                            "default_input": "default input" in m[7], "default_output": "default output" in m[7]})
        return out

    def live_command(self, release, values):
        with _build_lock:  # rebuild a stale live binary before spawning it
            _make(str(self.live_path.relative_to(ROOT)))
        argv = [str(self.live_path), "--stats-interval-ms", "250", "--processor", release]
        for key, v in values.items():
            argv += [f"--{key}", str(v)]
        return argv


class P2(_RtAudio):
    """AHS howling suppression on the Project 2 callback engine."""

    id = "p2"
    title = "P2 嘯叫抑制"
    description = "AHS 回授嘯叫抑制。離線為閉迴路模擬：合成喇叭→麥克風路徑，迴路增益中途跳升。"
    live_binary = "project2_live"
    release_glob = "release/ahs/ahs-*"
    release_prefix = "ahs-"
    SCENARIO = {"g1_db": -20.0, "g2_db": 6.0, "step_s": 4.0, "seconds": 12.0}

    def sources(self):
        return sorted(p.stem for p in P2_SOURCES.glob("*.wav"))

    def offline(self, source, releases, workdir):
        sc = self.SCENARIO
        src = read_wav48(P2_SOURCES / f"{source}.wav", sc["seconds"])
        bridge = _ensure_bridge("ahs_rt", ["librt_audio_ahs.a", "librt_audio_project2.a"])
        src_f, path_f = workdir / "p2_src.f32", workdir / "p2_path.f32"
        src.tofile(src_f)
        _glue("ahs_rt").make_path().astype(np.float32).tofile(path_f)
        tracks = [Track("source", "來源（無回授）", src)]
        for name in releases:
            prefix = workdir / f"p2_loop_{name}"
            s = _bridge(bridge, "loop", name, src_f, path_f, sc["g1_db"], sc["g2_db"], sc["step_s"],
                        128, prefix, "clip", "auto")
            spk = np.fromfile(f"{prefix}_spk.f32", dtype=np.float32)
            tracks.append(Track(name, name, spk, {"後 1 s RMS dBFS": rms_dbfs(spk[-FS:]),
                                                 "callback p99 µs": (s.get("callback_us") or {}).get("p99")}))
        return OfflineResult(tracks, marker_s=sc["step_s"],
                             note=f"閉迴路：迴路增益 {sc['g1_db']:+.0f} → {sc['g2_db']:+.0f} dB @ "
                                  f"{sc['step_s']:.0f} s，播放喇叭輸出")

    def live_params(self, release):
        return [*COMMON_PARAMS,
                Param("frames", "frames/callback", "int", 1, 2048, 32, 1,
                      "預設 32（實機測試用值；引擎本身預設 128）"),
                Param("gain", "輸出增益", "float", 0, 1, 0.1, 0.05, "AHS output gain"),
                Param("latency", "裝置延遲 ms", "float", 0.1, 1000, None, 0.1,
                      "向裝置要求的緩衝；留空 = 1 ms，由裝置調整到它的最小值")]

    def metrics(self):
        return [Metric("callbacks", "callbacks"), Metric("frames", "frames"),
                Metric("analysis_dropped", "分析丟棄", "bad"), Metric("commands_applied", "指令套用"),
                Metric("commands_dropped", "指令丟棄", "bad"), Metric("commands_late", "偵測晚到", "warn"),
                Metric("commands_rejected", "指令拒絕", "bad"), Metric("input_overflows", "input overflow", "bad"),
                Metric("output_underflows", "output underflow", "bad")]


class P3(_RtAudio):
    """KCS key-click suppression on the Project 3 worker engine."""

    id = "p3"
    title = "P3 按鍵噪音"
    description = "KCS 鍵盤敲擊聲抑制。離線使用 KCS 48 kHz demo 案例，輸出已依固定延遲對齊輸入。"
    live_binary = "project3_live"
    release_glob = "release/kcs/kcs-*"
    release_prefix = ""
    HOP = 32             # = project3_live KCS default, so offline A/B matches a default live run
    KCS_MAX_FRAMES = 128  # KCS releases reject larger callbacks/hops

    def sources(self):
        if not P3_SOURCES.is_dir():
            return []
        return sorted(p.name for p in P3_SOURCES.iterdir() if (p / "01_input_mix_48k.wav").exists())

    def offline(self, source, releases, workdir):
        folder = P3_SOURCES / source
        mix = read_wav48(folder / "01_input_mix_48k.wav")
        bridge = _ensure_bridge("kcs_rt", ["librt_audio_kcs.a", "librt_audio_project3.a"])
        in_f = workdir / "p3_in.f32"
        mix.tofile(in_f)
        tracks = [Track("input", "輸入（含按鍵噪音）", mix)]
        for name in releases:
            prefix = workdir / f"p3_{name}"
            s = _bridge(bridge, "run", name, in_f, prefix, self.HOP, "sync")
            y = np.fromfile(f"{prefix}_out.f32", dtype=np.float32)[s["delay_frames"]:][: len(mix)]
            tracks.append(Track(name, name, y, {"triggers": s["triggers"],
                                                "fallback_blocks": s["stats"]["fallback_blocks"],
                                                "delay ms": round(1000 * s["delay_frames"] / FS, 2)}))
        clean = folder / "03_clean_reference_48k.wav"
        if clean.exists():
            tracks.append(Track("clean", "乾淨參考（無按鍵）", read_wav48(clean)))
        return OfflineResult(tracks, note=f"hop {self.HOP} frames（同即時預設）；輸出已依固定延遲對齊輸入")

    def live_params(self, release):
        kcs = release != "passthrough"
        hi = self.KCS_MAX_FRAMES if kcs else 2048
        return [*COMMON_PARAMS,
                Param("frames", "frames/callback", "int", 1, hi, None, 1,
                      f"KCS 預設 {self.HOP}，上限 {hi}；hop 跟隨 callback" if kcs else "engine default 128")]

    def live_command(self, release, values):
        argv = super().live_command(release, values)
        if release != "passthrough" and "frames" in values:
            argv += ["--block-frames", str(values["frames"])]  # KCS hop = callback, as offline
        return argv

    def metrics(self):
        return [Metric("fallback_pct", "備援比例", "warn", "%", False), Metric("callbacks", "callbacks"),
                Metric("processed_frames", "已處理 frames", "good"), Metric("fallback_frames", "原音備援 frames", "warn"),
                Metric("output_late", "輸出逾時", "warn"), Metric("output_stale", "輸出過期", "warn"),
                Metric("input_dropped", "輸入丟棄", "bad"), Metric("input_overflows", "input overflow", "bad"),
                Metric("output_underflows", "output underflow", "bad")]

    def derive(self, stats):
        tot = stats.get("processed_frames", 0) + stats.get("fallback_frames", 0)
        return {"fallback_pct": round(100 * stats.get("fallback_frames", 0) / tot, 2) if tot else 0.0}
