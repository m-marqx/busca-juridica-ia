"""Barra segredos, dados do JurisTCU e resultados não autorizados no git (RNF05, AD-007).

python scripts/checar_artefatos.py                               arquivos rastreados (git ls-files)
python scripts/checar_artefatos.py --commits origin/main..HEAD   blobs que cada commit trouxe
python scripts/checar_artefatos.py --corpus data/raw             procura também texto do corpus

Lê os blobs do git, não a pasta de trabalho, e por isso vê os arquivos adicionados com `git add -f`.
Aponta só o arquivo, o motivo e o id do documento ou da consulta, nunca o texto. Código 1 se barrar.
"""

import argparse
import csv
import html
import json
import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterator
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import NamedTuple

RAIZ = Path(__file__).resolve().parents[1]
REVISOES = ("revisao_julgados.csv", "rag_revisao*.csv", "rag_revisao*.md", "rag_respostas.jsonl")
REVISOES += ("manifesto.json",)  # traz o texto das consultas
TABELAS = {".csv", ".jsonl", ".tsv"}
BINARIOS = {".parquet", ".npy", ".npz", ".pkl", ".sqlite", ".sqlite3", ".db", ".gz", ".zip"}
CHAVE = re.compile(rb"(?:sk-or-v1-|jina_|hf_)[A-Za-z0-9]{20,}")
TAG = re.compile(r"</?[a-z][^<>]*>", re.IGNORECASE)
# A única publicação com texto do corpus: a demonstração, com a atribuição (AD-019).
DEMO = "web/demo/juristcu.json"
LICENCA = "CC BY 4.0"
JANELA = 12
MIN_CONSULTA = 4


class Artefato(NamedTuple):
    rotulo: str
    caminho: str
    conteudo: bytes


def permitidos(gitignore: str) -> set[str]:
    return {linha[1:].strip() for linha in gitignore.splitlines() if linha.startswith("!results/")}


def motivos(caminho: str, conteudo: bytes, autorizados: set[str]) -> list[str]:
    p = PurePosixPath(caminho.lower())
    fixture = p.is_relative_to("tests/fixtures")
    em_results = p.parts[0] == "results"
    achados = []
    if (
        p.suffix == ".env" or p.name == ".env" or p.name.startswith(".env.")
    ) and p.name != ".env.example":
        achados.append("arquivo de ambiente")
    if "data" in p.parts[:-1]:
        achados.append("arquivo em data/")
    if p.suffix in BINARIOS or (p.suffix in TABELAS and not (fixture or em_results)):
        achados.append("arquivo de dados")
    if any(fnmatchcase(p.name, padrao) for padrao in REVISOES):
        achados.append("revisão ou resposta individual")
    if em_results and caminho not in autorizados:
        achados.append("fora da lista de results/ no .gitignore")
    if p.suffix == ".ipynb" and _tem_saida(conteudo):
        achados.append("notebook com saída de célula")
    if caminho == DEMO and not _tem_licenca(conteudo):
        achados.append(f"demonstração sem a licença {LICENCA}")
    if CHAVE.search(conteudo):
        achados.append("texto com formato de chave de API")
    return achados


def _tem_licenca(conteudo: bytes) -> bool:
    try:
        return json.loads(conteudo)["metadados"]["atribuicao"]["licenca"] == LICENCA
    except (ValueError, KeyError, TypeError):
        return False


def _tem_saida(conteudo: bytes) -> bool:
    return any(celula.get("outputs") for celula in json.loads(conteudo)["cells"])


def _palavras(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKC", html.unescape(texto)).casefold()
    return re.findall(r"[^\W_]+", texto)


def _janelas(palavras: list[str]) -> Iterator[str]:
    for i in range(len(palavras) - JANELA + 1):
        yield " ".join(palavras[i : i + JANELA])


def _versoes(conteudo: bytes) -> list[list[str]]:
    """Palavras do arquivo com e sem as tags: em código, `<` e `>` podem cercar texto comum."""
    if b"\0" in conteudo:
        return []
    texto = conteudo.decode("utf-8", errors="replace")
    # JSON e notebooks guardam os acentos e as quebras de linha como escapes.
    texto = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), texto)
    texto = re.sub(r"\\[nrt]", " ", texto)
    return [_palavras(texto), _palavras(TAG.sub(" ", texto))]


