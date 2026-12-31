"""Monta a retrospectiva 2026 (vertical 1080x1920) com frases e agradecimento.

Uso: python3 editor/trilha.py --duracao 84 --acao 13 --climax 43 --sol 63 --bpm 80
     python3 editor/retrospectiva.py PASTA_DOS_VIDEOS
Saída: saida/retrospectiva_2026.mp4
"""
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONTE = RAIZ / "editor" / "fontes" / "KaushanScript-Regular.ttf"
FUSAO = 0.5
FIM = 84.0
# (início no filme, vídeo, início na origem, velocidade, recorte opcional como fração x,y,escala)
TRECHOS = [
    (0.0, "IMG_5727", 0.5, 1, None),
    (6.5, "IMG_5720", 0.0, 1, None),
    (13.0, "IMG_5671", 9.6, 1, None),
    (19.0, "IMG_5695", 0.5, 1, None),
    (22.0, "IMG_5641", 0.0, 1, None),
    (28.0, "IMG_5642", 0.0, 1, None),
    (32.5, "IMG_5645", 5.0, 1, None),
    (37.0, "IMG_5565", 5.0, 1, None),
    (43.0, "IMG_5639", 3.3, 0.65, (0.33, 0.17, 0.67)),
    (50.0, "IMG_5570", 6.0, 0.72, None),
    (57.0, "IMG_5641", 8.6, 0.72, None),
    (63.0, "IMG_5574", 0.0, 1, None),
    (68.0, "IMG_5648", 0.0, 1, None),
    (75.0, "IMG_5656", 0.0, 0.33, None),
]
# (entrada, saída, altura relativa, tamanho, linhas)
FRASES = [
    (1.2, 6.0, 0.16, 108, ["O que faz a vida", "valer a pena?"]),
    (7.4, 12.4, 0.16, 90, ["Não é sobre quantos dias", "eu vivi em 2026."]),
    (43.6, 49.4, 0.35, 92, ["É sobre quantos dias", "me fizeram sentir vivo."]),
    (68.8, 74.4, 0.13, 88, ["Obrigado, 2026.", "Por cada vento, cada queda,", "cada abraço."]),
    (76.2, 82.2, 0.21, 118, ["Que venha 2027."]),
]


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def achar(pasta, nome):
    return next(p for p in pasta.iterdir() if nome in p.name)


def main():
    pasta = Path(sys.argv[1])
    destino = RAIZ / "saida" / "retrospectiva_2026.mp4"
    destino.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        partes = []
        cache = RAIZ / ".trechos" / "retro"
        cache.mkdir(parents=True, exist_ok=True)
        for i, (t0, nome, ini, vel, rec) in enumerate(TRECHOS):
            fim = TRECHOS[i + 1][0] + FUSAO if i + 1 < len(TRECHOS) else FIM
            dur = fim - t0
            f = []
            if rec:
                x, y, e = rec
                f.append(f"crop=iw*{e}:ih*{e}:iw*{x}:ih*{y}")
            f.append("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1")
            f.append("setpts=PTS-STARTPTS")
            if nome == "IMG_5656":  # clipe de 1 s: vai e volta em câmera lenta
                f.append(f"split=2[a][b];[b]reverse[r];[a][r]concat,loop=2:size=200:start=0,setpts=N/30/TB,trim=duration={dur*vel+.2}")
            if vel != 1:
                f.append(f"setpts=PTS/{vel},minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1")
            f.append("fps=30,eq=contrast=1.04:saturation=1.10,format=yuv420p")
            f.append(f"tpad=stop_mode=clone:stop_duration=2,trim=duration={dur},setpts=PTS-STARTPTS")
            saida = cache / f"{nome}_{ini}_{vel}_{dur}.mp4"
            partes.append(saida)
            if saida.exists():  # apague .trechos/retro para refazer os cortes
                continue
            ffmpeg("-ss", ini, "-t", dur * vel + 0.3, "-i", achar(pasta, nome), "-filter_complex",
                   "[0:v]" + ",".join(f) + "[v]", "-map", "[v]", "-an", "-c:v", "libx264", "-crf", 14, "-preset", "fast", saida)
            print(nome, f"{dur:.1f}s", flush=True)

        g, atual = [], "0:v"
        for i in range(1, len(partes)):
            g.append(f"[{atual}][{i}:v]xfade=transition=fade:duration={FUSAO}:offset={TRECHOS[i][0]}[x{i}]")
            atual = f"x{i}"
        textos = []
        for k, (a, b, y, tam, linhas) in enumerate(FRASES):
            for j, linha in enumerate(linhas):
                arq = tmp / f"t{k}_{j}.txt"
                arq.write_text(linha, encoding="utf-8")
                alfa = f"if(lt(t,{a}),0,if(lt(t,{a+.8}),(t-{a})/.8,if(lt(t,{b-.6}),1,max(0,({b}-t)/.6))))"
                textos.append(f"drawtext=fontfile={FONTE}:textfile={arq}:fontsize={tam}:fontcolor=white:"
                              f"shadowcolor=black@0.45:shadowx=2:shadowy=3:x=(w-text_w)/2:y=h*{y}+{int(j*tam*1.3)}:"
                              f"y_align=font:alpha='{alfa}':enable='between(t,{a},{b})'")
        g.append(f"[{atual}]" + ",".join(textos) + f",fade=in:d=1,fade=out:st={FIM-1.5}:d=1.5,format=yuv420p[v]")
        entradas = [x for p in partes for x in ("-i", p)]
        ffmpeg(*entradas, "-i", RAIZ / "musica" / "trilha.wav", "-filter_complex", ";".join(g),
               "-map", "[v]", "-map", f"{len(partes)}:a", "-c:v", "libx264", "-crf", 23, "-maxrate", "9M", "-bufsize", "18M", "-preset", "veryfast",
               "-c:a", "aac", "-b:a", "192k", "-t", FIM, "-movflags", "+faststart", destino)
    print(destino)


if __name__ == "__main__":
    main()
