"""Generate the two data files of hold-out scenario H12 (deterministic, seed 12):

1. uat/data/H12_chamber_step_test.csv: an open-loop step test of a thermal test chamber, columns time_s, heater_pct, chamber_C,
   one row every 5 s for 2400 s. Heater 40 % -> 50 % at t = 100 s. Plant: gain 1.1 degC per percent, a transport delay of 70 s
   (air circulation to the sensor), a main time constant of 380 s and a small extra sensor lag of 12 s, sensor noise 0.04 degC (sigma),
   base temperature 58 degC at 40 % heater.
2. uat/data/H12_pump_accel_5120Hz.csv: 6 s of accelerometer data (g, no header: time_s, acceleration) at 5120 Hz from a 2-pole 60 Hz
   pump with a 5-vane impeller: shaft 57.85 Hz (3471 rpm, 0.08 g), mains pickup 60 Hz 0.05 g, 120 Hz 0.03 g, 300 Hz 0.02 g, blade pass
   5 x 57.85 = 289.25 Hz 0.20 g (with 0.15 % slow speed wander at 0.3 Hz), 2 x blade pass 578.5 Hz 0.07 g, broadband noise 0.04 g (sigma).
Run: python uat/data/make_H12_data.py
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
rng = np.random.default_rng(12)

# --- chamber step test ------------------------------------------------------------------------------------------------
dt, T_END = 5.0, 2400.0
t = np.arange(0.0, T_END + dt / 2, dt)
u = np.where(t >= 100.0, 50.0, 40.0)
K, L, TAU, TAU2, T0 = 1.1, 70.0, 380.0, 12.0, 58.0
fine = np.arange(0.0, T_END + 0.25, 0.25)
uf = np.where(fine >= 100.0, 50.0, 40.0)
y = np.zeros_like(fine)
x1 = x2 = 0.0   # two first-order lags in series: state is the deviation from the 40 % equilibrium
for i in range(1, len(fine)):
    d = 0.25
    j = int(round((fine[i] - L) / d))
    ud = (np.where(fine[max(j, 0)] >= 100.0, 50.0, 40.0) if j >= 0 else 40.0) - 40.0
    x1 += d * (K * ud - x1) / TAU
    x2 += d * (x1 - x2) / TAU2
    y[i] = x2
temp = T0 + np.interp(t, fine, y) + rng.normal(0, 0.04, len(t))
np.savetxt(HERE / "H12_chamber_step_test.csv", np.column_stack([t, u, temp]), fmt=["%.1f", "%.1f", "%.3f"], delimiter=",",
           header="time_s,heater_pct,chamber_C", comments="")

# --- pump vibration ---------------------------------------------------------------------------------------------------
FS, DUR = 5120.0, 6.0
n = int(FS * DUR)
tt = np.arange(n) / FS
FR = 57.85
wander = 0.0015 * np.sin(2 * np.pi * 0.3 * tt + 0.7)          # relative speed deviation
phase = 2 * np.pi * FR * np.cumsum(1 + wander) / FS
def tone(f, a):
    return a * np.sin(2 * np.pi * f * tt + rng.uniform(0, 2 * np.pi))
x = (0.08 * np.sin(phase + 0.4) + 0.20 * np.sin(5 * phase + 1.1) + 0.07 * np.sin(10 * phase + 2.0)
     + tone(60.0, 0.05) + tone(120.0, 0.03) + tone(300.0, 0.02) + rng.normal(0, 0.04, n))
np.savetxt(HERE / "H12_pump_accel_5120Hz.csv", np.column_stack([tt, x]), fmt=["%.8f", "%.5f"], delimiter=",")
print("written", [p.name for p in HERE.glob("H12_*")])
