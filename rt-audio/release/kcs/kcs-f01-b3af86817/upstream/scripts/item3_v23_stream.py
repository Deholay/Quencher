"""技術驗證，非合約交付。Continuous transport for the unchanged v23 core.

Numerical order and EOS derived from item3_bridge48k.Bridge48k at df06925.
Only duration quotas are removed; diagnostics are discarded outside the core.
"""
from copy import deepcopy
import numpy as np
from item3_rt_host import CausalFIR, rate_taps
from item3_transient_v23 import TransientAR32

CORE_COMMIT = 'df06925a784681cfad059db66d541ee82cc2f0d9'
COUNTERS = ('device_frames', 'core_input_frames', 'core_tail_frames',
            'core_flush_frames', 'up_tail_frames', 'padding_frames')


class StreamError(Exception):
    def __init__(self, code, message, exception_type=None):
        super().__init__(message)
        self.code = code
        self.exception_type = exception_type or type(self).__name__


def checked_output(value, size):
    a = np.asarray(value)
    if a.shape != (size,) or a.dtype != np.float64 or not np.isfinite(a).all():
        raise StreamError('E_STAGE_OUTPUT', 'Invalid float64 stage output')
    return a


def cast_output(value):
    with np.errstate(over='ignore', invalid='ignore'):
        result = value.astype(np.float32)
    if not np.isfinite(result).all():
        raise StreamError('E_CAST', 'Nonfinite float32 output')
    return result


class BoundedV23Core:
    def __init__(self):
        self._core = TransientAR32(16000)
        self._failed = False
        self._closed = False
        self._observer = None  # private test seam; never configured by production
        self._generated = dict(events=0, timing=0)
        self._high_water = dict(events=0, timing=0)
        self._failure = None

    @property
    def latency_samples(self):
        return 144

    @property
    def lookahead_samples(self):
        return 64

    @property
    def counters(self):
        return self._core.counters.copy()

    def diagnostics(self):
        return dict(generated=self._generated.copy(), high_water=self._high_water.copy())

    def _collect(self):
        try:
            for name in ('events', 'timing'):
                n = len(getattr(self._core, name))
                self._generated[name] += n
                self._high_water[name] = max(self._high_water[name], n)
            if self._observer is not None:
                self._observer(self._core)
        finally:
            self._core.events.clear()
            self._core.timing.clear()

    def _call(self, x=None):
        if self._failed or self._closed:
            raise StreamError('E_LIFECYCLE', 'Core is terminal')
        try:
            if x is None:
                self._closed = True
                value = self._core.flush()
                size = 144
            else:
                value = self._core.push(x)
                size = len(x)
            return checked_output(value, size)
        except Exception as exc:
            self._failed = True
            self._failure = dict(exception=type(exc).__name__, message='Core call failed')
            if isinstance(exc, StreamError):
                raise
            raise StreamError('E_CORE_EXCEPTION', 'Core call failed', type(exc).__name__) from None
        finally:
            self._collect()

    def push(self, x):
        a = np.asarray(x)
        if a.ndim != 1 or a.dtype != np.float64 or not np.isfinite(a).all():
            self._failed = True
            raise StreamError('E_STAGE_OUTPUT', 'Invalid core adapter input')
        if not len(a):
            return self._call(a)
        out = np.empty(len(a), dtype=np.float64)
        for start in range(0, len(a), 128):
            stop = min(start + 128, len(a))
            out[start:stop] = self._call(a[start:stop])
        return out

    def flush(self):
        return self._call()


