"""
backend/pyadi_backend.py — backend SDR su pyadi-iio (AD936x: Pluto / LibreSDR).

Richiede:  pip install pyadi-iio  (porta con se' pylibiio)
LibreSDR via USB:  uri tipo 'usb:1.5.5' (usa scan_devices() per trovarlo),
o 'ip:192.168.2.1' via Ethernet.

Loopback RF: AD9361 e' full-duplex 2x2. Collegando TX1->RX1 e TX2->RX2 con un
semirigido puoi generare e analizzare lo stesso segnale in tempo reale.
Seleziona il canale (0 = ch1, 1 = ch2): viene usato sia in Rx sia in Tx.

Note hardware:
  * sample_rate minimo ~521 kSPS -> si campiona alto e si decima in DSP.
  * Copertura 70 MHz-6 GHz (range esteso): Marker 75, VOR/LOC 108-118,
    Glideslope ~330 MHz tutti raggiungibili.
  * In Tx i campioni vanno scalati a fondo scala DAC (~2**14).
"""
from __future__ import annotations
import numpy as np
from .base import SDRBackend


def scan_devices():
    """Scansiona i contesti IIO disponibili (USB, locale, rete).

    Restituisce una lista [(uri, descrizione), ...]. Funziona senza hardware
    (lista vuota) e senza far crashare la GUI se pylibiio non e' presente.
    """
    try:
        import iio
        ctxs = iio.scan_contexts()        # {uri: descrizione}
        return list(ctxs.items())
    except Exception as e:
        return [("__error__", f"scan non disponibile: {e}")]


class PyadiBackend(SDRBackend):

    def __init__(self, uri: str = "usb:", device: str = "ad9361",
                 channel: int = 0, rx_buffer: int = 1 << 18):
        self.uri = uri
        self.device = device
        self.channel = int(channel)       # 0 = canale 1, 1 = canale 2
        self.rx_buffer = rx_buffer
        self.sdr = None
        self._fs = 0.0
        self._tx_active = False
        self.if_offset = 0.0

    def open(self) -> None:
        import adi
        cls = {"ad9361": adi.ad9361, "pluto": adi.Pluto}[self.device]
        self.sdr = cls(uri=self.uri)

    def close(self) -> None:
        try:
            self.stop_tx()
        finally:
            self.sdr = None

    # ----- ricezione -----
    def configure_rx(self, freq_hz, sample_rate, bandwidth, gain,
                     if_offset: float = 0.0) -> None:
        s = self.sdr
        ch = self.channel
        self.if_offset = float(if_offset)     # offset tuning: evita il DC spur
        try:
            s.rx_enabled_channels = [ch]
        except Exception:
            pass
        s.sample_rate = int(sample_rate)
        s.rx_rf_bandwidth = int(bandwidth)
        s.rx_lo = int(freq_hz - if_offset)    # sintonia SOTTO la portante
        s.rx_buffer_size = int(self.rx_buffer)
        if gain == "auto":
            setattr(s, f"gain_control_mode_chan{ch}", "slow_attack")
        else:
            setattr(s, f"gain_control_mode_chan{ch}", "manual")
            setattr(s, f"rx_hardwaregain_chan{ch}", float(gain))
        self._fs = float(sample_rate)

    def read(self) -> np.ndarray:
        x = self.sdr.rx()
        if isinstance(x, list):          # 2x2 -> prendi il canale selezionato
            x = x[self.channel] if self.channel < len(x) else x[0]
        return np.asarray(x, dtype=np.complex128) / 2048.0

    # ----- trasmissione -----
    def configure_tx(self, freq_hz, sample_rate, bandwidth, gain) -> None:
        s = self.sdr
        ch = self.channel
        try:
            s.tx_enabled_channels = [ch]
        except Exception:
            pass
        s.sample_rate = int(sample_rate)
        s.tx_rf_bandwidth = int(bandwidth)
        s.tx_lo = int(freq_hz)
        setattr(s, f"tx_hardwaregain_chan{ch}", float(gain))  # es. -10..-50 dB
        self._fs = float(sample_rate)

    def transmit_cyclic(self, iq: np.ndarray) -> None:
        s = self.sdr
        if self._tx_active:
            s.tx_destroy_buffer()
        s.tx_cyclic_buffer = True
        samples = (iq / (np.max(np.abs(iq)) + 1e-12) * (2 ** 14)).astype(np.complex64)
        s.tx(samples)
        self._tx_active = True

    def stop_tx(self) -> None:
        if self.sdr is not None and self._tx_active:
            self.sdr.tx_destroy_buffer()
            self._tx_active = False
