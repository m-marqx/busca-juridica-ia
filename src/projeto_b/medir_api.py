"""Latência de GET /buscar medida por HTTP (RNF02), separada da medição interna de `avaliar`."""

import os
from time import perf_counter

import httpx
import pandas as pd
from pydantic import BaseModel, FiniteFloat, ValidationError

from projeto_b import avaliacao, config, dados, modelos

LOCAIS = [m.slug for m in modelos.MODELOS.values() if m.provedor == "local"]
MODO, K = "densa", 10
AQUECIMENTO, CONSULTAS = 10, 150
TIMEOUT = 60  # o primeiro aquecimento pode esperar a carga do modelo
META_P95_MS = 500
COLUNAS = ["modo", "modelo", "n", "p50_ms", "p95_ms"]


class MedicaoInvalida(Exception):
    """Rodada sem validade; a mensagem nunca contém o texto da consulta."""


# Repete o contrato de api.py: importar aquele módulo montaria a aplicação.
class _Resultado(BaseModel):
    posicao: int
    documento_id: str
    numacordao: str | None
    anoacordao: int | None
    area: str | None
    tema: str | None
    subtema: str | None
    enunciado: str
    score: FiniteFloat


class _Resposta(BaseModel):
    consulta: str
    modo: str
    modelo: str | None
    k: int
    latencia_ms: FiniteFloat
    resultados: list[_Resultado]


def _consultas() -> list[str]:
    raw = config.DATA_DIR / "raw"
    try:
        textos = dados.ler_consultas(raw).texto.dropna().str.strip()
    except FileNotFoundError:
        raise MedicaoInvalida(f"{raw / 'query.csv'} não existe: rode ingerir antes") from None
    textos = [t for t in textos if t]
    if len(textos) != CONSULTAS:
        raise MedicaoInvalida(f"query.csv tem {len(textos)} consultas com texto, não {CONSULTAS}")
    return textos


def _problema(resposta: httpx.Response, pedido: dict) -> str | None:
    # Corpo e valores ficam fora do motivo: os dois podem repetir a consulta.
    if resposta.status_code != 200:
        return f"HTTP {resposta.status_code}"
    try:
        corpo = _Resposta.model_validate_json(resposta.content, strict=True)
    except ValidationError:
        return "corpo fora do formato esperado"
    recebido = {"q": corpo.consulta, "modo": corpo.modo, "modelo": corpo.modelo, "k": corpo.k}
    if diferentes := [campo for campo in pedido if recebido[campo] != pedido[campo]]:
        return f"resposta de outro pedido ({', '.join(diferentes)})"
    if not 1 <= len(corpo.resultados) <= K:
        return f"{len(corpo.resultados)} resultados, esperados de 1 a {K}"
    if [r.posicao for r in corpo.resultados] != list(range(1, len(corpo.resultados) + 1)):
        return "posições fora de sequência"
    return None


def _serie(cliente: httpx.Client, modelo: str, fase: str, consultas: list[str]) -> list[float]:
    tempos = []
    for i, consulta in enumerate(consultas, 1):
        pedido = {"q": consulta, "modo": MODO, "modelo": modelo, "k": K}
        try:
            inicio = perf_counter()
            resposta = cliente.get("/buscar", params=pedido)  # já lê o corpo inteiro
            tempos.append((perf_counter() - inicio) * 1000)
            problema = _problema(resposta, pedido)
        except httpx.HTTPError as e:
            problema = type(e).__name__  # só o tipo: a exceção do httpx guarda a requisição
        if problema:
            raise MedicaoInvalida(
                f"{modelo}: requisição {i} de {len(consultas)} ({fase}): {problema}"
            )
    return tempos


def _gravar(linha: dict[str, str]) -> None:
    destino = config.pasta_resultados() / "latencia_api.csv"
    tabela = pd.DataFrame([linha], columns=COLUNAS)
    if destino.exists():
        anterior = pd.read_csv(destino, dtype=str)  # texto: a linha do outro modelo não muda
        outras = (anterior.modo != linha["modo"]) | (anterior.modelo != linha["modelo"])
        tabela = pd.concat([anterior[outras], tabela]).sort_values(["modo", "modelo"])
    # Escreve ao lado e troca com os.replace: uma falha preserva a medição anterior.
    tmp = destino.with_name(destino.name + ".tmp")
    try:
        tabela.to_csv(tmp, index=False, lineterminator="\n")
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)


def medir(url: str, modelo: str = "bge-m3") -> None:
    consultas = _consultas()
    try:
        cliente = httpx.Client(base_url=url, timeout=TIMEOUT)
    except httpx.InvalidURL as e:
        raise MedicaoInvalida(f"--url inválida: {e}") from None
    with cliente:
        _serie(cliente, modelo, "aquecimento", consultas[:AQUECIMENTO])
        tempos = _serie(cliente, modelo, "medição", consultas)
    resumo = avaliacao.latencia(tempos)
    n, p50, p95 = resumo["n"], f"{resumo['p50_ms']:.2f}", f"{resumo['p95_ms']:.2f}"
    _gravar({"modo": MODO, "modelo": modelo, "n": str(n), "p50_ms": p50, "p95_ms": p95})
    # A meta usa o valor arredondado, para o veredito nunca contradizer o número publicado.
    meta = "atingida" if float(p95) < META_P95_MS else "não atingida"
    print(f"medir-api: {MODO}/{modelo}, n={n}: p50 {p50} ms, p95 {p95} ms")
    print(f"medir-api: meta de p95 < {META_P95_MS} ms (RNF02) {meta}")
