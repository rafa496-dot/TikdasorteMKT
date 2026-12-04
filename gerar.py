#!/usr/bin/env python3
"""TIK DA SORTE - gera os posts diários (atrasados, palpites, bicho do dia, federal).

Uso:
    python gerar.py                    # posts de hoje (horário de Brasília)
    python gerar.py --data 2026-12-05  # data específica
    python gerar.py --sem-baixar       # usa só o cache
    python gerar.py --forcar-federal   # gera a arte da Federal mesmo fora do dia de sorteio

Saída: posts/AAAA-MM-DD/*.png + resumo.txt + dados.json
"""
import argparse
import concurrent.futures as cf
import html
import json
import random
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
CACHE = ROOT / "cache"
BRT = timezone(timedelta(hours=-3))  # Brasília (sem horário de verão desde 2019)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}

NOMES = ["Avestruz", "Águia", "Burro", "Borboleta", "Cachorro", "Cabra", "Carneiro", "Camelo", "Cobra",
         "Coelho", "Cavalo", "Elefante", "Galo", "Gato", "Jacaré", "Leão", "Macaco", "Porco", "Pavão",
         "Peru", "Touro", "Tigre", "Urso", "Veado", "Vaca"]

# Banca na arte -> fontes no resultadofacil.com.br ("!semfederal" ignora a extração Federal daquela fonte).
# Conferido linha a linha contra as artes originais de 03/12/2026.
BANCAS = {
    "BAHIA": ["paratodos-bahia"],
    "MALUCA": ["maluca-bahia"],
    "BOA SORTE": ["boa-sorte"],
    "PT RIO": ["pt-rio!semfederal"],
    "LOOK": ["look-loterias"],
    "NACIONAL": ["loteria-nacional"],
    "PT SP": ["pt-sp", "bandeirantes"],
    "LOTECE": ["lotece---loteria-dos-sonhos"],
    "LOTEP": ["lotep", "paratodos-pb"],
}
ARTES = [
    ("1_atrasados_bahia_maluca_boasorte", "base_atrasados_A.jpg", ["BAHIA", "MALUCA", "BOA SORTE"]),
    ("2_atrasados_ptrio_look_nacional", "base_atrasados_B.jpg", ["PT RIO", "LOOK", "NACIONAL"]),
    ("3_atrasados_ptsp_lotece_lotep", "base_atrasados_C.jpg", ["PT SP", "LOTECE", "LOTEP"]),
]
JANELA = 60  # dias de histórico


def nome(g):
    return NOMES[g - 1]


def dezenas(g):
    return [((g - 1) * 4 + 1 + k) % 100 for k in range(4)]


# ---------------------------------------------------------------- dados
def http_get(url, tentativas=3):
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if t == tentativas - 1:
                raise
            time.sleep(2 + t * 3)


H2 = re.compile(r'<h2 class="h4">([^<]+)</h2>[\s\S]*?<tbody>([\s\S]*?)</tbody>')
P1 = re.compile(r"<tr><td>1º</td><td>(\d+)</td><td>(\d+)</td>")
HORA = re.compile(r"(\d{1,2})(?::\d\d|hs?\b|h)", re.I)


def baixar_dia(slug, dia, hoje):
    f = CACHE / f"{slug}_{dia:%Y-%m-%d}.json"
    if f.exists() and dia < hoje - timedelta(days=1):
        return
    url = f"https://www.resultadofacil.com.br/resultados-{slug}-do-dia-{dia:%Y-%m-%d}"
    try:
        c = http_get(url)
    except Exception as e:  # noqa: BLE001
        print(f"  ! falhou {url}: {e}", file=sys.stderr)
        return
    data_br = f"{dia:%d/%m/%Y}"
    draws = []
    for m in H2.finditer(c):
        titulo = html.unescape(m.group(1)).strip()
        if data_br not in titulo:
            continue
        p = P1.search(m.group(2))
        if not p:
            continue
        h = HORA.search(titulo)
        draws.append({"titulo": titulo, "hora": int(h.group(1)) if h else 0,
                      "milhar": p.group(1), "grupo": int(p.group(2))})
    f.write_text(json.dumps(draws, ensure_ascii=False, indent=1), encoding="utf-8")


def baixar_bancas(dia, hoje):
    slugs = sorted({s.split("!")[0] for v in BANCAS.values() for s in v})
    tarefas = [(s, dia - timedelta(days=k)) for s in slugs for k in range(JANELA + 1)]
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        list(ex.map(lambda a: baixar_dia(a[0], a[1], hoje), tarefas))


