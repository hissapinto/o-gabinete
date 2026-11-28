"""
O Gabinete - Mapa de Similaridade Politica entre Deputados Federais
Arquivo: pipeline/modelo_nulo.py

Integrantes:
    Caio Ariel Cardoso Saraiva  - RA 10439611
    Isabela Hissa Pinto         - RA 10441873
    Kaique Barros Paiva         - RA 10441787

Sintese:
    Significancia dos blocos contra um modelo nulo (GUIMERA; SALES-PARDO;
    AMARAL, 2004): ate grafos aleatorios tem modularidade alta, entao a
    modularidade dos blocos so diz algo se for comparada com a de grafos
    aleatorios do mesmo formato.

    Para cada ano:
        1. refaz o grafo como o estabilidade.py (k vizinhos, limiar, minimo);
        2. gera N grafos aleatorios com os MESMOS graus de cada deputado e os
           mesmos pesos, por trocas de pontas de arestas (a-b, c-d viram
           a-d, c-b; cada aresta nova herda o peso da antiga);
        3. roda o mesmo algoritmo da opcao (j) (Kruskal e cortes, tamanho
           minimo 10) no grafo real e nos aleatorios, para k = 2 a K_MAXIMO
           blocos, e mede a modularidade;
        4. z(k) = (Q real - media dos aleatorios) / desvio dos aleatorios.
    O numero de blocos sugerido e o k de maior z: a regra e fixa e vale
    para qualquer ano; o valor sai de cada ano pelo mesmo procedimento.

    Execucao, a partir da raiz do projeto (cada ano leva cerca de 1 minuto):
        python pipeline/modelo_nulo.py
        ANOS_NULO=2024 AMOSTRAS_NULO=100 python pipeline/modelo_nulo.py

    Grava dados/processado/modelo_nulo-{ano}.json e imprime uma tabela.

Historico de alteracoes:
    28/11/2026 - Isabela - Criacao.
"""

import json
import os
import random
import statistics
import sys

import pandas as pd

from utils import RAIZ
from estabilidade import grafo_do_ano, TAMANHO_MINIMO

sys.path.insert(0, os.path.join(RAIZ, "grafos", "negocio"))
from grafo import GrafoPonderadoND  # noqa: E402
import blocos  # noqa: E402

ANOS = [int(a) for a in os.environ.get("ANOS_NULO", "2023,2024,2025,2026").split(",")]
AMOSTRAS = int(os.environ.get("AMOSTRAS_NULO", "100"))
K_MAXIMO = 6
TROCAS_POR_ARESTA = 10


# GRAFO ALEATORIO COM OS MESMOS GRAUS
def grafo_aleatorio(grafo, sorteio):
    """
    Copia do grafo com as arestas embaralhadas por trocas de pontas, sem
    laco nem aresta repetida. Os graus de todos os vertices e o conjunto de
    pesos ficam exatamente os mesmos; so muda quem liga com quem.
    """
    arestas = [[v, w, p] for (v, w, p) in grafo.arestas()]
    existentes = {frozenset((v, w)) for v, w, _p in arestas}
    m = len(arestas)
    for _ in range(TROCAS_POR_ARESTA * m):
        i, j = sorteio.randrange(m), sorteio.randrange(m)
        a, b, pab = arestas[i]
        c, d, pcd = arestas[j]
        if sorteio.random() < 0.5:
            c, d = d, c
        if len({a, b, c, d}) < 4:
            continue
        nova1, nova2 = frozenset((a, d)), frozenset((c, b))
        if nova1 in existentes or nova2 in existentes:
            continue
        existentes -= {frozenset((a, b)), frozenset((c, d))}
        existentes |= {nova1, nova2}
        arestas[i] = [a, d, pab]
        arestas[j] = [c, b, pcd]

    aleatorio = GrafoPonderadoND(grafo.n)
    for v, w, p in arestas:
        aleatorio.insereA(v, w, p)
    return aleatorio


# MODULARIDADE DOS BLOCOS PARA CADA k
def modularidade_por_k(grafo):
    """{k: modularidade dos k blocos da opcao (j)}, para k de 2 a K_MAXIMO."""
    resultado = {}
    for k in range(2, K_MAXIMO + 1):
        res = blocos.detectar_blocos(grafo, k, TAMANHO_MINIMO)
        if res["significativos"] < k:
            break                     # nao ha corte valido para chegar a k
        resultado[k] = blocos.modularidade(grafo, res["blocos"])
    return resultado


def analisar_ano(ano):
    processado = RAIZ / "dados" / "processado"
    votos = pd.read_csv(processado / f"votos-{ano}-merito.csv")
    deputados = pd.read_csv(processado / f"deputados-{ano}.csv")
    _ids, g, _fora = grafo_do_ano(votos, deputados)

    real = modularidade_por_k(g)
    sorteio = random.Random(ano)      # semente fixa: o resultado se repete
    nulos = {k: [] for k in real}
    for _ in range(AMOSTRAS):
        q = modularidade_por_k(grafo_aleatorio(g, sorteio))
        for k in real:
            if k in q:
                nulos[k].append(q[k])

    linhas = []
    for k, q_real in real.items():
        amostra = nulos[k]
        media = statistics.mean(amostra)
        desvio = statistics.stdev(amostra)
        acima = sum(1 for q in amostra if q >= q_real)
        linhas.append({"k": k, "q_real": q_real, "q_nulo_media": media,
                       "q_nulo_desvio": desvio, "z": (q_real - media) / desvio,
                       "p": (acima + 1) / (len(amostra) + 1), "amostras": len(amostra)})
    melhor = max(linhas, key=lambda l: l["z"])["k"]
    return {"ano": ano, "amostras": AMOSTRAS, "k": linhas, "k_sugerido": melhor}


def main():
    for ano in ANOS:
        r = analisar_ano(ano)
        with open(RAIZ / "dados" / "processado" / f"modelo_nulo-{ano}.json", "w",
                  encoding="utf-8") as arq:
            json.dump(r, arq, ensure_ascii=False, indent=2)
        print(f"\n## {ano} ({r['amostras']} grafos aleatorios) -> k sugerido: {r['k_sugerido']}\n")
        print("| k | Q real | Q aleatorio (media ± desvio) | z | p |")
        print("|---|---|---|---|---|")
        for l in r["k"]:
            print(f"| {l['k']} | {l['q_real']:.3f} | {l['q_nulo_media']:.3f} ± "
                  f"{l['q_nulo_desvio']:.3f} | {l['z']:.1f} | {l['p']:.3f} |")


if __name__ == "__main__":
    main()
