"""Registro dos modelos de embedding: única fonte de slugs válidos (AD-003)."""

import os
import re
from typing import NamedTuple


class ModeloEmb(NamedTuple):
    slug: str
    provedor: str
    hf_id: str | None  # None em provedor remoto: ver modelo_id
    revisao: str | None
    prefixo_consulta: str
    prefixo_trecho: str
    dim: int
    max_tokens: int | None


MODELOS: dict[str, ModeloEmb] = {
    "e5-base": ModeloEmb(
        slug="e5-base",
        provedor="local",
        hf_id="intfloat/multilingual-e5-base",
        revisao="d128750597153bb5987e10b1c3493a34e5a4502a",
        prefixo_consulta="query: ",
        prefixo_trecho="passage: ",
        dim=768,
        max_tokens=512,
    ),
    "bge-m3": ModeloEmb(
        slug="bge-m3",
        provedor="local",
        hf_id="BAAI/bge-m3",
        revisao="5617a9f61b028005a4858fdac845db406aefb181",
        prefixo_consulta="",
        prefixo_trecho="",
        dim=1024,
        max_tokens=8192,
    ),
    # A dimensão é fixada aqui e pedida em toda requisição (AD-010); a API da Jina não expõe a
    # revisão dos pesos.
    "jina": ModeloEmb(
        slug="jina",
        provedor="jina",
        hf_id=None,
        revisao=None,
        prefixo_consulta="",
        prefixo_trecho="",
        dim=1024,
        max_tokens=None,
    ),
}

# hnsw.ef_search padrão da busca densa, por modelo: valor escolhido por `avaliar --hnsw` (RF09.4).
EF_SEARCH: dict[str, int] = {"e5-base": 100, "bge-m3": 100, "jina": 100}


def modelo_id(slug: str) -> str:
    """hf_id dos modelos locais; na Jina, o JINA_MODEL do ambiente no momento da chamada."""
    if slug != "jina":
        return MODELOS[slug].hf_id
    modelo = os.environ.get("JINA_MODEL")
    if not modelo:
        raise RuntimeError("JINA_MODEL não definida")
    return modelo


def tabela(slug: str) -> str:
    # O nome volta interpolado no SQL: o slug passa pelo conjunto de caracteres e pelo registro.
    if not re.fullmatch(r"[a-z0-9-]+", slug) or slug not in MODELOS:
        raise KeyError(f"modelo desconhecido: {slug!r}; válidos: {', '.join(sorted(MODELOS))}")
    return "emb_" + slug.replace("-", "_")
