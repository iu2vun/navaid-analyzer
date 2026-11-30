"""
app.py — entry point del NAVAID Analyzer (Tornado Laboratori).

Avvio:
    python app.py

Backend 'Simulato' per provare senza hardware; 'pyadi-iio' per Pluto/LibreSDR.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
