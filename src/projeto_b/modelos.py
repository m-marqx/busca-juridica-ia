"""Registro dos modelos de embedding: única fonte de slugs válidos (AD-003)."""

import re
from typing import NamedTuple


class ModeloEmb(NamedTuple):
    slug: str
    provedor: str
    hf_id: str
    revisao: str
    prefixo_consulta: str
    prefixo_trecho: str
    dim: int
    max_tokens: int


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
}


def tabela(slug: str) -> str:
    # O nome volta interpolado no SQL: o slug passa pelo conjunto de caracteres e pelo registro.
    if not re.fullmatch(r"[a-z0-9-]+", slug) or slug not in MODELOS:
        raise KeyError(f"modelo desconhecido: {slug!r}; válidos: {', '.join(sorted(MODELOS))}")
    return "emb_" + slug.replace("-", "_")
