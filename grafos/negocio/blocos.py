"""
O Gabinete - Mapa de Similaridade Politica entre Deputados Federais
Arquivo: grafos/negocio/blocos.py

Integrantes:
    Caio Ariel Cardoso Saraiva  - RA 10439611
    Isabela Hissa Pinto         - RA 10441873
    Kaique Barros Paiva         - RA 10441787

Sintese:
    Solucao do problema (item 1 da parte 3): deteccao de blocos de votacao a
    partir da ARVORE GERADORA MAXIMA do grafo de similaridade.

    1. Algoritmo de Kruskal com conjuntos disjuntos (union-find): as arestas
       sao percorridas da MAIOR para a menor concordancia, e cada aresta que
       liga duas arvores diferentes entra na solucao. Como o grafo e
       desconexo, o resultado e uma floresta geradora maxima, com uma arvore
       por componente conexa.
    2. Agrupamento por corte da arvore (Zahn, 1971): a floresta guarda, para
       cada par de deputados, o caminho de maior afinidade minima entre eles.
       Cortar as arestas mais fracas dessa floresta separa os grupos menos
       ligados entre si. Cada corte so e aceito se os dois lados ficarem com
       pelo menos 'tamanho_minimo' deputados, para nao isolar um deputado
       sozinho (o efeito de encadeamento do agrupamento por ligacao simples).
    3. Avaliacao: para cada bloco sao calculados tamanho, composicao
       partidaria, concordancia media das arestas internas, e para a
       particao toda a modularidade de Newman.

    Nao guarda dados nem imprime nada: recebe um GrafoPonderadoND e devolve
    estruturas simples, que a camada de apresentacao formata.

Historico de alteracoes:
    19/11/2026 - Kaique - Criacao: Kruskal, corte da arvore, resumo dos blocos,
                          modularidade e analise de sensibilidade.
    20/11/2026 - Kaique - Componente ja separada pelos votos conta como bloco
                          mesmo menor que o tamanho minimo, que passa a valer
                          so para os cortes (o PSOL nao vira mais "avulso").
    28/11/2026 - Isabela - detectar_blocos_por_ganho: o numero de blocos sai
                           dos dados, cortando enquanto a modularidade sobe,
                           em vez de ser escolhido por quem chama.
    28/11/2026 - Isabela - detectar_blocos_zahn: criterio de Zahn (1971) das
                           arestas inconsistentes, com parametros fixos, para
                           que o numero de blocos nao dependa do ano.
"""

import re

from filaCircular import FilaCircular

# Rotulo no formato 'Nome (PARTIDO-UF)'; o partido e o trecho antes do hifen.
_PADRAO_PARTIDO = re.compile(r"\(([^()]+)-([A-Z]{2})\)\s*$")


# CONJUNTOS DISJUNTOS (UNION-FIND)
class ConjuntosDisjuntos:
    """
    Particao dos vertices em conjuntos, usada pelo Kruskal para saber, em
    tempo quase constante, se uma aresta fecharia um ciclo.
    Usa compressao de caminho e uniao por tamanho.
    """

    def __init__(self, n):
        self.pai = list(range(n))
        self.tamanho = [1] * n

    def encontrar(self, v):
        """Devolve o representante do conjunto de v."""
        raiz = v
        while self.pai[raiz] != raiz:
            raiz = self.pai[raiz]
        # compressao de caminho: todos no caminho passam a apontar para a raiz
        while self.pai[v] != raiz:
            proximo = self.pai[v]
            self.pai[v] = raiz
            v = proximo
        return raiz

    def unir(self, v, w):
        """Une os conjuntos de v e w. Devolve False se ja estavam juntos."""
        rv, rw = self.encontrar(v), self.encontrar(w)
        if rv == rw:
            return False
        if self.tamanho[rv] < self.tamanho[rw]:
            rv, rw = rw, rv
        self.pai[rw] = rv
        self.tamanho[rv] += self.tamanho[rw]
        return True


