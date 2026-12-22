"""Embeddings dos trechos com cache em parquet (RF03, RF04)."""

import functools
import hashlib
import json
import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from projeto_b import config, dispositivos, jina
from projeto_b.fatiamento import Trecho
from projeto_b.modelos import MODELOS, modelo_id

VERSAO_FORMATO = 1
CHAVE = b"projeto_b.identidade"  # metadado do parquet com a identidade de codificação (JSON)
TOKENS = b"projeto_b.tokens"  # tokens da API que o cache custou até agora; só na Jina
BLOCO = 2048  # textos codificados entre dois checkpoints do cache; na Jina, jina.LOTE
ESQUEMA = pa.schema(
    [("trecho_id", pa.string()), ("sha1", pa.string()), ("vetor", pa.list_(pa.float32()))]
)
# Modelo de cada slug na GPU, para as consultas; None: fica na CPU até o fim do processo.
_gpu_consultas: dict[str, Any] = {}
# Sem ela, duas threads carregariam o modelo duas vezes na GPU, e a que falha não conseguiria
# liberar a memória enquanto a outra ainda usa o modelo.
_trava_gpu = threading.Lock()
# Uma consulta por vez também na CPU: functools.cache não impede duas cargas simultâneas, e o
# tokenizer rápido falha ("Already borrowed") com dois encode ao mesmo tempo. O torch já usa todos
# os núcleos num encode só.
_trava_cpu = threading.Lock()


class CacheIncompativel(Exception):
    pass


def _carregar(slug: str, dispositivo: str):
    # Ponto de injeção dos testes: objeto com .encode(textos, batch_size, normalize_embeddings).
    # Sempre uma instância nova: quem chama decide quando soltar a memória da GPU.
    from sentence_transformers import SentenceTransformer  # import pesado (torch) só ao codificar

    m = MODELOS[slug]
    st = SentenceTransformer(
        m.hf_id,
        revision=m.revisao,
        device=dispositivo,
        model_kwargs={"dtype": dispositivos.PRECISAO},
    )
    st.max_seq_length = m.max_tokens
    return st


@functools.cache
def _modelo(slug: str):
    # Ponto de injeção dos testes. Instância da CPU, reaproveitada por trechos e consultas.
    return _carregar(slug, "cpu")


@functools.cache
def _tokenizador(slug: str):
    # Ponto de injeção dos testes: só o tokenizer na revisão fixada, sem carregar os pesos.
    from transformers import AutoTokenizer

    m = MODELOS[slug]
    return AutoTokenizer.from_pretrained(m.hf_id, revision=m.revisao)


def relatorio_truncamento(slug: str, trechos: list[Trecho]) -> dict:
    """Trechos acima do limite de tokens; grava data/resultados/truncamento_<slug>.csv.

    A API da Jina trunca do lado dela e não informa quantos textos cortou: os campos ficam "n/d".
    """
    m = MODELOS[slug]
    relatorio = {
        "modelo": slug,
        "trechos": len(trechos),
        "acima_limite": "n/d",
        "percentual": "n/d",
        "maximo_tokens": "n/d",
        "limite_tokens": "n/d",
    }
    if m.provedor == "local":
        textos = [m.prefixo_trecho + t.texto for t in trechos]
        # Conta o que o modelo vê: prefixo + texto + tokens especiais, que max_seq_length inclui.
        tamanhos = [len(ids) for ids in _tokenizador(slug)(textos, verbose=False)["input_ids"]]
        acima = sum(n > m.max_tokens for n in tamanhos)
        relatorio |= {
            "acima_limite": acima,
            "percentual": round(100 * acima / len(tamanhos), 1),
            "maximo_tokens": max(tamanhos),
            "limite_tokens": m.max_tokens,
        }
    destino = config.pasta_resultados() / f"truncamento_{slug}.csv"
    pd.DataFrame([relatorio]).to_csv(destino, index=False, lineterminator="\n")
    return relatorio


