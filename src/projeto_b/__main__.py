"""CLI: python -m projeto_b ingerir | embeddar | avaliar.

Código de saída: 0 ok; 1 erro conhecido (dados inválidos, cache incompatível, DATABASE_URL
ausente, modelo desconhecido), com a mensagem no stderr; 2 uso inválido (argparse).
"""

import argparse
import sys

import pandas as pd

from projeto_b import avaliacao, config, dados, embeddings, ingestao, modelos
from projeto_b.fatiamento import fatiar


def _embeddar(args) -> None:
    # Só CSVs e cache: nada aqui pode exigir DATABASE_URL (Colab/Kaggle).
    raw = config.DATA_DIR / "raw"
    dados.baixar(raw)
    corpus = dados.ler(raw)
    trechos = [
        t
        for d in corpus.docs.itertuples()
        for t in fatiar(d.id, d.enunciado, None if pd.isna(d.excerto) else d.excerto)
    ]
    cache = config.DATA_DIR / "cache" / "emb" / f"{args.modelo}.parquet"
    embeddings.gerar(args.modelo, trechos, cache, args.regenerar, args.batch_size)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m projeto_b")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("ingerir", help="baixa, valida e carrega corpus, trechos e vetores")
    p.add_argument("--modelos", nargs="+", default=["e5-base"])
    p.set_defaults(fn=lambda a: ingestao.ingerir(a.modelos), banco=True)
    p = sub.add_parser("embeddar", help="gera o cache de vetores sem banco")
    p.add_argument("--modelo", default="e5-base")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--regenerar", action="store_true", help="descarta o cache e começa outro")
    p.set_defaults(fn=_embeddar, banco=False)
    p = sub.add_parser("avaliar", help="grava metricas.csv e avisos.txt em results/")
    p.set_defaults(fn=lambda a: avaliacao.avaliar(), banco=True)
    args = parser.parse_args(argv)

    # Configuração conferida antes de baixar ou codificar (horas no corpus real).
    try:
        if args.banco:
            config.database_url()
        for slug in getattr(args, "modelos", None) or [getattr(args, "modelo", "e5-base")]:
            modelos.tabela(slug)
    except (RuntimeError, KeyError) as e:
        print(e.args[0], file=sys.stderr)  # str(KeyError) poria a mensagem entre aspas
        return 1
    try:
        args.fn(args)
    except (dados.DadosInvalidos, embeddings.CacheIncompativel) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
