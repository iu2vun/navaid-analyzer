"""
dsp/common.py — primitive DSP condivise da VOR / ILS / Marker.

Tutte le funzioni lavorano su array numpy, indipendenti dall'hardware,
così sono testabili a banco con segnali sintetici.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert


# --------------------------------------------------------------------------
# Demodulazione AM
# --------------------------------------------------------------------------
def am_envelope(iq: np.ndarray, remove_dc: bool = True) -> np.ndarray:
    """Demod AM d'inviluppo da IQ complesso gia' canalizzato sul navaid.

    Restituisce m(t) (la modulante) se remove_dc=True, altrimenti 1+m(t).
    L'inviluppo |iq| recupera additivamente *tutte* le componenti impresse
    in AM: il 30 Hz variabile, la sottoportante 9960 del VOR, i toni 90/150
    dell'ILS, il tono del marker e l'ident a 1020 Hz.
    """
    env = np.abs(iq).astype(np.float64)
    if remove_dc:
        return env - np.mean(env)
    return env


# --------------------------------------------------------------------------
# Misura ampiezza+fase di un tono (DFT a singolo bin / correlazione)
# --------------------------------------------------------------------------
def tone_phasor(x: np.ndarray, f: float, fs: float) -> complex:
    """Fasore complesso del tono a frequenza f in x.

    Per un x = A*cos(2*pi*f*t + phi) restituisce ~ A * exp(j*phi).
    |phasor| = ampiezza del tono, angle(phasor) = fase.
    Massima precisione se len(x) copre un numero intero di periodi di f.
    """
    n = len(x)
    t = np.arange(n) / fs
    ref = np.exp(-1j * 2 * np.pi * f * t)
    return np.dot(x, ref) * 2.0 / n


def tone_power(x: np.ndarray, f: float, fs: float) -> float:
    """Ampiezza (modulo) del tono a f — robusto al leakage, per i marker."""
    return float(np.abs(tone_phasor(x, f, fs)))


# --------------------------------------------------------------------------
# Filtri Butterworth a fase zero (sosfiltfilt: no ritardo di gruppo)
# --------------------------------------------------------------------------
def _sos_bandpass(f_lo: float, f_hi: float, fs: float, order: int = 4):
    nyq = fs / 2.0
    return butter(order, [f_lo / nyq, f_hi / nyq], btype="band", output="sos")


def _sos_lowpass(f_c: float, fs: float, order: int = 4):
    nyq = fs / 2.0
    return butter(order, f_c / nyq, btype="low", output="sos")


def resample_to(iq: np.ndarray, fs_in: float, fs_out: float) -> np.ndarray:
    """Decima/ricampiona l'IQ complesso da fs_in a fs_out (polifase).

    L'SDR campiona a >= ~521 kSPS (limite AD9361); qui si scende alla fs
    'audio' usata dalle catene di analisi (es. 48-50 kHz per il VOR).
    """
    from math import gcd
    from scipy.signal import resample_poly
    fi, fo = int(round(fs_in)), int(round(fs_out))
    g = gcd(fi, fo)
    up, down = fo // g, fi // g
    re = resample_poly(iq.real, up, down)
    im = resample_poly(iq.imag, up, down)
    return (re + 1j * im).astype(np.complex128)


def bandpass(x: np.ndarray, f_lo: float, f_hi: float, fs: float, order: int = 4):
    return sosfiltfilt(_sos_bandpass(f_lo, f_hi, fs, order), x)


def lowpass(x: np.ndarray, f_c: float, fs: float, order: int = 4):
    return sosfiltfilt(_sos_lowpass(f_c, fs, order), x)


def lowpass_complex(iq: np.ndarray, f_c: float, fs: float, order: int = 6):
    """Passa-basso complesso = filtro di canale centrato a 0 di larghezza +-f_c.

    Applicato all'IQ (gia' riportato a banda base) prima della demod AM,
    limita il rumore alla banda utile e appiattisce il fondo: l'inviluppo
    risulta molto piu' pulito.
    """
    sos = _sos_lowpass(f_c, fs, order)
    return (sosfiltfilt(sos, iq.real) + 1j * sosfiltfilt(sos, iq.imag))


# --------------------------------------------------------------------------
# Discriminatore FM (per recuperare il 30 Hz di riferimento del VOR
# dalla sottoportante a 9960 Hz)
# --------------------------------------------------------------------------
def fm_discriminator(x: np.ndarray, fs: float, f_center: float) -> np.ndarray:
    """Demod FM via frequenza istantanea dal segnale analitico.

    x = sottoportante reale gia' filtrata in banda attorno a f_center.
    Ritorna il messaggio (frequenza istantanea - f_center), in Hz.
    """
    analytic = hilbert(x)
    inst_phase = np.unwrap(np.angle(analytic))
    inst_freq = np.diff(inst_phase) * fs / (2.0 * np.pi)
    inst_freq = np.concatenate([inst_freq[:1], inst_freq])  # riallinea lunghezza
    return inst_freq - f_center


# --------------------------------------------------------------------------
# Decodifica Morse minimale (ident dei navaid, tono ~1020 Hz)
# --------------------------------------------------------------------------
_MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F",
    "--.": "G", "....": "H", "..": "I", ".---": "J", "-.-": "K", ".-..": "L",
    "--": "M", "-.": "N", "---": "O", ".--.": "P", "--.-": "Q", ".-.": "R",
    "...": "S", "-": "T", "..-": "U", "...-": "V", ".--": "W", "-..-": "X",
    "-.--": "Y", "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9",
}


def decode_morse_envelope(tone_env: np.ndarray, fs: float,
                          threshold: float = 0.5) -> str:
    """Decodifica una stringa Morse dall'inviluppo (gia' rettificato/smussato)
    di un tono keyato. Stima automaticamente l'unita' di tempo (dit)."""
    on = tone_env > (threshold * np.max(tone_env) + 1e-12)
    if not np.any(on):
        return ""
    # estrai run-length di ON e OFF
    edges = np.diff(on.astype(int))
    starts = np.where(edges == 1)[0] + 1
    stops = np.where(edges == -1)[0] + 1
    if on[0]:
        starts = np.concatenate([[0], starts])
    if on[-1]:
        stops = np.concatenate([stops, [len(on)]])
    on_durs = (stops - starts) / fs
    if len(on_durs) == 0:
        return ""
    off_durs = (starts[1:] - stops[:-1]) / fs if len(starts) > 1 else np.array([])
    dit = np.min(on_durs)  # tono ON piu' breve = dit
    text, sym = "", ""
    for i, d in enumerate(on_durs):
        sym += "." if d < 2 * dit else "-"
        if i < len(off_durs):
            gap = off_durs[i]
            if gap > 5 * dit:           # gap di parola
                text += _MORSE.get(sym, "?") + " "
                sym = ""
            elif gap > 2 * dit:         # gap di lettera
                text += _MORSE.get(sym, "?")
                sym = ""
    if sym:
        text += _MORSE.get(sym, "?")
    return text
