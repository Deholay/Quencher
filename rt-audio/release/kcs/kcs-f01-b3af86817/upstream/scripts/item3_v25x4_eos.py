"""e01: d01 with no new episodes in EOS padded frames.

技術驗證，非合約交付. The frame implementation is a frozen-source copy with
one additional predicate; synthetic_check verifies that exact textual delta.
No material I/O, scoring, labels, or parameter tuning.
"""
import numpy as np
from item3_v25x2_mask import SpectralCap as D01, detector_feature


class SpectralCap(D01):
    def __init__(self, fs=16000):
        super().__init__('d01', fs=fs)
        self._eos_n = None

    def configuration(self):
        return dict(super().configuration(), processor_version='e01',
                    eos_policy='no_new_episodes_after_flush_entry')

    def flush(self):
        if self._closed:
            raise RuntimeError('stream already flushed')
        self._eos_n = self._clock
        return super().flush()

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
                if nonzero and triggered and (self._eos_n is None or end <= self._eos_n):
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