def baixar_federal():
    f = CACHE / "federal.json"
    hist = {int(x["concurso"]): x for x in json.loads(f.read_text(encoding="utf-8-sig"))} if f.exists() else {}
    base = "https://servicebus2.caixa.gov.br/portaldeloterias/api/federal"
    try:
        ult = json.loads(http_get(base))
    except Exception as e:  # noqa: BLE001
        print(f"  ! Federal indisponível: {e}", file=sys.stderr)
        return
    n = int(ult["numero"])
    faltando = [k for k in range(n - 160, n + 1) if k not in hist]

    def um(k):
        r = ult if k == n else json.loads(http_get(f"{base}/{k}"))
        bil = str(r["dezenasSorteadasOrdemSorteio"][0])
        dz = int(bil[-2:])
        return k, {"concurso": k, "data": r["dataApuracao"], "bilhete": bil, "grupo": 25 if dz == 0 else (dz + 3) // 4}

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for fut in [ex.submit(um, k) for k in faltando]:
            try:
                k, v = fut.result()
                hist[k] = v
            except Exception as e:  # noqa: BLE001
                print(f"  ! Federal concurso: {e}", file=sys.stderr)
    f.write_text(json.dumps([hist[k] for k in sorted(hist)], ensure_ascii=False, indent=1), encoding="utf-8")


def texto_atraso(dias):
    return "saiu hoje" if dias <= 0 else "saiu ontem" if dias == 1 else f"atrasado há {dias} dias"


def atrasados(fontes, dia, corte):
    ultimo = {}
    for fonte in fontes:
        slug, _, flag = fonte.partition("!")
        for k in range(JANELA + 1):
            d = dia - timedelta(days=k)
            f = CACHE / f"{slug}_{d:%Y-%m-%d}.json"
            if not f.exists():
                continue
            for x in json.loads(f.read_text(encoding="utf-8-sig") or "[]"):
                if not x or not x.get("grupo"):
                    continue
                if flag == "semfederal" and "FEDERAL" in x["titulo"].upper():
                    continue
                t = datetime(d.year, d.month, d.day) + timedelta(hours=int(x["hora"]))
                if t > corte:
                    continue
                g = int(x["grupo"])
                if g not in ultimo or ultimo[g] < t:
                    ultimo[g] = t
    linhas = []
    for g in range(1, 26):
        t = ultimo.get(g, datetime(dia.year, dia.month, dia.day) - timedelta(days=JANELA + 1))
        dias = (dia - t.date()).days
        linhas.append({"grupo": g, "dias": dias, "quando": t, "texto": texto_atraso(dias)})
    linhas.sort(key=lambda r: (r["quando"], r["grupo"]))
    return linhas


def atrasados_federal(dia, agora):
    f = CACHE / "federal.json"
    hist = json.loads(f.read_text(encoding="utf-8-sig"))
    sorteios = []
    for x in hist:
        d = datetime.strptime(x["data"], "%d/%m/%Y").date()
        if d < dia or (d == dia and agora.hour >= 20):
            sorteios.append((d, int(x["grupo"])))
    linhas = []
    for g in range(1, 26):
        ds = [d for d, gg in sorteios if gg == g]
        dias = (dia - max(ds)).days if ds else 999
        linhas.append({"grupo": g, "dias": dias, "texto": texto_atraso(dias)})
    linhas.sort(key=lambda r: -r["dias"])
    return linhas


# ---------------------------------------------------------------- desenho
FONTE = str(ASSETS / "fonts" / "Oswald.ttf")
_fcache = {}


def fonte(tam, peso):
    k = (tam, peso)
    if k not in _fcache:
        f = ImageFont.truetype(FONTE, tam)
        try:
            f.set_variation_by_axes([peso])
        except Exception:  # noqa: BLE001
            pass
        _fcache[k] = f
    return _fcache[k]


_ecache = {}


def emoji(g, altura):
    k = (g, altura)
    if k not in _ecache:
        im = Image.open(ASSETS / "emoji" / f"{g:02d}.png").convert("RGBA")
        esc = altura / im.height
        _ecache[k] = im.resize((max(1, round(im.width * esc)), altura), Image.LANCZOS)
    return _ecache[k]


def grad_v(w, h, c1, c2):
    im = Image.new("RGBA", (w, h))
    px = im.load()
    for y in range(h):
        a = y / max(1, h - 1)
        c = tuple(round(c1[i] + (c2[i] - c1[i]) * a) for i in range(3)) + (255,)
        for x in range(w):
            px[x, y] = c
    return im


def cola_arredondado(base, bloco, xy, raio):
    m = Image.new("L", bloco.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, bloco.width - 1, bloco.height - 1), raio, fill=255)
    base.paste(bloco, xy, m)


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def caixa(base, x, y, w, h, cor, raio=0):
    d = ImageDraw.Draw(base)
    if raio:
        d.rounded_rectangle((x, y, x + w - 1, y + h - 1), raio, fill=hexc(cor))
    else:
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=hexc(cor))


