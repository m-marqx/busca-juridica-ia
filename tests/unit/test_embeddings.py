import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from projeto_b import embeddings
from projeto_b.embeddings import CacheIncompativel, codificar_consulta, gerar
from projeto_b.fatiamento import Trecho
from projeto_b.modelos import MODELOS

CHAVE = b"projeto_b.identidade"
REGENERAR = "embeddar --modelo e5-base --regenerar"
# Spec P1 Embeddings AC1 + design "Identidade do cache", com os valores do registro e5-base.
IDENTIDADE = {
    "versao_formato": 1,
    "modelo_id": "intfloat/multilingual-e5-base",
    "revisao": "d128750597153bb5987e10b1c3493a34e5a4502a",
    "dim": 768,
    "parametros": {
        "prefixo_consulta": "query: ",
        "prefixo_trecho": "passage: ",
        "normalizar": True,
        "max_tokens": 512,
    },
}
TRECHOS = [
    Trecho("1:0", "1", 0, "Enunciado um.\n\nlicitação dispensa valor", 3),
    Trecho("1:1", "1", 1, "Enunciado um.\n\ndispensa de licitação", 3),
    Trecho("2:0", "2", 0, "Enunciado dois.", 0),
]


def _sha1(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def _bruto(texto: str, semente: int = 0) -> np.ndarray:
    # Determinístico e NÃO unitário: só fica com norma 1 se gerar pedir normalize_embeddings.
    rng = np.random.default_rng([semente, *hashlib.sha256(texto.encode("utf-8")).digest()])
    return (rng.normal(size=768) * 3).astype(np.float32)


def _unit(texto: str, semente: int = 0) -> np.ndarray:
    v = _bruto(texto, semente)
    return v / np.linalg.norm(v)


class Codificador:
    """Imita SentenceTransformer.encode e registra cada lote de textos recebido."""

    def __init__(self, semente: int = 0, falhar_na_chamada: int | None = None):
        self.semente = semente
        self.falhar_na_chamada = falhar_na_chamada
        self.chamadas: list[list[str]] = []
        self.batch_sizes: list[int] = []

    @property
    def textos(self) -> list[str]:
        return [t for lote in self.chamadas for t in lote]

    def encode(self, textos, batch_size=32, normalize_embeddings=False):
        self.chamadas.append(list(textos))
        self.batch_sizes.append(batch_size)
        if len(self.chamadas) == self.falhar_na_chamada:
            raise RuntimeError("codificador caiu")
        v = np.stack([_bruto(t, self.semente) for t in textos])
        if normalize_embeddings:
            v /= np.linalg.norm(v, axis=1, keepdims=True)
        return v


def _usar(monkeypatch, cod: Codificador) -> Codificador:
    monkeypatch.setattr(embeddings, "_modelo", lambda slug: cod)
    return cod


def _proibir_modelo(monkeypatch) -> None:
    def _modelo(slug):
        raise AssertionError("modelo carregado quando não devia codificar nada")

    monkeypatch.setattr(embeddings, "_modelo", _modelo)


def _cache_de_outra_revisao(monkeypatch, cache: Path, trechos: list[Trecho]) -> None:
    original = MODELOS["e5-base"]
    monkeypatch.setitem(MODELOS, "e5-base", original._replace(revisao="0" * 40))
    _usar(monkeypatch, Codificador(semente=1))
    gerar("e5-base", trechos, cache)
    monkeypatch.setitem(MODELOS, "e5-base", original)


def _identidade_gravada(cache: Path) -> dict:
    return json.loads(pq.read_schema(cache).metadata[CHAVE])


def test_primeira_execucao_codifica_tudo_e_a_segunda_nao_codifica_nada(tmp_path, monkeypatch):
    cache = tmp_path / "emb" / "e5-base.parquet"
    cod = _usar(monkeypatch, Codificador())

    df1 = gerar("e5-base", TRECHOS, cache)

    assert cod.textos == ["passage: " + t.texto for t in TRECHOS]
    assert list(df1.columns) == ["trecho_id", "sha1", "vetor"]
    assert list(df1.trecho_id) == ["1:0", "1:1", "2:0"]
    assert list(df1.sha1) == [_sha1(t.texto) for t in TRECHOS]
    for vetor, t in zip(df1.vetor, TRECHOS, strict=True):
        np.testing.assert_allclose(vetor, _unit("passage: " + t.texto), atol=1e-6)
    arquivo = pd.read_parquet(cache)
    assert list(arquivo.columns) == ["trecho_id", "sha1", "vetor"]
    assert list(arquivo.trecho_id) == ["1:0", "1:1", "2:0"]
    assert list(arquivo.sha1) == list(df1.sha1)
    np.testing.assert_array_equal(np.stack(arquivo.vetor), np.stack(df1.vetor))

    _proibir_modelo(monkeypatch)
    df2 = gerar("e5-base", TRECHOS, cache)

    assert list(df2.trecho_id) == list(df1.trecho_id)
    assert list(df2.sha1) == list(df1.sha1)
    np.testing.assert_array_equal(np.stack(df2.vetor), np.stack(df1.vetor))


def test_texto_alterado_recodifica_so_esse_trecho(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    _usar(monkeypatch, Codificador())
    antes = gerar("e5-base", TRECHOS, cache)
    novo = TRECHOS[1]._replace(texto="Enunciado um.\n\ndispensa de licitação alterada")
    cod = _usar(monkeypatch, Codificador())

    depois = gerar("e5-base", [TRECHOS[0], novo, TRECHOS[2]], cache)

    assert cod.textos == ["passage: " + novo.texto]
    assert list(depois.trecho_id) == ["1:0", "1:1", "2:0"]
    assert depois.sha1[1] == _sha1(novo.texto) != antes.sha1[1]
    np.testing.assert_allclose(depois.vetor[1], _unit("passage: " + novo.texto), atol=1e-6)
    for i in (0, 2):
        assert depois.sha1[i] == antes.sha1[i]
        np.testing.assert_array_equal(depois.vetor[i], antes.vetor[i])
    assert list(pd.read_parquet(cache).sha1) == list(depois.sha1)


def test_mesmo_texto_com_outro_trecho_id_reutiliza_pelo_sha1(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    _usar(monkeypatch, Codificador())
    gerar("e5-base", TRECHOS, cache)
    renomeados = [t._replace(id=f"9:{i}", documento_id="9") for i, t in enumerate(TRECHOS)]
    _proibir_modelo(monkeypatch)

    df = gerar("e5-base", renomeados, cache)

    assert list(df.trecho_id) == ["9:0", "9:1", "9:2"]
    assert list(pd.read_parquet(cache).trecho_id) == ["9:0", "9:1", "9:2"]
    for vetor, t in zip(df.vetor, renomeados, strict=True):
        np.testing.assert_allclose(vetor, _unit("passage: " + t.texto), atol=1e-6)


def test_texto_repetido_e_codificado_uma_vez_com_uma_linha_por_trecho(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    repetido = Trecho("3:0", "3", 0, TRECHOS[2].texto, 0)
    cod = _usar(monkeypatch, Codificador())

    df = gerar("e5-base", [*TRECHOS, repetido], cache)

    assert cod.textos == ["passage: " + t.texto for t in TRECHOS]
    assert list(df.trecho_id) == ["1:0", "1:1", "2:0", "3:0"]
    assert list(pd.read_parquet(cache).trecho_id) == ["1:0", "1:1", "2:0", "3:0"]
    np.testing.assert_array_equal(df.vetor[3], df.vetor[2])


def test_prefixos_passage_e_query_chegam_ao_codificador(tmp_path, monkeypatch):
    cod = _usar(monkeypatch, Codificador())

    gerar("e5-base", TRECHOS[:1], tmp_path / "e5-base.parquet")
    consulta = codificar_consulta("e5-base", "dispensa de licitação")

    assert cod.chamadas == [["passage: " + TRECHOS[0].texto], ["query: dispensa de licitação"]]
    assert consulta.shape == (768,)
    np.testing.assert_allclose(consulta, _unit("query: dispensa de licitação"), atol=1e-6)


def test_batch_size_configurado_chega_ao_codificador(tmp_path, monkeypatch):
    cod = _usar(monkeypatch, Codificador())

    gerar("e5-base", TRECHOS, tmp_path / "e5-base.parquet", batch_size=8)

    assert cod.batch_sizes == [8]


def test_vetores_tem_norma_1(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    _usar(monkeypatch, Codificador())

    df = gerar("e5-base", TRECHOS, cache)
    consulta = codificar_consulta("e5-base", "licitação")

    for vetores in (np.stack(df.vetor), np.stack(pd.read_parquet(cache).vetor)):
        assert np.all(np.abs(np.linalg.norm(vetores, axis=1) - 1) <= 1e-3)
    assert abs(np.linalg.norm(consulta) - 1) <= 1e-3


def test_parquet_guarda_a_identidade_de_codificacao(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    _usar(monkeypatch, Codificador())

    gerar("e5-base", TRECHOS, cache)

    assert _identidade_gravada(cache) == IDENTIDADE


def _sem_metadados(monkeypatch, cache):
    pq.write_table(pq.read_table(cache).replace_schema_metadata(None), cache)


def _metadados_com_normalizar_falso(monkeypatch, cache):
    tabela = pq.read_table(cache)
    identidade = json.loads(tabela.schema.metadata[CHAVE])
    identidade["parametros"]["normalizar"] = False
    pq.write_table(tabela.replace_schema_metadata({CHAVE: json.dumps(identidade)}), cache)


def _vetores_de_outra_dimensao(monkeypatch, cache):
    tabela = pq.read_table(cache)
    df = tabela.to_pandas()
    df["vetor"] = [v[:3] for v in df.vetor]
    curta = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(curta.replace_schema_metadata(tabela.schema.metadata), cache)


def _mudar_registro(**campos):
    def mudar(monkeypatch, cache):
        monkeypatch.setitem(MODELOS, "e5-base", MODELOS["e5-base"]._replace(**campos))

    return mudar


@pytest.mark.parametrize(
    "alterar",
    [
        _sem_metadados,
        _mudar_registro(hf_id="intfloat/outro-modelo-768"),
        _mudar_registro(revisao="0" * 40),
        _mudar_registro(prefixo_trecho="passagem: "),
        _mudar_registro(max_tokens=256),
        _metadados_com_normalizar_falso,
        _vetores_de_outra_dimensao,
    ],
    ids=[
        "sem-metadados",
        "outro-modelo",
        "outra-revisao",
        "outro-prefixo",
        "outro-limite-de-tokens",
        "outra-normalizacao",
        "vetores-de-outra-dimensao",
    ],
)
def test_cache_incompativel_falha_sem_banco_antes_de_codificar(tmp_path, monkeypatch, alterar):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cache = tmp_path / "e5-base.parquet"
    _usar(monkeypatch, Codificador())
    gerar("e5-base", TRECHOS, cache)
    alterar(monkeypatch, cache)
    conteudo = cache.read_bytes()
    _proibir_modelo(monkeypatch)

    with pytest.raises(CacheIncompativel, match=REGENERAR):
        gerar("e5-base", TRECHOS, cache)

    assert cache.read_bytes() == conteudo


def test_regenerar_cria_cache_com_identidade_nova_sem_linhas_antigas(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    saiu = Trecho("7:0", "7", 0, "Trecho que saiu do corpus.", 0)
    _cache_de_outra_revisao(monkeypatch, cache, [*TRECHOS, saiu])
    cod = _usar(monkeypatch, Codificador())

    df = gerar("e5-base", TRECHOS, cache, regenerar=True)

    assert cod.textos == ["passage: " + t.texto for t in TRECHOS]
    assert _identidade_gravada(cache) == IDENTIDADE
    arquivo = pd.read_parquet(cache)
    assert list(arquivo.trecho_id) == ["1:0", "1:1", "2:0"]
    # Os vetores antigos vieram da semente 1; os da regeneração, da semente 0.
    for vetores in (df.vetor, arquivo.vetor):
        for vetor, t in zip(vetores, TRECHOS, strict=True):
            np.testing.assert_allclose(vetor, _unit("passage: " + t.texto), atol=1e-6)


def _escrita_que_quebra(tabela, destino, **kwargs):
    Path(destino).write_bytes(b"PAR1 parcial")
    raise OSError("disco cheio")


@pytest.mark.parametrize("falha", ["codificador", "escrita"])
def test_falha_antes_da_substituicao_preserva_o_arquivo_anterior(tmp_path, monkeypatch, falha):
    cache = tmp_path / "e5-base.parquet"
    _cache_de_outra_revisao(monkeypatch, cache, TRECHOS)
    conteudo = cache.read_bytes()
    if falha == "codificador":
        _usar(monkeypatch, Codificador(falhar_na_chamada=1))
        erro = RuntimeError
    else:
        _usar(monkeypatch, Codificador())
        monkeypatch.setattr(embeddings.pq, "write_table", _escrita_que_quebra)
        erro = OSError

    with pytest.raises(erro):
        gerar("e5-base", TRECHOS, cache, regenerar=True)

    assert cache.read_bytes() == conteudo
    assert [p.name for p in tmp_path.iterdir()] == ["e5-base.parquet"]


def test_falha_no_segundo_bloco_mantem_o_primeiro_e_a_retomada_codifica_o_resto(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(embeddings, "BLOCO", 2)
    cache = tmp_path / "e5-base.parquet"
    trechos = [Trecho(f"{i}:0", str(i), 0, f"Enunciado {i}.", 0) for i in range(5)]
    _cache_de_outra_revisao(monkeypatch, cache, trechos)
    _usar(monkeypatch, Codificador(falhar_na_chamada=2))

    with pytest.raises(RuntimeError):
        gerar("e5-base", trechos, cache, regenerar=True)

    assert _identidade_gravada(cache) == IDENTIDADE
    assert list(pd.read_parquet(cache).trecho_id) == ["0:0", "1:0"]

    cod = _usar(monkeypatch, Codificador())
    df = gerar("e5-base", trechos, cache)  # retomada sem --regenerar usa o cache novo

    assert cod.textos == ["passage: " + t.texto for t in trechos[2:]]
    assert list(df.trecho_id) == [t.id for t in trechos]
    for vetor, t in zip(df.vetor, trechos, strict=True):
        np.testing.assert_allclose(vetor, _unit("passage: " + t.texto), atol=1e-6)