def identidade_atual(slug: str) -> dict:
    """Identidade de codificação que a configuração de agora produz para o modelo.

    É o que o parquet e `modelo_emb` guardam. Na Jina depende de JINA_MODEL: sem ela, RuntimeError.
    """
    m = MODELOS[slug]
    if m.provedor == "jina":
        parametros = {
            "task_consulta": "retrieval.query",
            "task_trecho": "retrieval.passage",
            "normalizar": True,
            "truncar": True,
        }
    else:
        parametros = {
            "prefixo_consulta": m.prefixo_consulta,
            "prefixo_trecho": m.prefixo_trecho,
            "normalizar": True,
            "max_tokens": m.max_tokens,
        }
    return {
        "versao_formato": VERSAO_FORMATO,
        "modelo_id": modelo_id(slug),
        "revisao": m.revisao,
        "dim": m.dim,
        "parametros": parametros,
    }


def _consulta_na_gpu(slug: str, entrada: str) -> np.ndarray | None:
    """Vetor da consulta, ou None se ela deve sair da CPU. Chamar com `_trava_gpu`."""
    if slug not in _gpu_consultas and (motivo := dispositivos.verificar_cuda()):
        _gpu_consultas[slug] = None
        print(f"{slug}: consultas usando cpu ({motivo})", flush=True)
    if slug in _gpu_consultas and _gpu_consultas[slug] is None:
        return None
    try:
        if slug not in _gpu_consultas:
            _gpu_consultas[slug] = _carregar(slug, "cuda")
            print(f"{slug}: consultas usando cuda", flush=True)
        return _gpu_consultas[slug].encode([entrada], normalize_embeddings=True)[0]
    except Exception as e:
        if not dispositivos.falha_cuda(e):
            raise
        motivo = f"{type(e).__name__}: {str(e).partition('\n')[0]}"
    _gpu_consultas[slug] = None  # fora do except: a exceção prende os tensores do quadro que falhou
    dispositivos.liberar_cuda()
    print(f"{slug}: a GPU falhou ({motivo}); consultas usando cpu", flush=True)
    return None


def codificar_consulta(slug: str, texto: str, dispositivo: str = "cpu") -> np.ndarray:
    """Vetor da consulta. Com "cuda", tenta a GPU e volta para a CPU; a Jina ignora a opção."""
    m = MODELOS[slug]
    if m.provedor == "jina":
        return jina.codificar([texto], "retrieval.query")[0][0]
    entrada = m.prefixo_consulta + texto
    if dispositivo == "cuda":
        with _trava_gpu:
            vetor = _consulta_na_gpu(slug, entrada)
        if vetor is not None:
            return vetor
    with _trava_cpu:
        return _modelo(slug).encode([entrada], normalize_embeddings=True)[0]


def _ler_cache(cache: Path, slug: str, identidade: dict) -> dict[str, np.ndarray]:
    confirmar = " --confirmar" if MODELOS[slug].provedor == "jina" else ""
    regenerar = f"rode `python -m projeto_b embeddar --modelo {slug} --regenerar{confirmar}`"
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


def _sha1s(trechos: list[Trecho]) -> list[str]:
    return [hashlib.sha1(t.texto.encode("utf-8")).hexdigest() for t in trechos]


def _tabela(trechos: list[Trecho], sha1s: list[str], vetores: dict, dim: int) -> pa.Table:
    # Direto da matriz para o Arrow: passar por um DataFrame custa 5x mais, a cada lote da Jina.
    linhas = [(t.id, s) for t, s in zip(trechos, sha1s, strict=True) if s in vetores]
    matriz = np.stack([vetores[s] for _, s in linhas]) if linhas else np.empty((0, dim), "float32")
    fins = np.arange(len(linhas) + 1, dtype=np.int32) * dim
    return pa.Table.from_arrays(
        [
            pa.array([id_ for id_, _ in linhas], pa.string()),
            pa.array([s for _, s in linhas], pa.string()),
            pa.ListArray.from_arrays(fins, matriz.ravel()),
        ],
        schema=ESQUEMA,
    )


