"""Métricas de RI, latência e recall do HNSW sobre os rankings da busca (RF09)."""

import csv
import functools
import hashlib
import inspect
import io
import json
import math
import os
import random
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

import ir_measures
import numpy as np
import pandas as pd
from ir_measures import RR, Judged, P, R, nDCG
from sqlalchemy import Connection, text

from projeto_b import bm25, busca, config, db, embeddings, jina, rerank
from projeto_b.modelos import EF_SEARCH, MODELOS, modelo_id
from projeto_b.modelos import tabela as tabela_emb

AQUECIMENTO = 10  # consultas descartadas antes de medir cada configuração
EF_GRADE = (40, 100, 200, 400)  # valores de ef_search medidos, em ordem crescente (RF09.3)
RECALL_ALVO = 0.95
SEM_ARTIGO = "results/artigo.csv não encontrado; comparacao.md só com as linhas do projeto"
SEMENTE = 42  # sorteio das consultas da revisão manual
AMOSTRA = {"G1": 7, "G2": 7, "G3": 6}  # consultas sorteadas por grupo
GRUPOS = ("G1", "G2", "G3")
# Os dois lados da comparação de `avaliar --rerank` (RF15), como (modo, modelo).
SEM_RERANK, COM_RERANK = ("hibrida", "e5-base"), ("hibrida+rerank", "e5-base")
COLUNAS_REVISAO = [
    "revisao_id",
    "consulta_id",
    "grupo",
    "posicao",
    "documento_id",
    "enunciado",
    "nota_manual",
]

# Relevante = nota ≥ 1 (spec: nota > 0); nDCG com ganho linear igual à nota (trec_eval).
MEDIDAS = {
    "P@10": P(rel=1) @ 10,
    "R@10": R(rel=1) @ 10,
    "MRR@10": RR(rel=1) @ 10,
    "nDCG@10": nDCG @ 10,
    # Qualquer nota conta, 0 inclusive; com menos de 10 resultados, divide pelos retornados.
    "Judged@10": Judged @ 10,
}


class RecallInvalido(Exception):
    """A medição do HNSW não vale: um plano não é o esperado ou a grade está incompleta (RF09.4)."""


class RevisaoInvalida(Exception):
    """A revisão manual não pode ser criada, ou o CSV anotado não pode ser lido com segurança."""


class RerankInvalido(Exception):
    """A híbrida com e sem rerank não pode ser comparada grupo a grupo nas mesmas consultas."""


class Revisao(NamedTuple):
    pasta: Path
    manifesto: dict
    csv_novo: str | None  # None: o CSV já existe e nunca é regravado, para não perder notas
    aviso: str  # só contagens e percentual (AD-007)


def sem_relevantes(qrels: pd.DataFrame, consultas: Iterable[str]) -> list[str]:
    # Inclui consultas ausentes do gabarito; a ordem de entrada é preservada.
    com = set(qrels.consulta_id[qrels.nota > 0])
    return [c for c in consultas if c not in com]


def metricas(rankings: dict[str, list], qrels: pd.DataFrame) -> dict[str, float]:
    """rankings: consulta_id -> lista na ordem da busca; cada item tem .documento_id."""
    gabarito: dict[str, dict[str, int]] = {}
    for q in qrels.itertuples():
        gabarito.setdefault(q.consulta_id, {})[q.documento_id] = int(q.nota)
    # Score de avaliação = -posição, com posição = índice + 1 na lista: o avaliador não reordena
    # empates e o score publicado pela busca fica intocado (AD-008.3).
    run = {
        c: {r.documento_id: -float(i) for i, r in enumerate(lista, 1)}
        for c, lista in rankings.items()
        if lista  # Judged divide por zero em lista vazia; sem ela no run, vale 0 na média abaixo
    }
    nomes = {str(m): nome for nome, m in MEDIDAS.items()}
    valores = {
        (nomes[str(m.measure)], m.query_id): m.value
        for m in ir_measures.iter_calc(list(MEDIDAS.values()), gabarito, run)
    }
    # A média é feita aqui, sobre as consultas de rankings: o ir_measures omite as que não estão
    # no gabarito e preenche com 0 as que só estão no gabarito.
    excluidas = set(sem_relevantes(qrels, rankings))
    resultado = {}
    for nome in MEDIDAS:
        # Sem relevante julgado: fora de R@10 (AC4); nas demais vale 0 (spec não define).
        consultas = [c for c in rankings if nome != "R@10" or c not in excluidas]
        soma = sum(valores.get((nome, c), 0.0) for c in consultas)
        resultado[nome] = 100 * soma / len(consultas) if consultas else math.nan
    return resultado


