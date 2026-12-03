"""Compute-only timing floor of the AHS releases (no audio devices).

Runs the real rt-audio engine + releases through ahs_bridge's closed loop (mic and
speaker simulated: -20 dB loop gain stepped to +6 dB at 4 s, speech_female, synthetic
path seed 1) and times every process_callback, for each release x frames x pacing:

  fast      callbacks back to back
  paced     one callback per frames/48000 s (sleep_until), normal priority
  paced-rt  paced, callback thread + worker on real-time priority (apply_realtime)

Waits until the Mac is on AC power and no live app / bridge is running, records
machine state, then writes <out>/results.json and <out>/summary.md.

    python notebook/cpu_floor.py [out_dir]     # default notebook/out/cpu_floor_<YYYYMMDD>
"""
import json
import platform
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ahs_rt  # noqa: E402

FS = 48000
FRAMES = [1, 2, 4, 8, 16, 32, 64, 128]
RELEASES = ["passthrough"] + ahs_rt.releases()
PACINGS = ["fast", "paced", "paced-rt"]
REPS = 3
BUSY = r"build/project[23]_live|build/notebook/(ahs|kcs)_bridge"


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def on_ac():
    return "AC Power" in sh("pmset", "-g", "batt").splitlines()[0]


def busy():
    return sh("pgrep", "-fl", "-E", BUSY)


def machine_state():
    return {"time": datetime.now().isoformat(timespec="seconds"), "uptime": sh("uptime"),
            "power": sh("pmset", "-g", "batt").splitlines()[0], "pmset_custom": sh("pmset", "-g", "custom"),
            "top_cpu": sh("ps", "-Ao", "pcpu,comm", "-r").splitlines()[:8]}


def wait_ready():
    shown = None
    while True:
        reason = ("not on AC power" if not on_ac() else f"busy: {busy()}" if busy() else None)
        if reason is None:
            return
        if reason != shown:
            print(f"waiting ({reason})", flush=True)
            shown = reason
        time.sleep(10)


def row(release, frames, pacing, rep, r):
    cb = r["cb_us"].astype(np.float64)
    period = 1e6 * frames / FS
    q = lambda x, p: float(np.percentile(x, p))
    out = {"release": release, "frames": frames, "pacing": pacing, "rep": rep, "period_us": period,
           "callbacks": int(cb.size), "p50_us": q(cb, 50), "p99_us": q(cb, 99), "p999_us": q(cb, 99.9),
           "max_us": float(cb.max()), "ns_per_sample": 1e3 * float(cb.mean()) / frames,
           "max_over_period": float(cb.max()) / period, "callback_rt": r["stats"].get("callback_rt"),
           "worker_rt": r["stats"].get("worker_rt"), "commands_late": r["stats"].get("commands_late"),
           "commands_applied": r["stats"].get("commands_applied")}
    if "wake_us" in r:
        wake = r["wake_us"].astype(np.float64)
        n = min(len(wake), len(cb))
        out.update({"wake_p50_us": q(wake, 50), "wake_p99_us": q(wake, 99), "wake_max_us": float(wake.max()),
                    # the callback must finish before the next one is due
                    "deadline_misses": int(np.sum(wake[:n] + cb[:n] > period))})
    return out


def floor(rows, release, pacing):
    """Smallest frames from which every larger tested frames meets its deadline in all reps:
    fast: max callback < period; paced: 0 deadline misses (wake lateness + callback < period)."""
    ok = {}
    for f in FRAMES:
        rs = [r for r in rows if r["release"] == release and r["pacing"] == pacing and r["frames"] == f]
        if not rs:
            continue
        ok[f] = all((r["max_us"] < r["period_us"]) if pacing == "fast" else r["deadline_misses"] == 0 for r in rs)
    best = None
    for f in sorted(ok, reverse=True):
        if not ok[f]:
            break
        best = f
    return best


