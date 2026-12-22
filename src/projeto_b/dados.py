"""Download, leitura e validação dos CSVs do JurisTCU."""

import html
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from huggingface_hub import hf_hub_download

DATASET = "LeandroRibeiro/JurisTCU"
REVISAO = "3315ff726bd0870cf857623a4c88860c9c60ec6a"  # commit do dataset em 2026-12-21
ARQUIVOS = ["doc.csv", "query.csv", "qrel.csv"]

# Cabeçalho real (revisão 3315ff726bd0870cf857623a4c88860c9c60ec6a): UTF-8 sem BOM, vírgula, LF.
# Colunas fora do mapeamento são descartadas.
COLUNAS_DOC = {
    "KEY": "id",
    "NUMACORDAO": "numacordao",  # vem como "358.0"; vira "358"
    "ANOACORDAO": "anoacordao",  # vem como "2020.0"; vira inteiro (nulo em 207 linhas)
    "AREA": "area",
    "TEMA": "tema",
    "SUBTEMA": "subtema",
    "ENUNCIADO": "enunciado",
    "EXCERTO": "excerto",
}
COLUNAS_CONSULTA = {"ID": "id", "SOURCE": "grupo", "TEXT": "texto"}
COLUNAS_QREL = {"QUERY_ID": "consulta_id", "DOC_ID": "documento_id", "SCORE": "nota"}

# query.csv não tem grupo; SOURCE o identifica (README do dataset) e coincide com IDs
# 1–50 (G1), 51–100 (G2) e 101–150 (G3).
GRUPOS = {"search log": "G1", "expression from LLM question": "G2", "LLM": "G3"}

MAX_EXEMPLOS = 20


def baixar(destino: Path) -> dict[str, Path]:
    destino.mkdir(parents=True, exist_ok=True)
    caminhos = {}
    for nome in ARQUIVOS:
        final = destino / nome
        if not final.exists():
            # .part é um diretório local_dir: fica fora do cache do HF e no mesmo volume do destino.
            parcial = destino / f"{nome}.part"
            try:
                baixado = hf_hub_download(
                    DATASET, nome, repo_type="dataset", revision=REVISAO, local_dir=parcial
                )
                os.replace(baixado, final)
            finally:
                shutil.rmtree(parcial, ignore_errors=True)
        caminhos[nome] = final
    return caminhos


class DadosInvalidos(Exception):
    pass


@dataclass
class Corpus:
    docs: pd.DataFrame
    consultas: pd.DataFrame
    qrels: pd.DataFrame


def _ler_csv(caminho: Path, colunas: dict[str, str], tipos: dict | None = None) -> pd.DataFrame:
    # Tudo como texto: IDs preservam zeros à esquerda; só o campo vazio vira nulo.
    df = pd.read_csv(
        caminho,
        usecols=list(colunas),
        dtype=tipos or str,
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8",
    )
    return df.rename(columns=colunas)[list(colunas.values())]


_TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def _sem_html(texto: str) -> str:
    # AD-009: ENUNCIADO e EXCERTO vêm em HTML; tags viram espaço, entidades são decodificadas.
    return " ".join(html.unescape(_TAG.sub(" ", texto)).split())


def ler_consultas(raw: Path) -> pd.DataFrame:
    consultas = _ler_csv(raw / "query.csv", COLUNAS_CONSULTA)
    desconhecidos = set(consultas.grupo) - set(GRUPOS)
    if desconhecidos:
        raise DadosInvalidos(f"SOURCE desconhecido em query.csv: {sorted(desconhecidos)}")
    consultas["grupo"] = consultas.grupo.map(GRUPOS)
    return consultas


def ler(raw: Path) -> Corpus:
    docs = _ler_csv(raw / "doc.csv", COLUNAS_DOC)
    docs["numacordao"] = docs.numacordao.str.removesuffix(".0")
    docs["anoacordao"] = pd.to_numeric(docs.anoacordao).astype("Int64")
    for col in ("enunciado", "excerto"):
        docs[col] = docs[col].map(_sem_html, na_action="ignore")

    consultas = ler_consultas(raw)

    qrels = _ler_csv(
        raw / "qrel.csv", COLUNAS_QREL, {"QUERY_ID": str, "DOC_ID": str, "SCORE": "int64"}
    )
    return Corpus(docs, consultas, qrels)


def _problema(ruins: list[str], rotulo: str) -> str:
    return f"{len(ruins)} {rotulo}; exemplos: {', '.join(sorted(ruins)[:MAX_EXEMPLOS])}"


def validar(c: Corpus) -> None:
    q = c.qrels
    problemas = []
    docs = list(set(q.documento_id) - set(c.docs.id))
    if docs:
        problemas.append(_problema(docs, "documento_id de qrel.csv ausentes em doc.csv"))
    consultas = list(set(q.consulta_id) - set(c.consultas.id))
    if consultas:
        problemas.append(_problema(consultas, "consulta_id de qrel.csv ausentes em query.csv"))
    fora = q[~q.nota.between(0, 3)]
    if len(fora):
        notas = [f"{r.consulta_id}/{r.documento_id}={r.nota}" for r in fora.itertuples()]
        problemas.append(_problema(notas, "nota fora de 0 a 3 em qrel.csv"))
    if problemas:
        raise DadosInvalidos("\n".join(problemas))