def texto_centro(base, cx, cy, txt, tam, peso=700, cor=(255, 255, 255)):
    ImageDraw.Draw(base).text((cx, cy), txt, font=fonte(tam, peso), fill=cor, anchor="mm")


def pilula_data(base, dia):
    cola_arredondado(base, grad_v(314, 54, hexc("4a0272"), hexc("3a0260")), (383, 342), 14)
    texto_centro(base, 540, 369, f"{dia:%d/%m}", 30, 700)


def linha_lista(base, x, cy, i, r, tam, emo, centralizar=False):
    d = ImageDraw.Draw(base)
    f = fonte(tam, 600)
    a = f"{i}º"
    b = f"{nome(r['grupo'])} {r['texto']}"
    ic = emoji(r["grupo"], emo)
    wa, wb = d.textlength(a, font=f), d.textlength(b, font=f)
    total = wa + 5 + ic.width + 5 + wb
    if centralizar:
        x = round(x - total / 2)
    d.text((x, cy), a, font=f, fill="white", anchor="lm")
    xi = round(x + wa + 5)
    base.alpha_composite(ic, (xi, round(cy - ic.height / 2)))
    d.text((xi + ic.width + 5, cy), b, font=f, fill="white", anchor="lm")


def contem(img, w, h):
    esc = min(1.0, w / img.width, h / img.height)
    return img.resize((max(1, round(img.width * esc)), max(1, round(img.height * esc))), Image.LANCZOS) if esc < 1 else img


def foto(g):
    return Image.open(ASSETS / "animais" / f"grande_{g:02d}.png").convert("RGBA")


def abrir_base(nome_arq):
    return Image.open(ASSETS / nome_arq).convert("RGBA")


def salvar(im, pasta, nome_arq):
    p = pasta / f"{nome_arq}.png"
    im.convert("RGB").save(p, optimize=True)
    return p


def arte_atrasados(pasta, dia, nome_arq, base_arq, bancas, ATR):
    im = abrir_base(base_arq)
    pilula_data(im, dia)
    for (left, w), b in zip([(27, 327), (373, 327), (719, 333)], bancas):
        caixa(im, left, 533, w, 632, "37025c")
        for i, r in enumerate(ATR[b][:25]):
            linha_lista(im, left + 12, 537 + 24.96 * i + 12.48, i + 1, r, 16, 15)
    return salvar(im, pasta, nome_arq)


def arte_federal(pasta, dia, FED):
    im = abrir_base("base_federal.jpg")
    pilula_data(im, dia)
    caixa(im, 45, 529, 990, 672, "38025e")
    for i, r in enumerate(FED[:25]):
        linha_lista(im, 540, 530 + 26.95 * i + 13.47, i + 1, r, 21, 19, centralizar=True)
    return salvar(im, pasta, "6_atrasados_federal")