def _gravar(cache: Path, tabela: pa.Table, metadados: dict) -> None:
    # Escreve ao lado e troca com os.replace: uma falha antes da troca preserva o arquivo anterior.
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_name(cache.name + ".tmp")
    try:
        pq.write_table(tabela.replace_schema_metadata(metadados), tmp)
        os.replace(tmp, cache)
    finally:
        tmp.unlink(missing_ok=True)


def _gravar_jina(cache: Path, tabela: pa.Table, identidade: dict, tokens: int) -> None:
    # O total vai no próprio parquet, trocado junto com os vetores: uma interrupção entre os dois
    # arquivos não perde a conta, e jina_uso.json é só a cópia legível dela.
    _gravar(cache, tabela, {CHAVE: json.dumps(identidade), TOKENS: str(tokens)})
    uso = {
        "modelo": identidade["modelo_id"],
        "dim": identidade["dim"],
        "trechos": tabela.num_rows,
        "tokens": tokens,
    }
    destino = config.pasta_resultados() / "jina_uso.json"
    destino.write_text(json.dumps(uso, ensure_ascii=False, indent=2), encoding="utf-8")


def _codificar_local(
    slug: str, blocos: list[list[str]], dispositivo: str, batch_size: int
) -> Iterator[np.ndarray]:
    """Vetores de cada bloco. Se a GPU falha, o bloco é refeito na CPU, que segue até o fim."""

    def codificar(modelo, bloco):
        return modelo.encode(bloco, batch_size=batch_size, normalize_embeddings=True)

    preferencia = "não consultada, modo manual"
    if dispositivo == "auto":
        dispositivo, preferencia, _ = dispositivos.escolher(
            identidade_atual(slug),
            batch_size,
            [t for bloco in blocos for t in bloco],
            functools.partial(_carregar, slug),
        )
    else:
        motivo = dispositivos.verificar_cuda() if dispositivo == "cuda" else None
        dispositivo = "cpu" if motivo else dispositivo
        print(
            f"{slug}: usando {dispositivo} (preferência: {preferencia}"
            + (f"; {motivo})" if motivo else ")"),
            flush=True,
        )

    gpu = None
    for bloco in blocos:
        if dispositivo == "cuda":
            motivo = None
            try:
                if gpu is None:
                    gpu = _carregar(slug, "cuda")
                vetores = codificar(gpu, bloco)
            except Exception as e:
                if not dispositivos.falha_cuda(e):
                    raise
                motivo = f"{type(e).__name__}: {str(e).partition('\n')[0]}"
            if motivo:  # fora do except: a exceção prende os tensores do quadro que falhou
                gpu = None
                dispositivos.liberar_cuda()
                dispositivo = "cpu"
                print(
                    f"{slug}: a GPU falhou ({motivo}); usando cpu a partir deste bloco "
                    f"(preferência: {preferencia})",
                    flush=True,
                )
        if dispositivo == "cpu":
            vetores = codificar(_modelo(slug), bloco)
        yield vetores
    if gpu is not None:  # o próximo modelo da mesma execução precisa da memória
        gpu = None
        dispositivos.liberar_cuda()


def comparar_dispositivos(slug: str, trechos: list[Trecho], batch_size: int = 32) -> None:
    """Refaz a medição CPU/GPU do modelo com os textos do corpus, sem ler nem alterar o cache."""
    prefixo = MODELOS[slug].prefixo_trecho
    dispositivos.comparar(
        identidade_atual(slug),
        batch_size,
        [prefixo + t.texto for t in trechos],
        functools.partial(_carregar, slug),
    )


