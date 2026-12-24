#!/usr/bin/env python3
"""Renderiza o pato low-poly de óculos com a caneca de café, girando 360 graus.

Malha de poucos polígonos e rasterizador em numpy, sem Blender nem navegador.
Eixos do modelo: x é a frente do pato, y é para cima, z é o lado.
Uso: render.py <pasta de saída> [--quadros 60] [--lado 320] [--so 0,15]
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

AMARELO, ASA = (1.0, 0.86, 0.05), (0.97, 0.79, 0.03)
LARANJA, LARANJA_ESC = (1.0, 0.47, 0.06), (0.86, 0.34, 0.04)
PRETO, BRANCO = (0.07, 0.07, 0.09), (1.0, 1.0, 1.0)
LOUCA, LOUCA_DENTRO, CAFE = (0.93, 0.90, 0.95), (0.74, 0.70, 0.78), (0.30, 0.15, 0.07)
ESCALA, ELEVACAO, CENTRO_X, CENTRO_Y = 1.36, 0.26, 0.10, 0.18
SS = 3  # supersampling

malhas = []  # (vértices, triângulos, cor, liso)


def malha(v, f, cor, liso=True, dentro=False):
    """Guarda a malha com as faces orientadas para fora (ou para dentro)."""
    v, f = np.array(v, float), np.array(f, int)
    a, b, c = (v[f[:, i]] - v.mean(0) for i in range(3))
    if (np.einsum("ij,ij->i", a, np.cross(b, c)).sum() < 0) != dentro:
        f = f[:, ::-1]
    malhas.append((v, f, np.array(cor), liso))


def aneis(lista, tampas=True, fechado=False):
    """Liga anéis com o mesmo número de pontos."""
    n, m = len(lista[0]), len(lista)
    v = [p for anel in lista for p in anel]
    f = []
    for i in range(m if fechado else m - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            c, d = (i + 1) % m * n + j, (i + 1) % m * n + (j + 1) % n
            f += [(a, b, d), (a, d, c)]
    if tampas and not fechado:
        for ini in (0, (m - 1) * n):
            v.append(np.mean(v[ini : ini + n], 0))
            giro = [(len(v) - 1, ini + (j + 1) % n, ini + j) for j in range(n)]
            f += giro if ini == 0 else [t[::-1] for t in giro]
    return v, f


def elipsoide(c, r, lados=12, faixas=8, rot=0.0, deforma=None):
    lista = []
    for i in range(faixas + 1):
        t = np.pi * min(max(i / faixas, 0.004), 0.996)
        anel = []
        for j in range(lados):
            g = 2 * np.pi * j / lados
            n = np.array([np.sin(t) * np.cos(g), np.cos(t), np.sin(t) * np.sin(g)])
            p = n * r
            if deforma:
                p = p + deforma(n)
            x, y = p[0], p[1]
            p[0], p[1] = x * np.cos(rot) - y * np.sin(rot), x * np.sin(rot) + y * np.cos(rot)
            anel.append(p + c)
        lista.append(anel)
    return aneis(lista)


def tubo(pontos, r, lados=5, fechado=False):
    """Tubo de seção poligonal que segue uma linha."""
    P, lista = np.array(pontos, float), []
    for i, p in enumerate(P):
        ant = P[i - 1] if i or fechado else P[i]
        t = (P[(i + 1) % len(P)] if fechado or i < len(P) - 1 else P[i]) - ant
        t /= np.linalg.norm(t)
        u = np.cross(t, [0, 1, 0] if abs(t[1]) < 0.9 else [1, 0, 0])
        u /= np.linalg.norm(u)
        w = np.cross(t, u)
        lista.append([p + r * (u * np.cos(g) + w * np.sin(g))
                      for g in 2 * np.pi * (np.arange(lados) + 0.5) / lados])
    return aneis(lista, fechado=fechado)


def cilindro(c, perfil, lados=12):
    """Sólido de revolução em torno de y; perfil = [(raio, altura)]."""
    g = 2 * np.pi * np.arange(lados) / lados
    return aneis([[(c[0] + r * np.cos(a), c[1] + y, c[2] + r * np.sin(a)) for a in g]
                  for r, y in perfil])


def modelo():
    # corpo com o rabo puxado para trás e para cima
    cauda = np.array([-0.88, 0.47, 0])

    def rabo(n):
        return cauda * 0.42 * max(n @ cauda, 0) ** 7 * np.array([1, 1, 1])

    malha(*elipsoide((0, 0, 0), (0.80, 0.60, 0.66), 14, 9, deforma=rabo), AMARELO)
    malha(*elipsoide((0.30, 0.88, 0), (0.48, 0.47, 0.47), 14, 9), AMARELO)
    for s in (1, -1):
        # asinha simples, encostada no corpo
        # (a do lado da caneca fica mais à frente e encosta na alça)
        frente = s > 0
        malha(*elipsoide((0.14 if frente else -0.06, 0.06, s * 0.60), (0.44, 0.26, 0.13), 10, 6,
                         rot=0.12 if frente else -0.15), ASA)
        malha(*elipsoide((0.70, 0.95, s * 0.205), (0.055, 0.085, 0.07), 8, 6), PRETO)
        malha(*tubo([(0, -0.45, s * 0.27), (0, -0.90, s * 0.27)], 0.075, 6), LARANJA_ESC)
        # pé de pato: contorno com três dedos, extrudado
        pe = [(-0.12, -0.07), (0.30, -0.27), (0.31, -0.11), (0.42, 0), (0.31, 0.11),
              (0.30, 0.27), (-0.12, 0.07)]
        malha(*aneis([[(x + 0.02, y, z + s * 0.29) for x, z in pe] for y in (-0.97, -0.88)]),
              LARANJA, liso=False)

    # bico: anéis elípticos ao longo de x, com a ponta erguida
    def bico(secoes):
        g = 2 * np.pi * np.arange(8) / 8
        return aneis([[(x, y + ry * np.sin(a), rz * np.cos(a)) for a in g]
                      for x, y, ry, rz in secoes])

    malha(*bico([(0.68, 0.80, 0.09, 0.17), (0.86, 0.78, 0.06, 0.20),
                 (1.00, 0.80, 0.045, 0.20), (1.10, 0.83, 0.02, 0.11)]), LARANJA, liso=False)
    malha(*bico([(0.66, 0.71, 0.05, 0.13), (0.86, 0.70, 0.035, 0.15),
                 (0.98, 0.715, 0.015, 0.09)]), LARANJA_ESC, liso=False)

    # óculos: dois aros redondos, ponte e hastes
    def aro(s):
        centro, giro = np.array([0.775, 0.955, s * 0.225]), s * 0.36
        u = np.array([-np.sin(giro), 0, np.cos(giro)])
        return [centro + 0.175 * (u * np.cos(a) + np.array([0, 1, 0]) * np.sin(a))
                for a in 2 * np.pi * np.arange(12) / 12]

    for s in (1, -1):
        pts = aro(s)
        malha(*tubo(pts, 0.030, 4, fechado=True), PRETO)
        fora = pts[0] if s > 0 else pts[6]
        malha(*tubo([fora, (0.50, 0.97, s * 0.445), (0.24, 0.96, s * 0.465)], 0.026, 4), PRETO)
    malha(*tubo([(0.835, 0.985, 0.07), (0.85, 1.0, 0), (0.835, 0.985, -0.07)], 0.026, 4), PRETO)

    # caneca na frente do peito, com a alça voltada para a asa
    c = np.array([0.90, 0.10, 0.42])
    malha(*cilindro(c, [(0.255, -0.30), (0.265, 0.30)]), LOUCA)
    malhas[-1] = (*sem_tampa(malhas[-1], 12), LOUCA, True)
    malha(*cilindro(c, [(0.255, -0.301), (0.01, -0.301)]), LOUCA, liso=False)
    v, f = aneis([[(c[0] + r * np.cos(a), c[1] + 0.30, c[2] + r * np.sin(a))
                   for a in 2 * np.pi * np.arange(12) / 12] for r in (0.265, 0.215)], tampas=False)
    malhas.append((np.array(v), np.array(f), np.array(BRANCO), "cima"))
    v, f = aneis([[(c[0] + 0.215 * np.cos(a), y, c[2] + 0.215 * np.sin(a))
                   for a in 2 * np.pi * np.arange(12) / 12] for y in (c[1] + 0.30, c[1] + 0.255)])
    malhas.append((np.array(v), np.array(f[:24]), np.array(LOUCA_DENTRO), "cima"))
    malhas.append((np.array(v), np.array(f[36:]), np.array(CAFE), "cima"))
    d = np.array([-0.80, 0, 0.60])
    alca = [c + d * (0.25 + x) + np.array([0, y, 0])
            for x, y in [(0, 0.17), (0.13, 0.17), (0.20, 0.10), (0.20, -0.08), (0.13, -0.15), (0, -0.15)]]
    malha(*tubo(alca, 0.045, 6), LOUCA)


def sem_tampa(m, lados):
    """Só a parede do cilindro: as tampas entram à parte, com quina viva."""
    v, f = m[0], m[1]
    return v[: 2 * lados], f[(f < 2 * lados).all(1)]


def triangulos():
    """Vértices, normais por canto e cor de cada triângulo."""
    T, N, C = [], [], []
    for v, f, cor, liso in malhas:
        t = v[f]
        nf = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        if isinstance(liso, str):
            n = np.tile([0.0, 1.0, 0.0], (len(f), 3, 1))
        elif liso:
            nv = np.zeros_like(v)
            for i in range(3):
                np.add.at(nv, f[:, i], nf)
            n = nv[f]
        else:
            n = np.repeat(nf[:, None], 3, 1)
        T.append(t)
        N.append(n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9))
        C.append(np.tile(cor, (len(f), 1)))
    return np.concatenate(T), np.concatenate(N), np.concatenate(C)


def quadro(T, N, C, ang, lado):
    n = lado * SS
    c, s = np.cos(ang), np.sin(ang)
    # em ang = 0 a frente (x) olha para a câmera (+z)
    G = np.array([[-s, 0, c], [0, 1, 0], [-c, 0, -s]]) * np.array([[-1], [1], [-1]])
    ce, se = np.cos(ELEVACAO), np.sin(ELEVACAO)
    E = np.array([[1, 0, 0], [0, ce, -se], [0, se, ce]])
    M = E @ G
    P = (T - [CENTRO_X, CENTRO_Y, 0]) @ M.T
    nv = N @ M.T
    luz = np.array([-0.45, 0.70, 0.62])
    luz /= np.linalg.norm(luz)
    # luz simples de jogo antigo: ambiente e uma direcional, sem brilho nem sombra
    claro = 0.74 + 0.32 * np.clip(nv @ luz, 0, 1) - 0.12 * np.clip(-nv[..., 1], 0, 1)
    tela = P[..., :2] * [1, -1] / (2 * ESCALA) * (1 + 0.05 * P[..., 2:]) * n + n / 2
    z = np.full((n, n), -9.0)
    img = np.zeros((n, n, 4))
    for t, pz, k, cor in zip(tela, P[..., 2], claro, C):
        x0, y0 = np.maximum(np.floor(t.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(t.max(0)).astype(int) + 1, n)
        if x0 >= x1 or y0 >= y1:
            continue
        (ax, ay), (bx, by), (cx, cy) = t
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(det) < 1e-9:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
        a = ((by - cy) * (xx - cx) + (cx - bx) * (yy - cy)) / det
        b = ((cy - ay) * (xx - cx) + (ax - cx) * (yy - cy)) / det
        g = 1 - a - b
        prof = a * pz[0] + b * pz[1] + g * pz[2]
        ok = (a >= -1e-6) & (b >= -1e-6) & (g >= -1e-6) & (prof > z[y0:y1, x0:x1])
        z[y0:y1, x0:x1][ok] = prof[ok]
        tom = (a * k[0] + b * k[1] + g * k[2])[ok]
        img[y0:y1, x0:x1][ok] = np.c_[np.clip(cor * tom[:, None], 0, 1), np.ones(ok.sum())]
    # reduz com alfa pré-multiplicado, para a borda não ganhar halo
    img = Image.fromarray((img * 255).astype(np.uint8), "RGBA").convert("RGBa")
    return img.resize((lado, lado), Image.BOX).convert("RGBA")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("saida", type=Path)
    ap.add_argument("--quadros", type=int, default=60)
    ap.add_argument("--lado", type=int, default=320)
    ap.add_argument("--so", default="")
    a = ap.parse_args()
    a.saida.mkdir(parents=True, exist_ok=True)
    modelo()
    dados = triangulos()
    print(len(dados[0]), "triângulos")
    for i in [int(x) for x in a.so.split(",") if x] or range(a.quadros):
        quadro(*dados, 2 * np.pi * i / a.quadros, a.lado).save(a.saida / f"{i:03d}.png")
