"""Vídeo do pai. Uso: python editor/pai/render.py PASTA previa [t...] | parte I N"""
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv2.setNumThreads(1)
P = Path(sys.argv[1]) / "p2"
R = json.loads((P / "tempos.json").read_text())  # gerado por audio.py
W, H, FPS, X = 1080, 1920, 30, .55
PL, TOTAL, DED = R["planos"], R["total"], R["dedicatoria"]
FIMS = [p["ini"] for p in PL[1:]] + [DED["ini"]]
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
MASC = (np.clip(1 - .6 * (((xx - W / 2) / W) ** 2 + ((yy - H * .45) / H) ** 2), 0, 1)
        * (1 - .34 * np.exp(-((yy - 1370) / 260) ** 2)))[..., None]


def suave(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def cor(im):
    """Tom quente e suave de filme; não altera pessoas."""
    im = im.astype(np.float32) / 255
    g = im.mean(2, keepdims=True)
    im = g + (im - g) * .84
    im = im + .10 * (im - .5) * (1 - np.abs(2 * im - 1))
    im = np.clip(im, 0, 1) ** .88
    return np.clip(im * np.float32([.93, .99, 1.03]) + np.float32([.012, .012, .016]), 0, 1)


@lru_cache(None)
def foto(n):
    im = cv2.imread(str(P / f"{n}.png")).astype(np.float32)
    im = im + .3 * (im - cv2.GaussianBlur(im, (0, 0), 1.3))
    return cor(np.clip(im, 0, 255))


class Clipe:
    def __init__(self, n):
        self.v, self.i, self.im = cv2.VideoCapture(str(P / f"{n}.mp4")), -1, None
        self.n = int(self.v.get(7))

    def quadro(self, i):
        i = min(max(i, 0), self.n - 1)
        if i != self.i:
            if i != self.i + 1:
                self.v.set(1, i)
            ok, im = self.v.read()
            if ok:
                self.im = cor(im)
            self.i = i
        return self.im


clipe = lru_cache(None)(Clipe)


def plano(k, t):
    p, ini = PL[k], PL[k]["ini"] - X / 2
    dur = FIMS[k] + X / 2 - ini
    u = min(1, max(0, (t - ini) / dur))
    if "video" in p:
        c = clipe(p["video"])  # se o plano for mais longo que o clipe, desacelera um pouco mais
        im = c.quadro(int((t - ini) * min(FPS, (c.n - 1) / dur)))
    else:
        im = foto(p["foto"])
    h0, w0 = im.shape[:2]
    cx, cy, w = np.array(p["de"]) * (1 - u) + np.array(p["ate"]) * u
    w = min(w, w0, h0 * W / H)
    h = w * H / W
    cx, cy, s = np.clip(cx, w / 2, w0 - w / 2), np.clip(cy, h / 2, h0 - h / 2), W / w
    m = np.float32([[s, 0, W / 2 - s * cx], [0, s, H / 2 - s * cy]])
    if s < .8:
        im = reduzida(p["foto"])
        m[:, :2] *= 2
    return cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


@lru_cache(None)
def reduzida(n):
    return cv2.resize(foto(n), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)


OURO = (255, 206, 92)
FORTES = {"PAI", "ENSINOU", "HOJE", "NADA", "HUMILDADE", "BONDADE", "CASA", "PRESENTE", "OLHOS", "ABRAÇO", "PERTO",
          "SAUDADE", "SORRISO", "CRIANÇA", "COMIGO", "NATAL"}


@lru_cache(64)
def texto(tx, ditas, tam, y0):
    """Letra forte do primeiro reel: maiúsculas, palavra a palavra, com destaque dourado."""
    ls = [[w.rstrip(".,") for w in l.upper().split()] for l in tx.split("|")]
    while True:
        f = ImageFont.truetype(str(P.parent / "fontes" / "mont.ttf"), tam)
        if max(f.getlength(" ".join(l)) for l in ls) <= 900:
            break
        tam -= 2
    cam = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(cam)
    k = 0
    for i, l in enumerate(ls):
        x, y = W / 2 - f.getlength(" ".join(l)) / 2, y0 + (i - (len(ls) - 1) / 2) * tam * 1.14
        for w in l:
            dita = k < ditas
            d.text((x, y), w, font=f, fill=(OURO if w in FORTES and dita else (255, 255, 255)) + (255 if dita else 120,), anchor="lm")
            x += f.getlength(w + " ")
            k += 1
    a = np.asarray(cam).astype(np.float32) / 255
    s = np.clip(cv2.GaussianBlur(a[..., 3], (0, 0), 12) * 1.35, 0, .8)
    return a[..., 2::-1], a[..., 3:], s[..., None]


def por_texto(im, tx, ditas, tam, y0, a):
    c, m, s = texto(tx, ditas, tam, y0)
    return im * (1 - s * a) * (1 - m * a) + c * m * a


@lru_cache(None)
def logo(nome, larg, cx, cy):
    a = Image.open(P.parent / "logo" / nome)
    a = a.crop(a.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())
    a = a.resize((larg, round(larg * a.height / a.width)), Image.LANCZOS)
    cam = Image.new("RGBA", (W, H))
    cam.paste(a, (round(cx - a.width / 2), round(cy - a.height / 2)))
    a = np.asarray(cam).astype(np.float32) / 255
    return a[..., 2::-1], a[..., 3:], cv2.GaussianBlur(a[..., 3], (0, 0), 7)[..., None] * .35


def por_logo(im, a, *args):
    c, m, s = logo(*args)
    return im * (1 - s * a) * (1 - m * a) + c * m * a


def quadro(t):
    k = max(i for i, p in enumerate(PL) if p["ini"] <= t)
    im = plano(k, t)
    if k and t - PL[k]["ini"] < X / 2:
        q = suave(.5 + (t - PL[k]["ini"]) / X)
        im = plano(k - 1, t) * (1 - q) + im * q
    elif k + 1 < len(PL) and PL[k + 1]["ini"] - t < X / 2:
        q = suave(.5 - (PL[k + 1]["ini"] - t) / X)
        im = im * (1 - q) + plano(k + 1, t) * q
    im = im * MASC * suave((t + .35) / 1.1) * (1 - suave((t - DED["ini"] + 1.0) / 1.5))
    for f in R["frases"]:
        prox = min([g["ini"] for g in R["frases"] if g["ini"] > f["ini"]] + [99])
        sai = min(f["fim"] + .35, prox - .12)  # sem sobrepor a próxima legenda
        a = min(suave((t - f["ini"] + .1) / .2), 1 - suave((t - sai + .1) / .2))
        if a > 0:
            ditas = sum(w - .05 <= t for w in f["palavras"])
            im = por_texto(im, f["texto"], ditas, 86, 1370, a)
    a = .5 * suave((t - 1.2) / 1.2) * (1 - suave((t - DED["ini"] + 1.0) / 1.0))
    if a:  # assinatura discreta, dentro da área livre do Instagram
        im = por_logo(im, a, "03_Chico_Neto_Branca.png", 150, 150, 262)
    a = suave((t - DED["ini"] - .5) / .9)
    if a:
        im = por_texto(im, DED["texto"], 99, 92, 880, a)
    a = .85 * suave((t - DED["ini"] - 1.6) / .9)
    if a:
        im = por_logo(im, a, "05_Chico_Neto_Dourada.png", 190, W / 2, 1170)
    im = im * min(1, (TOTAL - t) / .8)
    g = np.random.default_rng(int(t * FPS)).normal(0, .011, (H // 2, W // 2)).astype(np.float32)
    return (np.clip(im + cv2.resize(g, (W, H))[..., None], 0, 1) * 255 + .5).astype(np.uint8)


if sys.argv[2] == "previa":
    ts = [float(x) for x in sys.argv[3:]] or [(f["ini"] + f["fim"]) / 2 for f in R["frases"]] + [DED["ini"] + 2]
    q = [cv2.resize(quadro(t), (405, 720), interpolation=cv2.INTER_AREA) for t in ts]
    q += [q[0] * 0] * (-len(q) % 5)
    cv2.imwrite(str(P / "previa.jpg"), np.vstack([np.hstack(q[i:i + 5]) for i in range(0, len(q), 5)]))
else:
    i, n = int(sys.argv[3]), int(sys.argv[4])
    N = round(TOTAL * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                           "-c:v", "libx264", "-threads", "1", "-preset", "medium", "-crf", "17", "-colorspace", "bt709",
                           "-color_primaries", "bt709", "-color_trc", "bt709", str(P / f"parte_{i}.mp4")], stdin=subprocess.PIPE)
    for f in range(N * i // n, N * (i + 1) // n):
        ff.stdin.write(quadro(f / FPS).tobytes())
    ff.stdin.close()
    sys.exit(ff.wait())
