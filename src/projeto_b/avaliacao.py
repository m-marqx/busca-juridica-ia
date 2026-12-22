"""Métricas de RI e latência sobre os rankings da busca (RF09)."""

import math
import time
from collections.abc import Callable, Iterable, Sequence

import ir_measures
import numpy as np
import pandas as pd
from ir_measures import RR, Judged, P, R, nDCG
from sqlalchemy import Connection, text

from projeto_b import bm25, busca, config, db, jina
from projeto_b.modelos import MODELOS

AQUECIMENTO = 10  # consultas descartadas antes de medir cada configuração

# Relevante = nota ≥ 1 (spec: nota > 0); nDCG com ganho linear igual à nota (trec_eval).
MEDIDAS = {
    "P@10": P(rel=1) @ 10,
    "R@10": R(rel=1) @ 10,
    "MRR@10": RR(rel=1) @ 10,
    "nDCG@10": nDCG @ 10,
    # Qualquer nota conta, 0 inclusive; com menos de 10 resultados, divide pelos retornados.
    "Judged@10": Judged @ 10,
}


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
    raise ValueError(f"modo desconhecido: {modo!r}")


def _medir(
    buscar: Callable[[str], list[busca.Resultado]],
    consultas: Sequence,
    relogio: Callable[[], float],
) -> tuple[dict[str, list[busca.Resultado]], list[float]]:
    """Rankings por consulta e tempo de cada busca em ms, numa só passada após o aquecimento."""
    for consulta in consultas[:AQUECIMENTO]:
        buscar(consulta.texto)
    rankings, tempos_ms = {}, []
    for consulta in consultas:
        inicio = relogio()
        rankings[consulta.id] = buscar(consulta.texto)
        tempos_ms.append((relogio() - inicio) * 1000)
    return rankings, tempos_ms


def avaliar(
    configs: Sequence[tuple[str, str]] | None = None,
    modelos: Iterable[str] | None = None,
    relogio: Callable[[], float] = time.perf_counter,
) -> pd.DataFrame:
    """Roda as consultas do gabarito com k=10 e grava os relatórios em data/resultados/.

    Cada config é (modo, modelo); lexical e bm25 usam modelo "-". Sem `configs`, roda a grade base:
    lexical, bm25 e, para cada um de `modelos` (padrão: todos os registrados), densa e híbrida.
    Modelo sem carga completa e compatível é pulado e vai para avisos.txt. Os arquivos só são
    escritos depois de tudo calculado: uma falha no meio preserva os da execução anterior.
    """
    eng = db.engine()
    try:
        with eng.connect() as conn:
            avisos = []
            if configs is None:
                configs, avisos = _grade(conn, MODELOS if modelos is None else modelos)
            for aviso in avisos:
                print(f"avaliar: {aviso}")
            consultas = conn.execute(
                text("SELECT id, grupo, texto FROM consulta ORDER BY grupo, id")
            ).all()
            qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
            medidas = {}  # config -> (rankings, tempos_ms), sem arredondar
            for modo, modelo in configs:
                print(f"avaliar: {modo} {modelo} ({len(consultas)} consultas)")
                buscar = _buscador(conn, modo, modelo)
                medidas[modo, modelo] = _medir(buscar, consultas, relogio)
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

    saidas = {
        # Média sem consulta elegível (NaN) vira célula vazia; separador decimal ".".
        "metricas.csv": tabela.to_csv(index=False, lineterminator="\n"),
        "latencia.csv": pd.DataFrame(latencias).round(2).to_csv(index=False, lineterminator="\n"),
        "avisos.txt": "".join(f"{aviso}\n" for aviso in avisos),
    }
    pasta = config.pasta_resultados()
    for nome, conteudo in saidas.items():
        (pasta / nome).write_text(conteudo, encoding="utf-8", newline="\n")
    return tabela
