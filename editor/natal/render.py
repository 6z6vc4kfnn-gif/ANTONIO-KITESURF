"""Renderiza o reel (1080x1920, 30 fps) a partir de fotos + tempos.json.

Uso: python editor/natal/render.py PASTA previa            -> PASTA/previa.jpg
     python editor/natal/render.py PASTA parte I N         -> PASTA/parte_I.mp4
"""
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv2.setNumThreads(1)
P = Path(sys.argv[1])
W, H, FPS = 1080, 1920, 30
T = json.loads((P / "tempos.json").read_text())
L = T["linhas"]
ROTEIRO = json.loads((Path(__file__).parent / "linhas.json").read_text())
OURO = (255, 206, 92)
FORTES = {"político", "política", "bem", "ruins", "ajudar", "contribuir", "estorvo", "carrapato", "nada", "prejudica", "más",
          "notícias", "capanema", "brasil", "vivi", "quem", "pessoas", "precisam", "público", "pará", "natalino", "incentivar", "diferença", "crianças", "futuro", "vivo", "vida"}


def pal(i, p):
    return next(x[1] for x in L[i]["palavras"] if x[0].startswith(p))


# início, foto, enquadramento inicial e final (centro x, centro y, largura) em pixels da foto, estilo
PLANOS = [
    (0, "A", (1250, 966, 1080), (1240, 830, 800), "luz"),
    (L[1]["ini"] - .1, "B", (1060, 1265, 590), (1055, 1240, 510), "luz"),
    (L[2]["ini"] - .15, "D", (650, 1160, 760), (610, 1090, 620), "luz"),
    (L[4]["ini"] - .1, "B", (1160, 1560, 800), (1230, 1560, 690), "luz"),
    (L[5]["ini"] - .1, "C", (345, 1250, 690), (315, 1230, 600), "luz"),
    (T["escuro"], "B", (800, 520, 560), (960, 500, 500), "sombra"),
    (T["luz"], "C", (235, 1172, 470), (225, 1160, 410), "luz"),
    (L[9]["ini"] - .1, "A", (640, 1000, 840), (1720, 1000, 840), "luz"),
    (L[11]["ini"] - .1, "B", (1440, 1560, 820), (1450, 1560, 700), "luz"),
    (L[13]["ini"] - .1, "B", (900, 1560, 800), (966, 1288, 1446), "luz"),
    (L[14]["ini"] - .1, "B", (520, 1590, 760), (560, 1590, 680), "luz"),
    (L[15]["ini"] - .1, "C", (705, 1240, 580), (705, 1225, 500), "luz"),
    (pal(15, "o") - .1, "A", (1090, 1080, 760), (1120, 1060, 700), "luz"),
    (L[15]["palavras"][8][1] - .1, "C", (560, 1180, 760), (560, 1130, 930), "luz"),
    (L[16]["ini"] - .15, "A", (1240, 850, 620), (1240, 830, 520), "luz"),
    (L[18]["ini"] - .1, "D", (625, 1030, 580), (610, 1010, 490), "luz"),
    (L[20]["ini"] - .1, "B", (430, 1560, 780), (1480, 1560, 780), "luz"),
    (L[22]["ini"] - .1, "A", (1590, 1060, 780), (1640, 1060, 720), "luz"),
    (L[23]["ini"] - .1, "C", (650, 1085, 580), (650, 1085, 680), "luz"),
    (T["fim"], "A", None, None, "cartao"),
]
FIMS = [p[0] for p in PLANOS[1:]] + [T["total"]]
TROCA = .30


@lru_cache(None)
def foto(n, estilo="luz"):
    im = cv2.imread(str(P / "fotos" / f"{n}.png")).astype(np.float32) / 255
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
    l = lab[..., 0] / 100
    # luz local: abre sombras dos rostos sem alterar traços
    base = cv2.GaussianBlur(l, (0, 0), 60)
    ganho = {"A": .45, "B": .30, "C": .62, "D": .55}[n]
    l = l * (1 + ganho * np.clip(.62 - base, 0, 1))
    if n == "A":  # remove a névoa
        l = np.clip((l - .07) / .90, 0, 1)
    l = np.clip(l, 0, 1) ** .86
    l = l + .12 * (l - .5) * (1 - np.abs(2 * l - 1))
    l = l + .35 * (l - cv2.GaussianBlur(l, (0, 0), 1.4))
    lab[..., 0] = np.clip(l, 0, 1) * 100
    lab[..., 1] = lab[..., 1] * 1.15 + .5
    lab[..., 2] = lab[..., 2] * 1.14 + 1.5
    im = np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), 0, 1)
    if estilo == "sombra":
        g = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 3), cv2.COLOR_BGR2GRAY)[..., None]
        im = g * np.float32([.50, .41, .37])
    return np.clip(im, 0, 1)


yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VINHETA = np.clip(1 - .25 * (((xx - W / 2) / W) ** 2 + ((yy - H * .46) / H) ** 2) * 2.2, 0, 1)[..., None]
BASE = (1 - .27 * np.exp(-((yy - 1300) / 250) ** 2))[..., None]
rng = np.random.default_rng(4)
BOK = rng.uniform(0, 1, (34, 5))


