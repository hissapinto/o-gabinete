"""
O Gabinete - Mapa de Similaridade Politica entre Deputados Federais
Arquivo: pipeline/figuras_estabilidade.py

Integrantes:
    Caio Ariel Cardoso Saraiva  - RA 10439611
    Isabela Hissa Pinto         - RA 10441873
    Kaique Barros Paiva         - RA 10441787

Sintese:
    Figuras da analise de estabilidade dos blocos entre anos, a partir de
    dados/processado/estabilidade.json (gravado por pipeline/estabilidade.py):
        - fig_fluxo_blocos.png: deputados que ficam ou mudam de bloco de um
          ano para o outro, com o que aconteceu em cada passagem;
        - fig_partidos_no_governo.png: porcentagem de cada partido no bloco
          do Governo, com o partido do proprio ano;
        - fig_alinhamento_anos.png: alinhamento de cada deputado com a
          orientacao do Governo, por bloco e ano;
        - fig_alinhamento_oposicao.png: o mesmo, com a orientacao da Oposicao;
        - fig_grafos_por_ano.png: o grafo de cada ano colorido pelo bloco,
          com o layout do pipeline/layout.py, dois anos por linha;
        - fig_grafos_partidos_por_ano.png: os mesmos grafos coloridos pelo
          partido, com as cores do website (web/frontend/css/estilo.css);
        - fig_concordancia_anos.png: distribuicao da concordancia de todos os
          pares de deputados de cada ano (2x2), com a media e o limiar de 75%;
        - tabelas_anos.md: Tabela I (metricas do grafo de cada ano) e
          Tabela II (blocos de cada ano), prontas para o artigo, tambem
          gravadas em tabela_metricas.csv e tabela_blocos.csv e desenhadas
          em tabela_metricas.png e tabela_blocos.png (linhas alternadas
          branca e azul-claro, cabecalho no azul dos grafos).

    Fica fora da carga e do CI: depende do matplotlib, que esta no
    requirements-notebook.txt e nao no requirements.txt.

    Execucao, a partir da raiz do projeto:
        python pipeline/figuras_estabilidade.py [pasta de saida]
    A pasta padrao e dados/processado/figuras/ (fora do git).

Historico de alteracoes:
    27/11/2026 - Kaique - Criacao.
    28/11/2026 - Isabela - Grafos por ano em duas linhas (2x2) e figura do
                 alinhamento com a orientacao da Oposicao.
    28/11/2026 - Isabela - Tabelas I e II do artigo geradas a partir do
                 estabilidade.json, tambem como imagens com linhas alternadas.
    28/11/2026 - Isabela - Histograma da concordancia entre pares por ano.
    28/11/2026 - Isabela - Fundo cinza-claro em todas as figuras e tabelas.
    28/11/2026 - Isabela - Nos maiores nos grafos e versao colorida por partido.
"""

import collections
import csv
import functools
import json
import re
import unicodedata
import sys

import networkx as nx
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from utils import RAIZ  # noqa: E402
from layout import calcular_layout  # noqa: E402
from similaridade import matriz_de_votos, concordancia  # noqa: E402

AZUL, LARANJA, VERDE, VERDE_TXT = "#2a78d6", "#eb6834", "#1baf7a", "#0f7a55"
LIMIAR = 75  # concordancia minima para virar aresta (o mesmo do gerar_grafo.py)
AZUL_CLARO = "#dbe8f8"  # o AZUL dos grafos misturado com branco, para o fundo das linhas da tabela
TXT, TXT2, GRADE = "#0b0b0b", "#52514e", "#dcdbd6"
FUNDO = "#f4f4f2"  # cinza bem claro: delimita as figuras e tabelas na pagina branca
COR = {"Governo": AZUL, "Oposição": LARANJA, "Terceiro": VERDE}
ORDEM = ["Governo", "Terceiro", "Oposição"]
NOMES = {"Governo": "Bloco do Governo", "Terceiro": "3º bloco", "Oposição": "Bloco da Oposição"}
PARTIDOS_DESTAQUE = {"MDB": "#8c6d31", "REPUBLICANOS": "#5a7d2a", "PSD": "#2f9e8f", "UNIÃO": "#d9467a",
                     "PP": "#7a5195", "PODE": "#e0a100", "PL": LARANJA}
NOME_PARTIDO = {"REPUBLICANOS": "Republicanos", "UNIÃO": "União", "PODE": "Podemos"}