def _ler_csv(caminho: Path) -> Iterator[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        yield from csv.DictReader(arquivo)


def texto_do_corpus(artefatos: list[Artefato], corpus: Path) -> list[str]:
    csv.field_size_limit(2**31 - 1)
    artefatos = [a for a in artefatos if a.caminho != DEMO]
    # O índice é o dos artefatos, pequeno; o corpus só passa pela memória, um documento por vez.
    indice = {j for a in artefatos for v in _versoes(a.conteudo) for j in _janelas(v)}
    documento_de = {}
    for linha in _ler_csv(corpus / "doc.csv"):
        for campo in ("ENUNCIADO", "EXCERTO"):
            for janela in _janelas(_palavras(TAG.sub(" ", linha[campo]))):
                if janela in indice:
                    documento_de.setdefault(janela, linha["KEY"])
    consultas = {
        linha["ID"]: f" {' '.join(palavras)} "
        for linha in _ler_csv(corpus / "query.csv")
        if len(palavras := _palavras(linha["TEXT"])) >= MIN_CONSULTA
    }

    erros = []
    for a in artefatos:
        versoes = _versoes(a.conteudo)
        documentos = {documento_de[j] for v in versoes for j in _janelas(v) if j in documento_de}
        textos = [f" {' '.join(v)} " for v in versoes]
        ids = {id_ for id_, consulta in consultas.items() if any(consulta in t for t in textos)}
        erros += [f"{a.rotulo}: texto do documento {d}" for d in sorted(documentos)]
        erros += [f"{a.rotulo}: texto da consulta {c}" for c in sorted(ids)]
    return erros


def _git(*args: str, entrada: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=RAIZ, input=entrada, stdout=subprocess.PIPE, check=True
    ).stdout


def _campos(saida: bytes) -> list[str]:
    return saida.decode("utf-8", errors="surrogateescape").split("\0")[:-1]


def listar(intervalo: str | None) -> list[Artefato]:
    blobs = {}  # (caminho, sha) -> rótulo: o mesmo blob em vários commits é lido uma vez
    if intervalo is None:
        for item in _campos(_git("ls-files", "-s", "-z")):
            meta, caminho = item.split("\t", 1)
            blobs[caminho, meta.split()[1]] = caminho
    else:
        for commit in _git("rev-list", "--reverse", intervalo, "--").decode().split():
            # -m: um merge também pode trazer conteúdo que não está em nenhum dos pais.
            opcoes = "-r -m -z --root --no-commit-id --no-renames --diff-filter=d".split()
            campos = _campos(_git("diff-tree", *opcoes, commit))
            for meta, caminho in zip(campos[::2], campos[1::2], strict=True):
                blobs.setdefault((caminho, meta.split()[3]), f"{commit[:7]} {caminho}")

    saida = _git("cat-file", "--batch", entrada="".join(f"{sha}\n" for _, sha in blobs).encode())
    artefatos, pos = [], 0
    for (caminho, _), rotulo in blobs.items():
        fim = saida.index(b"\n", pos)
        tamanho = int(saida[pos:fim].split()[2])
        artefatos.append(Artefato(rotulo, caminho, saida[fim + 1 : fim + 1 + tamanho]))
        pos = fim + tamanho + 2
    return artefatos


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--commits", metavar="INTERVALO", help="ex.: origin/main..HEAD")
    parser.add_argument("--corpus", type=Path, metavar="PASTA", help="pasta com doc.csv, query.csv")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

    autorizados = permitidos((RAIZ / ".gitignore").read_text("utf-8"))
    artefatos = listar(args.commits)
    erros = [
        f"{a.rotulo}: {motivo}"
        for a in artefatos
        for motivo in motivos(a.caminho, a.conteudo, autorizados)
    ]
    if args.corpus:
        erros += texto_do_corpus(artefatos, args.corpus)
    print("\n".join([*erros, f"{len(artefatos)} arquivos verificados, {len(erros)} violações"]))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
