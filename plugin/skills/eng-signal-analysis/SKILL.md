---
name: eng-signal-analysis
description: Use FIRST for "spectrum of my accelerometer or sensor record", which peak is 1x or gear mesh, is it aliased, design an anti-alias or low-pass filter, decimate a record (dsp_* tools). File format, alias check, filter traps.
---

# Signal analysis workflow (eng-toolkit)

Load `eng-toolkit` too. The six `dsp_*` tools are numpy FFT and closed-form filter design; they do not judge leakage, non-stationary signals or sensor physics.

## 1. Pin down the problem (ask if it changes the answer)

Sample rate, record length, units (g, V, mm/s); the machine (rpm or line frequency, tooth and pole counts); **which frequencies matter and which must be kept or rejected**; decimation target; **the analog front end (anti-alias filter order and corner, sensor resonance)**: ask it in the first reply; for a bearing the geometry (balls Z, ball diameter Bd, pitch diameter Pd, contact angle) or the catalogue number; the file layout.

## 2. Choose the tool

| Question | Tool |
|---|---|
| Spectrum, peak list, SNR/THD/ENOB | `dsp_spectrum` |
| Is a tone aliased; minimum sample rate; ADC bits | `dsp_sampling` (`alias`, `min_sample_rate`, `quantization`) |
| Decimate or interpolate with the right anti-alias FIR | `dsp_sampling` (`decimate`, `interpolate`) |
| Design a filter by order or by specification | `dsp_filter_design` |
| Apply a filter (causal or zero-phase) | `dsp_filter_apply` |
| Delay between two records, RMS, crest, envelope, period | `dsp_correlate` |
| Window properties (ENBW, side lobes) | `dsp_window` |

## 3. Build the inputs

- **Frequencies carry units and are Hz.** An `rpm` value is not a frequency: shaft `f = rpm / 60` (1750 rpm = 29.17 Hz). Mains 50/60 Hz is a different line from 2x.
- `samples_file` = numbers, optionally under one header line (skipped, `data.header_skipped`): one column (then give `sample_rate "8 kHz"`) or two columns time,value (rate from the time column). A wider table needs `column` (header name or 1-based number; `data.column_used` says which was read): `filtered.csv` of `dsp_filter_apply` is read at `output` by default, `decimated.csv` needs `column="value"`, `envelope.csv` needs `column="envelope"`. Inline `samples` is a JSON list.
- Give `dsp_spectrum` `unit="g"` (or `m/s^2`, `V`): amplitude, rms and the table carry it, PSD is unit^2/Hz; else `dimensionless`.
- `dsp_spectrum`: `window "hann"` (flattop for accurate amplitude, rectangular only for whole periods), `peaks 10`, `remove_mean true`. Peaks lie within `peak_threshold_db` (60) of the largest: raise it for weak lines. Bin = fs/N; Hann needs tones about 4 bins apart (1.67 Hz apart: 2.5 s or more). Welch (`segment_length`) trades resolution for variance.
- Filter by specification: `family chebyshev1 | butterworth | chebyshev2 | fir_kaiser ...`, `response lowpass`, `sample_rate`, `passband_edge`, `stopband_edge`, `passband_ripple_db`, `stopband_attenuation_db`. `fir_kaiser` adds taps until the measured attenuation is the request + 0.1 dB (`data.design_iteration`). Coefficients: `fir_coefficients.csv` or `iir_sos.csv`.

## 4. Recipe (synthetic example: 8 kHz, 10 s, 4-pole motor 1750 rpm on 60 Hz, 17-tooth pinion)

