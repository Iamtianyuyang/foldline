"""Deterministic illustrative inputs, never observations or benchmark results."""

from __future__ import annotations

import numpy as np
from numpy import cos, exp, pi, sin

SEED = 1729


def ricker(t, f):
    u = (pi * f * t) ** 2
    return (1 - 2 * u) * exp(-u)


def _structure():
    z, x = np.mgrid[0:241, 0:501] * 0.015
    # Faulted anticlines beneath a gently dipping sedimentary cover.
    fold = (
        0.36 * cos(1.7 * x + 0.8 * z)
        + 0.16 * sin(2.3 * x - 0.2 * z)
        + 0.065 * cos(4.2 * x + 0.16 * z)
    )
    fault = (
        0.42 * (x > 3.65 + 0.45 * z) - 0.23 * (x > 5.96 - 0.17 * z) + 0.18 * (x < 1.86 - 0.3 * z)
    )
    level = z - (1 - exp(-1.1 * np.maximum(z - 0.18, 0))) * (fold + fault)
    # A succession of fast and slow beds with a lateral facies transition.
    layers = np.floor(level * 10 + 0.32 * sin(4 * x + 3 * level))
    velocity = 1680 + 570 * level + 158 * sin(layers * 2.86) + 104 * cos(layers * 0.95)
    velocity += 85 * cos(x * 1.6 - 0.16 * z) + 320 * (level > 2.05)
    velocity[level < 0.19 + 0.04 * sin(2 * x)] = 1490
    roof = 1.48 + 0.16 * cos(3 * x) + 0.09 * sin(6 * x) + 0.07 * (x - 2.6) ** 2
    base = 2.38 + 0.15 * sin(4 * x) - 0.25 * (x - 2.2) ** 2
    velocity[(z > roof) & (z < base)] = 4460
    return x, z, level, velocity


def _wavefield(x, z, delay=0.0):
    r = np.hypot(x - 3.65, z - 0.92)
    r2 = np.hypot(x - 3.65, z + 1.32)
    d = np.hypot(x - 3.65, z - 4.84)
    u = r + 0.17 * np.maximum(z - 1.35 - 0.18 * sin(2.35 * x), 0)
    w = ricker(u - 2.53 - delay, 6) - 0.72 * ricker(u - 2.41 - delay, 7)
    w -= 0.7 * ricker(r2 - 2.81 - delay, 6)
    w += 0.52 * ricker(d - 3.69 - delay, 8) * (z < 2.28)
    for j in range(6):
        w += (
            0.24
            * (-1) ** j
            * ricker(u + 0.16 * sin(x * 1.5 + j * 0.1) - 1.36 - j * 0.085 - delay, 7)
        )
    for xp, zp in [(2.1, 1.97), (5.1, 1.82), (3.3, 2.43)]:
        w += 0.35 * ricker(np.hypot(x - xp, z - zp) - 0.73 - delay, 7)
    return w


