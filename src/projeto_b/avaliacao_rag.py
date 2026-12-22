"""Métricas das respostas do RAG: precisão das citações e recusa fora do domínio (RF12)."""

from collections.abc import Iterable, Sequence

import pandas as pd

NOTA_MINIMA = 2  # a citação é relevante a partir desta nota; na busca, basta 1


def sem_nota_minima(qrels: pd.DataFrame, consultas: Iterable[str]) -> list[str]:
    # Inclui consultas ausentes do gabarito; a ordem de entrada é preservada.
    com = set(qrels.consulta_id[qrels.nota >= NOTA_MINIMA])
    return [c for c in consultas if c not in com]


def _pct(parte: int, total: int) -> float | None:
    return round(100 * parte / total, 1) if total else None


def precisao_citacoes(respostas: Sequence[dict], qrels: pd.DataFrame) -> dict:
    """Colunas de rag_metricas.csv que saem das respostas, na ordem da spec.

    `respostas` são linhas de rag_respostas.jsonl de uma só execução. Denominador zero dá None.
    """
    gabarito = {(q.consulta_id, q.documento_id): q.nota for q in qrels.itertuples()}
    g3 = [r for r in respostas if r["grupo"] == "G3"]
    fora = [r for r in respostas if r["grupo"] == "fora"]
    # None: documento não julgado para a consulta.
    notas = [gabarito.get((r["consulta_id"], c["documento_id"])) for r in g3 for c in r["citacoes"]]
    relevantes = sum(n is not None and n >= NOTA_MINIMA for n in notas)
    recusas_fora = sum(r["recusou"] for r in fora)
    return {
        "n_g3": len(g3),
        "precisao_citacoes": _pct(relevantes, len(notas)),
        "pct_citacoes_nao_julgadas": _pct(notas.count(None), len(notas)),
        "pct_sem_citacao": _pct(sum(r["sem_citacao"] for r in g3), len(g3)),
        "pct_recusa_g3": _pct(sum(r["recusou"] for r in g3), len(g3)),
        "recusas_fora_dominio": f"{recusas_fora}/{len(fora)}" if fora else None,
        # Recusa sem LLM pode não ter as chaves de tokens.
        "tokens_entrada": sum(r["uso"].get("tokens_entrada", 0) for r in respostas),
        "tokens_saida": sum(r["uso"].get("tokens_saida", 0) for r in respostas),
        "custo_usd": 0,  # o cliente só aceita variantes :free
    }