def latencia(tempos_ms: Sequence[float]) -> dict[str, float]:
    """n, p50 e p95 com interpolação linear entre os dois tempos vizinhos."""
    p50, p95 = np.percentile(tempos_ms, [50, 95], method="linear")
    return {"n": len(tempos_ms), "p50_ms": p50, "p95_ms": p95}


def recall(aprox: Sequence[str], exata: Sequence[str]) -> Fraction:
    """Parte do top exato que a busca aproximada achou.

    O divisor é o tamanho do top exato, menor que n num corpus pequeno. Se a aproximada devolver
    menos trechos, os que faltam contam como perdidos.
    """
    return Fraction(len(set(aprox) & set(exata)), len(exata))


def escolher_ef_search(recall_medio: Mapping[int, float]) -> tuple[int, bool]:
    """Menor ef_search com recall médio >= 0,95 e True; se nenhum atinge, o maior (400) e False.

    Recebe a média sem arredondar de cada valor da grade; faltando algum, não há escolha.
    """
    if faltam := set(EF_GRADE) - set(recall_medio):
        raise RecallInvalido(
            f"medição do HNSW cancelada, grade incompleta: faltam os ef_search {sorted(faltam)}"
        )
    for ef in EF_GRADE:
        if recall_medio[ef] >= RECALL_ALVO:
            return ef, True
    return EF_GRADE[-1], False


def conferir_plano(plano: dict, modelo: str, ef_search: int | None) -> None:
    """RecallInvalido se o plano não lê a tabela do modelo só pelo caminho esperado.

    Busca exata (`ef_search` None): só Seq Scan, paralelo ou não. Aproximada: só Index Scan pelo
    HNSW do modelo.
    """
    tabela = tabela_emb(modelo)
    if ef_search is None:
        busca_, esperado = "busca exata", ("Seq Scan", None)
    else:
        busca_, esperado = f"ef_search={ef_search}", ("Index Scan", f"{tabela}_hnsw")
    nos, acessos = [plano], []
    while nos:
        no = nos.pop()
        nos += no.get("Plans", [])
        if no.get("Relation Name") == tabela:
            acessos.append((no["Node Type"], no.get("Index Name")))
    if acessos != [esperado]:
        raise RecallInvalido(
            f"medição do HNSW cancelada, plano inesperado em {tabela} ({busca_}): "
            f"esperado {esperado}, obtido {acessos}"
        )


