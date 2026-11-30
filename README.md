# NAVAID Analyzer — VOR / ILS / Marker Beacon

*Tornado Laboratori* — analizzatore e generatore SDR di radioaiuti alla
navigazione aerea, sulla falsariga dell'XPDR Analyzer ma per segnali **AM
analogici** in VHF/UHF. Backend **pyadi-iio** (ADALM-Pluto / LibreSDR),
DSP in numpy/scipy, GUI PySide6 + pyqtgraph.

## Cosa fa

| Modo   | Banda            | Misura principale                                  |
|--------|------------------|----------------------------------------------------|
| VOR    | 108–118 MHz      | radiale (confronto di fase dei due 30 Hz), CVOR/DVOR |
| ILS    | LOC 108–112 MHz / GS 329–335 MHz | DDM, SDM, deflessione CDI/GS         |
| Marker | 75 MHz           | classificazione OM/MM/IM (tono + keying)           |

Ogni modo ha sia **analisi** (Rx) sia **generazione** (Tx ciclico) per banco di test.

## Architettura

```
backend/      astrazione hardware (interfaccia SDRBackend)
  base.py        interfaccia astratta
  pyadi_backend.py  implementazione AD936x (Pluto/Libre)
  sim_backend.py    backend simulato (nessun hardware, per sviluppo)
dsp/          catene di analisi (indipendenti dall'hardware, testabili)
  common.py      AM demod, fasore DFT a singolo bin, discriminatore FM,
                 filtri, ricampionamento, decodifica Morse
  vor.py / ils.py / marker.py
gen/
  synth.py       generatori VOR / ILS / Marker -> IQ complesso per il Tx
gui/
  worker.py      thread acquisizione+analisi
  indicators.py  rosa VOR, croce CDI/GS, spie marker (QWidget/paintEvent)
  main_window.py finestra con tab analisi + generatore
app.py        entry point
selftest.py   verifica gen->analisi su segnali sintetici (no hardware)
```

Il backend è dietro un'interfaccia astratta: per passare un domani a
SoapySDR/RTL-SDR basta scrivere un nuovo `SDRBackend`, senza toccare DSP e GUI.

## Installazione

```bash
pip install numpy scipy PySide6 pyqtgraph pyadi-iio
python app.py
```

In GUI scegli il backend **Simulato** per provare tutto senza hardware,
oppure **pyadi-iio** con l'URI del Pluto/Libre (es. `ip:192.168.2.1`).

## Note tecniche

- **AD9361**: sample_rate minimo ~521 kSPS. Si campiona alto (es. 1 MSPS) e si
  decima in DSP (`dsp.common.resample_to`) alla fs audio (50 kHz), sufficiente
  per la sottoportante VOR a 9960 Hz.
- **Misura di profondità/fase**: usa un DFT a singolo bin su un numero intero
  di periodi (30/90/150/1020/9960 Hz sono tutti commensurabili con blocchi di
  1/30 s), così niente leakage e niente roll-off da filtraggio. Round-trip
  verificato: radiali VOR entro ±0.1°, DDM/SDM ILS esatte, marker netti.
- **Calibrazione VOR**: il ramo FM (discriminatore) introduce un offset fisso
  ~0.1° (sotto la tolleranza VOR di ±1°), azzerabile con `phase_offset_deg`.
- **DVOR**: ruoli AM/FM dei 30 Hz scambiati — opzione `mode='dvor'`.

## ⚠ Trasmissione

VOR/ILS/Marker sono **frequenze aeronautiche protette**. La trasmissione va
fatta **esclusivamente in cavo su carico fittizio o in camera schermata**, come
un ramp test set. Irradiare questi segnali in aria è illegale e pericoloso.

## Self-test

```bash
python selftest.py
```

Genera ogni tipo di segnale, lo ridecodifica e stampa l'errore — utile come
banco di regressione del DSP.