plt.rcParams.update({
    "font.family": "Arial", "font.size": 9, "axes.edgecolor": GRADE, "axes.labelcolor": TXT2,
    "xtick.color": TXT2, "ytick.color": TXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.facecolor": FUNDO, "axes.facecolor": FUNDO, "savefig.dpi": 300,
})


def salvar(fig, pasta, nome):
    fig.tight_layout()
    fig.savefig(pasta / nome, bbox_inches="tight")
    plt.close(fig)


def no_bloco(ano, bloco, campo=None):
    deps = [d for d in ano["deputados"].values() if d["bloco"] == bloco]
    return deps if campo is None else [d[campo] for d in deps if d[campo] is not None]


def rotulo_terceiro(ano):
    """'PSOL' ou os dois partidos mais frequentes do 3o bloco ('PL + NOVO')."""
    cont = collections.Counter(d["partido"] for d in no_bloco(ano, "Terceiro"))
    if not cont:
        return ""
    if cont.most_common(1)[0][0] == "PSOL":
        return "PSOL"
    return " + ".join(p for p, _ in cont.most_common(2))


def resumo_passagem(antes, depois):
    """Frase sobre a maior mudanca de bloco entre dois anos, com os partidos de quem mudou."""
    mudaram = collections.defaultdict(list)
    for i, d in antes["deputados"].items():
        novo = depois["deputados"].get(i)
        if novo and d["bloco"] != novo["bloco"] and d["bloco"] in COR and novo["bloco"] in COR:
            mudaram[(d["bloco"], novo["bloco"])].append(novo["partido"])
    if not mudaram:
        return "ninguém mudou de bloco"
    (a, b), partidos = max(mudaram.items(), key=lambda par: len(par[1]))
    principais = ", ".join(NOME_PARTIDO.get(p, p) for p, _ in collections.Counter(partidos).most_common(3))
    curto = {"Governo": "Governo", "Oposição": "Oposição", "Terceiro": "3º bloco"}
    return f"{len(partidos)} deputados: {curto[a]} → {curto[b]}\n(mais de {principais})"


def fig_fluxo(r, pasta):
    anos = r["anos"]
    fig, ax = plt.subplots(figsize=(7.4, 4.9))
    ax.grid(False)
    ax.axis("off")
    larg, esp = 0.13, 26
    pos = {}
    for k, ano in enumerate(anos):
        tam = collections.Counter()
        for b in ano["blocos"]:
            tam[b["nome"]] += b["tamanho"]
        y = 0
        for bloco in ORDEM:
            pos[(k, bloco)] = [y, y]  # cursor de saida, cursor de entrada
            if tam[bloco]:
                ax.add_patch(plt.Rectangle((k - larg / 2, y), larg, tam[bloco], color=COR[bloco], lw=0, zorder=3))
                ax.text(k, y + tam[bloco] / 2, str(tam[bloco]), ha="center", va="center", color="white",
                        fontsize=8, fontweight="bold", zorder=4)
            if bloco == "Terceiro" and tam[bloco]:
                ax.text(k, y + tam[bloco] + 3, rotulo_terceiro(ano), ha="center", va="top", color=VERDE_TXT,
                        fontsize=7, fontweight="bold", zorder=4)
            y += tam[bloco] + esp
            if k == 0:
                ax.text(-larg / 2 - 0.05, pos[(k, bloco)][0] + tam[bloco] / 2,
                        NOMES[bloco].replace(" da ", " da\n").replace(" do ", " do\n"), ha="right", va="center",
                        color=VERDE_TXT if bloco == "Terceiro" else COR[bloco], fontsize=8.5, fontweight="bold")
        ax.text(k, -40, str(ano["ano"]), ha="center", va="center", color=TXT, fontsize=10, fontweight="bold")

    for k, p in enumerate(r["passagens"]):
        ax.text(k + 0.5, -40, f"{100 * p['mesmo_bloco'] / p['em_comum']:.0f}% ficaram\nno mesmo bloco",
                ha="center", va="center", color=TXT2, fontsize=7.5)
        fluxos = {(a, b): v for a, b, v in p["fluxos"]}
        for a in ORDEM:
            for b in ORDEM:
                v = fluxos.get((a, b), 0)
                if not v:
                    continue
                y0, y1 = pos[(k, a)][0], pos[(k + 1, b)][1]
                pos[(k, a)][0] += v
                pos[(k + 1, b)][1] += v
                x0, x1 = k + larg / 2, k + 1 - larg / 2
                xm = (x0 + x1) / 2
                verts = [(x0, y0), (xm, y0), (xm, y1), (x1, y1), (x1, y1 + v), (xm, y1 + v), (xm, y0 + v),
                         (x0, y0 + v), (x0, y0)]
                codes = [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO,
                         MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.CLOSEPOLY]
                mudou = a != b
                ax.add_patch(PathPatch(MPath(verts, codes), facecolor=COR[a], alpha=0.75 if mudou else 0.16,
                                       lw=0, zorder=2 if mudou else 1))
                if mudou and v >= 10:
                    ax.text(x0 + 0.2, y0 + v / 2 + v * 0.25 * (1 if y1 > y0 else -1), str(v), ha="center",
                            va="center", fontsize=7.5, fontweight="bold", color=COR[a], zorder=5,
                            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=COR[a], lw=0.6))
        ax.text(k + 0.5, 625, resumo_passagem(anos[k], anos[k + 1]),
                ha="center", va="top", fontsize=7.2, color=TXT, linespacing=1.35)
    ax.text((len(anos) - 1) / 2, 730,
            "Números nas barras: deputados no bloco naquele ano.  Faixa clara: ficou no mesmo bloco.  "
            "Faixa forte: mudou de bloco (número = deputados).\n"
            "Só entram nas faixas os deputados que estão no grafo dos dois anos.",
            ha="center", va="top", fontsize=6.8, color=TXT2)
    ax.set_xlim(-0.55, len(anos) - 0.65)
    ax.set_ylim(-60, 790)
    ax.invert_yaxis()
    salvar(fig, pasta, "fig_fluxo_blocos.png")