def _grid(key):
    rng = np.random.default_rng(SEED)
    if key == "seismic_time_slice":
        # Evaluate folded, faulted reflectors at one two-way time (1.20 s).
        # Columns follow the trace direction, rows follow the line direction.
        y, x = np.mgrid[0:241, 0:401] * 0.025
        shift = 0.045 * sin(1.09 * x + 0.65 * y) + 0.032 * cos(1.33 * y - 0.54 * x)
        shift -= 0.085 * exp(-(((x - 6.4) / 2.3) ** 2) - ((y - 3.9) / 1.6) ** 2)
        shift += 0.039 * (x > 2.2 + 0.36 * y + 0.1 * sin(2 * y))
        shift -= 0.026 * (x > 8.9 - 0.25 * y)
        amplitude = np.zeros_like(x)
        for i in range(-8, 9):
            arrival = 1.2 + 0.022 * i + shift + 0.004 * cos(1.6 * x + i) * sin(2.8 * y)
            amplitude += rng.normal() * ricker(1.2 - arrival, 29 + i % 5)
        # A meandering channel with a contrasting bank response.
        channel = y - 2.8 - 0.95 * sin(0.86 * x - 1.3) - 0.32 * cos(2.4 * x)
        width = 0.13 + 0.035 * sin(3 * x + 0.8)
        amplitude *= 1 - 0.8 * exp(-((channel / (2 * width)) ** 2))
        amplitude += 1.8 * ricker(channel, 0.2 / width)
        return amplitude + 0.045 * rng.normal(size=x.shape)
    if key in ("shot_record", "wiggle", "fk_spectrum", "seismic_section"):
        t, x = np.mgrid[0:801, 0:301]
        t, x = t * 0.002, (x - 150) * 0.02
        if key == "seismic_section":
            a = np.zeros_like(t)
            for i in range(68):
                depth = 0.06 + i * 0.024
                t_ref = (
                    depth
                    + (0.03 + 0.04 * depth) * sin(2.3 * x + depth)
                    + 0.09 * depth * cos(1.6 * x)
                )
                t_ref += 0.11 * (x > 0.46 - 0.81 * depth) * (depth > 0.35)
                a += rng.normal() * ricker(t - t_ref, 29 + i % 5)
            return a + 0.12 * rng.normal(size=t.shape)
        a = 0.7 * ricker(t - 0.035 - np.abs(x) / 2.15, 24)
        for j, (zero, v, strength) in enumerate(
            [
                (0.21, 2.25, 1.0),
                (0.33, 2.62, -0.68),
                (0.47, 2.97, 0.52),
                (0.65, 3.1, -0.92),
                (0.88, 3.42, 0.64),
                (1.16, 3.64, -0.51),
                (1.32, 4.0, 0.65),
            ]
        ):
            arrival = np.hypot(zero, (x - 0.12 * sin(j)) / v)
            a += strength * (ricker(t - arrival, 22) - 0.36 * ricker(t - arrival - 0.034, 24))
        a += 0.24 * sin(42 * (t - np.abs(x) / 1.32)) * exp(-(((t - np.abs(x) / 1.32) / 0.17) ** 2))
        return a + 0.014 * rng.normal(size=a.shape)
    if key in ("gravity_anomaly", "magnetic_anomaly", "horizontal_gradient", "insar"):
        y, x = np.mgrid[0:181, 0:301] * 0.1

        def anomaly(xc, yc, rx, ry, skew=0):
            return exp(-(((x - xc + (y - yc) * skew) / rx) ** 2) - ((y - yc) / ry) ** 2)

        g = anomaly(9, 11, 4, 5, -0.63) - 0.79 * anomaly(19, 8, 6, 3, 0.86)
        if key == "gravity_anomaly":
            return 36 * (
                g
                + 0.56 * anomaly(25, 14, 3.3, 5, 0.4)
                - 0.36 * anomaly(4, 3, 5, 4, 0.8)
                + 0.075 * cos(0.71 * x) * sin(0.75 * y)
            )
        if key == "insar":
            return -54 * anomaly(13, 8, 6, 4, -0.28) + 11 * anomaly(21, 12, 3, 6) + 0.8 * sin(x + y)
        return (
            183 * g + 60 * sin(x - 0.8 * y) * cos(0.33 * x + 0.58 * y) + 21 * cos(1.2 * x + 1.4 * y)
        )
    x, z, level, velocity = _structure()
    if key == "velocity_model":
        return velocity
    if key == "wavefield_snapshot":
        return _wavefield(x, z)
    if key == "resistivity_section":
        return 10 ** (
            1.25
            + 1.9 * exp(-(((x - 2.7) / 1.38) ** 2) - ((z - 1.7) / 1.62) ** 2)
            - 0.85 * exp(-(((x - 5.2) / 0.63) ** 2) - ((z - 1) / 0.56) ** 2)
            + 0.19 * level
        )
    if key == "ip_section":
        return (
            2
            + 14 * exp(-(((x - 3 - 0.48 * z) / 0.9) ** 2) - ((z - 1.6) / 1.01) ** 2)
            + 1.5 * cos(4 * level)
        )
    raise KeyError(key)