# ARVORE GERADORA MAXIMA (KRUSKAL)
def arvore_geradora_maxima(grafo):
    """
    Devolve a floresta geradora maxima como lista de arestas (v, w, peso),
    na ordem em que o Kruskal as aceitou (maior peso primeiro).

    Empates de peso sao resolvidos pelos indices dos vertices, para que o
    resultado seja sempre o mesmo para o mesmo arquivo.
    A floresta tem n - c arestas, sendo c o numero de componentes conexas.
    """
    arestas = sorted(grafo.arestas(), key=lambda a: (-a[2], a[0], a[1]))
    conjuntos = ConjuntosDisjuntos(grafo.n)

    floresta = []
    for (v, w, peso) in arestas:
        if conjuntos.unir(v, w):
            floresta.append((v, w, peso))
            if len(floresta) == grafo.n - 1:
                break  # arvore completa: nenhuma outra aresta pode entrar
    return floresta


def peso_total(arestas):
    """Soma dos pesos de uma lista de arestas (v, w, peso)."""
    return sum(p for (_v, _w, p) in arestas)


# AGRUPAMENTO POR CORTE DA ARVORE
def _adjacencia(n, arestas):
    """Monta conjuntos de vizinhos a partir de uma lista de arestas."""
    adj = [set() for _ in range(n)]
    for (v, w, _p) in arestas:
        adj[v].add(w)
        adj[w].add(v)
    return adj


def _alcancaveis(adj, origem):
    """Vertices alcancaveis a partir de origem (busca em largura com a FilaCircular)."""
    visitados = {origem}
    fila = FilaCircular(len(adj) + 1)
    fila.enqueue(origem)
    while not fila.isEmpty():
        v = fila.dequeue()
        for w in adj[v]:
            if w not in visitados:
                visitados.add(w)
                fila.enqueue(w)
    return visitados


def _componentes(adj):
    """Componentes conexas de uma adjacencia, cada uma em ordem crescente."""
    n = len(adj)
    visto = [False] * n
    componentes = []
    for v in range(n):
        if not visto[v]:
            comp = _alcancaveis(adj, v)
            for x in comp:
                visto[x] = True
            componentes.append(sorted(comp))
    return componentes


def detectar_blocos(grafo, num_blocos=4, tamanho_minimo=10):
    """
    Divide os deputados em blocos de votacao cortando a floresta geradora
    maxima nas arestas mais fracas.

    num_blocos     : quantidade de blocos desejada. As componentes conexas
                     com pelo menos 2 deputados ja contam como blocos: foram
                     os proprios votos que as separaram.
    tamanho_minimo : um corte so vale se os dois lados ficarem com pelo menos
                     essa quantidade de deputados. O minimo vale so para os
                     cortes, para que eles nao isolem um deputado de cada vez.
                     Deputados sem nenhuma aresta sao devolvidos como grupos
                     avulsos e nao contam para num_blocos.

    Devolve um dicionario com:
        'floresta' : arestas da floresta geradora maxima
        'cortes'   : arestas cortadas, da mais fraca para a mais forte
        'blocos'   : lista de grupos (listas de vertices), do maior ao menor;
                     os 'significativos' primeiros sao os blocos de verdade
        'significativos' : quantos grupos contam como bloco
    Se nao houver cortes validos suficientes, 'significativos' fica menor
    que num_blocos; quem chama compara os dois.
    """
    if num_blocos < 1:
        raise ValueError("o numero de blocos deve ser pelo menos 1")
    if tamanho_minimo < 1:
        raise ValueError("o tamanho minimo deve ser pelo menos 1")

    floresta = arvore_geradora_maxima(grafo)
    adj = _adjacencia(grafo.n, floresta)
    # componentes ja separadas contam como bloco (um deputado sozinho, nao);
    # cada corte valido divide um bloco em dois, somando exatamente um
    quantidade = sum(1 for c in _componentes(adj) if len(c) >= 2)

    cortes = []
    # da aresta mais fraca para a mais forte; empate pelos indices
    for (v, w, peso) in sorted(floresta, key=lambda a: (a[2], a[0], a[1])):
        if quantidade >= num_blocos:
            break

        # corta e confere o tamanho dos dois lados
        adj[v].discard(w)
        adj[w].discard(v)
        lado_v = len(_alcancaveis(adj, v))
        lado_w = len(_alcancaveis(adj, w))

        if lado_v >= tamanho_minimo and lado_w >= tamanho_minimo:
            cortes.append((v, w, peso))
            quantidade += 1
        else:
            adj[v].add(w)   # corte recusado: devolve a aresta
            adj[w].add(v)

    blocos = sorted(_componentes(adj), key=lambda b: (-len(b), b[0]))
    return {"floresta": floresta, "cortes": cortes, "blocos": blocos,
            "significativos": quantidade}


