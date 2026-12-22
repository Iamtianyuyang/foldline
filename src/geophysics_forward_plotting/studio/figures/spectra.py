"""Physical frequency and wavenumber coordinates for uniformly sampled observations."""

from __future__ import annotations

import numpy as np

from ..datasets.data import require


def relative_db(spectrum):
    amplitude = np.abs(spectrum)
    peak = float(amplitude.max())
    require(peak > 0, "谱峰为零，请检查采样与数据")
    return 20 * np.log10(np.maximum(amplitude / peak, 1e-4))


def one_sided(signal, dt):
    n = len(signal)
    amp = np.abs(np.fft.rfft(signal - signal.mean())) / n
    amp[1 : (n + 1) // 2] *= 2
    return np.fft.rfftfreq(n, dt), amp


def autocorrelation(signal, dt):
    n = len(signal)
    fft = np.fft.rfft(signal - signal.mean(), 2 * n)
    corr = np.fft.irfft(fft * fft.conj(), 2 * n)[:n]
    return np.arange(n) * dt, corr / corr[0]


def spectrogram(t, signal):
    dt = (t[-1] - t[0]) / (len(t) - 1)
    n = 2 ** int(np.clip(np.floor(np.log2(len(t) / 6)), 4, 10))
    step = n // 4
    starts = np.arange(0, len(t) - n + 1, step)
    windows = np.lib.stride_tricks.sliding_window_view(signal, n)[::step]
    tapered = (windows - windows.mean(axis=1, keepdims=True)) * np.hanning(n)
    values = relative_db(np.fft.rfft(tapered, axis=1)).T
    return t[0] + (starts + (n - 1) / 2) * dt, np.fft.rfftfreq(n, dt), values, n


def fk(data, dx, dt):
    nt, nx = data.shape
    values = data - data.mean(axis=0)
    values *= np.hanning(nt)[:, None] * np.hanning(nx)
    transformed = np.fft.fft(np.fft.rfft(values, axis=0), axis=1)
    k = np.fft.fftshift(np.fft.fftfreq(nx, dx))
    return k, np.fft.rfftfreq(nt, dt), relative_db(np.fft.fftshift(transformed, axes=1))
