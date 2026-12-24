"""Piano lento + ambiente das crianças para o vídeo do pai. Uso: python editor/pai/audio.py PASTA"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

sys.path.insert(0, str(Path(__file__).parent.parent / "natal"))
from audio import SR, filtro, hz, nota  # noqa: E402

P = Path(sys.argv[1])
R = json.loads((Path(__file__).parent / "roteiro.json").read_text())
T = R["total"]
n = int(T * SR)
rng = np.random.default_rng(3)
piano, cordas = np.zeros((n, 2)), np.zeros((n, 2))


def por(alvo, t, s, pan):
    i = int(t * SR)
    s = s[:max(0, n - i)]
    alvo[i:i + len(s), 0] += s * np.cos(pan * np.pi / 2)
    alvo[i:i + len(s), 1] += s * np.sin(pan * np.pi / 2)


# fá maior; baixo, acorde e melodia (tempo relativo no compasso, nota)
C = [([41, 53, 57, 60], [(0, 72), (.5, 69)]), ([40, 52, 55, 60], [(0, 67), (.62, 69)]),
     ([38, 53, 57, 62], [(0, 65), (.5, 69)]), ([34, 53, 58, 62], [(0, 70), (.62, 69)]),
     ([41, 53, 57, 60], [(0, 72), (.5, 77)]), ([36, 52, 55, 60], [(0, 76), (.62, 72)]),
     ([34, 53, 58, 62], [(0, 74), (.5, 70)]), ([36, 53, 55, 60], [(0, 69), (.62, 67)]),
     ([38, 53, 57, 62], [(0, 69), (.5, 74)]), ([34, 53, 58, 62], [(0, 72), (.5, 70)]),
     ([41, 53, 57, 60], [(0, 69), (.62, 72)]), ([41, 53, 57, 60], [(0, 77)])]
c = (T - 4.5) / (len(C) - 1)
for k, (ac, mel) in enumerate(C):
    t0, v = k * c + .15, .38 + .12 * np.sin(np.pi * min(1, k / 10))
    por(piano, t0, nota(hz(ac[0]), 6, v), .38)
    if k < len(C) - 1:
        for j, g in enumerate([1, 2, 3, 2, 3, 2]):
            por(piano, t0 + (j + 1) * c / 7 + rng.normal(0, .012), nota(hz(ac[g]), 3, v * rng.uniform(.5, .68)), .35 + .08 * g)
    for x, m in mel:
        por(piano, t0 + x * c + rng.normal(0, .01), nota(hz(m), 4.5, v * 1.05), .62)
    d = c + 1.6
    t = np.arange(int(d * SR)) / SR
    jan = np.minimum(1, t / 1.6) * np.minimum(1, (d - t) / 1.6)
    if k >= 3:
        for g in ac[1:]:
            for det, pan in ((.998, .2), (1.002, .8)):
                por(cordas, t0, sum(np.sin(2 * np.pi * hz(g) * det * h * t) / h ** 1.8 for h in range(1, 5)) * jan * .045, pan)
seco = piano * .5 + filtro(cordas, "lowpass", 2200)
m = int(3.2 * SR)
ir = filtro(filtro(rng.normal(0, 1, (m, 2)) * np.exp(-np.arange(m) / SR / .75)[:, None], "lowpass", 4200), "highpass", 180)
ir /= np.sqrt((ir ** 2).sum(0))
mus = seco + .42 * fftconvolve(seco, ir, axes=0)[:n]
mus /= np.abs(mus).max()
# ambiente real, abafado e bem baixo, só onde há crianças em cena
a, _ = sf.read(P / "p2" / "amb.wav")
a = filtro(filtro(np.resize(a, n), "lowpass", 1700), "highpass", 150)
a /= np.sqrt((a ** 2).mean())
t = np.arange(n) / SR
g = np.interp(t, [0, 1.5, 12, 14, 28, 30, 32, 34, 39, 41], [0, .012, .012, .02, .02, .006, .012, .026, .02, 0])
y = mus * .7 + (a * g)[:, None]
y *= (np.minimum(1, t / .4) * np.clip((T - t) / 2.5, 0, 1))[:, None]
sf.write(P / "p2" / "pai.wav", y, SR, subtype="FLOAT")
