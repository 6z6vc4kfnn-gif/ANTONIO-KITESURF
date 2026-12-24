"""Narração (vozes por frase), trilha de piano/cordas e mixagem do reel de Natal.

Uso: python editor/natal/audio.py PASTA
Lê de PASTA as gravações citadas em linhas.json (wav mono 48 kHz) e gera tempos.json e com_voz.wav.
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 48000
P = Path(sys.argv[1])
LINHAS = json.loads((Path(__file__).parent / "linhas.json").read_text())
FINAL = 2.4  # respiro depois da última frase


def filtro(x, tipo, corte, ordem=2):
    return sosfilt(butter(ordem, corte, tipo, fs=SR, output="sos"), x, axis=0)


def palavras(modelo, audio16, texto, dur):
    alvo = texto.split()
    segs, _ = modelo.transcribe(audio16, language="pt", word_timestamps=True)
    w = [x for s in segs for x in s.words]
    if len(w) == len(alvo):
        return [[a, float(x.start), float(x.end)] for a, x in zip(alvo, w)], True
    pos = np.cumsum([0] + [len(a) + 1.5 for a in alvo])
    pos = pos / pos[-1] * dur
    return [[a, float(pos[i]), float(pos[i + 1])] for i, a in enumerate(alvo)], False


def narracao():
    from faster_whisper import WhisperModel
    m = WhisperModel("small", device="cpu", compute_type="int8")
    t, partes, linhas = 0.35, [], []
    for i, l in enumerate(LINHAS):
        if "mudo" in l:  # frase só na tela: as palavras surgem em ritmo de leitura
            ws = l["texto"].split()
            linhas.append({"ini": t, "fim": t + l["mudo"], "mudo": True,
                           "palavras": [[w, t + .1 + .22 * j, t + .32 + .22 * j] for j, w in enumerate(ws)]})
            t += l["mudo"] + l["pausa"]
            continue
        a, sr = sf.read(P / l["arquivo"], dtype="float32")
        a = a[int(l["de"] * sr):int(l["ate"] * sr)]
        bl = sr // 100
        n = len(a) // bl
        rms = np.sqrt((a[:n * bl].reshape(n, bl) ** 2).mean(1))
        ativo = np.where(np.convolve(rms > .008, np.ones(4), "same") >= 4)[0]
        i0, i1 = max(0, ativo[0] * bl - int(.10 * sr)), min(len(a), (ativo[-1] + 1) * bl + int(.16 * sr))
        print(f"   fala {l['de'] + i0 / sr:.2f}-{l['de'] + i1 / sr:.2f}")
        a = a[i0:i1]
        r = int(.03 * sr)  # emendas suaves entre os cortes
        a[:r] *= np.linspace(0, 1, r)
        a[-r:] *= np.linspace(1, 0, r)
        d = len(a) / sr
        w, ok = palavras(m, resample_poly(a, 16000, sr).astype("float32"), l["texto"], d)
        print(f"{i} {t:5.2f} {d:4.2f}s {'whisper' if ok else 'proporcional'}")
        linhas.append({"ini": t, "fim": t + d, "palavras": [[p, t + x, t + y] for p, x, y in w]})
        partes.append((t, resample_poly(a, SR, sr)))
        t += d + l["pausa"]
    total = round((t + FINAL) * 30) / 30
    voz = np.zeros(int(total * SR))
    for t0, a in partes:
        voz[int(t0 * SR):int(t0 * SR) + len(a)] += a
    # voz mais encorpada: corta sub-graves, leve calor e presença, compressão suave
    voz = filtro(voz, "highpass", 75)
    voz = voz + .10 * filtro(voz, "bandpass", [110, 260]) + .15 * filtro(voz, "bandpass", [2500, 5000])
    env = np.sqrt(np.maximum(filtro(voz ** 2, "lowpass", 12, 1), 1e-9))
    voz *= np.minimum(1, (0.12 / np.maximum(env, 0.12))) ** .4
    return voz / np.abs(voz).max(), linhas, total


def nota(f, dur, vel):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for h in range(1, 9):
        fh = f * h * np.sqrt(1 + .0004 * h * h)
        if fh > 9000:
            break
        s += np.sin(2 * np.pi * fh * t) * np.exp(-t * (0.9 + .55 * h) * (f / 260) ** .4) * vel ** (h * .35) / h ** 1.35
    return s * np.minimum(1, t / .006) * np.minimum(1, (dur - t) / .15) * vel


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def trilha(total, escuro, luz, fim):
    n = int(total * SR) + SR
    piano, cordas, sinos = (np.zeros((n, 2)) for _ in range(3))
    rng = np.random.default_rng(12)

    def por(alvo, t0, s, pan):
        i = int(t0 * SR)
        if 0 <= i < n:
            s = s[:n - i]
            alvo[i:i + len(s), 0] += s * np.cos(pan * np.pi / 2)
            alvo[i:i + len(s), 1] += s * np.sin(pan * np.pi / 2)

    claro = [[48, 60, 64, 67, 71], [43, 59, 62, 67, 71], [45, 60, 64, 69, 72], [41, 60, 65, 69, 72]]
    secoes = [(0, escuro, claro, .55, False), (escuro, luz, [[45, 57, 60, 64, 69]], .5, False), (luz, fim, claro, .72, True), (fim, total, [[41, 60, 65, 69, 72], [48, 60, 64, 67, 72]], .6, True)]
    for a, b, prog, vel, cheio in secoes:
        nc = max(1, round((b - a) / 3.0))
        c = (b - a) / nc
        for k in range(nc):
            ac, t0 = prog[k % len(prog)], a + k * c
            por(piano, t0, nota(hz(ac[0]), c * 1.5, vel), .4)
            if cheio:
                por(piano, t0, nota(hz(ac[0] - 12), c * 1.5, vel * .7), .4)
            for j, g in enumerate([1, 2, 3, 4, 3, 2, 3, 2]):
                passo = c / 8
                tt = t0 + j * passo + rng.normal(0, .006)
                por(piano, max(0, tt), nota(hz(ac[g]), 2.2, vel * rng.uniform(.55, .75)), .35 + .09 * g)
            if cheio:
                por(piano, t0, nota(hz(ac[4] + 12), 3, vel * .55), .7)
                for q in range(4):  # guizos natalinos bem discretos
                    m = int(.18 * SR)
                    r = filtro(rng.normal(0, 1, m), "highpass", 6500) * np.exp(-np.arange(m) / SR / .045)
                    por(sinos, t0 + q * c / 4, r * (.05 if q % 2 else .08), .6)
            d = c + 1.0
            t = np.arange(int(d * SR)) / SR
            jan = np.minimum(1, t / .9) * np.minimum(1, (d - t) / .9)
            for g in ac[:4]:
                for det, pan in ((.9975, .2), (1.0025, .8)):
                    f = hz(g) * det
                    vib = .003 * np.sin(2 * np.pi * 5.1 * t + g)
                    s = sum(np.sin(2 * np.pi * f * h * t + vib * f * h / 5) / h ** 1.6 for h in range(1, 6))
                    por(cordas, t0, s * jan * (.085 if cheio else .05), pan)
    seco = piano * .5 + filtro(cordas, "lowpass", 2600) + sinos
    m = int(2.6 * SR)
    ir = rng.normal(0, 1, (m, 2)) * np.exp(-np.arange(m) / SR / .55)[:, None]
    ir = filtro(filtro(ir, "lowpass", 5000), "highpass", 200)
    ir /= np.sqrt((ir ** 2).sum(0))
    y = seco + .33 * fftconvolve(seco, ir, axes=0)[:n]
    y = y[:int(total * SR)]
    t = np.arange(len(y)) / SR
    y *= (np.minimum(1, t / .25) * np.clip((total - t) / 2.2, 0, 1))[:, None]
    return y / np.abs(y).max()


def main():
    voz, linhas, total = narracao()
    escuro, luz = linhas[6]["ini"] - .3, linhas[7]["ini"] - .35
    fim = linhas[-1]["ini"] - .2  # cartela entra junto com "Feliz Natal"
    mus = trilha(total, escuro, luz, fim)
    json.dump({"total": total, "linhas": linhas, "escuro": escuro, "luz": luz, "fim": fim},
              open(P / "tempos.json", "w"), ensure_ascii=False, indent=1)
    env = np.zeros(len(voz))
    for l in linhas:
        if l.get("mudo"):
            continue
        env[int((l["ini"] - .1) * SR):int((l["fim"] + .1) * SR)] = 1
    env = np.clip(filtro(env, "lowpass", 2.5, 1), 0, 1)[:, None]
    sf.write(P / "com_voz.wav", voz[:, None] * .8 + mus * (.55 - .36 * env), SR, subtype="FLOAT")
    print(f"total {total:.2f}s luz {luz:.2f} fim {fim:.2f}")


if __name__ == "__main__":
    main()
