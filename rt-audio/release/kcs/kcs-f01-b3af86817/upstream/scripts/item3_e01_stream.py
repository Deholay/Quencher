"""技術驗證，非合約交付。Bounded diagnostic adapter for frozen e01."""
import numpy as np
from item3_v25x4_eos import SpectralCap
from item3_v23_stream import (BoundedV23Core, V23Stream16k, V23Stream48k,
                             StreamError, COUNTERS, checked_output, cast_output)

CORE_COMMIT = 'c7e89d818d9d6ab0dd76501742c05f8cd8435973'
PROCESSOR_HASHES = {
    'scripts/item3_v25x4_eos.py': 'c9c88a33b232558d1c7a890fa2aa645f3f7b21027ec9acb56524027581f27235',
    'scripts/item3_v25x2_mask.py': 'b15a3cef854720e6da77c38f80c9c7231de328dad0429740f1a906941a19f27d',
}


class BoundedE01Core(BoundedV23Core):
    latency_samples = 256
    lookahead_samples = None  # e01 has no separate declared lookahead constant.

    def __init__(self):
        self._core = SpectralCap(fs=16000)
        self._failed = self._closed = False
        self._failure = None
        self._generated = dict(episodes=0, actions=0)
        self._high_water = dict(episodes=0, actions=0)

    def _collect(self):
        for name in self._generated:
            rows = getattr(self._core, name)
            size = len(rows)
            self._generated[name] += size
            self._high_water[name] = max(self._high_water[name], size)
            rows.clear()

    def _call(self, x=None):
        if self._failed or self._closed:
            raise StreamError('E_LIFECYCLE', 'Core is terminal')
        try:
            if x is None:
                self._closed = True
                value, size = self._core.flush(), self.latency_samples
            else:
                value, size = self._core.push(x), len(x)
            return checked_output(value, size)
        except Exception as exc:
            self._failed = True
            self._failure = dict(exception=type(exc).__name__, message='Core call failed')
            if isinstance(exc, StreamError):
                raise
            raise StreamError('E_CORE_EXCEPTION', 'Core call failed', type(exc).__name__) from None
        finally:
            self._collect()


class E01Stream16k(V23Stream16k):
    latency_samples = 256

    def __init__(self):
        self._core = BoundedE01Core()
        self._state = 'ACTIVE'
        self._failure = None
        self._counts = dict.fromkeys(COUNTERS, 0)
        self.p = self.consumed_device_frames = 0

    def finish(self):
        if self._state in ('FINISHED', 'FAILED'):
            return np.empty(0, dtype=np.float32)
        try:
            self._state = 'CORE_FLUSH'
            y = checked_output(self._core.flush(), self.latency_samples)
            self._counts['core_flush_frames'] = self.latency_samples
            self.p += self.latency_samples
            result = cast_output(y)
            self._state = 'FINISHED'
            return result
        except Exception as exc:
            return self._fail(exc, self.latency_samples)

    def metadata(self):
        result = super().metadata()
        bridged = self.device_fs == 48000
        result.update(processor='spectral_e01_stream', core_source_commit=CORE_COMMIT,
                      algorithm_latency_samples_16k=256, algorithm_latency_ms=16,
                      lookahead_samples_16k=None,
                      nominal_total_device_samples=828 if bridged else 256,
                      nominal_total_ms=17.25 if bridged else 16,
                      diagnostics_high_water={k: str(v) for k, v in self._core.diagnostics()['high_water'].items()})
        return result


class E01Stream48k(V23Stream48k, E01Stream16k):
    """V23 FIR/phase/finish methods with E01 initialization and metadata.

    MRO: V23Stream48k.__init__ calls E01Stream16k.__init__ through super().
    V23Stream48k.finish uses self.latency_samples, hence the 256-point tail.
    """


def create_e01_stream(fs):
    if isinstance(fs, bool) or fs not in (16000, 48000):
        raise StreamError('E_CONFIG', 'Device fs must be 16000 or 48000')
    return E01Stream16k() if fs == 16000 else E01Stream48k()
