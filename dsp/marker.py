"""
dsp/marker.py — analisi Marker Beacon (tutti a 75 MHz, AM).

  Outer  (OM): tono  400 Hz, trattini (~2/s),  spia blu
  Middle (MM): tono 1300 Hz, punto-trattino,   spia ambra
  Inner  (IM): tono 3000 Hz, punti (~6/s),      spia bianca
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

from .common import am_envelope, tone_power, lowpass

TONES = {"OM": 400.0, "MM": 1300.0, "IM": 3000.0}
COLORS = {"OM": "blue", "MM": "amber", "IM": "white"}


@dataclass
class MarkerResult:
    marker: str           # 'OM' | 'MM' | 'IM' | ''
    tone_hz: float
    color: str
    levels: dict          # potenza per ciascun tono candidato
    keying_rate: float    # transizioni di keying al secondo (stima)
    valid: bool


def analyze_marker(iq: np.ndarray, fs: float) -> MarkerResult:
    """Classifica un blocco IQ canalizzato sui 75 MHz dei marker."""
    comp = am_envelope(iq, remove_dc=True)
    dc = np.mean(np.abs(iq)) + 1e-12

    levels = {name: tone_power(comp, f, fs) / dc for name, f in TONES.items()}
    best = max(levels, key=levels.get)
    peak = levels[best]

    if peak < 0.05:
        return MarkerResult("", 0.0, "", levels, 0.0, False)

    # stima del rate di keying dall'inviluppo del tono dominante
    env = lowpass(np.abs(comp), 30.0, fs)
    thr = 0.5 * np.max(env)
    on = env > thr
    transitions = int(np.sum(np.abs(np.diff(on.astype(int)))))
    dur = len(comp) / fs
    keying_rate = transitions / (2.0 * dur) if dur > 0 else 0.0

    return MarkerResult(best, TONES[best], COLORS[best], levels,
                        float(keying_rate), True)
