"""Exportação da demonstração estática: resultados reais num JSON conferido (feature 06)."""

import json
import os
import subprocess
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from sqlalchemy import Connection, text

from projeto_b import avaliacao, avaliacao_rag, conferencia, config, dados, db, fatiamento, rag
from projeto_b.modelos import MODELOS

ARQUIVO = "juristcu.json"
PUBLICADO = f"web/demo/{ARQUIVO}"  # a cópia é manual (AD-007 e AD-019)
MODELO = "bge-m3"
BUSCAS = {"densa": ("densa", MODELO), "bm25": ("bm25", "-")}  # nome no JSON -> (modo, modelo)
MODELO_LLM = "nvidia/nemotron-3.5-super-vl:free"  # o principal (AD-014)
METRICAS_RAG = [
    "n_g3",
    "precisao_citacoes",
    "pct_citacoes_nao_julgadas",
    "pct_sem_citacao",
    "pct_recusa_g3",
    "recusas_fora_dominio",
]
ATRIBUICAO = {
    "obra": "JurisTCU",
    "autores": "Fernandes et al.",
    "fonte": f"https://huggingface.co/datasets/{dados.DATASET}",
    "artigo": "https://arxiv.org/abs/2503.08379",
    "licenca": "CC BY 4.0",
    "licenca_url": "https://creativecommons.org/licenses/by/4.0/",
    "mudancas": "HTML removido dos textos e excertos cortados nas primeiras "
    f"{fatiamento.PALAVRAS_EXCERTO} palavras.",
}


class ExportacaoInvalida(Exception):
    """Dados que não batem com os publicados: nada é trocado."""