def arte_palpites(pasta, dia, PALP, pref):
    im = abrir_base("base_palpites.jpg")
    pilula_data(im, dia)
    for k, (x, y) in enumerate([(40, 0), (557, 0), (40, 395), (557, 395)]):
        g = PALP[k]
        caixa(im, x + 75, y + 454, 330, 44, "3d025e", 10)
        texto_centro(im, x + 75 + 165, y + 454 + 22, nome(g).upper(), 23)
        caixa(im, x + 6, y + 506, 470, 190, "fbf3e6")
        f = contem(foto(g), 470, 190)
        im.alpha_composite(f, (x + 6 + (470 - f.width) // 2, y + 506 + (190 - f.height) // 2))
        caixa(im, x + 14, y + 707, 454, 98, "3f0362")
        dz = [f"{pref}{n:02d}" for n in dezenas(g)]
        texto_centro(im, x + 14 + 227, y + 707 + 25, f"{dz[0]}, {dz[1]},", 26)
        texto_centro(im, x + 14 + 227, y + 707 + 73, f"{dz[2]}, {dz[3]}", 26)
    return salvar(im, pasta, "4_palpites_do_dia")


def arte_bicho(pasta, dia, g):
    im = abrir_base("base_bicho.jpg")
    pilula_data(im, dia)
    roxo = hexc("37025c")
    brilho = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(brilho).rounded_rectangle((66, 468, 1013, 1055), 32, fill=roxo + (255,))
    im.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(3)))
    caixa(im, 72, 474, 936, 576, "37025c", 26)
    f = contem(foto(g), 936, 576)
    im.alpha_composite(f, (72 + (936 - f.width) // 2, 474 + (576 - f.height) // 2))
    # faixa do nome com laterais esmaecidas
    faixa = Image.new("RGBA", (900, 96), hexc("4b0371") + (255,))
    m = Image.new("L", (900, 96), 255)
    mp = m.load()
    for x in range(900):
        a = 255 if 70 <= x <= 830 else round(255 * (x / 70 if x < 70 else (900 - x) / 70))
        for y in range(96):
            mp[x, y] = a
    faixa.putalpha(m)
    im.alpha_composite(faixa, (90, 1128))
    texto_centro(im, 540, 1176, nome(g).upper(), 76)
    return salvar(im, pasta, "5_bicho_do_dia")


# ---------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--sem-baixar", action="store_true")
    ap.add_argument("--forcar-federal", action="store_true")
    ap.add_argument("--corte-hora", type=int, default=8, help="hora (Brasília) até a qual os sorteios do dia contam")
    a = ap.parse_args()

    agora = datetime.now(BRT).replace(tzinfo=None)
    hoje = agora.date()
    dia = datetime.strptime(a.data, "%Y-%m-%d").date() if a.data else hoje
    corte = min(agora, datetime(dia.year, dia.month, dia.day, a.corte_hora))
    CACHE.mkdir(exist_ok=True)

    if not a.sem_baixar:
        print("Baixando resultados das bancas…")
        baixar_bancas(dia, hoje)
        print("Baixando Loteria Federal…")
        baixar_federal()

    ATR = {b: atrasados(f, dia, corte) for b, f in BANCAS.items()}
    FED = atrasados_federal(dia, corte)

    # Bicho do dia: ordem dos 25 grupos, um por dia (01/12/2026 = Avestruz, 02/12 = Águia, 03/12 = Burro…)
    bicho = (dia - datetime(2026, 12, 1).date()).days % 25 + 1
    # Palpites 1-3: entre os 12 mais pontuados nas 9 listas (1º = 25 pts … 25º = 1 pt), sorteio com semente = data.
    score = {g: 0 for g in range(1, 26)}
    for linhas in ATR.values():
        for i, r in enumerate(linhas):
            score[r["grupo"]] += 25 - i
    top = [g for g, _ in sorted(score.items(), key=lambda kv: -kv[1]) if g != bicho][:12]
    rng = random.Random(int(f"{dia:%Y%m%d}"))
    palp = rng.sample(top, 3) + [bicho]
    pref = f"{rng.randint(10, 99):02d}"

    pasta = ROOT / "posts" / f"{dia:%Y-%m-%d}"
    pasta.mkdir(parents=True, exist_ok=True)
    gerados = [arte_atrasados(pasta, dia, n, b, bs, ATR) for n, b, bs in ARTES]
    gerados.append(arte_palpites(pasta, dia, palp, pref))
    gerados.append(arte_bicho(pasta, dia, bicho))
    if a.forcar_federal or dia.weekday() in (2, 5, 6):  # quarta, sábado, domingo
        gerados.append(arte_federal(pasta, dia, FED))

    # checagem de sanidade: banca sem dados recentes vira alerta
    alertas = [b for b, l in ATR.items() if sum(1 for r in l if r["dias"] > JANELA) > 3 or l[-1]["dias"] > 2]
    resumo = [f"TIK DA SORTE — posts de {dia:%d/%m/%Y}", ""]
    for b, l in ATR.items():
        resumo.append(f"{b}: mais atrasado {nome(l[0]['grupo'])} ({l[0]['texto']})")
    resumo += ["", f"FEDERAL: mais atrasado {nome(FED[0]['grupo'])} ({FED[0]['texto']})",
               "", "Palpites: " + ", ".join(f"{nome(g)} ({', '.join(pref + f'{n:02d}' for n in dezenas(g))})" for g in palp),
               f"Bicho do dia: {nome(bicho)}"]
    if alertas:
        resumo += ["", "ALERTA — bancas com dados incompletos (conferir antes de postar): " + ", ".join(alertas)]
    (pasta / "resumo.txt").write_text("\n".join(resumo) + "\n", encoding="utf-8")
    dados = {"data": f"{dia:%Y-%m-%d}", "palpites": palp, "prefixo": pref, "bicho": bicho, "alertas": alertas,
             "atrasados": {b: [{k: v for k, v in r.items() if k != "quando"} for r in l] for b, l in ATR.items()},
             "federal": FED}
    (pasta / "dados.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(resumo))
    for p in gerados:
        print(p)
    return 1 if alertas else 0


if __name__ == "__main__":
    sys.exit(main())
