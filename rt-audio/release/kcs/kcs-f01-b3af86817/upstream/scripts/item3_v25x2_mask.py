"""Causal exploration-only spectral cap. 技術驗證，非合約交付.

No material I/O, truth labels, scorer imports, or data-dependent tuning.
"""
from collections import deque
from dataclasses import asdict, dataclass
import numpy as np


@dataclass(frozen=True)
class Constants:
    detector_threshold: float
    beta: float = 1.5
    floor_db: float = -30.0
    max_active_frames: int = 20
    energy_release: bool = True
    release_power_ratio: float = 2.0


THRESHOLDS = (2.0, 4.0, 8.0, 16.0)
DETECTOR_VARIANTS = dict(zip(("d01", "d02", "d03", "d04"), THRESHOLDS))
SUPPRESSION_VARIANTS = ("s01", "s02", "s03", "s04")
VARIANTS = (*DETECTOR_VARIANTS, *SUPPRESSION_VARIANTS)


def constants_for(variant, selected_threshold=None):
    if variant in DETECTOR_VARIANTS:
        if selected_threshold is not None:
            raise ValueError("detector variant fixes its own threshold")
        return Constants(DETECTOR_VARIANTS[variant])
    if variant not in SUPPRESSION_VARIANTS or selected_threshold not in THRESHOLDS:
        raise ValueError("suppression variant requires a preselected finite-grid threshold")
    return Constants(float(selected_threshold), beta=1.5 if variant == "s01" else 1.0,
        floor_db=-18.0 if variant == "s04" else -30.0,
        max_active_frames=32 if variant == "s03" else 20, energy_release=False)


def detector_feature(amplitude, two_frames_ago):
    """Median amplitude ratio, excluding DC; both inputs are raw spectra."""
    return float(np.median(amplitude[1:] / (two_frames_ago[1:] + 1e-9)))


class SpectralCap:
    """One-use stream; push emits one sample per input, flush emits exactly D.

    Signal state is bounded; actions are append-only telemetry. All intervals
    are half-open source-sample coordinates, possibly extending into EOS pad.
    """
    fs = 16000
    frame_length = 256
    hop = 64
    latency_samples = 256
    epsilon = 1e-12
    history_frames = 17

    def __init__(self, variant="d01", fs=16000, *, selected_threshold=None, unity=False):
        if fs != self.fs:
            raise ValueError("only 16000 Hz is supported")
        if variant not in VARIANTS:
            raise ValueError("unknown fixed variant")
        self.variant = variant
        self.constants = constants_for(variant, selected_threshold)
        self.unity = bool(unity)  # synthetic reconstruction tests only
        self._window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(256) / 256)
        self._input = deque([0.0] * 256, maxlen=256)
        self._history = deque(maxlen=17)
        self._history_power = deque(maxlen=17)
        self._detector_history = deque(maxlen=2)
        self._episode_id = 0
        self.episodes = []
        self._ola = np.zeros(512)
        self._weight = np.zeros(512)
        self._clock = 0
        self._closed = False
        self._active = 0
        self._reference = None
        self._reference_power = None
        self.actions = []
        self.counters = dict(frames=0, startup_frames=0, triggers=0,
                             active_frames=0,
                             max_hold_releases=0, nonfinite=0)

    def configuration(self):
        return dict(variant=self.variant, fs=self.fs, frame_length=256, hop=64,
                    latency_samples=256, history_frames=17, epsilon=self.epsilon,
                    unity_test_only=self.unity, detector_lag_frames=2, detector_epsilon=1e-9,
                    **asdict(self.constants))

    def _frame(self, end):
        start = end - 256
        spectrum = np.fft.rfft(np.asarray(self._input) * self._window)
        amplitude = np.abs(spectrum)
        power = float(np.dot(amplitude, amplitude))
        gain = np.ones(129)
        c = self.constants
        active_this_frame = False
        forced_release = False
        feature = (detector_feature(amplitude, self._detector_history[0])
                   if len(self._detector_history) == 2 else None)
        if start < 0 or len(self._history) < 17:
            self.counters["startup_frames"] += 1
        elif not self.unity:
            if self._active:
                if self._active >= c.max_active_frames:
                    self.counters["max_hold_releases"] += 1
                    forced_release = True
                    self._active = 0
                elif c.energy_release and power <= c.release_power_ratio * self._reference_power:
                    self._active = 0
            if not self._active and not forced_release:
                reference = np.median(np.stack(self._history), axis=0)
                reference_power = float(np.dot(reference, reference))
                nonzero = all(p > self.epsilon for p in self._history_power)
                triggered = feature is not None and feature > c.detector_threshold
                if nonzero and triggered:
                    self._reference = reference
                    self._reference_power = reference_power
                    self.counters["triggers"] += 1
                    self._episode_id += 1
                    self.episodes.append(dict(episode_id=self._episode_id,
                        start=start, end=end, decision_received_samples=end,
                        detector_feature=feature, detector_threshold=c.detector_threshold))
                    active_this_frame = True
            elif self._active:
                active_this_frame = True
            if active_this_frame:
                self._active += 1
                gain = np.maximum(10 ** (c.floor_db / 20),
                                  np.minimum(1.0, c.beta * self._reference /
                                             (amplitude + self.epsilon)))
                gain[0] = 1.0
                self.counters["active_frames"] += 1
                self.actions.append(dict(start=start, end=end,
                    decision_received_samples=end, active_index=self._active,
                    input_spectral_power=power, reference_power=self._reference_power,
                    episode_id=self._episode_id, detector_feature=feature,
                    detector_threshold=c.detector_threshold,
                    gain_min=float(gain.min()), gain_mean=float(gain.mean()),
                    attenuated_bins=int(np.count_nonzero(gain < 1))))
        if start >= 0:
            self._detector_history.append(amplitude)
        if start >= 0 and not active_this_frame:
            self._history.append(amplitude)
            self._history_power.append(power)
        reconstructed = np.fft.irfft(spectrum * gain, n=256) * self._window
        first = max(0, -start)
        indices = np.arange(start + first, end) % 512
        self._ola[indices] += reconstructed[first:]
        self._weight[indices] += self._window[first:] ** 2
        self.counters["frames"] += 1

    def _tick(self, value):
        self._input.append(float(value))
        received = self._clock + 1
        if received % self.hop == 0:
            self._frame(received)
        source = self._clock - self.latency_samples
        result = 0.0
        if source >= 0:
            index = source % 512
            weight = self._weight[index]
            if weight <= 0:
                raise RuntimeError("missing overlap-add coverage")
            result = self._ola[index] / weight
            self._ola[index] = self._weight[index] = 0.0
        self._clock += 1
        if not np.isfinite(result):
            self.counters["nonfinite"] += 1
            raise FloatingPointError("nonfinite output")
        return result

    def push(self, samples):
        if self._closed:
            raise RuntimeError("stream already flushed")
        if np.iscomplexobj(samples):
            raise ValueError("real mono samples required")
        samples = np.asarray(samples, dtype=np.float64)
        if samples.ndim != 1 or not np.all(np.isfinite(samples)):
            raise ValueError("finite mono samples required")
        return np.fromiter((self._tick(x) for x in samples), dtype=np.float64,
                           count=len(samples))

    def flush(self):
        if self._closed:
            raise RuntimeError("stream already flushed")
        self._closed = True
        return np.fromiter((self._tick(0.0) for _ in range(256)),
                           dtype=np.float64, count=256)

    def process(self, samples):
        if self._clock or self._closed:
            raise RuntimeError("process requires a fresh instance")
        return np.concatenate((self.push(samples), self.flush()))