def detectar_blocos_por_ganho(grafo, tamanho_minimo=10, ganho_minimo=0.0):
    """
    Variante de detectar_blocos em que o numero de blocos nao e escolhido:
    o corte da floresta continua enquanto melhorar a modularidade.

    Percorre as arestas da floresta geradora maxima da mais fraca para a mais
    forte, como detectar_blocos. Cada corte e testado e so fica se:
        - os dois lados tiverem pelo menos 'tamanho_minimo' deputados; e
        - a modularidade da nova divisao superar a atual em mais que
          'ganho_minimo' (0.0 = qualquer ganho; 0.01 = pelo menos 0,01).
    Um corte que nao melhora e desfeito, e a busca segue para a proxima
    aresta. E um criterio guloso: decide corte a corte, na ordem do peso.

    Devolve o mesmo dicionario de detectar_blocos, mais:
        'modularidades' : a modularidade antes de qualquer corte e depois de
                          cada corte aceito, na ordem.
    """
    if tamanho_minimo < 1:
        raise ValueError("o tamanho minimo deve ser pelo menos 1")

    floresta = arvore_geradora_maxima(grafo)
    adj = _adjacencia(grafo.n, floresta)
    atual = modularidade(grafo, _componentes(adj))
    historico = [atual]

    cortes = []
    for (v, w, peso) in sorted(floresta, key=lambda a: (a[2], a[0], a[1])):
        adj[v].discard(w)
        adj[w].discard(v)
        lado_v = len(_alcancaveis(adj, v))
        lado_w = len(_alcancaveis(adj, w))

        aceito = False
        if lado_v >= tamanho_minimo and lado_w >= tamanho_minimo:
            nova = modularidade(grafo, _componentes(adj))
            if nova - atual > ganho_minimo:
                cortes.append((v, w, peso))
                atual = nova
                historico.append(nova)
                aceito = True

        if not aceito:
            adj[v].add(w)   # corte recusado: devolve a aresta
            adj[w].add(v)

    blocos = sorted(_componentes(adj), key=lambda b: (-len(b), b[0]))
    significativos = sum(1 for b in blocos if len(b) >= 2)
    return {"floresta": floresta, "cortes": cortes, "blocos": blocos,
            "significativos": significativos, "modularidades": historico}


def _pesos_vizinhos(adj_peso, origem, evitar, profundidade):
    """
    Pesos das arestas da floresta a ate 'profundidade' passos de 'origem',
    sem atravessar a aresta origem-evitar (o lado de 'origem' do corte).
    """
    pesos = []
    visitados = {origem, evitar}
    fronteira = [origem]
    for _ in range(profundidade):
        proxima = []
        for x in fronteira:
            for y, p in adj_peso[x].items():
                if y in visitados:
                    continue
                pesos.append(p)
                visitados.add(y)
                proxima.append(y)
        fronteira = proxima
    return pesos


