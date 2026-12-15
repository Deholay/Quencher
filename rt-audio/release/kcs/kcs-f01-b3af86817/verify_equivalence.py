"""Equivalence: KCS f01 F01Stream48k (Python reference, upstream/) vs the C++ chain.

Technical validation, not contract delivery. Synthetic signals only (not KCS
material; no quality claim). Run from rt-audio root after `make all`:

    python -I release/kcs/kcs-f01-b3af86817/verify_equivalence.py [--kcs ../KCS]

Checks: upstream/ files are byte-identical to the pinned KCS commit; per signal,
float32 outputs (same length, process_block in 128-frame blocks), episodes
(start, end in the 16 kHz core clock) and counters. Writes equivalence_results.json.
"""
import argparse
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
COMMIT = 'b3af868170340f5869bf5471e35a064654fd50f5'
UPSTREAM = HERE / 'upstream'
KCS_PATHS = {'scripts': 'scripts', 'cpp': 'item3/cpp/kcs-f01-6c517b5a6'}
sys.dont_write_bytecode = True  # keep upstream/ byte-identical (no __pycache__)
sys.path.insert(0, str(UPSTREAM / 'scripts'))
from item3_f01_stream import create_f01_stream  # noqa: E402

FS = 48000
COUNTERS = ('frames', 'startup_frames', 'triggers', 'active_frames', 'max_hold_releases', 'nonfinite')


def check_upstream(kcs):
    rows = {}
    for sub, kcs_dir in KCS_PATHS.items():
        for path in sorted(p for p in (UPSTREAM / sub).iterdir() if p.is_file()):
            ours = hashlib.sha256(path.read_bytes()).hexdigest()
            row = {'sha256': ours, 'kcs_path': f'{kcs_dir}/{path.name}'}
            if kcs:
                ref = subprocess.run(['git', '-C', str(kcs), 'show', f'{COMMIT}:{kcs_dir}/{path.name}'],
                                     capture_output=True, check=True).stdout
                row['matches_commit'] = hashlib.sha256(ref).hexdigest() == ours
                if not row['matches_commit']:
                    raise SystemExit(f'upstream mismatch: {sub}/{path.name}')
            rows[f'{sub}/{path.name}'] = row
    return rows


def tone(n, rng, f0=233.0):
    t = np.arange(n) / FS
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t)
    phase = 2 * np.pi * np.cumsum(f0 * vib) / FS
    x = sum(0.25 / h * np.sin(h * phase + rng.uniform(0, 6.28)) for h in range(1, 7))
    return x * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t) ** 2)


def clicks(n, rng, every, amp):
    x = np.zeros(n)
    for start in range(FS, n - 2000, every):
        length = int(rng.integers(120, 600))
        burst = rng.standard_normal(length) * np.exp(-np.arange(length) / rng.uniform(30, 120))
        x[start:start + length] += amp * burst
    return x


def signals():
    n = 6 * FS
    out = {}
    for seed in range(4):
        rng = np.random.default_rng(seed)
        out[f'tone_clicks_seed{seed}'] = tone(n, rng, 180 + 40 * seed) + clicks(n, rng, 14000 + 1000 * seed, 0.3 + 0.2 * seed)
    rng = np.random.default_rng(10)
    out['tone_strong_clicks'] = tone(n, rng) * 0.5 + clicks(n, rng, 20000, 1.5)
    rng = np.random.default_rng(14)  # very strong clicks (v23: R >= 20 dB, S >= -5 dBFS, W = 256)
    out['tone_very_strong_clicks'] = tone(n, rng) * 0.2 + clicks(n, rng, 20000, 5.0)
    rng = np.random.default_rng(11)
    out['silence_clicks'] = clicks(n, rng, 24000, 0.5)
    rng = np.random.default_rng(12)
    out['noise'] = 0.05 * rng.standard_normal(n)
    rng = np.random.default_rng(13)
    out['loud_clipped'] = np.clip(2.0 * tone(n, rng) + clicks(n, rng, 16000, 2.0), -1, 1)
    return {k: v.astype(np.float32) for k, v in out.items()}


