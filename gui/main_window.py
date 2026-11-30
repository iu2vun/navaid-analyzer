"""
gui/main_window.py — finestra unica dell'analizzatore/generatore navaid.

Pensata per loopback RF reale su LibreSDR via USB:
  1) Scansiona USB -> seleziona il contesto della Libre
  2) Scegli il canale (1=TX1/RX1, 2=TX2/RX2) e Connetti
  3) Imposta la sintonia, Avvia analisi e Trasmetti: full-duplex sullo stesso device.

Indicatori compatti (rosa VOR, croce CDI/GS, spie marker), spettro del composito
con span adattato al modo, controlli RX e generatore tutti in un'unica schermata.
"""
from __future__ import annotations
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QComboBox, QPushButton, QLabel, QGroupBox, QDoubleSpinBox, QSlider,
    QLineEdit, QPlainTextEdit, QCheckBox,
)

from .indicators import VORCompass, CDIIndicator, MarkerLamps
from .worker import AnalysisWorker, AUDIO_FS

SDR_FS = 1_000_000.0           # sample_rate condiviso Rx/Tx sull'AD9361
IF_OFFSET = 50_000.0           # offset tuning RX: porta il segnale fuori dal DC spur
RX_BW = 200_000
TX_BW = 300_000
# span dello spettro del composito demodulato, per modo (Hz)
SPAN = {"vor": 11000, "ils": 1300, "marker": 3600}
MONO = "font-family:monospace;"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tornado Laboratori \u2014 NAVAID Analyzer (VOR/ILS/Marker)")
        self.resize(1080, 700)
        self.backend = None
        self.worker = None
        self.mode = "vor"
        self._spec_avg = None
        pg.setConfigOptions(antialias=True, background="#0d1117", foreground="#9ab")

        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.addWidget(self._conn_bar())

        body = QHBoxLayout()
        body.addWidget(self._left_column(), 0)
        body.addWidget(self._right_column(), 1)
        root.addLayout(body)

        self.status = QLabel("Pronto. Scansiona l'USB e connetti la LibreSDR.")
        root.addWidget(self.status)
        self._update_span()

    # ====================================================== connection bar
    def _conn_bar(self) -> QWidget:
        box = QGroupBox("Sorgente SDR")
        lay = QHBoxLayout(box)
        self.backend_sel = QComboBox()
        self.backend_sel.addItems(["pyadi-iio (Pluto/Libre)", "Simulato"])
        self.uri = QComboBox(); self.uri.setEditable(True)
        self.uri.addItem("usb:"); self.uri.setMinimumWidth(220)
        self.btn_scan = QPushButton("Scansiona USB")
        self.btn_scan.clicked.connect(self.scan_usb)
        self.chan = QComboBox(); self.chan.addItems(["Canale 1", "Canale 2"])
        self.btn_conn = QPushButton("Connetti")
        self.btn_disc = QPushButton("Disconnetti"); self.btn_disc.setEnabled(False)
        self.btn_conn.clicked.connect(self.connect_sdr)
        self.btn_disc.clicked.connect(self.disconnect_sdr)
        for w in (QLabel("Backend:"), self.backend_sel, QLabel("URI:"), self.uri,
                  self.btn_scan, self.chan, self.btn_conn, self.btn_disc):
            lay.addWidget(w)
        lay.addStretch(1)
        return box

    # ====================================================== left column
    def _left_column(self) -> QWidget:
        w = QWidget(); w.setMaximumWidth(440)
        col = QVBoxLayout(w)

        # --- controllo RX ---
        rx = QGroupBox("Ricezione / Analisi"); g = QGridLayout(rx)
        self.mode_sel = QComboBox(); self.mode_sel.addItems(["VOR", "ILS", "Marker"])
        self.mode_sel.currentTextChanged.connect(self.on_mode_changed)
        self.rx_lo = QDoubleSpinBox(); self.rx_lo.setRange(70, 6000)
        self.rx_lo.setDecimals(3); self.rx_lo.setValue(113.500); self.rx_lo.setSuffix(" MHz")
        self.rx_auto = QCheckBox("AGC"); self.rx_auto.setChecked(True)
        self.rx_gain = QDoubleSpinBox(); self.rx_gain.setRange(0, 70)
        self.rx_gain.setValue(40); self.rx_gain.setSuffix(" dB")
        self.vor_type = QComboBox(); self.vor_type.addItems(["cvor", "dvor"])
        self.ils_chan = QComboBox(); self.ils_chan.addItems(["loc", "gs"])
        self.vor_cal = QDoubleSpinBox(); self.vor_cal.setRange(-180, 180)
        self.vor_cal.setSingleStep(0.5); self.vor_cal.setSuffix(" \u00b0")
        self.vor_cal.valueChanged.connect(self._apply_cal)
        self.btn_cal = QPushButton("Azzera su Tx")
        self.btn_cal.clicked.connect(self.cal_on_tx)
        self.btn_start = QPushButton("Avvia analisi"); self.btn_start.setEnabled(False)
        self.btn_stop = QPushButton("Stop"); self.btn_stop.setEnabled(False)
        self.btn_start.clicked.connect(self.start_analysis)
        self.btn_stop.clicked.connect(self.stop_analysis)
        g.addWidget(QLabel("Modo:"), 0, 0); g.addWidget(self.mode_sel, 0, 1)
        g.addWidget(QLabel("RX LO:"), 0, 2); g.addWidget(self.rx_lo, 0, 3)
        g.addWidget(self.rx_auto, 1, 0); g.addWidget(QLabel("Gain:"), 1, 1)
        g.addWidget(self.rx_gain, 1, 2)
        g.addWidget(QLabel("VOR:"), 2, 0); g.addWidget(self.vor_type, 2, 1)
        g.addWidget(QLabel("ILS:"), 2, 2); g.addWidget(self.ils_chan, 2, 3)
        g.addWidget(QLabel("VOR cal:"), 3, 0); g.addWidget(self.vor_cal, 3, 1)
        g.addWidget(self.btn_cal, 3, 2, 1, 2)
        g.addWidget(self.btn_start, 4, 0, 1, 2); g.addWidget(self.btn_stop, 4, 2, 1, 2)
        col.addWidget(rx)

        # --- indicatori compatti ---
        ind = QGroupBox("Strumenti"); il = QHBoxLayout(ind)
        self.vor_compass = VORCompass(); self.cdi = CDIIndicator()
        self.lamps = MarkerLamps()
        il.addWidget(self.vor_compass); il.addWidget(self.cdi)
        lampbox = QVBoxLayout(); lampbox.addWidget(self.lamps)
        self.marker_info = QLabel("\u2014"); self.marker_info.setAlignment(Qt.AlignCenter)
        lampbox.addWidget(self.marker_info); il.addLayout(lampbox)
        col.addWidget(ind)

        # --- readout numerici ---
        ro = QGroupBox("Letture"); f = QGridLayout(ro)
        self.vor_radial = QLabel("\u2014"); self.vor_var = QLabel("\u2014")
        self.vor_dev = QLabel("\u2014"); self.vor_ident = QLabel("\u2014")
        self.ils_ddm = QLabel("\u2014"); self.ils_sdm = QLabel("\u2014")
        self.ils_m = QLabel("\u2014"); self.ils_ident = QLabel("\u2014")
        for lbl in (self.vor_radial,):
            lbl.setStyleSheet(MONO + "font-size:15px;color:#2ecc71;font-weight:bold;")
        f.addWidget(QLabel("VOR radiale:"), 0, 0); f.addWidget(self.vor_radial, 0, 1)
        f.addWidget(QLabel("30Hz / FMdev:"), 1, 0)
        f.addWidget(self._pair(self.vor_var, self.vor_dev), 1, 1)
        f.addWidget(QLabel("VOR ident:"), 2, 0); f.addWidget(self.vor_ident, 2, 1)
        f.addWidget(QLabel("ILS DDM/SDM:"), 3, 0)
        f.addWidget(self._pair(self.ils_ddm, self.ils_sdm), 3, 1)
        f.addWidget(QLabel("ILS m90/m150:"), 4, 0); f.addWidget(self.ils_m, 4, 1)
        f.addWidget(QLabel("ILS ident:"), 5, 0); f.addWidget(self.ils_ident, 5, 1)
        col.addWidget(ro)
        col.addStretch(1)
        return w

    # ====================================================== right column
    def _right_column(self) -> QWidget:
        w = QWidget(); col = QVBoxLayout(w)
        self.spec = pg.PlotWidget(title="Composito demodulato")
        self.spec.setLabel("bottom", "Hz"); self.spec.setLabel("left", "dB")
        self.spec.showGrid(x=True, y=True, alpha=0.3)
        self.curve = self.spec.plot(pen="#2ecc71")
        col.addWidget(self.spec, 1)
        col.addWidget(self._gen_group())
        return w

    def _gen_group(self) -> QWidget:
        box = QGroupBox("Generatore (Tx ciclico)")
        v = QVBoxLayout(box)
        warn = QLabel("\u26a0 Solo in cavo / loopback su carico fittizio o schermato \u2014 "
                      "frequenze aeronautiche protette.")
        warn.setStyleSheet("color:#e74c3c;"); warn.setWordWrap(True); v.addWidget(warn)

        g = QGridLayout()
        self.gen_mode = QComboBox(); self.gen_mode.addItems(["VOR", "ILS", "Marker"])
        self.gen_lo = QDoubleSpinBox(); self.gen_lo.setRange(70, 6000)
        self.gen_lo.setDecimals(3); self.gen_lo.setValue(113.500); self.gen_lo.setSuffix(" MHz")
        self.gen_gain = QDoubleSpinBox(); self.gen_gain.setRange(-89, 0)
        self.gen_gain.setValue(-20); self.gen_gain.setSuffix(" dB")
        g.addWidget(QLabel("Modo:"), 0, 0); g.addWidget(self.gen_mode, 0, 1)
        g.addWidget(QLabel("TX LO:"), 0, 2); g.addWidget(self.gen_lo, 0, 3)
        g.addWidget(QLabel("TX gain:"), 0, 4); g.addWidget(self.gen_gain, 0, 5)

        self.gen_radial = QSlider(Qt.Horizontal); self.gen_radial.setRange(0, 359)
        self.gen_radial.setValue(90)
        self.gen_radial_lbl = QLabel("090\u00b0")
        self.gen_radial.valueChanged.connect(
            lambda val: self.gen_radial_lbl.setText(f"{val:03d}\u00b0"))
        g.addWidget(QLabel("VOR rad:"), 1, 0)
        g.addWidget(self.gen_radial, 1, 1, 1, 4); g.addWidget(self.gen_radial_lbl, 1, 5)

        self.gen_ddm = QDoubleSpinBox(); self.gen_ddm.setRange(-0.4, 0.4)
        self.gen_ddm.setSingleStep(0.005); self.gen_ddm.setDecimals(3)
        self.gen_sdm = QDoubleSpinBox(); self.gen_sdm.setRange(0.0, 0.9)
        self.gen_sdm.setValue(0.40); self.gen_sdm.setSingleStep(0.01)
        self.gen_marker = QComboBox(); self.gen_marker.addItems(["OM", "MM", "IM"])
        self.gen_ident = QLineEdit(); self.gen_ident.setPlaceholderText("ident es. ABC")
        g.addWidget(QLabel("DDM:"), 2, 0); g.addWidget(self.gen_ddm, 2, 1)
        g.addWidget(QLabel("SDM:"), 2, 2); g.addWidget(self.gen_sdm, 2, 3)
        g.addWidget(QLabel("Marker:"), 2, 4); g.addWidget(self.gen_marker, 2, 5)
        g.addWidget(QLabel("Ident:"), 3, 0); g.addWidget(self.gen_ident, 3, 1, 1, 3)
        v.addLayout(g)

        row = QHBoxLayout()
        self.btn_tx = QPushButton("Trasmetti"); self.btn_tx.setEnabled(False)
        self.btn_tx_stop = QPushButton("Stop Tx"); self.btn_tx_stop.setEnabled(False)
        self.btn_tx.clicked.connect(self.start_tx)
        self.btn_tx_stop.clicked.connect(self.stop_tx)
        row.addWidget(self.btn_tx); row.addWidget(self.btn_tx_stop)
        v.addLayout(row)
        self.gen_log = QPlainTextEdit(); self.gen_log.setReadOnly(True)
        self.gen_log.setMaximumHeight(70); v.addWidget(self.gen_log)

        # ricarica il buffer Tx ciclico quando cambi un parametro (se Tx attivo)
        self.gen_radial.sliderReleased.connect(self._retx_if_active)
        self.gen_ddm.valueChanged.connect(self._retx_if_active)
        self.gen_sdm.valueChanged.connect(self._retx_if_active)
        self.gen_marker.currentTextChanged.connect(self._retx_if_active)
        self.gen_mode.currentTextChanged.connect(self._retx_if_active)
        self.gen_ident.editingFinished.connect(self._retx_if_active)
        return box

    def _pair(self, a, b):
        w = QWidget(); l = QHBoxLayout(w); l.setContentsMargins(0, 0, 0, 0)
        a.setStyleSheet(MONO); b.setStyleSheet(MONO)
        l.addWidget(a); l.addWidget(QLabel("/")); l.addWidget(b); return w

    # ====================================================== USB scan
    def scan_usb(self):
        from backend.pyadi_backend import scan_devices
        found = scan_devices()
        if found and found[0][0] == "__error__":
            self.uri.clear(); self.uri.addItem("usb:")
            self.status.setText(found[0][1]); return
        self.uri.clear()
        if not found:
            self.uri.addItem("usb:")
            self.status.setText("Nessun contesto IIO trovato. Verifica driver/USB.")
            return
        usb_first = sorted(found, key=lambda kv: (0 if "usb" in kv[0] else 1))
        for uri, desc in usb_first:
            self.uri.addItem(uri)
            self.gen_log.appendPlainText(f"[scan] {uri}  ({desc})")
        self.status.setText(f"Trovati {len(found)} contesti IIO.")

    # ====================================================== connect / disconnect
    def _build_backend(self):
        if self.backend_sel.currentText().startswith("Sim"):
            from backend.sim_backend import SimBackend
            b = SimBackend(scenario=self.mode)
        else:
            from backend.pyadi_backend import PyadiBackend
            b = PyadiBackend(uri=self.uri.currentText(), device="ad9361",
                             channel=self.chan.currentIndex())
        b.open()
        return b

    def connect_sdr(self):
        try:
            self.backend = self._build_backend()
        except Exception as e:
            self.status.setText(f"Errore connessione: {e}"); return
        self.btn_conn.setEnabled(False); self.btn_disc.setEnabled(True)
        self.btn_start.setEnabled(True); self.btn_tx.setEnabled(True)
        self.status.setText(f"Connesso: {self.uri.currentText()} "
                            f"(canale {self.chan.currentIndex() + 1}).")

    def disconnect_sdr(self):
        self.stop_analysis(); self.stop_tx()
        if self.backend:
            self.backend.close(); self.backend = None
        self.btn_conn.setEnabled(True); self.btn_disc.setEnabled(False)
        self.btn_start.setEnabled(False); self.btn_tx.setEnabled(False)
        self.status.setText("Disconnesso.")

    # ====================================================== analisi
    def on_mode_changed(self, txt):
        self.mode = txt.lower()
        self._update_span()
        if self.worker and self.worker.isRunning():
            self.start_analysis()   # riavvia con il nuovo modo

    def _update_span(self):
        self.spec.setXRange(0, SPAN.get(self.mode, 11000), padding=0.02)
        self.spec.enableAutoRange(axis="y")

    def start_analysis(self):
        if self.backend is None:
            self.status.setText("Connetti prima l'SDR."); return
        self.stop_analysis()
        try:
            gain = "auto" if self.rx_auto.isChecked() else self.rx_gain.value()
            is_sim = self.backend_sel.currentText().startswith("Sim")
            fs = AUDIO_FS if is_sim else SDR_FS
            if_off = 0.0 if is_sim else IF_OFFSET
            self.backend.configure_rx(self.rx_lo.value() * 1e6, fs, RX_BW, gain, if_off)
        except Exception as e:
            self.status.setText(f"Errore configurazione RX: {e}"); return
        self.worker = AnalysisWorker(self.backend, self.mode,
                                     ils_channel=self.ils_chan.currentText(),
                                     vor_mode=self.vor_type.currentText(),
                                     vor_phase_offset=self.vor_cal.value())
        self.worker.vor_result.connect(self.on_vor)
        self.worker.ils_result.connect(self.on_ils)
        self.worker.marker_result.connect(self.on_marker)
        self.worker.spectrum.connect(self.on_spectrum)
        self.worker.error.connect(lambda s: self.status.setText("RX: " + s))
        self.worker.start()
        self.btn_stop.setEnabled(True)
        self.status.setText(f"Analisi {self.mode.upper()} in corso\u2026")

    def stop_analysis(self):
        if self.worker:
            self.worker.stop(); self.worker.wait(1500); self.worker = None
        self.btn_stop.setEnabled(False)

    # ====================================================== slots risultati
    def on_vor(self, r):
        self.vor_compass.set_radial(r.radial_deg)
        self.vor_radial.setText(f"{r.radial_deg:05.1f}\u00b0")
        self.vor_var.setText(f"{r.var_depth*100:.0f}%")
        self.vor_dev.setText(f"{r.ref_dev_hz:.0f}Hz")
        self.vor_ident.setText(r.ident or "\u2014")

    def on_ils(self, r):
        is_loc = self.ils_chan.currentText() == "loc"
        self.cdi.set_deflection(r.deflection if is_loc else self.cdi.loc,
                                r.deflection if not is_loc else self.cdi.gs)
        self.ils_ddm.setText(f"{r.ddm:+.3f}"); self.ils_sdm.setText(f"{r.sdm:.3f}")
        self.ils_m.setText(f"{r.m90:.3f}/{r.m150:.3f}")
        self.ils_ident.setText(r.ident or "\u2014")

    def on_marker(self, r):
        self.lamps.set_active(r.marker)
        self.marker_info.setText(
            f"{r.marker} {r.tone_hz:.0f}Hz" if r.valid else "nessun marker")

    def on_spectrum(self, freqs, mag_db):
        # media esponenziale per attenuare il rumore del loopback e
        # far risaltare le righe spettrali (30Hz, 1020, sottoportante 9960)
        if self._spec_avg is None or len(self._spec_avg) != len(mag_db):
            self._spec_avg = mag_db
        else:
            a = 0.3
            self._spec_avg = a * mag_db + (1 - a) * self._spec_avg
        self.curve.setData(freqs, self._spec_avg)

    # ----- calibrazione VOR (offset di fase del loopback) -----
    def _apply_cal(self):
        if self.worker:
            self.worker.vor_phase_offset = self.vor_cal.value()

    def cal_on_tx(self):
        """Imposta l'offset cos\u00ec che la radiale letta coincida con quella in Tx."""
        measured = self.vor_compass.radial
        target = float(self.gen_radial.value())
        delta = ((target - measured + 180) % 360) - 180
        self.vor_cal.setValue(self.vor_cal.value() + delta)  # _apply_cal a cascata
        self.status.setText(f"Calibrato: offset {self.vor_cal.value():+.1f}\u00b0 "
                            f"(Tx {target:.0f}\u00b0).")

    # ====================================================== generatore
    def _retx_if_active(self):
        # se il Tx ciclico e' attivo, ricarica il buffer con i parametri correnti
        if self.backend is not None and self.btn_tx_stop.isEnabled():
            self.start_tx(log=False)

    def start_tx(self, log: bool = True):
        from gen.synth import gen_vor, gen_ils, gen_marker
        if self.backend is None:
            self.gen_log.appendPlainText("Connetti prima l'SDR."); return
        fs = SDR_FS; dur = 1.0
        mode = self.gen_mode.currentText(); ident = self.gen_ident.text().strip()
        if mode == "VOR":
            iq = gen_vor(self.gen_radial.value(), fs, dur, ident=ident)
        elif mode == "ILS":
            iq = gen_ils(self.gen_ddm.value(), self.gen_sdm.value(), fs, dur, ident=ident)
        else:
            iq = gen_marker(self.gen_marker.currentText(), fs, dur)
        try:
            self.backend.configure_tx(self.gen_lo.value() * 1e6, fs, TX_BW,
                                      self.gen_gain.value())
            self.backend.transmit_cyclic(iq)
            self.btn_tx.setEnabled(False); self.btn_tx_stop.setEnabled(True)
            if log:
                self.gen_log.appendPlainText(
                    f"Tx {mode} @ {self.gen_lo.value():.3f} MHz, "
                    f"gain {self.gen_gain.value():.0f} dB.")
        except Exception as e:
            self.gen_log.appendPlainText(f"Errore Tx: {e}")

    def stop_tx(self):
        if self.backend:
            self.backend.stop_tx()
        self.btn_tx.setEnabled(self.backend is not None)
        self.btn_tx_stop.setEnabled(False)
        self.gen_log.appendPlainText("Tx fermato.")

    def closeEvent(self, ev):
        self.disconnect_sdr(); ev.accept()