def suave(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def camera(k, t):
    ini, n, a, b, est = PLANOS[k]
    im = foto(n, est)
    h0, w0 = im.shape[:2]
    p = (t - ini + TROCA / 2) / (FIMS[k] - ini + TROCA)
    p = min(1, max(0, p))
    p = .55 * p + .45 * suave(p)
    cx, cy, w = (np.array(a) * (1 - p) + np.array(b) * p)
    w = min(w, w0, h0 * W / H)
    h = w * H / W
    cx, cy = np.clip(cx, w / 2, w0 - w / 2), np.clip(cy, h / 2, h0 - h / 2)
    s = W / w
    m = np.float32([[s, 0, W / 2 - s * cx], [0, s, H / 2 - s * cy]])
    return cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


@lru_cache(None)
def fundo_cartao():
    f = cv2.resize(foto("A")[300:1500, 900:1575], (W // 4, H // 4))
    f = cv2.resize(cv2.GaussianBlur(f, (0, 0), 14), (W, H))
    return f * .34 + np.float32([.025, .02, .06])


@lru_cache(None)
def cartao():
    c = cv2.resize(foto("A")[500:1540, 340:2220], (900, 498), interpolation=cv2.INTER_AREA)
    m = np.ones((498 + 36, 936, 3), np.float32) * .97
    m[18:-18, 18:-18] = c
    return m


def compor_cartao(t):
    d = t - PLANOS[-1][0]
    f = fundo_cartao().copy()
    c = cartao()
    p = suave(d / .7)
    ang, s = np.deg2rad(-2.2 * p), (.90 + .10 * p + .008 * d)
    h, w = c.shape[:2]
    ca, sa = np.cos(ang) * s, np.sin(ang) * s
    cy = 1010 + 60 * (1 - p)
    m = np.float32([[ca, -sa, W / 2 - ca * w / 2 + sa * h / 2], [sa, ca, cy - sa * w / 2 - ca * h / 2]])
    alfa = cv2.warpAffine(np.ones((h, w), np.float32), m, (W, H), flags=cv2.INTER_LINEAR)
    som = cv2.GaussianBlur(cv2.resize(alfa, (270, 480)), (0, 0), 7)
    f *= 1 - .6 * cv2.resize(som, (W, H))[..., None]
    q = cv2.warpAffine(c, m, (W, H), flags=cv2.INTER_AREA)
    f = f * (1 - alfa[..., None]) + q * alfa[..., None]
    im = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)[..., ::-1])
    cam = Image.new("RGBA", (W, H))
    g = ImageDraw.Draw(cam)
    ult = L[-1]["palavras"]
    a = int(255 * suave((d - .1) / .5))
    g.text((W / 2, 560), "Feliz Natal", font=fonte("vibes", 200), fill=OURO + (a,), anchor="mm")
    a = int(255 * suave((t - ult[2][1] + .1) / .5))
    g.text((W / 2, 1365), "e feliz Ano Novo", font=fonte("vibes", 118), fill=OURO + (a,), anchor="mm")
    a = int(255 * suave((t - ult[8][1] + .1) / .5))
    g.text((W / 2, 1460), "AO QUERIDO POVO\nDE CAPANEMA", font=fonte("mont", 54), fill=(255, 255, 255, a),
           anchor="ma", align="center", spacing=16)
    im.paste(cam, (0, 0), cam)
    return np.asarray(im)[..., ::-1].astype(np.float32) / 255


@lru_cache(None)
def fonte(n, t):
    return ImageFont.truetype(str(P / "fontes" / f"{n}.ttf"), t)


def blocos():
    """Agrupa as palavras nos blocos de legenda marcados com | em linhas.json."""
    r = []
    for i, l in enumerate(L[:-1]):  # a última frase aparece na própria cartela
        lista, k = [], 0
        for trecho in ROTEIRO[i]["blocos"].split("|"):
            n = len(trecho.split())
            lista.append(l["palavras"][k:k + n])
            k += n
        assert k == len(l["palavras"])
        for j, b in enumerate(lista):
            fim = lista[j + 1][0][1] if j + 1 < len(lista) else l["fim"] + (-.15 if l.get("mudo") else .2)
            r.append((b[0][1] - .05, fim - .05, b, i))
    r[0] = (-1,) + r[0][1:]  # gancho visível desde o primeiro quadro
    return r


BLOCOS = blocos()


def legenda(im, t):
    at = next((b for b in BLOCOS if b[0] <= t < b[1]), None)
    if not at:
        return im
    ini, _, ws, i = at
    grande = i < 2
    tam = 104 if grande else 88
    y0 = {1: 1130, 6: 900, 16: 1480, 17: 1480}.get(i, 1290)
    while True:
        f = fonte("mont", tam)
        esp = f.getlength(" ")
        linhas, c, x = [], [], 0
        for w in ws:
            tx = w[0].rstrip(".,:").upper()
            l = f.getlength(tx)
            if c and x + l > 860:
                linhas.append(c)
                c, x = [], 0
            c.append((tx, l, w))
            x += l + esp
        linhas.append(c)
        if len(linhas) <= (5 if i == 6 else 3) and all(a[1] <= 880 for q in linhas for a in q):
            break
        tam -= 4
    alt = tam * 1.12
    pop = 1 if ini < 0 else 1 - (1 - min(1, (t - ini) / .16)) ** 3
    cam = Image.new("RGBA", (W, H))
    g = ImageDraw.Draw(cam)
    y = y0 - alt * (len(linhas) - 1) / 2 + 22 * (1 - pop)
    for q in linhas:
        x = W / 2 - (sum(a[1] for a in q) + esp * (len(q) - 1)) / 2
        for tx, l, w in q:
            dita = ini < 0 or t >= w[1] - .04
            forte = w[0].rstrip(".,:").lower() in FORTES
            cor = ((255, 104, 84) if tx == "RUINS" else OURO) if forte and dita else (255, 255, 255)
            g.text((x, y), tx, font=f, fill=cor + (int(255 * pop * (1 if dita else .5)),), anchor="lm")
            x += l + esp
        y += alt
    y1, y2 = int(y0 - 280), int(y0 + 280)
    rec = np.asarray(cam)[y1:y2].astype(np.float32) / 255
    a = rec[..., 3:]
    s = cv2.GaussianBlur(cv2.resize(rec[..., 3], (270, 140)), (0, 0), 3.2)
    s = np.clip(cv2.resize(s, (W, 560)) * 1.3, 0, .8)[..., None]
    im[y1:y2] = im[y1:y2] * (1 - s) * (1 - a) + rec[..., 2::-1] * a
    return im


def bokeh(t, forca):
    c = np.zeros((H // 4, W // 4, 3), np.float32)
    for x, y, r, v, f in BOK:
        px = (x + .03 * np.sin(t * .7 + f * 6)) * W / 4
        py = ((y - t * (.015 + .03 * v)) % 1.1 - .05) * H / 4
        b = (.35 + .65 * np.sin(t * (1 + v) + f * 9) ** 2) * (.15 + .35 * f)
        cv2.circle(c, (int(px * 16), int(py * 16)), int((2 + 9 * r * r) * 16), (b * .42, b * .78, b), -1, cv2.LINE_AA, 4)
    return cv2.resize(cv2.GaussianBlur(c, (0, 0), 1.6), (W, H)) * forca


def plano(k, t):
    return compor_cartao(t) if PLANOS[k][4] == "cartao" else camera(k, t)


def quadro(t):
    k = max(i for i, p in enumerate(PLANOS) if p[0] <= t)
    im = plano(k, t)
    # fusão curta centrada no corte; clarão dourado quando a história volta à luz
    if k and t - PLANOS[k][0] < TROCA / 2:
        q = .5 + (t - PLANOS[k][0]) / TROCA
        im = plano(k - 1, t) * (1 - suave(q)) + im * suave(q)
    elif k + 1 < len(PLANOS) and PLANOS[k + 1][0] - t < TROCA / 2:
        q = .5 - (PLANOS[k + 1][0] - t) / TROCA
        im = im * (1 - suave(q)) + plano(k + 1, t) * suave(q)
    est = PLANOS[k][4]
    if est != "cartao":
        im = im * VINHETA * (BASE if est == "luz" else 1)
    im = im + bokeh(t, {"luz": .22, "sombra": 0, "cartao": .65}[est])
    for c in (T["luz"], T["fim"]):
        if abs(t - c) < .6:
            im = im + np.float32([.22, .5, .75]) * .6 * (1 - suave(abs(t - c) / .6))
    im = legenda(im, t)
    im = im * min(1, (T["total"] - t) / .5)
    r = np.random.default_rng(int(t * FPS))  # grão leve: evita faixas nos degradês
    im = im + cv2.resize(r.normal(0, .009, (H // 2, W // 2)).astype(np.float32), (W, H))[..., None]
    return (np.clip(im, 0, 1) * 255 + .5).astype(np.uint8)


if sys.argv[2] == "previa":
    ts = [float(x) for x in sys.argv[3:]] or [
        p[0] + (f - p[0]) * .62 for p, f in zip(PLANOS, FIMS)]
    q = [cv2.resize(quadro(t), (432, 768), interpolation=cv2.INTER_AREA) for t in ts]
    q += [q[0] * 0] * (-len(q) % 5)
    cv2.imwrite(str(P / "previa.jpg"), np.vstack([np.hstack(q[i:i + 5]) for i in range(0, len(q), 5)]))
else:
    i, n = int(sys.argv[3]), int(sys.argv[4])
    tot = round(T["total"] * FPS)
    a, b = tot * i // n, tot * (i + 1) // n
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                           "-c:v", "libx264", "-threads", "1", "-preset", "medium", "-crf", "16",
                           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                           str(P / f"parte_{i}.mp4")], stdin=subprocess.PIPE)
    for f in range(a, b):
        ff.stdin.write(quadro(f / FPS).tobytes())
    ff.stdin.close()
    sys.exit(ff.wait())
