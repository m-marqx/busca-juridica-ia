"""Avaliação das respostas do RAG: precisão das citações e recusa fora do domínio (RF12)."""

import csv
import io
import json
import os
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Literal, NamedTuple

import pandas as pd
from sqlalchemy import Connection, text

from projeto_b import avaliacao, config, db, embeddings, llm, rag

NOTA_MINIMA = 2  # a citação é relevante a partir desta nota; na busca, basta 1
MODO, MODELO_EMB = "densa", "bge-m3"  # a busca do atendimento (AD-011)
FORA_DOMINIO = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "fora_dominio.json"
COLUNAS_MANUAIS = ["pct_fiel", "pct_citacoes_corretas"]  # vêm da revisão manual
PREFIXO_AVISO = "rag: "  # marca, em avisos.txt, as linhas deste comando


class AvaliacaoInvalida(Exception):
    """As respostas gravadas não podem ser lidas, ou uma resposta não é do modelo avaliado."""


class Pergunta(NamedTuple):
    id: str
    grupo: str  # G3 ou fora
    texto: str
    documentos: list[rag.Documento]
    geracao_id: str


class Execucao(NamedTuple):
    id: str
    alvo: str  # slug avaliado
    perguntas: list[Pergunta]
    qrels: pd.DataFrame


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


def _preparar(conn: Connection, alvo: str) -> Execucao:
    """Perguntas com os documentos e a identidade de cada geração, sem chamar o LLM."""
    g3 = conn.execute(text("SELECT id, texto FROM consulta WHERE grupo = 'G3' ORDER BY id"))
    fora = json.loads(FORA_DOMINIO.read_text(encoding="utf-8"))
    itens = [(c.id, "G3", c.texto) for c in g3]
    itens += [(f"fora-{n:02d}", "fora", pergunta) for n, pergunta in enumerate(fora, 1)]
    parametros = llm.parametros_do_modelo(alvo)
    perguntas = []
    for id_, grupo, pergunta in itens:
        docs = rag.recuperar_documentos(conn, pergunta, MODELO_EMB, MODO)
        prompts = rag.montar_prompt(pergunta, docs)
        geracao_id = llm.identidade_geracao(alvo, *prompts, parametros)
        perguntas.append(Pergunta(id_, grupo, pergunta, docs, geracao_id))
    sql_qrels = "SELECT consulta_id, documento_id, nota FROM qrel"
    identidade = {
        "modelo_alvo": alvo,
        "parametros": parametros,
        "recuperacao": {
            "modo": MODO,
            "modelo": MODELO_EMB,
            "identidade_modelo": embeddings.identidade_atual(MODELO_EMB),
            "parametros": avaliacao._parametros(conn, MODO, MODELO_EMB) | {"k": rag.K_DOCUMENTOS},
        },
        "qrels": avaliacao._hash_tabela(conn, sql_qrels),
        "perguntas": [[p.id, p.geracao_id, [d.id for d in p.documentos]] for p in perguntas],
    }
    # Letra na frente pelo Excel, como em revisao_id; 64 bits bastam para separar as execuções.
    execucao_id = "e" + avaliacao._hash_json(identidade)[:16]
    return Execucao(execucao_id, alvo, perguntas, pd.read_sql(text(sql_qrels), conn))


def _ler_respostas(caminho: Path) -> tuple[list[dict], int]:
    """Respostas gravadas e o tamanho em bytes do trecho válido.

    A última linha pode ter sido interrompida e fica fora; outra linha inválida é erro.
    """
    if not caminho.exists():
        return [], 0
    conteudo = caminho.read_bytes()
    # Só "\n" separa: o texto do LLM pode ter U+2028, que str.splitlines também quebraria.
    *linhas, resto = conteudo.split(b"\n")
    respostas, validos = [], len(conteudo) - len(resto)
    for n, linha in enumerate(linhas, 1):
        try:
            resposta = json.loads(linha)
        except ValueError:
            resposta = None
        if isinstance(resposta, dict) and {"execucao_id", "consulta_id"} <= resposta.keys():
            respostas.append(resposta)
        elif n == len(linhas) and not resto:
            validos -= len(linha) + 1
        else:
            raise AvaliacaoInvalida(f"{caminho}, linha {n}: resposta ilegível")
    return respostas, validos


