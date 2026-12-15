"""技術驗證，非合約交付。f01 core in the signed e01 bounded stream."""
from item3_v25x5_f01 import SpectralCap
from item3_e01_stream import BoundedE01Core, E01Stream16k, StreamError, V23Stream48k

CORE_COMMIT = '6c517b5a6d77fa07c8b4e71288b67dfdab7aca3b'
PROCESSOR_HASHES = {
    'scripts/item3_v25x5_f01.py': '433aa30574b7848275b0255faf3ff85e2926a3c0fafde089ffe4ad35d6508551',
    'scripts/item3_v25x4_eos.py': 'c9c88a33b232558d1c7a890fa2aa645f3f7b21027ec9acb56524027581f27235',
    'scripts/item3_v25x2_mask.py': 'b15a3cef854720e6da77c38f80c9c7231de328dad0429740f1a906941a19f27d',
}

class BoundedF01Core(BoundedE01Core):
    def __init__(self):
        super().__init__()
        self._core = SpectralCap(fs=16000)

class F01Stream16k(E01Stream16k):
    def __init__(self):
        super().__init__()
        self._core = BoundedF01Core()

    def metadata(self):
        result = super().metadata()
        result.update(processor='spectral_f01_stream',core_source_commit=CORE_COMMIT,
                      processor_sha256=PROCESSOR_HASHES.copy())
        return result

class F01Stream48k(V23Stream48k, F01Stream16k):
    """Same FIR/phase/finish MRO as signed E01Stream48k, using f01 core."""


def create_f01_stream(fs):
    if isinstance(fs,bool) or fs not in (16000,48000):
        raise StreamError('E_CONFIG','Device fs must be 16000 or 48000')
    return F01Stream16k() if fs==16000 else F01Stream48k()
