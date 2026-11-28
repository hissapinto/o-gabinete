"""
O Gabinete - Mapa de Similaridade Politica entre Deputados Federais
Arquivo: tests/pipeline/test_modelo_nulo.py

Integrantes:
    Caio Ariel Cardoso Saraiva  - RA 10439611
    Isabela Hissa Pinto         - RA 10441873
    Kaique Barros Paiva         - RA 10441787

Sintese:
    Testes do grafo aleatorio do modelo nulo (pipeline/modelo_nulo.py): ele
    so serve de comparacao se mantiver exatamente os graus e os pesos do
    grafo real e mudar apenas quem liga com quem.

Historico de alteracoes:
    28/11/2026 - Isabela - Criacao.
"""

import random
import sys
import os
from collections import Counter

from utils import RAIZ
import modelo_nulo as mn

sys.path.insert(0, os.path.join(RAIZ, "grafos", "negocio"))
from grafo import GrafoPonderadoND  # noqa: E402


def _grafo_exemplo():
    g = GrafoPonderadoND(8)
    for v, w, p in [(0, 1, 99), (1, 2, 98), (2, 3, 97), (3, 0, 96), (4, 5, 95),
                    (5, 6, 94), (6, 7, 93), (7, 4, 92), (0, 4, 80), (2, 6, 81)]:
        g.insereA(v, w, p)
    return g


def test_aleatorio_mantem_os_graus():
    g = _grafo_exemplo()
    a = mn.grafo_aleatorio(g, random.Random(1))
    assert [a.grau(v) for v in range(a.n)] == [g.grau(v) for v in range(g.n)]
    assert a.m == g.m


def test_aleatorio_mantem_os_pesos():
    g = _grafo_exemplo()
    a = mn.grafo_aleatorio(g, random.Random(1))
    assert Counter(p for _v, _w, p in a.arestas()) == Counter(p for _v, _w, p in g.arestas())


def test_aleatorio_sem_laco_nem_aresta_repetida():
    a = mn.grafo_aleatorio(_grafo_exemplo(), random.Random(2))
    pares = [frozenset((v, w)) for v, w, _p in a.arestas()]
    assert all(len(par) == 2 for par in pares)
    assert len(pares) == len(set(pares))


def test_aleatorio_muda_as_ligacoes():
    g = _grafo_exemplo()
    a = mn.grafo_aleatorio(g, random.Random(3))
    originais = {frozenset((v, w)) for v, w, _p in g.arestas()}
    novas = {frozenset((v, w)) for v, w, _p in a.arestas()}
    assert novas != originais


def test_mesma_semente_mesmo_grafo():
    g = _grafo_exemplo()
    a = mn.grafo_aleatorio(g, random.Random(7))
    b = mn.grafo_aleatorio(g, random.Random(7))
    assert sorted(a.arestas()) == sorted(b.arestas())