def fig_partidos(r, pasta):
    anos = [a["ano"] for a in r["anos"]]
    pct = {}
    for ano in r["anos"]:
        for partido in PARTIDOS_DESTAQUE:
            deps = [d for d in ano["deputados"].values() if d["partido"] == partido]
            pct[(partido, ano["ano"])] = (100 * sum(d["bloco"] == "Governo" for d in deps) / len(deps)
                                          if deps else np.nan)
    fig, ax = plt.subplots(figsize=(6.3, 3.1))
    ultimo = -99
    for v, partido in sorted((pct[(p, anos[-1])], p) for p in PARTIDOS_DESTAQUE):
        y = max(v, ultimo + 4.2)  # rotulos sem sobrepor
        ultimo = y
        ax.text(anos[-1] + 0.1, y, NOME_PARTIDO.get(partido, partido), va="center", fontsize=7.5,
                color=PARTIDOS_DESTAQUE[partido])
    for partido, cor in PARTIDOS_DESTAQUE.items():
        ax.plot(anos, [pct[(partido, a)] for a in anos], marker="o", ms=3.5, color=cor, lw=1.6)
    ax.set_xticks(anos)
    ax.set_xlim(anos[0] - 0.2, anos[-1] + 0.7)
    ax.set_ylim(0, 102)
    ax.set_ylabel("% dos deputados do partido\nno bloco do Governo")
    ax.grid(axis="x", visible=False)
    salvar(fig, pasta, "fig_partidos_no_governo.png")


