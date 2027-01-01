"""Monta um filme vertical (1080x1920) com frases, a partir de um roteiro em filmes/.

Uso: python3 editor/trilha.py <opções do campo "trilha" do roteiro>
     python3 editor/retrospectiva.py ROTEIRO PASTA_DOS_VIDEOS   (ex.: retrospectiva_2026) [--sem-texto]
Saída: saida/ROTEIRO.mp4

trechos: [início no filme, vídeo, início na origem, velocidade, recorte (x, y, escala) ou null]
frases:  [entrada, saída, altura relativa, tamanho, linhas]
"""
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "editor" / "fontes"
FUSAO = 0.5


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def som_natural(video, ini, dur, saida):
    """Som original do vídeo em velocidade normal (mesmo na câmera lenta), com volume nivelado."""
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                 check=True, capture_output=True, text=True).stdout)
    trecho = ["-ss", str(max(0, min(ini, total - dur - 0.1))), "-t", str(dur), "-i", str(video), "-vn"]
    medida = subprocess.run(["ffmpeg", "-hide_banner", *trecho, "-af", "volumedetect", "-f", "null", "-"],
                            check=True, capture_output=True, text=True).stderr
    ganho = max(-10, min(10, -26 - float(re.search(r"mean_volume: (-?[\d.]+)", medida).group(1))))
    ffmpeg(*trecho, "-af", f"volume={ganho}dB,alimiter=limit=0.8,aresample=48000,apad,atrim=duration={dur}",
           "-ac", 2, "-c:a", "pcm_s16le", saida)


def quadros(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate",
                        "-of", "csv=p=0", str(video)], check=True, capture_output=True, text=True).stdout.strip().strip(",")
    a, b = r.split("/")
    return int(a) / int(b)


def achar(pasta, nome):
    return next(p for p in sorted(pasta.iterdir()) if nome in p.name)


def main():
    roteiro = json.loads((RAIZ / "filmes" / f"{sys.argv[1]}.json").read_text(encoding="utf-8"))
    TRECHOS, FRASES, FIM = roteiro["trechos"], roteiro["frases"], roteiro["fim"]
    sem_texto = "--sem-texto" in sys.argv
    if sem_texto:
        FRASES = []
    FONTE = FONTES / roteiro.get("fonte", "KaushanScript-Regular.ttf")
    pasta = Path(sys.argv[2])
    destino = RAIZ / "saida" / f"{sys.argv[1]}{'_sem_texto' if sem_texto else ''}.mp4"
    destino.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        partes, tarefas, sons = [], [], []
        natural = roteiro.get("som") == "natural"
        cache = RAIZ / ".trechos" / "retro"
        cache.mkdir(parents=True, exist_ok=True)
        for i, (t0, nome, ini, vel, rec) in enumerate(TRECHOS):
            fim = TRECHOS[i + 1][0] + FUSAO if i + 1 < len(TRECHOS) else FIM
            dur = fim - t0
            if natural:
                sons.append(tmp / f"som{i}.wav")
                som_natural(achar(pasta, nome), ini, dur, sons[-1])
            f = []
            if rec:
                x, y, e = rec
                f.append(f"crop=iw*{e}:ih*{e}:iw*{x}:ih*{y}")
            f.append("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1")
            f.append("setpts=PTS-STARTPTS")
            if roteiro["nitidez"]:  # vídeos comprimidos (WhatsApp): menos ruído, mais definição
                f.insert(0, "hqdn3d=1.5:1.5:4:4")
                f.append("unsharp=7:7:0.7")
            if nome == "IMG_5656":  # clipe de 1 s: vai e volta em câmera lenta
                f.append(f"split=2[a][b];[b]reverse[r];[a][r]concat,loop=2:size=200:start=0,setpts=N/30/TB,trim=duration={dur*vel+.2}")
            if vel != 1 and (vel < 0.5 or quadros(achar(pasta, nome)) < 50):  # sem quadros de sobra: interpola
                f.append(f"setpts=PTS/{vel},minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1")
            elif nome != "IMG_5656":
                f.insert(0, f"setpts=(PTS-STARTPTS)/{vel},fps=30")
            f.append("fps=30,eq=contrast=1.04:saturation=1.10,format=yuv420p")
            f.append(f"tpad=stop_mode=clone:stop_duration=2,trim=duration={dur},setpts=PTS-STARTPTS")
            saida = cache / f"{nome}_{ini}_{vel}_{dur}{'_r' + '_'.join(map(str, rec)) if rec and roteiro["nitidez"] else ""}.mp4"
            partes.append(saida)
            if saida.exists():  # apague .trechos/retro para refazer os cortes
                continue
            tarefas.append(("-ss", ini, "-t", dur * vel + 0.3, "-i", achar(pasta, nome), "-filter_complex",
                   "[0:v]" + ",".join(f) + "[v]", "-map", "[v]", "-an", "-c:v", "libx264", "-crf", 14, "-preset", "fast", saida))
        with ThreadPoolExecutor(3) as fila:
            list(fila.map(lambda a: ffmpeg(*a), tarefas))
        print(len(tarefas), "cortes novos", flush=True)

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
                              f"shadowcolor=black@0.45:shadowx=2:shadowy=3:x=(w-text_w)/2:y=h*{y}+{int(j*tam*1.15)}:"
                              f"y_align=font:alpha='{alfa}':enable='between(t,{a},{b})'")
        g.append(f"[{atual}]" + ",".join(textos + [""]) + f"fade=in:d=1,fade=out:st={FIM-1.5}:d=1.5,format=yuv420p[v]")
        entradas = [x for p in partes for x in ("-i", p)]
        n = len(partes)
        if natural:
            atual = f"{n}:a"
            for i in range(1, n):
                g.append(f"[{atual}][{n + i}:a]acrossfade=d={FUSAO}[s{i}]")
                atual = f"s{i}"
            g.append(f"[{atual}]afade=in:d=1,afade=out:st={FIM - 2}:d=2[a]")
        else:
            sons, atual = [RAIZ / "musica" / "trilha.wav"], None
        entradas += [x for p in sons for x in ("-i", p)]
        ffmpeg(*entradas, "-filter_complex", ";".join(g),
               "-map", "[v]", "-map", "[a]" if natural else f"{n}:a", "-c:v", "libx264", "-crf", 23, "-maxrate", "9M", "-bufsize", "18M", "-preset", "veryfast",
               "-c:a", "aac", "-b:a", "192k", "-t", FIM, "-movflags", "+faststart", destino)
    print(destino)


if __name__ == "__main__":
    main()