def _responder_pendentes(
    conn: Connection, execucao: Execucao, feitas: dict[str, dict], caminho: Path, validos: int
) -> None:
    """Completa `feitas` (consulta_id -> resposta), gravando cada resposta assim que ela chega."""
    total = len(execucao.perguntas)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "ab") as arquivo:
        arquivo.truncate(validos)
        for n, p in enumerate(execucao.perguntas, 1):
            if p.id in feitas:
                continue
            resposta = rag.responder(
                conn,
                p.texto,
                modelo_llm=execucao.alvo,
                permitir_fallback=False,
                documentos_preparados=p.documentos,
            )
            if resposta.modelo_llm not in (None, execucao.alvo):  # None: recusa sem LLM
                raise AvaliacaoInvalida(
                    f"consulta {p.id} respondida por {resposta.modelo_llm}, e não pelo modelo "
                    f"avaliado, {execucao.alvo}"
                )
            feitas[p.id] = asdict(resposta) | {
                "execucao_id": execucao.id,
                "geracao_id": p.geracao_id,
                "consulta_id": p.id,
                "grupo": p.grupo,
                "modelo_alvo": execucao.alvo,
            }
            arquivo.write(json.dumps(feitas[p.id], ensure_ascii=False).encode() + b"\n")
            arquivo.flush()
            print(f"avaliar-rag: {n}/{total}", flush=True)


def _trocar(caminho: Path, conteudo: str) -> None:
    # Troca atômica: os dois arquivos guardam linhas que este comando não sabe refazer.
    parcial = caminho.with_suffix(".part")
    parcial.write_text(conteudo, encoding="utf-8", newline="")
    os.replace(parcial, caminho)


def _gravar_metricas(execucao: Execucao, metricas: dict) -> None:
    """Insere ou atualiza a linha da execução; as outras e as colunas manuais ficam como estão."""
    caminho = config.pasta_resultados() / "rag_metricas.csv"
    linhas = {}
    if caminho.exists():
        with open(caminho, encoding="utf-8", newline="") as arquivo:
            linhas = {linha["execucao_id"]: linha for linha in csv.DictReader(arquivo)}
    nova = {"execucao_id": execucao.id, "modelo_llm": execucao.alvo, **metricas}
    linhas[execucao.id] = linhas.get(execucao.id, {}) | nova
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, [*nova, *COLUNAS_MANUAIS], lineterminator="\n")
    escritor.writeheader()
    escritor.writerows(linhas.values())
    _trocar(caminho, saida.getvalue())


def _gravar_avisos(consultas: Sequence[str]) -> None:
    """Troca só as linhas do RAG em avisos.txt, que `avaliar` também grava."""
    caminho = config.pasta_resultados() / "avisos.txt"
    atual = caminho.read_bytes().decode() if caminho.exists() else ""
    outras = re.sub(rf"(?m)^{PREFIXO_AVISO}.*\n?", "", atual)
    if outras and not outras.endswith("\n"):
        outras += "\n"
    novas = [
        f"{PREFIXO_AVISO}consulta {c} (G3) sem documento com nota >= {NOTA_MINIMA} no gabarito\n"
        for c in consultas
    ]
    _trocar(caminho, outras + "".join(novas))


def avaliar_rag(modelo_llm: Literal["principal", "fallback"] = "principal") -> int:
    """Responde o G3 e as perguntas fora do domínio com um só modelo e grava as métricas.

    Cada resposta vai para data/revisoes/rag/rag_respostas.jsonl assim que chega: rodar de novo
    com a mesma configuração continua de onde parou. As métricas e os avisos só saem com todas as
    perguntas respondidas. Devolve o código de saída: 0; 2 no limite de uso (HTTP 429); 1 em
    configuração inválida ou LLM indisponível. AvaliacaoInvalida se as respostas gravadas estão
    ilegíveis ou se outro modelo respondeu.
    """
    try:
        alvo = llm.resolver_modelo(modelo_llm)
        llm._chave()
    except llm.LLMIndisponivel as e:
        print(e, file=sys.stderr)
        return 1
    caminho = config.DATA_DIR / "revisoes" / "rag" / "rag_respostas.jsonl"
    gravadas, validos = _ler_respostas(caminho)  # antes da busca: um arquivo inválido falha cedo
    eng = db.engine()
    try:
        with eng.connect() as conn:
            with conn.begin():  # encerrada antes do LLM, que pode levar minutos
                execucao = _preparar(conn, alvo)
            print(f"avaliar-rag: {alvo}, execução {execucao.id}", flush=True)
            feitas = {r["consulta_id"]: r for r in gravadas if r["execucao_id"] == execucao.id}
            _responder_pendentes(conn, execucao, feitas, caminho, validos)
    except llm.LLMIndisponivel as e:
        limite = e.status == 429
        motivo = "limite do LLM atingido" if limite else "LLM indisponível"
        print(f"{e}\n{motivo}; rode avaliar-rag de novo para continuar", file=sys.stderr)
        return 2 if limite else 1
    finally:
        eng.dispose()
    respostas = [feitas[p.id] for p in execucao.perguntas]
    g3 = [p.id for p in execucao.perguntas if p.grupo == "G3"]
    _gravar_metricas(execucao, precisao_citacoes(respostas, execucao.qrels))
    _gravar_avisos(sem_nota_minima(execucao.qrels, g3))
    return 0
