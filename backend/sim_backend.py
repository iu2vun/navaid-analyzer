"""
backend/sim_backend.py — backend simulato (nessun hardware).

Genera al volo IQ sintetici di VOR/ILS/Marker con parametri impostabili,
per sviluppare e collaudare l'intera GUI/pipeline senza SDR collegato.
Il Tx e' un no-op (logga soltanto).
"""
from __future__ import annotations
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from .base import SDRBackend
from gen.synth import gen_vor, gen_ils, gen_marker


class SimBackend(SDRBackend):

    def __init__(self, scenario: str = "vor", **params):
        self.scenario = scenario      # 'vor' | 'ils' | 'marker'
        self.params = params
        self._fs = 50000.0
        self.if_offset = 0.0
        self._block = int(self._fs * 0.5)   # 0.5 s per blocco

    def open(self): pass
    def close(self): pass

    def configure_rx(self, freq_hz, sample_rate, bandwidth, gain, if_offset=0.0):
        self._fs = float(sample_rate)
        self.if_offset = 0.0          # il simulatore non ha DC spur

    def set_scenario(self, scenario: str, **params):
        self.scenario = scenario
        self.params = params

    def read(self) -> np.ndarray:
        dur = self._block / self._fs
        noise = 0.01 * (np.random.randn(self._block) +
                        1j * np.random.randn(self._block))
        if self.scenario == "vor":
            iq = gen_vor(self.params.get("radial", 90.0), self._fs, dur,
                         mode=self.params.get("mode", "cvor"),
                         ident=self.params.get("ident", ""))
        elif self.scenario == "ils":
            iq = gen_ils(self.params.get("ddm", 0.0),
                         self.params.get("sdm", 0.40), self._fs, dur,
                         ident=self.params.get("ident", ""))
        else:
            iq = gen_marker(self.params.get("marker", "MM"), self._fs, dur)
        return iq[:self._block] + noise

    # Tx simulato (no-op)
    def configure_tx(self, freq_hz, sample_rate, bandwidth, gain):
        self._fs = float(sample_rate)

    def transmit_cyclic(self, iq):
        print(f"[SIM] Tx ciclico: {len(iq)} campioni (no-op)")

    def stop_tx(self):
        print("[SIM] Tx stop (no-op)")