def _commit() -> str:
    comando = ["git", "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"]
    try:
        saida = subprocess.run(comando, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        raise ExportacaoInvalida("commit desconhecido: rode num clone, com o git instalado") from e
    return saida.stdout.strip()


def _consultas(conn: Connection) -> list[dict]:
    consultas = conn.execute(
        text("SELECT id, grupo, texto FROM consulta ORDER BY grupo, id::int")
    ).all()
    qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
    gabarito = {c.id: {} for c in consultas}
    for q in qrels.itertuples():
        gabarito[q.consulta_id][q.documento_id] = int(q.nota)
    buscadores = {nome: avaliacao._buscador(conn, *par) for nome, par in BUSCAS.items()}
    linhas = []
    for c in consultas:
        notas = gabarito[c.id]
        linha = {"id": c.id, "grupo": c.grupo, "texto": c.texto, "gabarito": notas}
        for nome, buscar in buscadores.items():
            achados = buscar(c.texto)
            linha[nome] = {
                "ndcg10": round(avaliacao.metricas({c.id: achados}, qrels)["nDCG@10"], 1),
                "resultados": [
                    {
                        "documento_id": r.documento_id,
                        "posicao": r.posicao,
                        "score": round(r.score, 4),
                        "nota": notas.get(r.documento_id),  # None: não julgado
                    }
                    for r in achados
                ],
            }
        linhas.append(linha)
    return linhas


def _referencia_rag() -> dict:
    tabela = pd.read_csv(config.RESULTS_DIR / "rag_metricas.csv").set_index("modelo_llm")
    if list(tabela.index).count(MODELO_LLM) != 1:
        raise ExportacaoInvalida(f"rag_metricas.csv: esperada uma execução de {MODELO_LLM}")
    return tabela.loc[MODELO_LLM].to_dict()


def _respostas(consultas: Sequence[dict], execucao_id: str) -> tuple[list[dict], dict[str, dict]]:
    """As respostas publicadas, sem buscar nem chamar o LLM, e os documentos que elas guardam."""
    caminho = config.DATA_DIR / "revisoes" / "rag" / "rag_respostas.jsonl"
    gravadas, _ = avaliacao_rag._ler_respostas(caminho)
    feitas = {r["consulta_id"]: r for r in gravadas if r["execucao_id"] == execucao_id}
    esperadas = {c["id"]: ("G3", c["texto"]) for c in consultas if c["grupo"] == "G3"}
    fora = json.loads(avaliacao_rag.FORA_DOMINIO.read_text(encoding="utf-8"))
    esperadas |= {f"fora-{n:02d}": ("fora", pergunta) for n, pergunta in enumerate(fora, 1)}
    if faltam := esperadas.keys() - feitas.keys():
        raise ExportacaoInvalida(
            f"{caminho}: faltam respostas da execução {execucao_id}: {', '.join(sorted(faltam))}"
        )
    respostas, documentos = [], {}
    for id_, (grupo, pergunta) in esperadas.items():
        r = feitas[id_]
        ids = [d["id"] for d in r["documentos"]]
        citacoes = [{"n": c["n"], "documento_id": c["documento_id"]} for c in r["citacoes"]]
        if r["pergunta"] != pergunta:
            raise ExportacaoInvalida(f"resposta {id_}: a pergunta gravada não é a da consulta")
        if any(ids[c["n"] - 1 : c["n"]] != [c["documento_id"]] for c in citacoes):
            raise ExportacaoInvalida(f"resposta {id_}: citação sem o documento correspondente")
        for d in r["documentos"]:
            if documentos.setdefault(d["id"], d) != d:
                raise ExportacaoInvalida(f"resposta {id_}: documento {d['id']} com dois textos")
        respostas.append(
            {
                "id": id_,
                "grupo": grupo,
                "pergunta": pergunta,
                "resposta": r["resposta"],
                "documentos": ids,
                "citacoes": citacoes,
                "citacoes_invalidas": r["citacoes_invalidas"],
                "recusou": r["recusou"],
                "sem_citacao": r["sem_citacao"],
            }
        )
    return respostas, documentos


def _documentos(conn: Connection, ids: set[str], das_respostas: dict[str, dict]) -> dict:
    """Cada acórdão uma vez, por id. O colegiado não está no banco: vem do CSV."""
    raw = pd.read_csv(
        config.DATA_DIR / "raw" / "doc.csv",
        usecols=["KEY", "COLEGIADO"],
        dtype=str,
        keep_default_na=False,
        encoding="utf-8",
    )
    colegiados = dict(zip(raw.KEY, raw.COLEGIADO, strict=True))
    documentos = {}
    for linha in conn.execute(text(rag.SQL_DOCUMENTOS), {"ids": sorted(ids)}):
        doc = asdict(rag.Documento(*linha))
        id_ = doc["id"]
        if id_ in das_respostas and das_respostas[id_] != doc:
            raise ExportacaoInvalida(f"documento {id_}: o texto da resposta não é o do corpus")
        excerto = fatiamento.cortar_excerto(doc["excerto"])
        documentos[id_] = {
            "numacordao": doc["numacordao"],
            "anoacordao": doc["anoacordao"],
            "colegiado": colegiados.get(id_) or None,
            "area": doc["area"],
            "tema": doc["tema"],
            "enunciado": doc["enunciado"],
            "excerto": excerto or None,
            "excerto_cortado": len((doc["excerto"] or "").split()) > fatiamento.PALAVRAS_EXCERTO,
        }
    if faltam := ids - documentos.keys():
        raise ExportacaoInvalida(f"documentos fora do banco: {', '.join(sorted(faltam))}")
    return documentos


def sugerir(consultas: Sequence[dict]) -> list[dict]:
    """Por grupo, a vitória e a derrota medianas da densa no nDCG@10 (AD-021)."""
    sugeridas = []
    for grupo in avaliacao.GRUPOS:
        # Arredondada: a conta em float criaria diferenças entre valores iguais no arquivo.
        diferencas = sorted(
            (round(c["densa"]["ndcg10"] - c["bm25"]["ndcg10"], 1), int(c["id"]), c["id"])
            for c in consultas
            if c["grupo"] == grupo
        )
        for vence, lado in (
            ("densa", [d for d in diferencas if d[0] > 0]),
            ("bm25", [d for d in diferencas if d[0] < 0]),
        ):
            if not lado:
                raise ExportacaoInvalida(f"{grupo}: nenhuma consulta em que {vence} vence")
            sugeridas.append({"consulta_id": lado[(len(lado) - 1) // 2][2], "vence": vence})
    return sugeridas


def _sugerir_perguntas(sugeridas: Sequence[dict], respostas: Sequence[dict]) -> list[str]:
    ids = {s["consulta_id"] for s in sugeridas}
    recusas = [r["id"] for r in respostas if r["grupo"] == "fora" and r["recusou"]]
    if not recusas:
        raise ExportacaoInvalida("nenhuma pergunta fora do domínio terminou em recusa")
    return [r["id"] for r in respostas if r["id"] in ids] + recusas[:1]


def conferir(exportado: dict) -> list[str]:
    """Recalcula as métricas só com o JSON, imprime a tabela e devolve o que não confere.

    O limite do nDCG@10 é o do AD-015. As métricas das respostas têm de ser iguais às publicadas.
    """
    consultas = exportado["consultas"]
    qrels = pd.DataFrame(
        [(c["id"], d, nota) for c in consultas for d, nota in c["gabarito"].items()],
        columns=["consulta_id", "documento_id", "nota"],
    )
    falhas: list[str] = []
    referencia = conferencia._ler(config.RESULTS_DIR / "metricas.csv", falhas)
    if falhas:
        return falhas
    print("busca  grupo  exportado  results/  diferença  limite")
    for nome, (modo, modelo) in BUSCAS.items():
        for grupo in avaliacao.GRUPOS:
            rankings = {
                c["id"]: [
                    SimpleNamespace(**r)
                    for r in sorted(c[nome]["resultados"], key=lambda r: r["posicao"])
                ]
                for c in consultas
                if c["grupo"] == grupo
            }
            publicado = referencia.loc[(modo, modelo, grupo)]
            valor = round(avaliacao.metricas(rankings, qrels)["nDCG@10"], 1)
            diferenca = round(valor - publicado["nDCG@10"], 6)
            limite = conferencia.TOLERANCIA[modo]
            print(
                f"{nome:<5}  {grupo:<5}  {valor:>9.1f}  {publicado['nDCG@10']:>8.1f}  "
                f"{diferenca:>+9.1f}  {limite:>6.1f}"
            )
            if len(rankings) != publicado["n_consultas"]:
                falhas.append(f"{nome}/{grupo}: {len(rankings)} consultas, não as publicadas")
            if not abs(diferenca) <= limite:  # assim NaN também falha
                falhas.append(f"{nome}/{grupo}: nDCG@10 difere {diferenca:+.1f} (limite {limite})")
    respostas = [{**r, "consulta_id": r["id"], "uso": {}} for r in exportado["respostas"]]
    metricas_rag, publicadas = avaliacao_rag.precisao_citacoes(respostas, qrels), _referencia_rag()
    falhas += [
        f"respostas: {m}: exportado {metricas_rag[m]}, publicado {publicadas[m]}"
        for m in METRICAS_RAG
        if metricas_rag[m] != publicadas[m]
    ]
    return falhas


def exportar() -> int:
    """Grava data/resultados/juristcu.json. ExportacaoInvalida, sem trocá-lo, se algo não bate."""
    commit, execucao_id = _commit(), _referencia_rag()["execucao_id"]
    eng = db.engine()
    try:
        with eng.connect() as conn:
            print("exportar-demo: buscando", flush=True)
            consultas = _consultas(conn)
            respostas, das_respostas = _respostas(consultas, execucao_id)
            ids = {r["documento_id"] for c in consultas for b in BUSCAS for r in c[b]["resultados"]}
            documentos = _documentos(conn, ids | das_respostas.keys(), das_respostas)
    finally:
        eng.dispose()
    sugeridas = sugerir(consultas)
    conteudo = {
        "metadados": {
            "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "commit": commit,
            "modelo": MODELOS[MODELO].hf_id,
            "modelo_revisao": MODELOS[MODELO].revisao,
            "dataset_revisao": dados.REVISAO,
            "execucao_id": execucao_id,
            "modelo_llm": MODELO_LLM,
            "palavras_excerto": fatiamento.PALAVRAS_EXCERTO,
            "atribuicao": ATRIBUICAO,
        },
        "sugeridas": sugeridas,
        "perguntas_sugeridas": _sugerir_perguntas(sugeridas, respostas),
        "consultas": consultas,
        "respostas": respostas,
        "documentos": documentos,
    }
    destino: Path = config.pasta_resultados() / ARQUIVO
    parcial = destino.with_suffix(".part")
    try:
        parcial.write_text(
            json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        if falhas := conferir(json.loads(parcial.read_text(encoding="utf-8"))):
            raise ExportacaoInvalida("\n".join(falhas))
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
    print(
        f"exportar-demo: {destino}: {destino.stat().st_size} bytes, {len(documentos)} acórdãos\n"
        f"exportar-demo: para publicar, copie para {PUBLICADO}"
    )
    return 0
