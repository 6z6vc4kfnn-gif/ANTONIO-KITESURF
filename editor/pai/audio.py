"""Voz dele (cortes do roteiro) + piano lento + ambiente das crianças; grava p2/tempos.json. Uso: python editor/pai/audio.py PASTA"""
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
voz, _ = sf.read(P / "p2" / R["voz"])
t, partes, frases = 1.0, [], []
for f in R["frases"]:
    ini, ws = t, []
    for j, (a, b) in enumerate(f["clipes"]):
        t += f["respiro"] if j else 0
        ws += [t + w - a for w in f["palavras"] if a <= w < b]
        s = voz[int(a * SR):int(b * SR)].copy()
        r = int(.025 * SR)
        s[:r] *= np.linspace(0, 1, r)
        s[-r:] *= np.linspace(1, 0, r)
        partes.append((t, s))
        t += b - a
    assert len(ws) == len(f["palavras"]), f["texto"]
    frases.append({"texto": f["texto"], "ini": ini, "fim": t, "palavras": ws})
    t += f["pausa"]
DED = t + .4
T = round((DED + 5.0) * 30) / 30
pl = [dict(p, ini=max(0, frases[p["frase"]]["ini"] - .3) if p["frase"] else 0) for p in R["planos"]]
json.dump({"frases": frases, "planos": pl, "dedicatoria": {"texto": R["dedicatoria"], "ini": DED}, "total": T},
          open(P / "p2" / "tempos.json", "w"), ensure_ascii=False, indent=1)
print(f"total {T:.2f}s")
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
i12, f13 = frases[12]["ini"], frases[13]["fim"]
g = np.interp(t, [0, 1.5, i12 - 1, i12 + 1, f13, f13 + 1.5], [0, .006, .006, .013, .010, 0])
v, env = np.zeros(n), np.zeros(n)
for t0, s in partes:
    i = int(t0 * SR)
    v[i:i + len(s)] += s
    env[max(0, i - int(.15 * SR)):i + len(s) + int(.2 * SR)] = 1
v = filtro(v, "highpass", 80)
v = v + .10 * filtro(v, "bandpass", [110, 260]) + .18 * filtro(v, "bandpass", [2500, 5000])
e = np.sqrt(np.maximum(filtro(v ** 2, "lowpass", 12, 1), 1e-9))
v *= np.minimum(1, .1 / np.maximum(e, .1)) ** .45  # aproxima trechos baixos e altos
v /= np.abs(v).max()
env = np.clip(filtro(env, "lowpass", 1.6, 1), 0, 1)[:, None]
y = v[:, None] * .8 + mus * (.5 - .3 * env) + (a * g)[:, None]
y *= (np.minimum(1, t / .4) * np.clip((T - t) / 2.5, 0, 1))[:, None]
sf.write(P / "p2" / "pai.wav", y, SR, subtype="FLOAT")