def _grade(conn: Connection, slugs: Iterable[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Configurações (modo, modelo) da grade base e um aviso por modelo que não pode ser usado."""
    configs, avisos = [("lexical", "-"), ("bm25", "-")], []
    for slug in dict.fromkeys(slugs):
        motivo = db.motivo_indisponivel(conn, slug)
        if not motivo and MODELOS[slug].provedor == "jina":
            try:
                jina.codificar([], "retrieval.query")  # sem textos, só confere a chave
            except RuntimeError as e:
                motivo = f"modelo {slug!r}: {e}"
        if motivo:
            avisos.append(f"pulado: {motivo}")
        else:
            configs += [("densa", slug), ("hibrida", slug)]
    return configs, avisos


def _buscador(conn: Connection, modo: str, modelo: str) -> Callable[[str], list[busca.Resultado]]:
    """Consulta -> top 10, pelas mesmas funções da API (AD-004)."""
    if modo == "lexical":
        return lambda consulta: busca.lexical(conn, consulta, k=10)
    if modo == "bm25":
        docs = pd.read_sql(text("SELECT id, enunciado, excerto FROM documento"), conn)
        indice = bm25.construir(docs, config.DATA_DIR / "cache" / "bm25")
        return lambda consulta: indice.buscar(consulta, k=10)
    if modo == "densa":
        return lambda consulta: busca.densa(conn, consulta, modelo, k=10)
    if modo == "hibrida":
        return lambda consulta: busca.hibrida(conn, consulta, modelo, k=10)
    if modo == "hibrida+rerank":
        return lambda consulta: busca.hibrida(conn, consulta, modelo, k=10, rerank=True)
    raise ValueError(f"modo desconhecido: {modo!r}")


def _medir(
    buscar: Callable[[str], list],
    consultas: Sequence,
    relogio: Callable[[], float],
    conferir: Callable[[str], None] = lambda texto: None,
    aquecimento: int = AQUECIMENTO,
) -> tuple[dict[str, list], list[float]]:
    """Rankings por consulta e tempo de cada busca em ms, numa só passada após o aquecimento.

    `conferir` roda depois de cada busca medida, fora do tempo.
    """
    for consulta in consultas[:aquecimento]:
        buscar(consulta.texto)
    rankings, tempos_ms = {}, []
    for consulta in consultas:
        inicio = relogio()
        rankings[consulta.id] = buscar(consulta.texto)
        tempos_ms.append((relogio() - inicio) * 1000)
        conferir(consulta.texto)
    return rankings, tempos_ms


def _medir_hnsw(
    conn: Connection, slugs: Sequence[str], consultas: Sequence, relogio: Callable[[], float]
) -> list[dict]:
    """Linhas de hnsw_recall.csv, sem arredondar: uma por modelo e ef_search.

    O tempo é o de `busca.densa_trechos`, sem a codificação da consulta. O aquecimento é uma
    passada inteira: com 10 consultas, a primeira configuração de cada modelo pagava a leitura do
    índice em disco, e o ef_search 40 parecia o mais lento da grade. A referência exata não
    depende do ef_search: roda uma vez por modelo, e o p95 dela se repete nas linhas do modelo.
    """
    vetores = {
        slug: {c.texto: embeddings.codificar_consulta(slug, c.texto) for c in consultas}
        for slug in slugs
    }

    def argumentos(slug: str, ef: int | None, texto: str) -> tuple:
        return conn, vetores[slug][texto], slug, busca.N_TRECHOS, ef is None, ef  # None: exata

    def buscar(slug: str, ef: int | None, texto: str) -> list[str]:
        return busca.densa_trechos(*argumentos(slug, ef, texto))

    def conferir(slug: str, ef: int | None, texto: str) -> None:
        conferir_plano(busca.plano_trechos(*argumentos(slug, ef, texto)), slug, ef)

    # O plano depende dos ajustes, do LIMIT e das estatísticas, não do vetor: uma consulta por
    # configuração já barra a rodada antes de medir. As estatísticas e o índice podem mudar durante
    # a medição, então o plano de cada consulta medida também é conferido, em poucos ms.
    for slug in slugs:
        for ef in (None, *EF_GRADE):
            conferir(slug, ef, consultas[0].texto)
    linhas = []
    for slug in slugs:
        medidas = {}
        for ef in (None, *EF_GRADE):
            print(f"avaliar: hnsw {slug} {'exata' if ef is None else f'ef_search={ef}'}")
            medidas[ef] = _medir(
                functools.partial(buscar, slug, ef),
                consultas,
                relogio,
                functools.partial(conferir, slug, ef),
                aquecimento=len(consultas),
            )
        exatos, tempos_exata = medidas.pop(None)
        for ef, (aproximados, tempos_indice) in medidas.items():
            recalls = [recall(aproximados[c.id], exatos[c.id]) for c in consultas]
            linhas.append(
                {
                    "modelo": slug,
                    "ef_search": ef,
                    # Média exata em frações: somar floats poderia pôr 0,95 abaixo do alvo.
                    "recall_medio": float(sum(recalls) / len(recalls)),
                    "recall_min": float(min(recalls)),
                    "p95_ms_indice": latencia(tempos_indice)["p95_ms"],
                    "p95_ms_exata": latencia(tempos_exata)["p95_ms"],
                }
            )
    return linhas


def _ler_artigo() -> pd.DataFrame | None:
    """Números do artigo (results/artigo.csv) como texto, sem arredondar; None se não existe."""
    colunas = ["metodo", "grupo", "metrica", "valor"]
    try:
        return pd.read_csv(
            config.RESULTS_DIR / "artigo.csv", usecols=colunas, dtype=str, keep_default_na=False
        )
    except FileNotFoundError:
        return None


def _comparacao(tabela: pd.DataFrame, artigo: pd.DataFrame | None) -> str:
    """comparacao.md: nDCG@10 por grupo, com as nossas linhas seguidas das do artigo."""
    linhas: dict[tuple[str, str, str], dict[str, str]] = {}  # (origem, método, modelo) -> grupos
    for modo, modelo, grupo, v in zip(
        tabela.modo, tabela.modelo, tabela.grupo, tabela["nDCG@10"], strict=True
    ):
        linhas.setdefault(("projeto", modo, modelo), {})[grupo] = f"{v:.1f}"
    notas = ["Valores de nDCG@10 × 100 (de 0 a 100), média das consultas de cada grupo."]
    if artigo is None:
        notas.append(f"Aviso: {SEM_ARTIGO}.")
    else:
        for r in artigo[artigo.metrica == "nDCG@10"].itertuples():
            linhas.setdefault(("artigo", r.metodo, "-"), {})[r.grupo] = r.valor
        notas.append(
            "Linhas `artigo`: JurisTCU, [arXiv:2503.08379v2](https://arxiv.org/abs/2503.08379v2), "
            "Tabelas 5 (G1), 6 (G2) e 7 (G3)."
        )
    if "jina" in set(tabela.modelo):  # AD-010
        notas.append(
            f"Modelo `jina`: vetores do `{modelo_id('jina')}` reduzidos a "
            f"{MODELOS['jina'].dim} dimensões."
        )
    grupos = sorted({g for valores in linhas.values() for g in valores})
    celulas = [["origem", "método", "modelo", *grupos], ["---"] * 3 + ["---:"] * len(grupos)]
    celulas += [[*chave, *(v.get(g, "") for g in grupos)] for chave, v in linhas.items()]
    corpo = "\n".join(f"| {' | '.join(c)} |" for c in celulas)
    return "\n\n".join(["# nDCG@10 por grupo: projeto e artigo", *notas, corpo]) + "\n"


def _preparar_rerank(configs: Sequence[tuple[str, str]], consultas: Sequence) -> None:
    """Falha antes de medir se a comparação não puder ser feita; deixa o cross-encoder carregado."""
    if SEM_RERANK not in configs:
        raise RerankInvalido(
            "--rerank exige o modelo e5-base na rodada: inclua-o em --modelos e confira se está "
            "ingerido no banco"
        )
    if faltam := [g for g in GRUPOS if g not in {c.grupo for c in consultas}]:
        raise RerankInvalido(f"--rerank: nenhuma consulta no banco para {', '.join(faltam)}")
    rerank._modelo()


def _latencia_por_grupo(medidas: Mapping[tuple, tuple], consultas: Sequence) -> pd.DataFrame:
    """latencia_por_grupo.csv: os mesmos tempos de latencia.csv, separados por grupo."""
    linhas = []
    for modo, modelo in (SEM_RERANK, COM_RERANK):
        rankings, tempos_ms = medidas[modo, modelo]
        if list(rankings) != [c.id for c in consultas]:
            raise RerankInvalido(
                f"--rerank: {modo} {modelo} não foi medido nas mesmas consultas da rodada; "
                "nada foi gravado"
            )
        for grupo in GRUPOS:
            do_grupo = [t for c, t in zip(consultas, tempos_ms, strict=True) if c.grupo == grupo]
            linhas.append({"modo": modo, "modelo": modelo, "grupo": grupo} | latencia(do_grupo))
    return pd.DataFrame(linhas).round(2)


def _secao_rerank(tabela: pd.DataFrame, por_grupo: pd.DataFrame) -> str:
    """Seção de comparacao.md com as diferenças por grupo, com o sinal."""
    chave = ["modo", "modelo", "grupo"]
    ndcg = tabela.set_index(chave)["nDCG@10"]
    p95 = por_grupo.set_index(chave)["p95_ms"]

    # Entre os valores já arredondados: é a conta que o leitor refaz com os arquivos publicados.
    def diferenca(valores: pd.Series, grupo: str) -> float:
        return valores[*COM_RERANK, grupo] - valores[*SEM_RERANK, grupo]

    linhas = [f"| {g} | {diferenca(ndcg, g):+.1f} | {diferenca(p95, g):+.2f} |\n" for g in GRUPOS]
    return (
        "\n## Efeito do rerank por grupo\n\n"
        "Híbrida com rerank menos híbrida sem rerank, com o mesmo modelo e as mesmas consultas. "
        "No nDCG@10 × 100, positivo é ganho e negativo é perda; no p95, positivo é busca mais "
        "lenta e negativo é mais rápida.\n\n"
        "Diferenças entre os valores arredondados de `metricas.csv` e entre os p95 de cada modo em "
        "`latencia_por_grupo.csv`.\n\n"
        "Os números são do `e5-base`. O padrão da API é outro: a busca densa com `bge-m3`, sem "
        "rerank.\n\n"
        "| grupo | diferença de nDCG@10 | diferença de p95 (ms) |\n| --- | ---: | ---: |\n"
    ) + "".join(linhas)


def _pior_par(rankings: dict[tuple, dict[str, list]], julgados: set[tuple]) -> tuple[str, str]:
    """Par (modo, modelo) de menor Judged@10 médio; empate pela ordem alfabética do par."""

    def judged(par: tuple) -> Fraction:  # exata: em float, médias iguais poderiam diferir
        return sum(
            Fraction(sum((c, r.documento_id) in julgados for r in lista), len(lista))
            for c, lista in rankings[par].items()
            if lista
        ) / Fraction(len(rankings[par]))

    return min(rankings, key=lambda par: (judged(par), par))


def _hash_json(conteudo) -> str:
    canonico = json.dumps(conteudo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode()).hexdigest()


def _hash_tabela(conn: Connection, sql: str) -> str:
    return _hash_json(sorted([*linha] for linha in conn.execute(text(sql))))


def _parametros(conn: Connection, modo: str, modelo: str) -> dict:
    """Configuração de busca do par, sem nada dos outros modelos avaliados."""

    def padroes(funcao: Callable) -> dict:  # _buscador só informa k, igual ao padrão
        parametros = inspect.signature(funcao).parameters.values()
        # Ficam fora: mudariam o revisao_id e soltariam as notas já preenchidas.
        return {
            p.name: p.default
            for p in parametros
            if p.default is not p.empty and p.name not in ("dispositivo", "filtros", "rerank")
        }

    if modo == "lexical":
        return padroes(busca.lexical)
    if modo == "bm25":
        return padroes(bm25.BM25Ref.buscar) | {
            "pontuacao": bm25.PONTUACAO,
            "tokenizacao": {"forma_unicode": bm25.FORMA_UNICODE, **bm25.TOKENIZACAO},
        }
    parametros = padroes(busca.densa) | {
        "ef_search": EF_SEARCH[modelo],
        "trechos": _hash_tabela(conn, "SELECT id, texto FROM trecho"),
    }
    if modo == "hibrida":
        parametros |= padroes(busca.hibrida)
    return parametros


def _ler_notas(caminho: Path, itens: list[dict]) -> dict[tuple[str, str], int]:
    """(consulta_id, documento_id) -> nota das linhas preenchidas; RevisaoInvalida se algo não bate.

    Aceita o que o Excel grava: separador ";" ou ",", com ou sem BOM, e nota como "2,0" ou "2.0".
    """
    try:
        # As colunas conferidas são ASCII: um arquivo salvo em ANSI só estraga o enunciado, que
        # não é lido daqui.
        conteudo = caminho.read_text(encoding="utf-8-sig", errors="replace")
    except PermissionError as e:
        raise RevisaoInvalida(f"{caminho}: sem acesso; feche o arquivo no Excel") from e
    separador = ";" if ";" in conteudo.partition("\n")[0] else ","
    leitor = csv.reader(io.StringIO(conteudo, newline=""), delimiter=separador)
    if next(leitor, None) != COLUNAS_REVISAO:
        raise RevisaoInvalida(
            f"{caminho}: cabeçalho diferente de {', '.join(COLUNAS_REVISAO)}; "
            "salve como CSV UTF-8, sem mudar as colunas"
        )
    chaves = COLUNAS_REVISAO[:5]
    esperadas = {tuple(str(item[c]) for c in chaves) for item in itens}
    vistas, notas = set(), {}
    for linha in leitor:
        if not any(linha):
            continue
        if len(linha) == len(COLUNAS_REVISAO) - 1:
            linha.append("")  # o Excel pode omitir o separador final quando a nota está vazia
        onde = f"{caminho}, linha {leitor.line_num}"
        chave = tuple(linha[:5])
        if len(linha) != len(COLUNAS_REVISAO) or chave not in esperadas:
            raise RevisaoInvalida(f"{onde}: não corresponde a um item do manifesto")
        if chave in vistas:
            raise RevisaoInvalida(f"{onde}: item duplicado")
        vistas.add(chave)
        nota = linha[6].strip()
        if not nota:
            continue
        if not re.fullmatch(r"[0-3]([.,]0+)?", nota):
            raise RevisaoInvalida(f"{onde}: nota {nota!r} inválida; use 0, 1, 2, 3 ou deixe vazia")
        notas[chave[1], chave[4]] = int(nota[0])
    if faltam := len(esperadas) - len(vistas):
        raise RevisaoInvalida(f"{caminho}: faltam {faltam} itens do manifesto")
    return notas


def _preparar_revisao(
    conn: Connection, rankings: dict[tuple, dict[str, list]], consultas: Sequence, qrels
) -> Revisao:
    """Revisão manual do par com menor Judged@10, criada ou retomada; não grava nada.

    `revisao_id` depende só do par escolhido, e não dos outros avaliados na mesma rodada: incluir
    um modelo que não mude o par conserva as notas.
    """
    julgados = set(zip(qrels.consulta_id, qrels.documento_id, strict=True))
    modo, modelo = _pior_par(rankings, julgados)
    sorteio, amostra = random.Random(SEMENTE), []
    for grupo, n in AMOSTRA.items():
        ids = sorted(c.id for c in consultas if c.grupo == grupo)
        if len(ids) < n:
            raise RevisaoInvalida(f"revisão: {grupo} tem {len(ids)} consultas, precisa de {n}")
        amostra += [{"consulta_id": id_, "grupo": grupo} for id_ in sorteio.sample(ids, n)]
    textos = {c.id: c.texto for c in consultas}
    for a in amostra:
        a["texto"] = textos[a["consulta_id"]]  # o CSV não tem a pergunta: quem anota a lê aqui
        lista = rankings[modo, modelo][a["consulta_id"]]
        a["ranking"] = [r.documento_id for r in lista[:10]]
    manifesto = {
        "modo": modo,
        "modelo": modelo,
        "identidade_modelo": None if modelo == "-" else embeddings.identidade_atual(modelo),
        "parametros": _parametros(conn, modo, modelo),
        "corpus": {
            "documentos": _hash_tabela(conn, "SELECT id, enunciado, excerto FROM documento"),
            "consultas": _hash_tabela(conn, "SELECT id, grupo, texto FROM consulta"),
        },
        "qrels": _hash_tabela(conn, "SELECT consulta_id, documento_id, nota FROM qrel"),
        "semente": SEMENTE,
        "amostra": amostra,
    }
    # Prefixo "r": um id só de dígitos, ou como 12e45, viraria número no Excel.
    revisao_id = "r" + _hash_json(manifesto)[:16]
    manifesto = {"revisao_id": revisao_id} | manifesto

    enunciados = dict(conn.execute(text("SELECT id, enunciado FROM documento")).all())
    itens = [
        {
            "revisao_id": revisao_id,
            "consulta_id": a["consulta_id"],
            "grupo": a["grupo"],
            "posicao": posicao,
            "documento_id": doc,
            "enunciado": enunciados[doc],
            "nota_manual": "",
        }
        for a in amostra
        for posicao, doc in enumerate(a["ranking"], 1)
        if (a["consulta_id"], doc) not in julgados
    ]
    pasta = config.DATA_DIR / "revisoes" / "julgados" / revisao_id
    caminho = pasta / "revisao_julgados.csv"
    if caminho.exists():
        csv_novo, notas = None, _ler_notas(caminho, itens)
    else:
        # ";" e BOM: é o que o Excel em português abre em colunas e com os acentos certos.
        csv_novo = "\ufeff" + pd.DataFrame(itens, columns=COLUNAS_REVISAO).to_csv(
            sep=";", index=False, lineterminator="\n"
        )
        notas = {}
    com_itens = {i["consulta_id"] for i in itens}
    pendentes = {
        i["consulta_id"] for i in itens if (i["consulta_id"], i["documento_id"]) not in notas
    }
    percentual = (
        f"{100 * sum(n > 0 for n in notas.values()) / len(notas):.1f}%" if notas else "indefinido"
    )
    aviso = (
        f"revisao {revisao_id} ({modo} {modelo}): consultas sorteadas: {len(amostra)}; "
        f"consultas com itens: {len(com_itens)}; "
        f"consultas avaliadas (sem item pendente): {len(com_itens - pendentes)}; "
        f"itens pendentes: {len(itens) - len(notas)}; itens avaliados: {len(notas)}; "
        f"notas positivas: {percentual}"
    )
    return Revisao(pasta, manifesto, csv_novo, aviso)


def _gravar_revisao(revisao: Revisao) -> None:
    revisao.pasta.mkdir(parents=True, exist_ok=True)
    manifesto = json.dumps(revisao.manifesto, ensure_ascii=False, indent=2) + "\n"
    (revisao.pasta / "manifesto.json").write_text(manifesto, encoding="utf-8", newline="\n")
    caminho = revisao.pasta / "revisao_julgados.csv"
    if revisao.csv_novo is not None:
        # Troca atômica: um CSV pela metade seria recusado nas execuções seguintes.
        parcial = caminho.with_suffix(".part")
        parcial.write_text(revisao.csv_novo, encoding="utf-8", newline="\n")
        os.replace(parcial, caminho)
    print(f"avaliar: {revisao.aviso}\navaliar: preencha nota_manual (0 a 3) em {caminho}")


def avaliar(
    configs: Sequence[tuple[str, str]] | None = None,
    modelos: Iterable[str] | None = None,
    hnsw: bool = False,
    relogio: Callable[[], float] = time.perf_counter,
    revisao: bool = False,
    rerank: bool = False,
) -> pd.DataFrame:
    """Roda as consultas do gabarito com k=10 e grava os relatórios em data/resultados/.

    Cada config é (modo, modelo); lexical e bm25 usam modelo "-". Sem `configs`, roda a grade base:
    lexical, bm25 e, para cada um de `modelos` (padrão: todos os registrados), densa e híbrida.
    Modelo sem carga completa e compatível é pulado e vai para avisos.txt. Os arquivos só são
    escritos depois de tudo calculado: uma falha no meio preserva os da execução anterior.
    comparacao.md junta o nosso nDCG@10 ao de results/artigo.csv; sem esse arquivo, sai só com as
    nossas linhas e um aviso.

    Com `hnsw`, mede antes o recall do índice de cada modelo da grade contra a busca exata, grava
    hnsw_recall.csv e imprime o ef_search escolhido por modelo. A grade base continua com o
    `modelos.EF_SEARCH` atual, que não é alterado. RecallInvalido se a medição não vale.

    Com `revisao`, cria ou retoma em data/revisoes/julgados/ a revisão manual do par com menor
    Judged@10 e põe as contagens em avisos.txt. RevisaoInvalida, sem gravar nada, se o CSV anotado
    tem duplicatas, notas inválidas ou linhas que não batem com a revisão.

    Com `rerank`, mede também a híbrida com rerank do e5-base, depois da grade base, grava
    latencia_por_grupo.csv e acrescenta a comparacao.md as diferenças por grupo. O par da revisão
    manual continua saindo só da grade base. RerankInvalido ou RerankIndisponivel, antes de medir,
    se faltar o e5-base, um grupo ou o cross-encoder; RerankInvalido, sem gravar nada, se os dois
    modos não tiverem as mesmas consultas.
    """
    artigo = _ler_artigo()  # antes de medir: um arquivo inválido falha cedo
    eng = db.engine()
    try:
        with eng.connect() as conn:
            avisos = []
            if configs is None:
                configs, avisos = _grade(conn, MODELOS if modelos is None else modelos)
            if artigo is None:
                avisos.append(SEM_ARTIGO)
            for aviso in avisos:
                print(f"avaliar: {aviso}")
            consultas = conn.execute(
                text("SELECT id, grupo, texto FROM consulta ORDER BY grupo, id")
            ).all()
            qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
            if rerank:
                _preparar_rerank(configs, consultas)
                configs = [*configs, COM_RERANK]
            recalls, escolhas = [], {}  # escolhas: modelo -> (ef_search, atingiu o alvo)
            if hnsw:  # antes da grade base: um plano errado falha cedo
                slugs = list(dict.fromkeys(modelo for _, modelo in configs if modelo != "-"))
                if not slugs:
                    raise RecallInvalido("nenhum modelo disponível para medir o recall do HNSW")
                conn.rollback()  # encerra as leituras acima: cada busca medida abre a sua transação
                recalls = _medir_hnsw(conn, slugs, consultas, relogio)
                for slug in slugs:
                    medias = {
                        r["ef_search"]: r["recall_medio"] for r in recalls if r["modelo"] == slug
                    }
                    escolhas[slug] = escolher_ef_search(medias)
            medidas = {}  # config -> (rankings, tempos_ms), sem arredondar
            for modo, modelo in configs:
                print(f"avaliar: {modo} {modelo} ({len(consultas)} consultas)")
                buscar = _buscador(conn, modo, modelo)
                medidas[modo, modelo] = _medir(buscar, consultas, relogio)
            if rerank:
                por_grupo = _latencia_por_grupo(medidas, consultas)
            revisado = None
            if revisao:
                rankings_por_par = {
                    par: rankings for par, (rankings, _) in medidas.items() if par != COM_RERANK
                }
                revisado = _preparar_revisao(conn, rankings_por_par, consultas, qrels)
    finally:
        eng.dispose()

    linhas, latencias = [], []
    for (modo, modelo), (rankings, tempos_ms) in medidas.items():
        par = {"modo": modo, "modelo": modelo}
        for grupo in sorted({c.grupo for c in consultas}):
            ids = [c.id for c in consultas if c.grupo == grupo]
            valores = metricas({id_: rankings[id_] for id_ in ids}, qrels)
            linhas.append(
                par
                | {"grupo": grupo, "n_consultas": len(ids)}
                | {m: round(v, 1) for m, v in valores.items()}
            )
        latencias.append(par | latencia(tempos_ms))
    tabela = pd.DataFrame(linhas, columns=["modo", "modelo", "grupo", "n_consultas", *MEDIDAS])
    grupo_de = {c.id: c.grupo for c in consultas}
    avisos = [f"{c}\t{grupo_de[c]}" for c in sem_relevantes(qrels, grupo_de)] + avisos
    avisos += [
        f"hnsw: modelo {slug!r}: nenhum ef_search atingiu recall médio de {RECALL_ALVO}; usar {ef}"
        for slug, (ef, atingiu) in escolhas.items()
        if not atingiu
    ]
    if revisado:
        avisos.append(revisado.aviso)

    saidas = {
        # Média sem consulta elegível (NaN) vira célula vazia; separador decimal ".".
        "metricas.csv": tabela.to_csv(index=False, lineterminator="\n"),
        "latencia.csv": pd.DataFrame(latencias).round(2).to_csv(index=False, lineterminator="\n"),
        "comparacao.md": _comparacao(tabela, artigo),
        "avisos.txt": "".join(f"{aviso}\n" for aviso in avisos),
    }
    if rerank:
        saidas["latencia_por_grupo.csv"] = por_grupo.to_csv(index=False, lineterminator="\n")
        saidas["comparacao.md"] += _secao_rerank(tabela, por_grupo)
    if hnsw:
        # 6 casas: com 150 consultas e 300 trechos, o menor passo da média é 0,000022.
        casas = {"recall_medio": 6, "recall_min": 6, "p95_ms_indice": 2, "p95_ms_exata": 2}
        saidas["hnsw_recall.csv"] = (
            pd.DataFrame(recalls).round(casas).to_csv(index=False, lineterminator="\n")
        )
    if revisado:
        _gravar_revisao(revisado)
    pasta = config.pasta_resultados()
    for nome, conteudo in saidas.items():
        (pasta / nome).write_text(conteudo, encoding="utf-8", newline="\n")
    for slug, (ef, _) in escolhas.items():
        print(f"avaliar: ef_search escolhido para {slug}: {ef} (em uso: {EF_SEARCH[slug]})")
    return tabela
