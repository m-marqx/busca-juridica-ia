"""CLI: python -m projeto_b ingerir | embeddar | avaliar | avaliar-rag | conferir | grafico |
medir-api | exportar-demo.

Código de saída: 0 ok; 1 erro conhecido (dados inválidos, cache ou modelo publicado incompatível,
falha da API da Jina, medição do HNSW sem validade, revisão manual inválida, comparação do rerank
impossível, cross-encoder indisponível, LLM indisponível,
respostas do RAG ilegíveis, variável de ambiente ausente, modelo desconhecido, reprodução que não
confere com as referências, medição da API sem validade, exportação da
demonstração que não confere), com a mensagem no stderr; 2 uso inválido (argparse) ou, em
avaliar-rag, limite de uso do LLM atingido.
"""

import argparse
import sys

import pandas as pd

from projeto_b import (
    avaliacao,
    avaliacao_rag,
    conferencia,
    config,
    dados,
    db,
    demo,
    embeddings,
    grafico,
    ingestao,
    jina,
    llm,
    medir_api,
    modelos,
    rerank,
)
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
    if args.comparar_dispositivos:
        embeddings.comparar_dispositivos(args.modelo, trechos, args.batch_size)
        return
    if args.modelo == "jina" and not args.confirmar:
        tokens = jina.estimar(trechos)
        print(
            f"jina: cerca de {tokens} tokens para {len(trechos)} trechos; nada foi gerado. "
            "Para gerar, rode de novo com --confirmar."
        )
        return
    cache = config.DATA_DIR / "cache" / "emb" / f"{args.modelo}.parquet"
    embeddings.gerar(
        args.modelo,
        trechos,
        cache,
        dispositivo=args.dispositivo,
        regenerar=args.regenerar,
        batch_size=args.batch_size,
    )


def _conferir_opcoes(parser: argparse.ArgumentParser, args) -> None:
    """Combinações de `embeddar` que ignorariam em silêncio o que foi pedido (saída 2)."""
    if args.modelo == "jina" and (args.comparar_dispositivos or args.dispositivo != "auto"):
        parser.error("a Jina gera os vetores pela API: não há dispositivo a escolher ou comparar")
    if args.modelo != "jina" and (args.estimar or args.confirmar):
        parser.error("--estimar e --confirmar só valem para --modelo jina")
    if args.comparar_dispositivos and (args.dispositivo != "auto" or args.regenerar):
        parser.error("--comparar-dispositivos não combina com --dispositivo manual nem --regenerar")