class _KeptRows(list):
    """The stream's bounded adapter clears core.episodes after each call; keep them."""

    def __init__(self):
        super().__init__()
        self.kept = []

    def clear(self):
        self.kept.extend(self)
        super().clear()


def run_python(x):
    stream = create_f01_stream(FS)
    core = stream._core._core  # SpectralCap (f01)
    core.episodes = _KeptRows()
    y = np.concatenate([stream.process_block(x[i:i + 128]) for i in range(0, len(x), 128)])
    if stream.state != 'ACTIVE':
        raise RuntimeError(f'reference stream failed: {stream.failure}')
    episodes = [(e['start'], e['end'], e['detector_feature']) for e in core.episodes.kept + list(core.episodes)]
    return y, episodes, {k: int(core.counters[k]) for k in COUNTERS}


def run_cpp(binary, x):
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, 'in.f32'), Path(tmp, 'out.f32')
        x.tofile(src)
        proc = subprocess.run([str(binary), str(src), str(dst)], capture_output=True, text=True, check=True)
        y = np.fromfile(dst, dtype=np.float32)
    episodes = []
    for line in proc.stdout.split('\n'):
        if line:
            start, end, feature = line.split()
            episodes.append((int(start), int(end), float(feature)))
    counters = {k: int(v) for k, v in (kv.split('=') for kv in proc.stderr.split())}
    return y, episodes, counters


def compare(name, x, binary):
    yp, ep, cp = run_python(x)
    yc, ec, cc = run_cpp(binary, x)
    assert len(yp) == len(yc) == len(x)
    diff = np.abs(yp.astype(np.float64) - yc.astype(np.float64))
    i = int(np.argmax(diff))
    same_events = [e[:2] for e in ep] == [e[:2] for e in ec]
    f_err = max((abs(a[2] - b[2]) for a, b in zip(ep, ec)), default=0.0) if same_events else None
    return {
        'signal': name, 'frames': len(x),
        'max_abs_error': float(diff[i]), 'max_error_sample_48k': i,
        'nonidentical_samples': int(np.count_nonzero(diff)),
        'peak_abs_output': float(np.max(np.abs(yp))),
        'episodes_python': len(ep), 'episodes_cpp': len(ec), 'episodes_identical': same_events,
        'max_detector_feature_error': f_err,
        'counters_identical': cp == cc, 'counters_python': cp, 'counters_cpp': cc,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kcs', type=Path, default=HERE.parents[4] / 'KCS')  # Quencher repo's sibling
    ap.add_argument('--binary', type=Path, default=HERE.parents[2] / 'build' / 'kcs_f01_equiv')
    args = ap.parse_args()
    kcs = args.kcs if (args.kcs / '.git').exists() else None
    report = {
        'kcs_commit': COMMIT, 'upstream': check_upstream(kcs),
        'environment': {'platform': platform.platform(), 'machine': platform.machine(),
                        'python': sys.version.split()[0], 'numpy': np.__version__},
        'note': 'synthetic signals only; not KCS material; equivalence, not quality',
        'results': [compare(name, x, args.binary) for name, x in signals().items()],
    }
    (HERE / 'equivalence_results.json').write_text(json.dumps(report, indent=2) + '\n')
    for r in report['results']:
        print(f"{r['signal']:24s} max|err|={r['max_abs_error']:.3e} @{r['max_error_sample_48k']:7d} "
              f"nonidentical={r['nonidentical_samples']:6d}/{r['frames']} episodes {r['episodes_python']}/"
              f"{r['episodes_cpp']} identical={r['episodes_identical']} counters={r['counters_identical']}")
    ok = all(r['episodes_identical'] and r['counters_identical'] for r in report['results'])
    print('PASS' if ok else 'FAIL: discrete divergence (episodes/counters)')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