def fig_alinhamento(r, pasta, campo="gov"):
    """Alinhamento de cada deputado com a orientacao do Governo (campo="gov") ou da Oposicao (campo="opo")."""
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    rng = np.random.default_rng(7)
    for k, ano in enumerate(r["anos"]):
        for j, bloco in enumerate(["Governo", "Terceiro", "Oposição"]):
            v = np.array(no_bloco(ano, bloco, campo))
            if not len(v):
                continue
            xc = k + (j - 1) * 0.26
            ax.scatter(xc + rng.uniform(-0.09, 0.09, len(v)), v, s=4, color=COR[bloco], alpha=0.45, lw=0)
            ax.hlines(np.median(v), xc - 0.11, xc + 0.11, color=TXT, lw=1.4)
    ax.set_xticks(range(len(r["anos"])), [str(a["ano"]) for a in r["anos"]])
    ax.set_ylim(0, 102)
    ax.tick_params(axis="x", length=0)
    quem = "do Governo" if campo == "gov" else "da Oposição"
    ax.set_ylabel(f"% dos votos iguais à\norientação {quem}")
    ax.grid(axis="x", visible=False)
    # Na figura da Oposicao o bloco do Governo fica embaixo: a legenda vai para cima do grafico
    posicao = dict(loc="lower left") if campo == "gov" else dict(loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ax.legend([Line2D([], [], marker="o", ls="", color=COR[b], ms=5) for b in ["Governo", "Terceiro", "Oposição"]],
              [NOMES[b] for b in ["Governo", "Terceiro", "Oposição"]], fontsize=7.5,
              frameon=False, ncol=3, **posicao)
    salvar(fig, pasta, "fig_alinhamento_anos.png" if campo == "gov" else "fig_alinhamento_oposicao.png")


def cores_dos_partidos():
    """
    Cor de cada partido lida do CSS do website (--partido-pl: #2b85f8; ...),
    para a figura usar as mesmas cores da interface. A chave e o nome da
    variavel sem acento e em minusculas (UNIÃO -> uniao, PCdoB -> pcdob).
    """
    css = (RAIZ / "web" / "frontend" / "css" / "estilo.css").read_text(encoding="utf-8")
    return dict(re.findall(r"--partido-([a-z]+):\s*(#[0-9a-fA-F]{6})", css))


def cor_do_partido(sigla, cores):
    chave = unicodedata.normalize("NFD", sigla).encode("ascii", "ignore").decode().lower()
    return cores.get(chave, cores.get("outro", "#9a9a94"))


@functools.lru_cache(maxsize=None)
def layout_do_ano(caminho, indice):
    """Layout do grafo de um ano, calculado uma vez e reaproveitado pelas duas figuras de grafos."""
    with open(caminho, encoding="utf-8") as f:
        ano = json.load(f)["anos"][indice]
    ids = [int(i) for i in ano["deputados"]]
    partidos = {int(i): d["partido"] for i, d in ano["deputados"].items()}
    arestas = {(a, b): p for a, b, p in ano["lista_arestas"]}
    return calcular_layout(ids, partidos, arestas)


def fig_grafos(r, pasta, por="bloco"):
    """Grafo de cada ano em 2x2, colorido pelo bloco (por="bloco") ou pelo partido (por="partido")."""
    cores_partido = cores_dos_partidos()
    total = collections.Counter()
    for ano in r["anos"]:
        total.update(d["partido"] for d in ano["deputados"].values())
    colunas = 2
    linhas = -(-len(r["anos"]) // colunas)  # divisao arredondada para cima
    fig, eixos = plt.subplots(linhas, colunas, figsize=(3.6 * colunas, 2.6 * linhas))
    eixos = np.atleast_1d(eixos).ravel()
    for ax in eixos[len(r["anos"]):]:
        ax.axis("off")  # sobra quando o numero de anos e impar
    for k, (ax, ano) in enumerate(zip(eixos, r["anos"])):
        ids = [int(i) for i in ano["deputados"]]
        xy = layout_do_ano(str(RAIZ / "dados" / "processado" / "estabilidade.json"), k)
        segs = [((xy[a][0], -xy[a][1]), (xy[b][0], -xy[b][1])) for a, b, _ in ano["lista_arestas"]]
        ax.add_collection(LineCollection(segs, colors="#cfcec9", linewidths=0.25, zorder=1))
        if por == "bloco":
            cores = [COR.get(ano["deputados"][str(i)]["bloco"], "#b9b8b3") for i in ids]
        else:
            cores = [cor_do_partido(ano["deputados"][str(i)]["partido"], cores_partido) for i in ids]
        ax.scatter([xy[i][0] for i in ids], [-xy[i][1] for i in ids], s=7, c=cores,
                   edgecolors=FUNDO, linewidths=0.2, zorder=2)
        ax.set_title(str(ano["ano"]), fontsize=9, color=TXT)
        ax.axis("off")
        ax.set_aspect("equal")
        ax.autoscale()
    if por == "bloco":
        fig.legend([Line2D([], [], marker="o", ls="", color=COR[b], ms=5) for b in ORDEM],
                   [NOMES[b] for b in ORDEM], loc="lower center", ncol=3, frameon=False, fontsize=7.5,
                   bbox_to_anchor=(0.5, -0.02))
        salvar(fig, pasta, "fig_grafos_por_ano.png")
    else:
        # partidos do maior para o menor (somando os quatro anos); NOME_PARTIDO deixa os nomes legiveis
        # partidos sem cor no website (cinza) viram um item so, "Outros", no fim da legenda
        cinza = cor_do_partido("outro", cores_partido)
        siglas = [p for p, _ in total.most_common() if cor_do_partido(p, cores_partido) != cinza]
        nomes = [NOME_PARTIDO.get(p, p) for p in siglas]
        cores_leg = [cor_do_partido(p, cores_partido) for p in siglas]
        if len(siglas) < len(total):
            nomes.append("Outros")
            cores_leg.append(cinza)
        fig.legend([Line2D([], [], marker="o", ls="", color=c, ms=5) for c in cores_leg],
                   nomes, loc="upper center", ncol=7, frameon=False,
                   fontsize=7, bbox_to_anchor=(0.5, 0.0), columnspacing=1.0, handletextpad=0.2)
        salvar(fig, pasta, "fig_grafos_partidos_por_ano.png")


def concordancias_do_ano(ano):
    """
    Concordancia (%) de todos os pares de deputados do ano com pelo menos 30
    votacoes em comum, cada par uma vez. Usa as mesmas funcoes do grafo
    (similaridade.py), entao nao depende do estabilidade.json.
    """
    votos = pd.read_csv(RAIZ / "dados" / "processado" / f"votos-{ano}-merito.csv")
    C = concordancia(matriz_de_votos(votos)).to_numpy(dtype=float)
    acima = C[np.triu_indices_from(C, k=1)]  # triangulo de cima: cada par uma vez, sem a diagonal
    return acima[~np.isnan(acima)]


def fig_concordancia(r, pasta):
    anos = [a["ano"] for a in r["anos"]]
    colunas = 2
    linhas = -(-len(anos) // colunas)
    fig, eixos = plt.subplots(linhas, colunas, figsize=(3.6 * colunas, 2.3 * linhas), sharex=True, sharey=True)
    eixos = np.atleast_1d(eixos).ravel()
    for ax in eixos[len(anos):]:
        ax.axis("off")
    for ax, ano in zip(eixos, anos):
        valores = concordancias_do_ano(ano)
        media_ano = valores.mean()
        ax.hist(valores, bins=np.arange(0, 102, 2), color=AZUL, edgecolor=FUNDO, linewidth=0.5)
        ax.axvline(media_ano, color=TXT, ls="--", lw=1)
        ax.axvline(LIMIAR, color=TXT2, ls=":", lw=1)
        topo = ax.get_ylim()[1]
        ax.text(media_ano - 1.5, topo * 0.97, f"média {br(media_ano, 1, '%')}", ha="right", va="top",
                fontsize=7, color=TXT)
        ax.text(LIMIAR + 1.5, topo * 0.97, f"limiar {LIMIAR}%", ha="left", va="top", fontsize=7, color=TXT2)
        ax.set_title(f"{ano}  ({br(len(valores), 0)} pares)", fontsize=9, color=TXT)
        ax.grid(axis="x", visible=False)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: br(v, 0)))
    for ax in eixos[-colunas:]:
        ax.set_xlabel("Concordância entre o par de deputados (%)")
    for ax in eixos[::colunas]:
        ax.set_ylabel("Pares de deputados")
    ax.set_xlim(10, 102)
    salvar(fig, pasta, "fig_concordancia_anos.png")


def br(valor, casas=1, sufixo=""):
    """Numero no formato do artigo: virgula decimal e ponto nos milhares (2.293; 1,58%)."""
    texto = f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return texto + sufixo


def media(valores):
    valores = [v for v in valores if v is not None]
    return sum(valores) / len(valores) if valores else float("nan")


def tabela_metricas(r):
    """Tabela I: uma linha por metrica, uma coluna por ano."""
    colunas = {}
    for ano in r["anos"]:
        g = nx.Graph()
        g.add_nodes_from(int(i) for i in ano["deputados"])
        g.add_weighted_edges_from(ano["lista_arestas"])
        partido = {int(i): d["partido"] for i, d in ano["deputados"].items()}
        n, m = g.number_of_nodes(), g.number_of_edges()
        graus = [grau for _, grau in g.degree()]
        mesmo = sum(partido[a] == partido[b] for a, b in g.edges())
        colunas[ano["ano"]] = [
            str(ano["votacoes_merito"]),
            f"{n} ({ano['fora_do_grafo']})",
            br(m, 0),
            br(100 * 2 * m / (n * (n - 1)), 2, "%"),
            f"{br(sum(graus) / n, 2)} / {max(graus)}",
            br(100 * mesmo / m, 1, "%"),
            str(nx.number_connected_components(g)),
        ]
    nomes = ["Votações de mérito", "Vértices (fora do grafo)", "Arestas", "Densidade",
             "Grau médio / máximo", "Arestas entre deputados do mesmo partido (%)",
             "Componentes conexas"]
    return "Métrica", nomes, colunas


def tabela_blocos(r):
    """Tabela II: tamanhos, modularidades, alinhamentos e permanencia, por ano."""
    permanencia = {p["para"]: br(100 * p["mesmo_bloco"] / p["em_comum"], 1, "%") for p in r["passagens"]}
    colunas = {}
    for ano in r["anos"]:
        tam = collections.Counter()
        for b in ano["blocos"]:
            tam[b["nome"]] += b["tamanho"]
        colunas[ano["ano"]] = [
            f"{tam['Governo']} / {tam['Oposição']} / {tam['Terceiro']}",
            br(ano["modularidade_blocos"], 3),
            br(ano["modularidade_partidos"], 3),
            br(media(no_bloco(ano, "Governo", "gov")), 1, "%"),
            br(media(no_bloco(ano, "Oposição", "opo")), 1, "%"),
            permanencia.get(ano["ano"], "—"),
        ]
    nomes = ["Blocos (gov. / opos. / 3º)", "Modularidade dos blocos", "Modularidade dos partidos",
             "Bloco gov. com o Governo", "Bloco opos. com a Oposição", "Permanência no mesmo bloco"]
    return "Blocos de votação", nomes, colunas


def desenhar_tabela(canto, nomes, colunas, pasta, arquivo):
    """Desenha a tabela como imagem: cabecalho azul e linhas alternando branco e azul-claro."""
    anos = list(colunas)
    corpo = [[nome] + [colunas[a][k] for a in anos] for k, nome in enumerate(nomes)]
    fig, ax = plt.subplots(figsize=(7.4, 0.3 * (len(nomes) + 1)))
    ax.axis("off")
    tab = ax.table(cellText=corpo, colLabels=[canto] + [str(a) for a in anos], cellLoc="center",
                   colWidths=[0.40] + [0.15] * len(anos), loc="center")
    tab.auto_set_font_size(False)
    tab.set_fontsize(8)
    tab.scale(1, 1.45)
    for (linha, coluna), celula in tab.get_celld().items():
        celula.set_edgecolor("white")
        if linha == 0:
            celula.set_facecolor(AZUL)
            celula.set_text_props(color="white", fontweight="bold")
        else:
            celula.set_facecolor(AZUL_CLARO if linha % 2 == 0 else FUNDO)
            celula.set_text_props(color=TXT)
        if coluna == 0:
            celula.set_text_props(ha="left")
            celula.PAD = 0.03
    salvar(fig, pasta, arquivo)


def gravar_tabelas(r, pasta):
    """Grava as duas tabelas em markdown (tabelas_anos.md) e em CSV, e imprime o markdown."""
    tabelas = [("Tabela I. Métricas dos grafos por ano", tabela_metricas(r), "tabela_metricas.csv"),
               ("Tabela II. Blocos de votação por ano", tabela_blocos(r), "tabela_blocos.csv")]
    texto = []
    for titulo, (canto, nomes, colunas), arquivo in tabelas:
        anos = list(colunas)
        texto += [f"**{titulo}**", "", "| " + " | ".join([canto] + [str(a) for a in anos]) + " |",
                  "|" + "---|" * (len(anos) + 1)]
        linhas = [[nome] + [colunas[a][k] for a in anos] for k, nome in enumerate(nomes)]
        texto += ["| " + " | ".join(linha) + " |" for linha in linhas] + [""]
        with open(pasta / arquivo, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([[canto] + anos] + linhas)
        desenhar_tabela(canto, nomes, colunas, pasta, arquivo.replace(".csv", ".png"))
    (pasta / "tabelas_anos.md").write_text("\n".join(texto), encoding="utf-8")
    print("\n".join(texto))


def main():
    with open(RAIZ / "dados" / "processado" / "estabilidade.json", encoding="utf-8") as f:
        r = json.load(f)
    pasta = RAIZ / "dados" / "processado" / "figuras" if len(sys.argv) < 2 else RAIZ / sys.argv[1]
    pasta.mkdir(parents=True, exist_ok=True)
    fig_fluxo(r, pasta)
    fig_partidos(r, pasta)
    fig_alinhamento(r, pasta)
    fig_alinhamento(r, pasta, campo="opo")
    fig_grafos(r, pasta)
    fig_grafos(r, pasta, por="partido")
    fig_concordancia(r, pasta)
    gravar_tabelas(r, pasta)
    print(f"Figuras gravadas em {pasta}")


if __name__ == "__main__":
    main()
