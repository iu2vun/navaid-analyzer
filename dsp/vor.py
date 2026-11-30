"""
dsp/vor.py — analisi VOR.

Il VOR codifica la radiale nella differenza di fase tra due segnali a 30 Hz:
  - VARIABILE: 30 Hz in AM diretta (pattern d'antenna rotante).
  - RIFERIMENTO: 30 Hz che modula in FM (dev. +-480 Hz) la sottoportante 9960 Hz.
Per il CVOR convenzionale: radiale = fase(variabile) - fase(riferimento).
Per il DVOR i ruoli AM/FM sono invertiti (opzione 'dvor').
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

from .common import (am_envelope, tone_phasor, bandpass, lowpass,
                     fm_discriminator, decode_morse_envelope)

F_REF = 30.0          # tono di riferimento/variabile (Hz)
F_SUB = 9960.0        # sottoportante FM (Hz)
F_DEV = 480.0         # deviazione FM nominale (Hz)
F_IDENT = 1020.0      # tono ident Morse (Hz)


@dataclass
class VORResult:
    radial_deg: float          # radiale FROM the station (0-360)
    var_depth: float           # profondita' AM del 30 Hz variabile
    ref_dev_hz: float          # deviazione FM stimata della sottoportante
    sub_level: float           # livello della sottoportante 9960
    ident: str                 # ident Morse decodificato
    valid: bool


def analyze_vor(iq: np.ndarray, fs: float, mode: str = "cvor",
                phase_offset_deg: float = 0.0) -> VORResult:
    """Analizza un blocco IQ complesso gia' canalizzato sul VOR.

    fs        : sample rate audio dopo canalizzazione (>= ~25 kHz per il 9960).
    mode      : 'cvor' (convenzionale) o 'dvor' (Doppler).
    phase_offset_deg : calibrazione fissa del ramo FM (ritardo discriminatore).
    """
    comp = am_envelope(iq, remove_dc=True)
    dc = np.mean(np.abs(iq)) + 1e-12

    # --- 30 Hz variabile: fasore diretto a 30 Hz ---
    # Su un numero intero di periodi il bin a 30 Hz non riceve leakage dalle
    # componenti a 9960/1020 Hz, quindi si misura senza il filtro (no roll-off).
    var_phasor = tone_phasor(comp, F_REF, fs)
    var_depth = np.abs(var_phasor) / dc

    # --- 30 Hz riferimento: estrai sottoportante 9960, demod FM ---
    sub = bandpass(comp, F_SUB - 600.0, F_SUB + 600.0, fs)
    sub_level = np.sqrt(np.mean(sub**2)) / dc
    msg = fm_discriminator(sub, fs, F_SUB)       # ~480*cos(2pi*30*t)
    ref_phasor = tone_phasor(msg, F_REF, fs)
    ref_dev_hz = np.abs(ref_phasor)

    # --- differenza di fase -> radiale ---
    if mode == "dvor":
        # DVOR: riferimento in AM, variabile in FM -> ruoli scambiati
        d = np.angle(ref_phasor) - np.angle(var_phasor)
    else:
        d = np.angle(var_phasor) - np.angle(ref_phasor)
    radial = (np.degrees(d) + phase_offset_deg) % 360.0

    # --- ident Morse a 1020 Hz ---
    idt = bandpass(comp, F_IDENT - 200.0, F_IDENT + 200.0, fs)
    env = lowpass(np.abs(idt), 50.0, fs)
    ident = decode_morse_envelope(env, fs)

    valid = (var_depth > 0.05) and (sub_level > 0.02)
    return VORResult(float(radial), float(var_depth), float(ref_dev_hz),
                     float(sub_level), ident, bool(valid))