def importar(slug: str, trechos: list[Trecho], cache: Path) -> pd.DataFrame:
    """Como `gerar`, mas só com o que já está no cache: falta de vetor é CacheIncompativel.

    É o caminho da Jina na ingestão, que nunca chama a API paga por conta própria (AD-008).
    """
    sha1s = _sha1s(trechos)
    identidade = identidade_atual(slug)
    vetores = _ler_cache(cache, slug, identidade) if cache.exists() else {}
    if faltam := len(set(sha1s) - vetores.keys()):
        raise CacheIncompativel(
            f"cache {cache} incompleto: faltam {faltam} de {len(set(sha1s))} textos; "
            f"rode `python -m projeto_b embeddar --modelo {slug} --confirmar`"
        )
    return _tabela(trechos, sha1s, vetores, identidade["dim"]).to_pandas()


def gerar(
    slug: str,
    trechos: list[Trecho],
    cache: Path,
    dispositivo: str = "auto",
    regenerar: bool = False,
    batch_size: int = 32,
) -> pd.DataFrame:
    """Vetores dos trechos (trecho_id, sha1, vetor), reutilizando o parquet `cache` por sha1.

    O cache só é reutilizado com a mesma identidade de codificação; `regenerar` começa um cache
    novo sem ler o antigo. Cada bloco codificado é gravado, então uma execução interrompida é
    retomada sem `regenerar` e codifica só o que falta. `dispositivo` ("auto", "cpu" ou "cuda") e
    `batch_size` valem para os modelos locais. Na Jina, chamar esta função gasta tokens.
    """
    m = MODELOS[slug]
    remoto = m.provedor == "jina"
    identidade = identidade_atual(slug)
    sha1s = _sha1s(trechos)
    vetores, tokens = {}, 0
    if cache.exists() and not regenerar:
        vetores = _ler_cache(cache, slug, identidade)
        tokens = int(pq.read_schema(cache).metadata.get(TOKENS, 0))
    relatorio_truncamento(slug, trechos)
    textos = {s: m.prefixo_trecho + t.texto for s, t in zip(sha1s, trechos, strict=True)}
    pendentes = [s for s in textos if s not in vetores]
    print(f"{slug}: {len(trechos)} trechos, {len(pendentes)} textos a codificar", flush=True)

    def salvar() -> pa.Table:
        tabela = _tabela(trechos, sha1s, vetores, m.dim)
        if remoto:
            _gravar_jina(cache, tabela, identidade, tokens)
        else:
            _gravar(cache, tabela, {CHAVE: json.dumps(identidade)})
        return tabela

    if not pendentes:
        return salvar().to_pandas()  # alinha o arquivo aos trechos atuais (um por trecho)

    tamanho = jina.LOTE if remoto else BLOCO
    blocos = [pendentes[i : i + tamanho] for i in range(0, len(pendentes), tamanho)]
    entradas = [[textos[s] for s in bloco] for bloco in blocos]
    if remoto:
        saidas = (jina.codificar(entrada, "retrieval.passage") for entrada in entradas)
    else:
        saidas = ((v, 0) for v in _codificar_local(slug, entradas, dispositivo, batch_size))

    inicio, tokens_antes, feitos = time.perf_counter(), tokens, 0
    # Os geradores são preguiçosos: um bloco só é codificado depois de gravado o anterior.
    for bloco, (saida, usados) in zip(blocos, saidas, strict=True):
        vetores.update(zip(bloco, np.asarray(saida, dtype=np.float32), strict=True))
        tokens += usados
        tabela = salvar()
        feitos += len(bloco)
        taxa = feitos / (time.perf_counter() - inicio)
        print(f"{slug}: {feitos}/{len(pendentes)} codificados ({taxa:.1f} textos/s)", flush=True)
    if remoto:
        print(f"{slug}: {tokens - tokens_antes} tokens usados agora, {tokens} no cache", flush=True)
    return tabela.to_pandas()
