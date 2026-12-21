"""Embeddings dos trechos com cache em parquet (RF03)."""

import functools
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from projeto_b import config
from projeto_b.fatiamento import Trecho
from projeto_b.modelos import MODELOS, ModeloEmb

VERSAO_FORMATO = 1
CHAVE = b"projeto_b.identidade"  # metadado do parquet com a identidade de codificação (JSON)
BLOCO = 2048  # textos codificados entre dois checkpoints do cache
ESQUEMA = pa.schema(
    [("trecho_id", pa.string()), ("sha1", pa.string()), ("vetor", pa.list_(pa.float32()))]
)


class CacheIncompativel(Exception):
    pass


@functools.cache
def _modelo(slug: str):
    # Ponto de injeção dos testes: objeto com .encode(textos, batch_size, normalize_embeddings).
    from sentence_transformers import SentenceTransformer  # import pesado (torch) só ao codificar

    m = MODELOS[slug]
    st = SentenceTransformer(m.hf_id, revision=m.revisao, device="cpu")
    st.max_seq_length = m.max_tokens
    return st


@functools.cache
def _tokenizador(slug: str):
    # Ponto de injeção dos testes: só o tokenizer na revisão fixada, sem carregar os pesos.
    from transformers import AutoTokenizer

    m = MODELOS[slug]
    return AutoTokenizer.from_pretrained(m.hf_id, revision=m.revisao)


def relatorio_truncamento(slug: str, trechos: list[Trecho]) -> dict:
    """Trechos acima do limite de tokens do modelo; grava results/truncamento_<slug>.csv."""
    m = MODELOS[slug]
    textos = [m.prefixo_trecho + t.texto for t in trechos]
    # Conta o que o modelo vê: prefixo + texto com os tokens especiais, que max_seq_length inclui.
    tamanhos = [len(ids) for ids in _tokenizador(slug)(textos, verbose=False)["input_ids"]]
    acima = sum(n > m.max_tokens for n in tamanhos)
    relatorio = {
        "modelo": slug,
        "trechos": len(tamanhos),
        "acima_limite": acima,
        "percentual": round(100 * acima / len(tamanhos), 1),
        "maximo_tokens": max(tamanhos),
        "limite_tokens": m.max_tokens,
    }
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    destino = config.RESULTS_DIR / f"truncamento_{slug}.csv"
    pd.DataFrame([relatorio]).to_csv(destino, index=False, lineterminator="\n")
    return relatorio


def _identidade(m: ModeloEmb) -> dict:
    return {
        "versao_formato": VERSAO_FORMATO,
        "modelo_id": m.hf_id,
        "revisao": m.revisao,
        "dim": m.dim,
        "parametros": {
            "prefixo_consulta": m.prefixo_consulta,
            "prefixo_trecho": m.prefixo_trecho,
            "normalizar": True,
            "max_tokens": m.max_tokens,
        },
    }


def codificar_consulta(slug: str, texto: str) -> np.ndarray:
    m = MODELOS[slug]
    return _modelo(slug).encode([m.prefixo_consulta + texto], normalize_embeddings=True)[0]


def _ler_cache(cache: Path, slug: str, identidade: dict) -> dict[str, np.ndarray]:
    regenerar = f"rode `python -m projeto_b embeddar --modelo {slug} --regenerar`"
    bruto = (pq.read_schema(cache).metadata or {}).get(CHAVE)
    achada = json.loads(bruto) if bruto else None
    if achada != identidade:
        raise CacheIncompativel(
            f"cache {cache} sem identidade ou incompatível com {slug!r} "
            f"(gravada: {achada}; atual: {identidade}); {regenerar}"
        )
    df = pq.read_table(cache).to_pandas()
    if any(len(v) != identidade["dim"] for v in df.vetor):
        raise CacheIncompativel(
            f"cache {cache} tem vetores fora da dimensão {identidade['dim']}; {regenerar}"
        )
    return dict(zip(df.sha1, df.vetor, strict=True))


def _linhas(trechos: list[Trecho], sha1s: list[str], vetores: dict) -> pd.DataFrame:
    linhas = [(t.id, s, vetores[s]) for t, s in zip(trechos, sha1s, strict=True) if s in vetores]
    return pd.DataFrame(linhas, columns=["trecho_id", "sha1", "vetor"])


def _gravar(cache: Path, identidade: dict, df: pd.DataFrame) -> None:
    # Escreve ao lado e troca com os.replace: uma falha antes da troca preserva o arquivo anterior.
    cache.parent.mkdir(parents=True, exist_ok=True)
    esquema = ESQUEMA.with_metadata({CHAVE: json.dumps(identidade)})
    tmp = cache.with_name(cache.name + ".tmp")
    try:
        pq.write_table(pa.Table.from_pandas(df, schema=esquema, preserve_index=False), tmp)
        os.replace(tmp, cache)
    finally:
        tmp.unlink(missing_ok=True)


def gerar(
    slug: str,
    trechos: list[Trecho],
    cache: Path,
    regenerar: bool = False,
    batch_size: int = 32,
) -> pd.DataFrame:
    """Vetores dos trechos (trecho_id, sha1, vetor), reutilizando o parquet `cache` por sha1.

    O cache só é reutilizado com a mesma identidade de codificação; `regenerar` começa um cache
    novo sem ler o antigo. Cada bloco codificado é gravado, então uma execução interrompida é
    retomada sem `regenerar` e codifica só o que falta.
    """
    m = MODELOS[slug]
    identidade = _identidade(m)
    sha1s = [hashlib.sha1(t.texto.encode("utf-8")).hexdigest() for t in trechos]
    vetores = {} if regenerar or not cache.exists() else _ler_cache(cache, slug, identidade)
    relatorio_truncamento(slug, trechos)
    textos = dict(zip(sha1s, (t.texto for t in trechos), strict=True))
    pendentes = [s for s in textos if s not in vetores]
    print(f"{slug}: {len(trechos)} trechos, {len(pendentes)} textos a codificar", flush=True)

    inicio = time.perf_counter()
    for i in range(0, len(pendentes), BLOCO):
        bloco = pendentes[i : i + BLOCO]
        saida = _modelo(slug).encode(
            [m.prefixo_trecho + textos[s] for s in bloco],
            batch_size=batch_size,
            normalize_embeddings=True,
        )
        vetores.update(zip(bloco, np.asarray(saida, dtype=np.float32), strict=True))
        _gravar(cache, identidade, _linhas(trechos, sha1s, vetores))
        feitos = i + len(bloco)
        taxa = feitos / (time.perf_counter() - inicio)
        print(f"{slug}: {feitos}/{len(pendentes)} codificados ({taxa:.1f} textos/s)", flush=True)

    df = _linhas(trechos, sha1s, vetores)
    if not pendentes:
        _gravar(cache, identidade, df)  # alinha o arquivo aos trechos atuais (um por trecho)
    return df