def _conferir_modelo(slug: str) -> None:
    modelos.tabela(slug)
    modelos.modelo_id(slug)
    db.validar_dim(modelos.MODELOS[slug].dim)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m projeto_b")
    sub = parser.add_subparsers(dest="comando", required=True)
    dispositivo = {
        "choices": ["auto", "cpu", "cuda"],
        "default": "auto",
        "help": "onde gerar os vetores locais; auto usa a medição gravada ou mede",
    }
    p = sub.add_parser("ingerir", help="baixa, valida e carrega corpus, trechos e vetores")
    p.add_argument(
        "--modelos",
        type=lambda s: s.split(","),
        default="e5-base",
        help="separados por vírgula, como em e5-base,bge-m3",
    )
    p.add_argument("--dispositivo", **dispositivo)
    p.add_argument(
        "--substituir-modelo",
        action="store_true",
        help="refaz a tabela dos modelos pedidos cuja identidade publicada mudou ou é desconhecida",
    )
    p.set_defaults(
        fn=lambda a: ingestao.ingerir(a.modelos, a.dispositivo, a.substituir_modelo), banco=True
    )
    p = embeddar = sub.add_parser("embeddar", help="gera o cache de vetores sem banco")
    p.add_argument("--modelo", default="e5-base")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--dispositivo", **dispositivo)
    p.add_argument(
        "--comparar-dispositivos",
        action="store_true",
        help="só refaz a medição CPU/GPU, sem gerar vetores",
    )
    p.add_argument("--regenerar", action="store_true", help="descarta o cache e começa outro")
    gasto = p.add_mutually_exclusive_group()
    gasto.add_argument(
        "--estimar",
        action="store_true",
        help="jina: só estima os tokens do corpus, por uma amostra (é o padrão sem --confirmar)",
    )
    gasto.add_argument("--confirmar", action="store_true", help="jina: gera, gastando tokens")
    p.set_defaults(fn=_embeddar, banco=False)
    p = sub.add_parser(
        "avaliar",
        help="grava metricas.csv, latencia.csv, comparacao.md e avisos.txt em data/resultados/",
    )
    p.add_argument(
        "--modelos",
        type=lambda s: s.split(","),
        help="separados por vírgula; sem a opção, todos os disponíveis no banco",
    )
    p.add_argument(
        "--hnsw",
        action="store_true",
        help="mede também o recall do HNSW contra a busca exata (hnsw_recall.csv) e escolhe o "
        "ef_search de cada modelo",
    )
    p.add_argument(
        "--revisao",
        action="store_true",
        help="cria ou retoma em data/revisoes/julgados/ a revisão manual dos documentos sem "
        "julgamento e resume as notas em avisos.txt",
    )
    p.add_argument(
        "--rerank",
        action="store_true",
        help="mede também a híbrida do e5-base com rerank por cross-encoder, grava "
        "latencia_por_grupo.csv e põe em comparacao.md as diferenças por grupo",
    )
    p.set_defaults(
        fn=lambda a: avaliacao.avaliar(
            modelos=a.modelos, hnsw=a.hnsw, revisao=a.revisao, rerank=a.rerank
        ),
        banco=True,
    )
    p = sub.add_parser(
        "avaliar-rag",
        help="responde o G3 e as perguntas fora do domínio com o LLM e grava rag_metricas.csv em "
        "data/resultados/; rodar de novo continua de onde parou",
    )
    p.add_argument(
        "--modelo-llm",
        choices=list(llm.VARIAVEIS),
        default="principal",
        help="principal usa OPENROUTER_MODEL; fallback, OPENROUTER_MODEL_FALLBACK",
    )
    p.add_argument(
        "--revisao",
        action="store_true",
        help="cria ou retoma em data/revisoes/rag/ a revisão manual de 30 respostas do G3 e resume "
        "as notas em rag_metricas.csv",
    )
    p.set_defaults(fn=lambda a: avaliacao_rag.avaliar_rag(a.modelo_llm, a.revisao), banco=True)
    p = sub.add_parser(
        "conferir",
        help="compara data/resultados/metricas.csv com as referências publicadas em results/",
    )
    p.set_defaults(fn=lambda a: conferencia.conferir(), banco=False)
    p = sub.add_parser(
        "grafico",
        help="desenha em ndcg10.png o nDCG@10 do G1 de data/resultados/metricas.csv",
    )
    p.set_defaults(fn=lambda a: grafico.gerar(), banco=False)
    p = sub.add_parser(
        "medir-api",
        help="mede p50 e p95 de GET /buscar por HTTP e grava latencia_api.csv em data/resultados/; "
        "a API não informa o dispositivo: para publicar, meça a imagem padrão, de CPU",
    )
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--modelo", choices=medir_api.LOCAIS, default="bge-m3")
    p.set_defaults(fn=lambda a: medir_api.medir(a.url, a.modelo), banco=False)
    p = sub.add_parser(
        "exportar-demo",
        help="grava em data/resultados/juristcu.json os dados da demonstração estática, depois de "
        "conferi-los com results/; exige a carga do bge-m3 e as respostas publicadas do RAG",
    )
    p.set_defaults(fn=lambda a: demo.exportar(), banco=True)
    args = parser.parse_args(argv)
    if args.comando == "embeddar":
        _conferir_opcoes(embeddar, args)

    # Configuração conferida antes de baixar ou codificar (horas no corpus real).
    try:
        if args.banco:
            config.database_url()
        # A avaliação pula com aviso o modelo registrado que não pode usar: só o slug é conferido.
        conferir = modelos.tabela if args.comando == "avaliar" else _conferir_modelo
        for slug in getattr(args, "modelos", None) or [getattr(args, "modelo", "e5-base")]:
            conferir(slug)
        if args.comando == "embeddar" and args.modelo == "jina":
            jina.codificar([], "retrieval.passage")  # sem textos, só confere a chave
    except (RuntimeError, KeyError, ValueError) as e:
        print(e.args[0], file=sys.stderr)  # str(KeyError) poria a mensagem entre aspas
        return 1
    try:
        codigo = args.fn(args)
    except (
        avaliacao.RecallInvalido,
        avaliacao.RerankInvalido,
        avaliacao.RevisaoInvalida,
        avaliacao_rag.AvaliacaoInvalida,
        dados.DadosInvalidos,
        db.ModeloIndisponivel,
        demo.ExportacaoInvalida,
        embeddings.CacheIncompativel,
        jina.ErroJina,
        medir_api.MedicaoInvalida,
        rerank.RerankIndisponivel,
    ) as e:
        print(e, file=sys.stderr)
        return 1
    return codigo if isinstance(codigo, int) else 0  # avaliar devolve a tabela


if __name__ == "__main__":
    sys.exit(main())