Before designing a filter ask: highest frequency to keep, target rate, alias rejection.
1. `dsp_spectrum samples_file <path> unit g peaks 12 remove_mean true`: bin 0.1 Hz; peaks 495.83 Hz 0.122 g, 29.165 0.051, 60.00 0.040, 2900.0 0.040, 58.335, 466.67, 525.00. Hann reads up to 1.4 dB low off a bin: `flattop` for amplitudes.
2. Name every peak with a rule: 1x = rpm/60 = 29.17 Hz, 2x = 58.33 Hz (resolved from the 60.00 Hz line), **gear mesh = teeth x 1x = 17 x 29.167 = 495.8 Hz** (hand check), sidebands mesh +- 1x = 466.7, 525.0 Hz. Synchronous speed `120 f / poles` = 1800 rpm, slip 2.8 %. An unexplained line stays "unexplained".
3. **Alias check of every peak that matches no 1x, 2x, mesh or mains line** (here 2900 Hz), **in the first reply**: list it with its fold candidates fs - f and fs + f (5100 Hz; `dsp_sampling alias frequency "5.1 kHz" sample_rate "8 kHz"` gives 2900 Hz). Never write "not aliased" because it lies below Nyquist. Ask whether an analog anti-alias filter exists. One record cannot tell: record again at another rate (a real line stays, an alias moves) or add a steeper analog filter; a digital filter cannot remove an alias afterwards.
4. **Decimate by 4 (8 to 2 kHz, keep 0..550 Hz, alias 60 dB down, ripple 0.5 dB)**: stopband edge = new rate - kept band = 2.0 - 0.55 = 1.45 kHz. `dsp_sampling operation decimate factor 4 samples_file <path> sample_rate "8 kHz" column 2 attenuation_db 60 passband_fraction 0.55` gives 35 taps, alias band attenuation 60.2 dB, ripple 0.014 dB, delay removed, `decimated.csv`. **Finish by running it on the person's file and comparing spectra** (`dsp_spectrum` on `decimated.csv`, `column value`, `sample_rate "2 kHz"`). For firmware give the first and last 4 taps and the path of `fir_coefficients.csv`. An IIR alternative (`chebyshev1`, order 5) has group delay 2.1 ms at 500 Hz rising to 3.2 ms at 550 Hz and runs as `iir_sos.csv` rows. FIR (linear phase) is the default for waveforms.
5. Plot (skill `eng-plot-results`, give `data.png_path`): `plot_xy` on `spectrum.csv` (`x_column "frequency_hz"`, `y_columns "amplitude"`, `x_range "0,700"`, `vlines` at 1x, 2x, mesh; a 0 Hz row blocks `x_scale log`), plus a zoom on the lines in question. Filter: `filter_response.csv`, `y_range "-90,5"`.

## 5. Delay, envelope, bearing defects

`dsp_correlate samples "[...]" samples_b "[...]" sample_rate "2 kHz"`: positive `delay` means the second record lags the first. `envelope true` writes `envelope.csv` (`index,time_s,x,envelope`); whole periods only.

**Bearing fault**: ask the geometry first; label recalled values "from memory, not a tool result". Chain: `dsp_filter_apply` (`response bandpass` on the resonance band, `zero_phase true`) -> `dsp_correlate envelope true` -> `dsp_spectrum samples_file envelope.csv column envelope remove_mean true`. Compare peaks with (my arithmetic; shaft `fr` Hz, `c = Bd cos(angle)/Pd`): BPFO = Z/2 fr (1 - c), BPFI = Z/2 fr (1 + c), BSF = Pd/(2 Bd) fr (1 - c^2), FTF = fr/2 (1 - c). No tool computes these; there is no one-call envelope spectrum and no kurtosis: say so. Confidence = peak amplitude over the median of the spectrum column. Plain wording: each ball passing the damaged spot is one hit; hits per second = balls x cage speed, so BPFO/fr hits per turn, not one; a peak at that rate and its multiples, N times the floor, points to this fault, no proof.

## 6. Outside the toolkit

Order tracking with varying speed, wavelet or time-frequency maps, ISO 10816 limits, accelerometer resonance and mounting, analog filter design (a digital Butterworth at a high rate is an order estimate, never "measured"), Kalman filtering, integration to velocity. Say so.

## 7. Report

As in `eng-toolkit`: peak table (Hz, amplitude with unit, naming rule); filter spec versus measured attenuation and delay; assumptions (record length, window); checks (mesh = teeth x 1x, alias check, resolution); limits (one record cannot separate an alias from a real tone).
