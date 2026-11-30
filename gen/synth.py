"""
gen/synth.py — generatori di VOR / ILS / Marker.

Ogni funzione produce la MODULANTE m(t) e l'IQ complesso in banda base
(1 + m(t)) gia' pronto per il Tx ciclico dell'SDR (pyadi-iio).
Il segnale viene posto a un piccolo offset f_offset dalla LO per evitare il DC.
"""
from __future__ import annotations
import numpy as np

# ---- costanti VOR ----
F_REF = 30.0
F_SUB = 9960.0
F_DEV = 480.0
# ---- costanti ILS ----
F90, F150 = 90.0, 150.0
# ---- ident ----
F_IDENT = 1020.0

_MORSE = {  # per generare l'ident
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
}


def _ident_keying(text: str, fs: float, n: int, dit: float = 0.12) -> np.ndarray:
    """Inviluppo on/off (0/1) per l'ident Morse, ripetuto fino a n campioni."""
    if not text:
        return np.zeros(n)
    seq = []  # (on/off, durata in dit)
    for ch in text.upper():
        code = _MORSE.get(ch, "")
        for k, sym in enumerate(code):
            seq.append((1, 1 if sym == "." else 3))
            seq.append((0, 1))               # gap intra-lettera
        seq.append((0, 2))                   # gap fra lettere (tot 3)
    seq.append((0, 4))                       # gap fra parole (tot 7)
    pattern = []
    for state, units in seq:
        pattern += [state] * int(round(units * dit * fs))
    pattern = np.array(pattern, dtype=np.float64)
    if len(pattern) == 0:
        return np.zeros(n)
    reps = int(np.ceil(n / len(pattern)))
    return np.tile(pattern, reps)[:n]


def gen_vor(radial_deg: float, fs: float, dur: float, mode: str = "cvor",
            var_depth: float = 0.30, sub_depth: float = 0.30,
            ident: str = "", ident_depth: float = 0.10,
            f_offset: float = 0.0) -> np.ndarray:
    """IQ complesso di un VOR alla radiale data."""
    n = int(fs * dur)
    t = np.arange(n) / fs
    theta = np.radians(radial_deg)

    # 30 Hz variabile (AM diretta): fase = radiale
    var = var_depth * np.cos(2 * np.pi * F_REF * t + theta)

    # sottoportante 9960 in FM, messaggio = cos(2pi*30*t) -> rif a fase 0
    beta = F_DEV / F_REF
    sub = sub_depth * np.cos(2 * np.pi * F_SUB * t + beta * np.sin(2 * np.pi * F_REF * t))

    if mode == "dvor":   # scambia i ruoli AM/FM
        var, sub = sub_depth * np.cos(2 * np.pi * F_REF * t), \
            var_depth * np.cos(2 * np.pi * F_SUB * t +
                               beta * np.sin(2 * np.pi * F_REF * t + theta))

    m = var + sub
    if ident:
        key = _ident_keying(ident, fs, n)
        m = m + ident_depth * key * np.cos(2 * np.pi * F_IDENT * t)

    iq = (1.0 + m).astype(np.complex128)
    if f_offset:
        iq = iq * np.exp(1j * 2 * np.pi * f_offset * t)
    return iq / np.max(np.abs(iq))


def gen_ils(ddm: float, sdm: float, fs: float, dur: float,
            ident: str = "", ident_depth: float = 0.10,
            f_offset: float = 0.0) -> np.ndarray:
    """IQ complesso di un ILS con DDM e SDM dati (m150-m90=DDM, m90+m150=SDM)."""
    n = int(fs * dur)
    t = np.arange(n) / fs
    m150 = (sdm + ddm) / 2.0
    m90 = (sdm - ddm) / 2.0
    m = m90 * np.cos(2 * np.pi * F90 * t) + m150 * np.cos(2 * np.pi * F150 * t)
    if ident:
        key = _ident_keying(ident, fs, n)
        m = m + ident_depth * key * np.cos(2 * np.pi * F_IDENT * t)
    iq = (1.0 + m).astype(np.complex128)
    if f_offset:
        iq = iq * np.exp(1j * 2 * np.pi * f_offset * t)
    return iq / np.max(np.abs(iq))


# pattern di keying standard dei marker (durate in secondi, on/off)
_MARKER_PATTERN = {
    "OM": [(0.5, 0.5)],                       # trattini ~2/s
    "MM": [(0.12, 0.12), (0.36, 0.36)],       # punto-trattino alternati
    "IM": [(0.083, 0.083)],                   # punti ~6/s
}
_MARKER_TONE = {"OM": 400.0, "MM": 1300.0, "IM": 3000.0}


def gen_marker(marker: str, fs: float, dur: float, depth: float = 0.95,
               f_offset: float = 0.0) -> np.ndarray:
    """IQ complesso di un Marker Beacon ('OM'|'MM'|'IM')."""
    n = int(fs * dur)
    t = np.arange(n) / fs
    f = _MARKER_TONE[marker]
    pat = _MARKER_PATTERN[marker]
    key = []
    while len(key) < n:
        for on, off in pat:
            key += [1.0] * int(on * fs) + [0.0] * int(off * fs)
    key = np.array(key[:n])
    m = depth * key * np.cos(2 * np.pi * f * t)
    iq = (1.0 + m).astype(np.complex128)
    if f_offset:
        iq = iq * np.exp(1j * 2 * np.pi * f_offset * t)
    return iq / np.max(np.abs(iq))
