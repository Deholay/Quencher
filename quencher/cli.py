"""quencher command line: the same Service the web UI uses, without a browser.

    quencher serve [--port 8765]
    quencher systems [--json]
    quencher devices [--json]
    quencher offline p3 snr0_sparse_in_gap_t1 kcs-v23-ce6237c12 [--out DIR] [--json]
    quencher live p2 v7-minphase-c0291dd1e --input 1 --output 1   (runs until Ctrl-C)
"""

import argparse
import json
import shutil
import signal
import sys
import time
import webbrowser
from pathlib import Path

from . import __version__, systems
from .service import DEFAULT_OUT, Service


def _print_json(x):
    print(json.dumps(x, ensure_ascii=False, indent=2))


def cmd_serve(svc, a):
    from .api import serve
    server = serve(svc, a.port)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Quencher {__version__}: {url}  (Ctrl-C 結束)")
    if a.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        svc.live_stop()
        server.server_close()


def cmd_systems(svc, a):
    info = svc.systems()
    if a.json:
        return _print_json(info)
    for s in info:
        print(f"{s['id']}  {s['title']}  (live {'ready' if s['live_ready'] else 'not built'})")
        print(f"    releases: {', '.join(s['releases'])}")
        print(f"    sources:  {', '.join(s['sources']) or '(none found)'}")
        params = sorted({p['key'] for ps in s['live_params'].values() for p in ps})
        print(f"    live params: {', '.join(params)}")


def cmd_devices(svc, a):
    devs = svc.devices()
    if a.json:
        return _print_json(devs)
    for d in devs:
        io = f"in {d['inputs']} / out {d['outputs']}"
        mark = " ".join(m for m, on in (("[default in]", d["default_input"]), ("[default out]", d["default_output"])) if on)
        print(f"{d['index']:>3}  {d['name']}  ({io}, {d['rate'] / 1000:g} kHz) {mark}")


def cmd_offline(svc, a):
    r = svc.offline(a.system, a.source, a.releases)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        for t in r["tracks"]:
            shutil.copy2(svc.out / t["file"], a.out / t["file"])
    folder = a.out or svc.out
    for t in r["tracks"]:
        t.pop("envelope_db")
        t["path"] = str(folder / t["file"])
    if a.json:
        return _print_json(r)
    print(r["note"])
    for t in r["tracks"]:
        stats = "  ".join(f"{k}={v}" for k, v in t["stats"].items() if v is not None)
        print(f"  {t['label']:<28} {t['seconds']:>6.2f} s  {stats}\n      {t['path']}")


def cmd_live(svc, a):
    params = {k: getattr(a, k) for k in a.param_keys if getattr(a, k) is not None}
    s = svc.live_start(a.system, a.release, params)
    print(f"live {a.system} {a.release} {s['meta']['params']}  (Ctrl-C 停止)", file=sys.stderr)
    signal.signal(signal.SIGINT, lambda *_: svc.live_stop())
    last, shown = None, 0
    while True:
        s = svc.live_status()
        log = s["log"]  # engine header/warnings, shown as they arrive (bounded buffer)
        if len(log) > shown:
            print("\n".join(log[shown:]), file=sys.stderr, flush=True)
        shown = len(log)
        st = s["stats"]
        if st and st is not last and not a.json:
            print("  ".join(f"{k}={v}" for k, v in st.items()), flush=True)
        elif st and st is not last:
            print(json.dumps(st), flush=True)
        last = st
        if not s["running"]:
            break
        time.sleep(1.0)
    svc.live.wait(5)
    s = svc.live_status()
    if len(s["log"]) > shown:
        print("\n".join(s["log"][shown:]), file=sys.stderr)
    return s["exit_code"] or 0


def build_parser(svc_systems):
    p = argparse.ArgumentParser(prog="quencher", description="Quencher console, API server and CLI")
    p.add_argument("--version", action="version", version=f"quencher {__version__}")
    p.add_argument("--workdir", type=Path, default=DEFAULT_OUT, help="scratch/output folder (default: %(default)s)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="start the web UI and REST API on 127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--open", action="store_true", help="open the browser")
    s.set_defaults(fn=cmd_serve)

    for name, fn, h in (("systems", cmd_systems, "list systems, releases, sources and live params"),
                        ("devices", cmd_devices, "list audio devices")):
        s = sub.add_parser(name, help=h)
        s.add_argument("--json", action="store_true")
        s.set_defaults(fn=fn)

    s = sub.add_parser("offline", help="process an input with one or more releases (offline A/B)")
    s.add_argument("system")
    s.add_argument("source")
    s.add_argument("releases", nargs="+")
    s.add_argument("--out", type=Path, help="copy the WAVs here")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_offline)

    s = sub.add_parser("live", help="run a release on live audio until done or Ctrl-C")
    s.add_argument("system")
    s.add_argument("release")
    s.add_argument("--json", action="store_true", help="stats as JSON lines")
    seen = {}
    for sy in svc_systems.values():  # flags = union of every system's live params
        for prm in sy.live_params("passthrough"):
            seen.setdefault(prm.key, prm)
    for prm in seen.values():
        s.add_argument(f"--{prm.key}", type=float if prm.kind == "float" else int,
                       help=f"{prm.label}{'; ' + prm.help if prm.help else ''}")
    s.set_defaults(fn=cmd_live, param_keys=list(seen))
    return p


def main(argv=None):
    syss = systems.load()
    a = build_parser(syss).parse_args(argv)
    svc = Service(syss, a.workdir)
    try:
        return a.fn(svc, a) or 0
    except (ValueError, RuntimeError) as e:
        print(f"quencher: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
