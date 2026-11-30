"""
dsp/ils.py — analisi ILS (Localizer e Glideslope).

La guida e' codificata nella DDM (Difference in Depth of Modulation) tra i
toni a 90 e 150 Hz:
    SDM = m90 + m150   (~0.40 nominale, somma delle profondita')
    DDM = m150 - m90   (0 sull'asse/sul sentiero)
Fondo scala: Localizer ~0.155 DDM, Glideslope ~0.175 DDM.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

from .common import am_envelope, tone_phasor, bandpass, lowpass, decode_morse_envelope

F90 = 90.0
F150 = 150.0
F_IDENT = 1020.0
FULL_SCALE = {"loc": 0.155, "gs": 0.175}   # DDM al fondo scala


@dataclass
class ILSResult:
    ddm: float            # m150 - m90
    sdm: float            # m90 + m150
    m90: float
    m150: float
    deflection: float     # -1..+1 (frazione del fondo scala)
    ident: str
    valid: bool


def analyze_ils(iq: np.ndarray, fs: float, channel: str = "loc") -> ILSResult:
    """Analizza un blocco IQ canalizzato su Localizer ('loc') o Glideslope ('gs').

    fs : sample rate audio (>= ~1 kHz basta per 90/150 Hz; 8-48 kHz tipico).
    """
    comp = am_envelope(iq, remove_dc=True)
    dc = np.mean(np.abs(iq)) + 1e-12

    # Su un numero intero di periodi i bin a 90/150 Hz non ricevono leakage
    # reciproco ne' dall'ident: misura diretta senza filtro (no roll-off).
    m90 = np.abs(tone_phasor(comp, F90, fs)) / dc
    m150 = np.abs(tone_phasor(comp, F150, fs)) / dc

    ddm = m150 - m90
    sdm = m90 + m150
    deflection = float(np.clip(ddm / FULL_SCALE.get(channel, 0.155), -1.5, 1.5))

    # ident solo sul localizer
    ident = ""
    if channel == "loc":
        idt = bandpass(comp, F_IDENT - 200.0, F_IDENT + 200.0, fs)
        env = lowpass(np.abs(idt), 50.0, fs)
        ident = decode_morse_envelope(env, fs)

    valid = sdm > 0.05
    return ILSResult(float(ddm), float(sdm), float(m90), float(m150),
                     deflection, ident, bool(valid))
