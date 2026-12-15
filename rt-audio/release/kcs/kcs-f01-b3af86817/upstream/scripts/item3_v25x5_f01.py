"""技術驗證，非合約交付。f01 candidate: e01 with energy release disabled.

No file I/O, material scoring, parameter selection or runtime truth labels.
"""
from dataclasses import replace
from item3_v25x4_eos import SpectralCap as E01


class SpectralCap(E01):
    def __init__(self, fs=16000):
        super().__init__(fs=fs)
        self.constants = replace(self.constants, energy_release=False)

    def configuration(self):
        return dict(super().configuration(), processor_version='f01')