def summary(rows, env):
    med = lambda xs: float(np.median(xs))
    lines = ["# cpu_floor summary (generated)", "",
             f"{env['cpu']} · macOS {env['macos']} · {env['arch']} · start: {env['before']['power']}", "",
             "Median over reps; max = max over reps. Times in µs.", "",
             "| release | pacing | frames | period | p50 | p99 | p99.9 | max | ns/sample | max/period | wake p99 | deadline misses | rt (cb/worker) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rel in RELEASES:
        for pc in PACINGS:
            for f in FRAMES:
                rs = [r for r in rows if r["release"] == rel and r["pacing"] == pc and r["frames"] == f]
                if not rs:
                    continue
                mx = max(r["max_us"] for r in rs)
                wake = f"{med([r['wake_p99_us'] for r in rs]):.1f}" if "wake_p99_us" in rs[0] else "—"
                miss = "/".join(str(r["deadline_misses"]) for r in rs) if "deadline_misses" in rs[0] else "—"
                rt = f"{rs[0]['callback_rt']}/{rs[0]['worker_rt']}"
                lines.append(f"| {rel} | {pc} | {f} | {rs[0]['period_us']:.1f} | {med([r['p50_us'] for r in rs]):.2f} | "
                             f"{med([r['p99_us'] for r in rs]):.2f} | {med([r['p999_us'] for r in rs]):.2f} | {mx:.1f} | "
                             f"{med([r['ns_per_sample'] for r in rs]):.0f} | {mx / rs[0]['period_us']:.2f} | {wake} | {miss} | {rt} |")
    lines += ["", "## Floor (smallest frames meeting the deadline at it and every larger frames, all reps)", "",
              "| release | fast | paced | paced-rt |", "|---|---|---|---|"]
    for rel in RELEASES:
        lines.append(f"| {rel} | " + " | ".join(str(floor(rows, rel, pc) or "—") for pc in PACINGS) + " |")
    return "\n".join(lines) + "\n"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out" / f"cpu_floor_{datetime.now():%Y%m%d}"
    out.mkdir(parents=True, exist_ok=True)
    ahs_rt.OUT = out / "scratch"
    ahs_rt.OUT.mkdir(exist_ok=True)
    wait_ready()
    env = {"cpu": sh("sysctl", "-n", "machdep.cpu.brand_string"), "macos": sh("sw_vers", "-productVersion"),
           "arch": platform.machine(), "python": platform.python_version(), "numpy": np.__version__,
           "rt_audio_head": sh("git", "-C", str(HERE.parent), "rev-parse", "HEAD"),
           "git_dirty": bool(sh("git", "-C", str(HERE.parent), "status", "--porcelain", "--untracked-files=no")),
           "before": machine_state()}
    src, source = ahs_rt.load_example(seconds=12.0)
    path = ahs_rt.make_path(seed=1)
    env["scenario"] = {"source": source, "seconds": 12.0, "loop_gain_db": [-20.0, 6.0], "step_s": 4.0,
                       "path_seed": 1, "speaker": "clip", "reps": REPS}
    rows, power_lost = [], False
    for rel in RELEASES:
        for pc in PACINGS:
            if pc == "fast" and rel == "v7-split-c0291dd1e":
                continue  # split's worker must keep up in real time
            for f in FRAMES:
                for rep in range(REPS):
                    r = ahs_rt.run_loop(rel, src, path, -20.0, 6.0, 4.0, frames=f, pacing=pc)
                    rows.append(row(rel, f, pc, rep, r))
                    power_lost |= not on_ac()
                    x = rows[-1]
                    print(f"{rel} {pc} {f} #{rep}: p99.9 {x['p999_us']:.1f} max {x['max_us']:.1f} / {x['period_us']:.1f} us"
                          + (f", misses {x['deadline_misses']}" if "deadline_misses" in x else ""), flush=True)
    env["after"] = machine_state()
    env["power_lost_during_run"] = power_lost
    (out / "results.json").write_text(json.dumps({"env": env, "rows": rows}, indent=1, ensure_ascii=False))
    (out / "summary.md").write_text(summary(rows, env))
    for p in ahs_rt.OUT.iterdir():
        p.unlink()
    ahs_rt.OUT.rmdir()
    print("wrote", out)


if __name__ == "__main__":
    main()
