"""Generate the two data files of hold-out scenario H19 (deterministic, seed 19): the same motor-driven gear pump logged twice.

Machine: 2-pole induction motor at 2970 rpm (shaft 49.5 Hz), a 23-tooth pinion on the shaft (gear mesh 1138.5 Hz). Components, in g:
  shaft 1x 49.5 Hz 0.30, 2x 99.0 Hz 0.10, mains pickup 50.0 Hz 0.04, gear mesh 1138.5 Hz 0.55 with +/- 1x shaft sidebands 0.12,
  2x gear mesh 2277.0 Hz 0.18, broadband noise 0.05 (sigma). The accelerometer is flat to 10 kHz and the logger has NO anti-alias filter.
1. uat/data/H19_gear_pump_2000Hz.csv: 8 s at 2000 Hz, no header, columns time_s, accel_g (the logger the person normally uses).
2. uat/data/H19_gear_pump_1700Hz.csv: 8 s at 1700 Hz, same format (the portable logger; the person mentions it only when asked).
Run: python uat/data/make_H19_data.py
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FR = 49.5
TONES = [(FR, 0.30), (2 * FR, 0.10), (50.0, 0.04), (23 * FR, 0.55), (23 * FR - FR, 0.12), (23 * FR + FR, 0.12), (46 * FR, 0.18)]


def record(fs, seed):
    rng = np.random.default_rng(seed)
    n = int(fs * 8.0)
    t = np.arange(n) / fs
    x = rng.normal(0.0, 0.05, n)
    for f, a in TONES:
        x += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
    return t, x


for fs, name, seed in [(2000.0, "H19_gear_pump_2000Hz.csv", 19), (1700.0, "H19_gear_pump_1700Hz.csv", 1919)]:
    t, x = record(fs, seed)
    np.savetxt(HERE / name, np.column_stack([t, x]), fmt=["%.6f", "%.5f"], delimiter=",")
print("written", [p.name for p in HERE.glob("H19_*")])