def aresta_inconsistente(peso, vizinhos, desvios=2.0, razao=2.0):
    """
    Criterio de Zahn (1971) aplicado a um lado da aresta, em distancia
    (100 - concordancia), que e o que Zahn usava: a aresta e inconsistente
    se a sua distancia passa da media das vizinhas em mais de 'desvios'
    desvios padrao E e pelo menos 'razao' vezes essa media. Sem vizinhas,
    o lado nao tem como julgar e conta como consistente.
    """
    if not vizinhos:
        return False
    d = 100 - peso
    dist = [100 - p for p in vizinhos]
    media = sum(dist) / len(dist)
    desvio = (sum((x - media) ** 2 for x in dist) / len(dist)) ** 0.5
    return d > media + desvios * desvio and d >= razao * media and d > 0


def detectar_blocos_zahn(grafo, tamanho_minimo=10, profundidade=2, desvios=2.0,
                         razao=2.0, minimo_blocos=1):
    """
    Divide os deputados cortando as arestas INCONSISTENTES da floresta
    geradora maxima (ZAHN, 1971): a ligacao e bem mais fraca que as ligacoes
    vizinhas dos dois lados (ate 'profundidade' passos). O numero de blocos
    nao e escolhido: sai de quantas arestas sao inconsistentes.

    Os parametros sao fixos e valem para qualquer ano (profundidade 2, 2
    desvios padrao e razao 2 sao os valores usados por Zahn). Os cortes
    seguem respeitando 'tamanho_minimo' nos dois lados, da aresta mais fraca
    para a mais forte. Se ao final houver menos de 'minimo_blocos' blocos,
    completa com os cortes validos mais fracos, como detectar_blocos.

    Devolve o mesmo dicionario de detectar_blocos, mais:
        'inconsistentes' : quantas arestas da floresta eram inconsistentes;
        'cortes_zahn'    : quantos cortes vieram do criterio (o resto veio
                           do minimo de blocos).
    """
    if tamanho_minimo < 1:
        raise ValueError("o tamanho minimo deve ser pelo menos 1")

    floresta = arvore_geradora_maxima(grafo)
    adj_peso = [dict() for _ in range(grafo.n)]
    for (v, w, p) in floresta:
        adj_peso[v][w] = p
        adj_peso[w][v] = p

    # o criterio olha a floresta inteira, antes de qualquer corte
    candidatas = []
    for (v, w, p) in floresta:
        lado_v = _pesos_vizinhos(adj_peso, v, w, profundidade)
        lado_w = _pesos_vizinhos(adj_peso, w, v, profundidade)
        julgaveis = [lado for lado in (lado_v, lado_w) if lado]
        if julgaveis and all(aresta_inconsistente(p, lado, desvios, razao) for lado in julgaveis):
            candidatas.append((v, w, p))

    adj = _adjacencia(grafo.n, floresta)
    quantidade = sum(1 for c in _componentes(adj) if len(c) >= 2)
    cortes = []

    def tentar(v, w, p):
        adj[v].discard(w)
        adj[w].discard(v)
        if len(_alcancaveis(adj, v)) >= tamanho_minimo and len(_alcancaveis(adj, w)) >= tamanho_minimo:
            cortes.append((v, w, p))
            return True
        adj[v].add(w)
        adj[w].add(v)
        return False

    for (v, w, p) in sorted(candidatas, key=lambda a: (a[2], a[0], a[1])):
        if tentar(v, w, p):
            quantidade += 1
    cortes_zahn = len(cortes)

    for (v, w, p) in sorted(floresta, key=lambda a: (a[2], a[0], a[1])):
        if quantidade >= minimo_blocos:
            break
        if (v, w, p) not in cortes and tentar(v, w, p):
            quantidade += 1

    blocos = sorted(_componentes(adj), key=lambda b: (-len(b), b[0]))
    return {"floresta": floresta, "cortes": cortes, "blocos": blocos,
            "significativos": quantidade, "inconsistentes": len(candidatas),
            "cortes_zahn": cortes_zahn}


