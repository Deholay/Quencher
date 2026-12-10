"""WAV I/O and level envelopes shared by systems, service and CLI. Mono float32 at FS."""

from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

FS = 48000


def read_wav48(path, seconds=None):
    """Any PCM/float WAV -> mono float32 at 48 kHz, optionally cut to `seconds`."""
    sr, x = wavfile.read(path)
    if x.dtype == np.int16:
        x = x.astype(np.float32) / 32768.0
    elif x.dtype == np.int32:
        x = x.astype(np.float32) / 2147483648.0
    else:
        x = x.astype(np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != FS:
        g = np.gcd(FS, sr)
        x = resample_poly(x, FS // g, sr // g).astype(np.float32)
    return x[: int(seconds * FS)] if seconds else x


def write_wav16(path: Path, x):
    """16-bit PCM: plays in every browser (float WAV does not in Safari)."""
    wavfile.write(path, FS, (np.clip(np.nan_to_num(x), -1, 1) * 32767).astype(np.int16))


def envelope_db(x, win_ms=20, floor_db=-100.0):
    """RMS level per window in dBFS, rounded to 0.1 dB, for waveform display."""
    w = int(FS * win_ms / 1000)
    n = len(x) // w
    r = np.sqrt(np.mean(np.asarray(x[: n * w], np.float64).reshape(n, w) ** 2, axis=1))
    return np.round(20 * np.log10(r + 1e-9), 1).clip(floor_db, 0).tolist()


def rms_dbfs(x):
    return round(float(20 * np.log10(np.sqrt(np.mean(np.asarray(x, np.float64) ** 2)) + 1e-9)), 1)