class V23Stream16k:
    device_fs = 16000
    core_fs = 16000
    latency_samples = 144

    def __init__(self):
        self._core = BoundedV23Core()
        self._state = 'ACTIVE'
        self._failure = None
        self._counts = dict.fromkeys(COUNTERS, 0)
        self.p = 0
        self.consumed_device_frames = 0

    @property
    def state(self):
        return self._state

    @property
    def failure(self):
        return deepcopy(self._failure)

    def counters(self):
        return self._counts.copy()

    def _fail(self, exc, size):
        if self._failure is None:
            self._failure = dict(code=getattr(exc, 'code', 'E_CORE_EXCEPTION'),
                stage=self._state, exception=getattr(exc, 'exception_type', type(exc).__name__),
                message='Stream stopped; inspect failure code', position=self.p,
                consumed_device_frames=self.consumed_device_frames,
                counters=self.counters())
        self._state = 'FAILED'
        return np.zeros(size, dtype=np.float32)

    def _through(self, a):
        self._counts['core_input_frames'] += len(a)
        self.consumed_device_frames += len(a)
        y = checked_output(self._core.push(a), len(a))
        self.p += len(a)
        return y

    def process_block(self, x):
        size = 0
        try:
            a = np.asarray(x)
            size = int(a.shape[0]) if a.ndim else 0
            if self._state != 'ACTIVE':
                raise StreamError('E_LIFECYCLE', 'Input after terminal state')
            if a.ndim != 1 or not size:
                raise StreamError('E_INPUT_SHAPE', 'Nonempty mono input required')
            if a.dtype != np.float32:
                raise StreamError('E_INPUT_DTYPE', 'Float32 input required')
            if not np.isfinite(a).all():
                raise StreamError('E_NONFINITE', 'Nonfinite input')
            out = np.empty(size, dtype=np.float32)
            for start in range(0, size, 128):
                stop = min(start + 128, size)
                out[start:stop] = cast_output(self._through(a[start:stop].astype(np.float64)))
            self._counts['device_frames'] += size
            return out
        except Exception as exc:
            return self._fail(exc, size)

    def finish(self):
        if self._state in ('FINISHED', 'FAILED'):
            return np.empty(0, dtype=np.float32)
        try:
            self._state = 'CORE_FLUSH'
            y = checked_output(self._core.flush(), 144)
            self._counts['core_flush_frames'] = 144
            self.p += 144
            result = cast_output(y)
            self._state = 'FINISHED'
            return result
        except Exception as exc:
            return self._fail(exc, 144)

    def metadata(self):
        bridged = self.device_fs == 48000
        failure = self.failure
        if failure:
            failure['position'] = str(failure['position'])
            failure['consumed_device_frames'] = str(failure['consumed_device_frames'])
            failure['counters'] = {k: str(v) for k, v in failure['counters'].items()}
        return dict(schema_version=1, scope='技術驗證，非合約交付',
            processor='transient_ar_v23_stream', core_source_commit=CORE_COMMIT,
            bridge_source_commit=None, host_source_commit=None,
            provenance_note='New file commits supplied by host startup, not DSP runtime',
            state=self.state, success=self.state == 'FINISHED',
            device_fs=self.device_fs, core_fs=16000, channels=1, dtype='float32',
            algorithm_latency_samples_16k=144, algorithm_latency_ms=9,
            lookahead_samples_16k=64, conversion_group_delay_device_samples=60 if bridged else 0,
            conversion_group_delay_ms=1.25 if bridged else 0,
            nominal_total_device_samples=492 if bridged else 144,
            nominal_total_ms=10.25 if bridged else 9, end_to_end_hardware_ms=None,
            end_to_end_status='未量測', deadline_status='未驗證',
            counters={k: str(v) for k, v in self.counters().items()},
            counter_units={k: ('16k_samples' if k.startswith('core_') else 'device_samples') for k in COUNTERS},
            core_counters={k: str(v) for k, v in self._core.counters.items()},
            consumed_device_frames=str(self.consumed_device_frames),
            telemetry_policy='discarded_after_each_core_call',
            diagnostics_generated={k: str(v) for k, v in self._core.diagnostics()['generated'].items()},
            failure=failure)


class V23Stream48k(V23Stream16k):
    device_fs = 48000

    def __init__(self):
        super().__init__()
        canonical = rate_taps()
        self._down = CausalFIR(canonical.copy())
        self._up = CausalFIR(3 * canonical)

    @staticmethod
    def _fir(fir, x, delivered=None):
        y = np.empty(len(x), dtype=np.float64)
        for i in range(len(x)):
            try:
                if delivered is not None:
                    delivered()
                value = fir.push(x[i:i+1])
            except Exception as exc:
                raise StreamError('E_FIR_EXCEPTION', 'FIR call failed', type(exc).__name__) from None
            y[i] = checked_output(value, 1)[0]
        return y

    def _expand(self, core_output, size):
        expanded = np.zeros(size, dtype=np.float64)
        expanded[(-self.p) % 3::3] = core_output
        y = self._fir(self._up, expanded)
        self.p += size
        return y

    def _delivered_device_sample(self):
        # Number delivered to the down FIR, including a call that raises.
        self.consumed_device_frames += 1

    def _through(self, x, tail=False):
        filtered = self._fir(self._down, x, None if tail else self._delivered_device_sample)
        selected = filtered[(-self.p) % 3::3]
        n = len(selected)
        if tail:
            if self._counts['core_tail_frames'] + n > 20:
                raise StreamError('E_STAGE_OUTPUT', 'Tail quota exceeded')
            self._counts['core_tail_frames'] += n
        else:
            self._counts['core_input_frames'] += n
        core_output = checked_output(self._core.push(selected), n)
        return self._expand(core_output, len(x))

    def finish(self):
        if self._state in ('FINISHED', 'FAILED'):
            return np.empty(0, dtype=np.float32)
        f = self.latency_samples
        pad = (-(self._counts['device_frames'] + 120 + 3*f)) % 128
        size = 120 + 3*f + pad
        try:
            self._state = 'DOWN_DRAIN'
            down = self._through(np.zeros(60, dtype=np.float64), tail=True)
            self._state = 'CORE_FLUSH'
            flushed = checked_output(self._core.flush(), f)
            self._counts['core_flush_frames'] = f
            core = self._expand(flushed, 3*f)
            self._state = 'UP_DRAIN'
            up = self._fir(self._up, np.zeros(60, dtype=np.float64))
            self._counts['up_tail_frames'] = 60
            self._state = 'PAD'
            self._counts['padding_frames'] = pad
            y = cast_output(np.concatenate((down, core, up, np.zeros(pad))))
            if len(y) != size:
                raise StreamError('E_STAGE_OUTPUT', 'Termination length mismatch')
            self._state = 'FINISHED'
            return y
        except Exception as exc:
            return self._fail(exc, size)


def create_v23_stream(fs):
    if isinstance(fs, bool) or fs not in (16000, 48000):
        raise StreamError('E_CONFIG', 'Device fs must be 16000 or 48000')
    return V23Stream16k() if fs == 16000 else V23Stream48k()