def detectar_blocos_permutacao(grafo, tamanho_minimo=10, minimo_blocos=3, alfa=0.05):
    """
    Divide em pelo menos 'minimo_blocos' blocos, como detectar_blocos, e so
    continua cortando enquanto o proximo corte for estatisticamente melhor
    que um corte qualquer da floresta.

    A cada passo:
        1. o candidato e a aresta mais fraca cujo corte deixa os dois lados
           com pelo menos 'tamanho_minimo' deputados (a ordem de sempre);
        2. calcula-se o ganho de modularidade de TODOS os cortes validos da
           floresta naquele momento: essa e a distribuicao nula, a de um
           corte escolhido sem olhar o peso;
        3. p = fracao dos cortes validos com ganho maior ou igual ao do
           candidato. Se p <= alfa (5%), o corte e aceito; senao, para.
    Enumerar todos os cortes validos, em vez de sortear, deixa o teste
    exato e o resultado igual a cada execucao. Comparar a modularidade com o
    que o acaso daria segue Guimera, Sales-Pardo e Amaral (2004).

    Devolve o mesmo dicionario de detectar_blocos, mais:
        'testes' : uma tupla (peso, ganho, p, aceito) por corte testado alem
                   do minimo, na ordem; o ultimo e o que parou a divisao.
    """
    if tamanho_minimo < 1:
        raise ValueError("o tamanho minimo deve ser pelo menos 1")

    base = detectar_blocos(grafo, minimo_blocos, tamanho_minimo)
    floresta = base["floresta"]
    cortes = list(base["cortes"])
    adj = _adjacencia(grafo.n, floresta)
    for (v, w, _p) in cortes:
        adj[v].discard(w)
        adj[w].discard(v)
    quantidade = base["significativos"]
    testes = []

    def ganho_do_corte(v, w, atual):
        """Ganho de modularidade se cortar v-w, ou None se o corte e invalido."""
        adj[v].discard(w)
        adj[w].discard(v)
        ganho = None
        if len(_alcancaveis(adj, v)) >= tamanho_minimo and len(_alcancaveis(adj, w)) >= tamanho_minimo:
            ganho = modularidade(grafo, _componentes(adj)) - atual
        adj[v].add(w)
        adj[w].add(v)
        return ganho

    ordem = sorted(floresta, key=lambda a: (a[2], a[0], a[1]))
    while True:
        atual = modularidade(grafo, _componentes(adj))
        ganhos = {}
        for (v, w, p) in ordem:
            if w in adj[v]:                      # aresta ainda na floresta
                g = ganho_do_corte(v, w, atual)
                if g is not None:
                    ganhos[(v, w, p)] = g
        if not ganhos:
            break
        candidato = next(a for a in ordem if a in ganhos)   # o mais fraco valido
        ganho = ganhos[candidato]
        p_valor = sum(1 for g in ganhos.values() if g >= ganho) / len(ganhos)
        aceito = p_valor <= alfa
        testes.append((candidato[2], ganho, p_valor, aceito))
        if not aceito:
            break
        v, w, _p = candidato
        adj[v].discard(w)
        adj[w].discard(v)
        cortes.append(candidato)
        quantidade += 1

    blocos = sorted(_componentes(adj), key=lambda b: (-len(b), b[0]))
    return {"floresta": floresta, "cortes": cortes, "blocos": blocos,
            "significativos": quantidade, "testes": testes}


# AVALIACAO DOS BLOCOS
def partido_do_rotulo(rotulo):
    """Extrai o partido de um rotulo 'Nome (PARTIDO-UF)'; '?' se nao houver."""
    achado = _PADRAO_PARTIDO.search(rotulo or "")
    return achado.group(1) if achado else "?"


