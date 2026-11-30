"""selftest.py — verifica gen->analisi su segnali sintetici (no hardware)."""
import sys, numpy as np
sys.path.insert(0, "/home/claude/navaid")

from gen.synth import gen_vor, gen_ils, gen_marker
from dsp.vor import analyze_vor
from dsp.ils import analyze_ils
from dsp.marker import analyze_marker

FS = 48000.0
DUR = 1.0   # 1 s = numero intero di periodi di 30/90/150 Hz

print("=== VOR ===")
for radial in [0.0, 45.0, 123.4, 270.0, 359.0]:
    iq = gen_vor(radial, FS, DUR, ident="IU2")
    r = analyze_vor(iq, FS)
    err = ((r.radial_deg - radial + 180) % 360) - 180
    print(f" radiale set={radial:6.1f}  mis={r.radial_deg:6.1f}  err={err:+6.2f}  "
          f"var_depth={r.var_depth:.3f} dev={r.ref_dev_hz:.0f}Hz ident='{r.ident}'")

print("\n=== ILS Localizer ===")
for ddm, sdm in [(0.0, 0.40), (0.093, 0.40), (-0.155, 0.40), (0.155, 0.40)]:
    iq = gen_ils(ddm, sdm, FS, DUR, ident="IL")
    r = analyze_ils(iq, FS, channel="loc")
    print(f" DDM set={ddm:+.3f} mis={r.ddm:+.3f} | SDM set={sdm:.3f} mis={r.sdm:.3f} "
          f"| m90={r.m90:.3f} m150={r.m150:.3f} defl={r.deflection:+.2f}")

print("\n=== Glideslope ===")
for ddm in [0.0, 0.175, -0.0875]:
    iq = gen_ils(ddm, 0.80, FS, DUR)
    r = analyze_ils(iq, FS, channel="gs")
    print(f" DDM set={ddm:+.3f} mis={r.ddm:+.3f} defl={r.deflection:+.2f}")

print("\n=== Marker ===")
for mk in ["OM", "MM", "IM"]:
    iq = gen_marker(mk, FS, 2.0)
    r = analyze_marker(iq, FS)
    print(f" set={mk}  rilevato={r.marker} ({r.tone_hz:.0f}Hz, {r.color}) "
          f"rate~{r.keying_rate:.1f}/s  levels="
          + ", ".join(f"{k}:{v:.2f}" for k, v in r.levels.items()))
