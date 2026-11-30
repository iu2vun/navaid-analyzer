"""
gui/worker.py — thread di acquisizione e analisi.

Legge blocchi IQ dal backend, li ricampiona alla fs 'audio' e lancia
l'analizzatore del modo selezionato, emettendo i risultati alla GUI.
"""
from __future__ import annotations
import numpy as np
from PySide6.QtCore import QThread, Signal

from dsp.common import resample_to, lowpass_complex
from dsp.vor import analyze_vor
from dsp.ils import analyze_ils
from dsp.marker import analyze_marker

AUDIO_FS = 50000.0   # fs dopo ricampionamento, adeguata al 9960 del VOR
# larghezza del filtro di canale (passa-basso complesso) prima dell'inviluppo
CHANNEL_BW = {"vor": 11500.0, "ils": 1300.0, "marker": 3600.0}


class AnalysisWorker(QThread):
    vor_result = Signal(object)
    ils_result = Signal(object)
    marker_result = Signal(object)
    spectrum = Signal(object, object)   # (freqs, magnitudes_dB)
    error = Signal(str)

    def __init__(self, backend, mode: str, ils_channel: str = "loc",
                 vor_mode: str = "cvor", vor_phase_offset: float = 0.0):
        super().__init__()
        self.backend = backend
        self.mode = mode               # 'vor' | 'ils' | 'marker'
        self.ils_channel = ils_channel
        self.vor_mode = vor_mode
        self.vor_phase_offset = vor_phase_offset   # calibrazione loopback (gradi)
        self._running = False

    def stop(self):
        self._running = False

    def run(self):
        self._running = True
        while self._running:
            try:
                iq = self.backend.read()
                fs_in = self.backend.sample_rate or AUDIO_FS
                f_if = float(getattr(self.backend, "if_offset", 0.0))

                # --- front-end pulito ---
                # 1) se in offset tuning, il segnale e' a +f_if e lo spur DC/LO
                #    leakage e' a 0: lo spur e' un termine statico -> media nulla
                #    sul segnale (che oscilla a +f_if), quindi la sottrazione
                #    della media rimuove SOLO lo spur, non la portante.
                if f_if != 0.0:
                    iq = iq - np.mean(iq)
                    n = np.arange(len(iq))
                    iq = iq * np.exp(-1j * 2 * np.pi * f_if * n / fs_in)  # IF->banda base
                # 2) decima alla fs audio (anti-alias incluso)
                if abs(fs_in - AUDIO_FS) > 1.0:
                    iq = resample_to(iq, fs_in, AUDIO_FS)
                fs = AUDIO_FS
                # 3) filtro di canale stretto: limita il rumore alla banda utile
                #    -> inviluppo molto piu' pulito, fondo piatto
                iq = lowpass_complex(iq, CHANNEL_BW.get(self.mode, 11500.0), fs)

                # spettro del composito (post demod inviluppo)
                comp = np.abs(iq) - np.mean(np.abs(iq))
                spec = np.abs(np.fft.rfft(comp * np.hanning(len(comp))))
                freqs = np.fft.rfftfreq(len(comp), 1.0 / fs)
                mag_db = 20 * np.log10(spec + 1e-9)
                self.spectrum.emit(freqs, mag_db)

                if self.mode == "vor":
                    self.vor_result.emit(
                        analyze_vor(iq, fs, self.vor_mode, self.vor_phase_offset))
                elif self.mode == "ils":
                    self.ils_result.emit(analyze_ils(iq, fs, self.ils_channel))
                else:
                    self.marker_result.emit(analyze_marker(iq, fs))
            except Exception as e:      # non far morire il thread su un blocco
                self.error.emit(str(e))
                self.msleep(200)
