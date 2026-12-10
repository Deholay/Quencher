"""Generate synthetic test inputs for offline A/B when the real recordings are not available.

    python3 scripts/make_synthetic_data.py            # writes data/p2 and data/p3
    python3 scripts/make_synthetic_data.py --out DIR  # writes DIR/p2 and DIR/p3

Outputs (48 kHz, mono, 16-bit PCM; deterministic, fixed seed):
  p2/synthetic_voice.wav       12 s speech-like harmonic tone bursts (syllables with pitch glides)
  p2/synthetic_tones.wav       12 s steady tone chords with pauses
  p3/<case>/01_input_mix_48k.wav       tone bed + keyboard-click transients
  p3/<case>/03_clean_reference_48k.wav the same tone bed without clicks

These are test signals only; they say nothing about real-world algorithm quality.
data/p2 and data/p3 are git-ignored.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy.io import wavfile

FS = 48000
REPO = Path(__file__).resolve().parents[1]


def _write(path: Path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(path, FS, (np.clip(x, -1, 1) * 32767).astype(np.int16))


def speech_like(seconds, rng):
    """Voiced 'syllables': harmonic stacks with pitch glides and a syllable-rate envelope."""
    n = int(seconds * FS)
    y = np.zeros(n)
    t = 0.3
    while t < seconds - 0.4:
        dur = rng.uniform(0.12, 0.35)
        i0, i1 = int(t * FS), int((t + dur) * FS)
        tt = np.arange(i1 - i0) / FS
        f0 = rng.uniform(140, 240) * (1 + rng.uniform(-0.15, 0.15) * tt / dur)
        phase = 2 * np.pi * np.cumsum(f0) / FS
        seg = sum((0.6 / k) * np.sin(k * phase) for k in range(1, 9))
        env = np.sin(np.pi * tt / dur) ** 2
        y[i0:i1] += env * seg
        t += dur + rng.uniform(0.04, 0.25) + (rng.uniform(0.3, 0.6) if rng.random() < 0.15 else 0)
    y += 0.002 * rng.standard_normal(n)
    return 0.25 * y / np.max(np.abs(y))


def tone_chord(seconds):
    n = int(seconds * FS)
    t = np.arange(n) / FS
    y = sum(np.sin(2 * np.pi * f * t) for f in (220, 330, 440, 550)) / 4
    gate = (np.floor(t / 1.5) % 2 == 0).astype(float)
    return 0.2 * y * np.convolve(gate, np.ones(480) / 480, mode="same")


def tone_bed(seconds, rng, f=(196.0, 293.7)):
    n = int(seconds * FS)
    t = np.arange(n) / FS
    y = 0.12 * np.sin(2 * np.pi * f[0] * t) + 0.08 * np.sin(2 * np.pi * f[1] * t)
    return y + 0.001 * rng.standard_normal(n)


def click(rng):
    """Keyboard-like click: a few ms of decaying filtered noise plus a short resonance."""
    n = int(rng.uniform(0.006, 0.015) * FS)
    t = np.arange(n) / FS
    noise = rng.standard_normal(n)
    noise = np.diff(noise, prepend=0.0)  # high-pass tilt
    res = np.sin(2 * np.pi * rng.uniform(2000, 4500) * t)
    return (0.6 * noise + 0.4 * res) * np.exp(-t / rng.uniform(0.0015, 0.004))


def with_clicks(bed, times, level, rng):
    y = bed.copy()
    for s in times:
        c = level * click(rng)
        i = int(s * FS)
        y[i:i + len(c)] += c[: len(y) - i]
    return y


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=REPO / "data")
    a = ap.parse_args()
    rng = np.random.default_rng(20260108)

    _write(a.out / "p2" / "synthetic_voice.wav", speech_like(12.0, rng))
    _write(a.out / "p2" / "synthetic_tones.wav", tone_chord(12.0))

    cases = {
        "synthetic_sparse_clicks": (np.arange(0.5, 6.0, 0.7), 0.5),
        "synthetic_typing_burst": (np.sort(rng.uniform(0.5, 5.5, 24)), 0.35),
    }
    for name, (times, level) in cases.items():
        bed = tone_bed(6.0, rng)
        _write(a.out / "p3" / name / "03_clean_reference_48k.wav", bed)
        _write(a.out / "p3" / name / "01_input_mix_48k.wav", with_clicks(bed, times, level, rng))
    print(f"wrote synthetic data under {a.out}")


if __name__ == "__main__":
    main()
