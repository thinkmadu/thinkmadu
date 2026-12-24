#!/usr/bin/env python3
"""Embute os quadros do pato nos cards e gera um GIF avulso.

Uso: montar.py <pasta dos quadros> <pasta assets> [gif de saída]

Os quadros viram uma folha WebP (grade de 10 colunas) embutida em base64. Duas
animações CSS em degraus movem a folha: uma anda nas colunas, outra nas linhas.
Quem pede menos movimento no sistema vê o pato parado (quadro QUADRO_PARADO).
"""

import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image

COLUNAS = 10
SEGUNDOS = 2.4  # uma volta, o mesmo tempo do linux-tux.gif
QUADRO_PARADO = 6
X, Y, TAM = 30, 35, 260  # área do pato no card (940 x 330)

quadros = [Image.open(f) for f in sorted(Path(sys.argv[1]).glob("*.png"))]
assets = Path(sys.argv[2])
lado, linhas = quadros[0].width, len(quadros) // COLUNAS
assert len(quadros) == COLUNAS * linhas, "número de quadros não fecha a grade"

folha = Image.new("RGBA", (COLUNAS * lado, linhas * lado))
for i, q in enumerate(quadros):
    folha.paste(q, (i % COLUNAS * lado, i // COLUNAS * lado))
buf = io.BytesIO()
folha.save(buf, "WEBP", quality=80, alpha_quality=85, method=6)
dados = base64.b64encode(buf.getvalue()).decode()

larg, alt = COLUNAS * TAM, linhas * TAM
px, py = QUADRO_PARADO % COLUNAS * TAM, QUADRO_PARADO // COLUNAS * TAM
bloco = f"""<style>
.pato-x{{animation:pato-x {SEGUNDOS / linhas:g}s steps({COLUNAS}) infinite}}
.pato-y{{animation:pato-y {SEGUNDOS:g}s steps({linhas}) infinite}}
@keyframes pato-x{{from{{transform:translateX(0)}}to{{transform:translateX(-{larg}px)}}}}
@keyframes pato-y{{from{{transform:translateY(0)}}to{{transform:translateY(-{alt}px)}}}}
@media (prefers-reduced-motion:reduce){{.pato-x{{animation:none;transform:translateX(-{px}px)}}.pato-y{{animation:none;transform:translateY(-{py}px)}}}}
</style>
<svg class="pato" x="{X}" y="{Y}" width="{TAM}" height="{TAM}" viewBox="0 0 {TAM} {TAM}" overflow="hidden"><g class="pato-y"><g class="pato-x"><image width="{larg}" height="{alt}" href="data:image/webp;base64,{dados}"/></g></g></svg>"""

antigo = re.compile(
    r'<image [^>]*href="data:image/png;base64,[^"]*"/>|<style>\n\.pato-x.*?</g></g></svg>', re.S
)
for tema in ("dark", "light"):
    card = assets / f"card-{tema}.svg"
    novo, n = antigo.subn(lambda _: bloco, card.read_text())
    assert n == 1, f"{card}: esperava 1 pato, achei {n}"
    card.write_text(novo)
    print(card, card.stat().st_size // 1024, "KB")

if len(sys.argv) > 3:
    gif = []
    for q in quadros:
        f = Image.new("RGBA", q.size, "#0d1117")
        f.alpha_composite(q)
        gif.append(f.convert("RGB"))
    gif[0].save(sys.argv[3], save_all=True, append_images=gif[1:],
                duration=round(SEGUNDOS * 1000 / len(gif) / 10) * 10, loop=0)