def _table(key):
    rng = np.random.default_rng(SEED)
    u = np.linspace(0, 1, 200)
    noise = rng.standard_normal
    stack = np.column_stack
    if key in ("amplitude_spectrum", "autocorrelation", "time_frequency"):
        t = np.arange(2048) * 0.002
        v = sin(2 * pi * (8 * t + 6 * t**2)) * exp(-(((t - 2.1) / 1.45) ** 2))
        v += 0.56 * sin(2 * pi * (90 * t - 3 * t**2)) * exp(-(((t - 1.05) / 0.54) ** 2))
        v += 0.7 * cos(2 * pi * 122 * t) * exp(-(((t - 3.02) / 0.42) ** 2))
        return stack([t, v + 0.013 * noise(len(t))])
    if key == "dispersion":
        return stack([1 + 49 * u, 0.55 + 1.2 * exp(-u * 4), 0.86 + 1.5 * exp(-u * 3)])
    if key == "gravity_profile":
        g = 14 * sin(5.2 * u) * exp(-(((u - 0.59) / 0.34) ** 2)) + 8 * exp(
            -(((u - 0.24) / 0.08) ** 2)
        )
        return stack([40 * u, g + 0.43 * noise(200), g + 0.75 * cos(12 * u)])
    if key == "mt_response":
        p = np.logspace(-3, 3, 41)
        a = np.log10(p)
        return stack([p, 10 ** (1.86 + 0.73 * cos(a * 1.45) + 0.23 * a), 40 + 22 * sin(1.45 * a)])
    if key == "tem_decay":
        t = np.logspace(-2, 1, 34)
        return stack([t, 92 * (t + 0.06) ** (-1.9) * exp(-t * 0.16)])
    if key == "dc_sounding":
        r = np.logspace(0, 3, 30)
        a = np.log10(r)
        return stack([r, 10 ** (2.06 + 0.38 * sin(2.72 * a) + 0.15 * a)])
    if key in ("epicenters", "hypocenters", "magnitude_frequency", "magnitude_time"):
        mag = np.round(1.3 + rng.exponential(0.48, 420), 1)
        x = rng.uniform(2, 98, 420)
        y = 7 + 0.46 * x + noise(420) * 5 + 5 * sin(x / 11)
        z = np.maximum(1, 2 + 0.2 * x + 4 * noise(420))
        if key == "epicenters":
            return stack([x, y, z, mag])
        if key == "hypocenters":
            return stack([x, z, mag])
        if key == "magnitude_time":
            return stack([np.sort(44 * rng.random(420) ** 3), mag])
        return mag[:, None]
    if key == "travel_time":
        r = np.linspace(1, 150, 40)
        return stack([r, np.hypot(8, r) / 6, np.hypot(8, r) / 3.5])
    if key in ("well_logs", "velocity_density", "impedance", "porosity_histogram"):
        z = 1400 + 400 * u
        phi = 14 + 6 * sin(22 * u) + 4 * cos(76 * u) + noise(200) * 1.7
        rho = 2.77 - 0.019 * phi + noise(200) * 0.046
        vp = 5.48 - 0.083 * phi + 0.53 * u + noise(200) * 0.12
        if key == "well_logs":
            return stack([z, 29 + phi * 2.2 + 11 * noise(200), rho, vp])
        if key == "velocity_density":
            return stack([rho, vp, phi])
        if key == "impedance":
            return stack([z, rho, vp])
        return phi[:, None]
    if key == "gnss_vectors":
        x, y = (a.ravel() for a in np.mgrid[0:81:8, 0:51:8])
        return stack([x, y, 5 + 10 * np.tanh((y - 23) / 8), 6 * cos(0.064 * x) + 2])
    if key == "displacement":
        return stack(
            [300 * u, -15 * u + 2.5 * sin(14 * u) + noise(200) * 0.69, 1.9 + 0.6 * cos(34 * u)]
        )
    if key == "survey_geometry":
        y, x = np.mgrid[0:7, 0:29]
        return np.vstack(
            [
                stack([x.ravel() * 0.25, y.ravel() * 0.52, np.zeros(x.size)]),
                stack([np.linspace(0.3, 6.7, 13), np.full(13, 1.3), np.ones(13)]),
            ]
        )
    if key == "azimuth_rose":
        return np.mod(
            np.r_[noise(448) * 21 + 34, noise(413) * 17 + 217, noise(180) * 54 + 119], 360
        )[:, None]
    if key == "convergence":
        n = np.arange(41)
        return stack([n, 0.019 + 0.98 * exp(-n * 0.142), 0.002 + 0.99 * exp(-n * 0.21)])
    if key in ("observed_predicted", "residual_histogram"):
        v = 1600 + 2900 * rng.random(200)
        return stack([v, v + noise(200) * (110 if key == "observed_predicted" else 3)])
    if key == "uncertainty":
        v = 1660 + 1420 * u + 160 * sin(15 * u)
        d = 68 + 185 * u**2
        return stack([3 * u, v - d, v, v + d * 1.2])
    if key == "l_curve":
        t = np.logspace(-2, 2, 26)
        return stack([0.13 + t**0.8, 0.18 + t ** (-0.98), t])
    if key == "performance":
        return np.array([[83.6], [42.7], [19.4], [11.2]])
    if key == "scaling":
        p = 2 ** np.arange(7)
        return stack([p, 316 / p + 1.4 + np.log2(p) * 0.23])
    if key == "accuracy_cost":
        t = np.logspace(-1, 2, 13)
        return stack([t, 0.061 * t ** (-0.82) + 0.00075])
    raise KeyError(key)


def samples(spec: dict, count: int = 4) -> tuple[np.ndarray, ...]:
    key = spec["id"]
    if key in ("multi_method_comparison", "error_map"):
        x, z, _, _ = _structure()
        if key == "error_map":
            return _wavefield(x, z, 0.012) * 0.96, _wavefield(x, z)
        return tuple(_wavefield(x, z, shift) for shift in [0, 0.016, 0.036, 0.06][:count])
    if spec["layout"] == "table":
        return (_table(key),)
    return (_grid(key),)