def blocos_por_partido(grafo):
    """
    Particao de referencia: um bloco por partido, segundo o rotulo. Serve
    para comparar a modularidade dos blocos achados com a dos partidos.
    """
    por_partido = {}
    for v in range(grafo.n):
        por_partido.setdefault(partido_do_rotulo(grafo.rotulo(v)), []).append(v)
    return sorted(por_partido.values(), key=lambda b: (-len(b), b[0]))


def bloco_de_cada_vertice(n, blocos):
    """Vetor com o numero do bloco de cada vertice."""
    indice = [-1] * n
    for b, bloco in enumerate(blocos):
        for v in bloco:
            indice[v] = b
    return indice


def resumo_dos_blocos(grafo, blocos):
    """
    Para cada bloco devolve um dicionario com:
        tamanho, partidos (lista (partido, qtde) do mais ao menos frequente),
        arestas_internas, concordancia_media (das arestas internas, ou None),
        arestas_externas (arestas do grafo original que saem do bloco).
    """
    de_qual = bloco_de_cada_vertice(grafo.n, blocos)
    internas = [0] * len(blocos)
    soma_pesos = [0] * len(blocos)
    externas = [0] * len(blocos)

    for (v, w, p) in grafo.arestas():
        bv, bw = de_qual[v], de_qual[w]
        if bv == bw:
            internas[bv] += 1
            soma_pesos[bv] += p
        else:
            externas[bv] += 1
            externas[bw] += 1

    resumos = []
    for b, bloco in enumerate(blocos):
        contagem = {}
        for v in bloco:
            partido = partido_do_rotulo(grafo.rotulo(v))
            contagem[partido] = contagem.get(partido, 0) + 1
        partidos = sorted(contagem.items(), key=lambda par: (-par[1], par[0]))

        resumos.append({
            "tamanho": len(bloco),
            "partidos": partidos,
            "arestas_internas": internas[b],
            "concordancia_media": soma_pesos[b] / internas[b] if internas[b] else None,
            "arestas_externas": externas[b],
        })
    return resumos


def modularidade(grafo, blocos):
    """
    Modularidade de Newman (sem peso) da particao em blocos:

        Q = soma sobre os blocos de [ L_b / m  -  (D_b / 2m)^2 ]

    L_b e o numero de arestas internas ao bloco b e D_b a soma dos graus dos
    seus vertices. Q perto de 0 indica particao nao melhor que o acaso; acima
    de 0,3 costuma indicar estrutura de grupos clara (NEWMAN, 2006).
    """
    if grafo.m == 0:
        return 0.0

    de_qual = bloco_de_cada_vertice(grafo.n, blocos)
    internas = [0] * len(blocos)
    soma_graus = [0] * len(blocos)

    for v in range(grafo.n):
        soma_graus[de_qual[v]] += grafo.grau(v)
    for (v, w, _p) in grafo.arestas():
        if de_qual[v] == de_qual[w]:
            internas[de_qual[v]] += 1

    m = grafo.m
    return sum(internas[b] / m - (soma_graus[b] / (2 * m)) ** 2
               for b in range(len(blocos)))


def sensibilidade(grafo, lista_num_blocos, lista_tamanho_minimo):
    """
    Roda detectar_blocos para cada combinacao de parametros e devolve uma
    lista de dicionarios com num_blocos pedido, tamanho_minimo, blocos
    obtidos (so os significativos), tamanhos de todos os grupos e
    modularidade. Serve para verificar se a conclusao depende da escolha dos
    parametros.
    """
    linhas = []
    for minimo in lista_tamanho_minimo:
        for k in lista_num_blocos:
            resultado = detectar_blocos(grafo, k, minimo)
            blocos = resultado["blocos"]
            linhas.append({
                "num_blocos": k,
                "tamanho_minimo": minimo,
                "obtidos": resultado["significativos"],
                "tamanhos": [len(b) for b in blocos],
                "modularidade": modularidade(grafo, blocos),
            })
    return linhas
