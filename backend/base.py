"""
backend/base.py — interfaccia astratta dell'SDR.

DSP e GUI dipendono solo da questa interfaccia: per passare un domani a
SoapySDR / RTL-SDR basta scrivere un altro backend, senza toccare il resto.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
import numpy as np


class SDRBackend(ABC):

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    # ----- ricezione -----
    @abstractmethod
    def configure_rx(self, freq_hz: float, sample_rate: float,
                     bandwidth: float, gain) -> None: ...

    @abstractmethod
    def read(self) -> np.ndarray:
        """Restituisce un blocco di IQ complesso (numpy complex)."""
        ...

    # ----- trasmissione (generatore di test) -----
    @abstractmethod
    def configure_tx(self, freq_hz: float, sample_rate: float,
                     bandwidth: float, gain) -> None: ...

    @abstractmethod
    def transmit_cyclic(self, iq: np.ndarray) -> None:
        """Carica un buffer IQ in trasmissione ciclica (loop continuo)."""
        ...

    @abstractmethod
    def stop_tx(self) -> None: ...

    @property
    def sample_rate(self) -> float:
        return getattr(self, "_fs", 0.0)
