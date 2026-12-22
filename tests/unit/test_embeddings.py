import functools
import hashlib
import json
import sys
import threading
import weakref
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from projeto_b import dispositivos, embeddings, jina
from projeto_b.embeddings import CacheIncompativel, codificar_consulta, gerar
from projeto_b.fatiamento import Trecho
from projeto_b.modelos import MODELOS

CHAVE = b"projeto_b.identidade"
ESCOLHER, CARREGAR = dispositivos.escolher, embeddings._carregar  # o conftest troca os dois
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


# Escolha do dispositivo na geração (RF03.5-10)

CINCO = [Trecho(f"{i}:0", str(i), 0, f"Enunciado {i}.", 0) for i in range(5)]


class FaltaMemoria(RuntimeError):
    pass


class Maquina:
    """PyTorch falso e codificadores de CPU e GPU; a medição gravada dá a vitória a `vencedor`."""

    def __init__(self, monkeypatch, vencedor: str, trechos=CINCO):
        self.cuda_disponivel = True
        self.verificacoes = 0
        self.gpus: list[weakref.ref] = []
        self.vivas_ao_liberar: list[int] = []
        self.carregar_gpu = Codificador
        self.textos_gpu: list[list[str]] = []
        self.torch = SimpleNamespace(
            __version__="2",
            version=SimpleNamespace(cuda="13.0"),
            get_num_threads=lambda: 1,
            ones=self._ones,
            cuda=SimpleNamespace(
                is_available=lambda: self.cuda_disponivel,
                synchronize=lambda: None,
                empty_cache=self._liberar,
                get_device_properties=lambda: SimpleNamespace(name="GPU", total_memory=1),
                OutOfMemoryError=FaltaMemoria,
                AcceleratorError=FaltaMemoria,
                DeferredCudaCallError=FaltaMemoria,
            ),
        )
        monkeypatch.setattr(dispositivos, "_torch", lambda: self.torch)
        monkeypatch.setattr(dispositivos, "_driver", lambda: "1")
        monkeypatch.setattr(dispositivos, "_cpu", lambda: "CPU")
        monkeypatch.setattr(dispositivos, "escolher", ESCOLHER)
        tempos = {"cpu": 100, "cuda": 50 if vencedor == "cuda" else 200}
        relogio = iter(
            t for d in tempos for i in range(4) for t in (i * 10**9, i * 10**9 + tempos[d])
        )
        dispositivos.comparar(
            embeddings.identidade_atual("e5-base"),
            32,
            ["passage: " + t.texto for t in trechos],
            lambda dispositivo: Codificador(),
            relogio.__next__,
        )
        self.verificacoes = 0
        self.vivas_ao_liberar.clear()
        self.cpu = _usar(monkeypatch, Codificador())
        monkeypatch.setattr(embeddings, "_carregar", self._carregar)

    def _ones(self, formato, device):
        self.verificacoes += 1
        return np.ones(formato)

    def _liberar(self):
        self.vivas_ao_liberar.append(sum(ref() is not None for ref in self.gpus))

    def _carregar(self, slug, dispositivo):
        assert (slug, dispositivo) == ("e5-base", "cuda")
        gpu = self.carregar_gpu()
        gpu.ciclo = gpu  # como um módulo real, só o coletor de ciclos o libera
        self.textos_gpu = gpu.chamadas
        self.gpus.append(weakref.ref(gpu))
        return gpu

    @staticmethod
    def decisao() -> bytes:
        (arquivo,) = Path("data/cache/dispositivos").iterdir()
        return arquivo.read_bytes()


def _prefixados(trechos) -> list[str]:
    return ["passage: " + t.texto for t in trechos]


def _conferir_vetores(df, trechos) -> None:
    assert list(df.trecho_id) == [t.id for t in trechos]
    for vetor, t in zip(df.vetor, trechos, strict=True):
        np.testing.assert_allclose(vetor, _unit("passage: " + t.texto), atol=1e-6)


def test_auto_escolhe_so_com_faltantes_e_pelos_textos_pendentes(tmp_path, monkeypatch):
    cache = tmp_path / "e5-base.parquet"
    chamadas = []

    def escolher(identidade, batch_size, textos, carregar):
        chamadas.append((identidade, batch_size, list(textos), carregar("cuda")))
        return dispositivos.Escolha("cpu", "cpu", None)

    monkeypatch.setattr(dispositivos, "escolher", escolher)
    monkeypatch.setattr(embeddings, "_carregar", lambda slug, dispositivo: (slug, dispositivo))
    _usar(monkeypatch, Codificador())
    gerar("e5-base", TRECHOS[:1], cache)
    chamadas.clear()

    gerar("e5-base", TRECHOS, cache, batch_size=8)
    gerar("e5-base", TRECHOS, cache)  # completo: nenhuma calibração

    assert chamadas == [(IDENTIDADE, 8, _prefixados(TRECHOS[1:]), ("e5-base", "cuda"))]


def test_cpu_vencedora_gera_na_cpu_mesmo_com_gpu_disponivel(tmp_path, monkeypatch):
    maquina = Maquina(monkeypatch, vencedor="cpu")

    df = gerar("e5-base", CINCO, tmp_path / "e5-base.parquet")

    _conferir_vetores(df, CINCO)
    assert maquina.cpu.textos == _prefixados(CINCO)
    assert maquina.gpus == [] and maquina.verificacoes == 0


def test_gpu_vencedora_e_conferida_e_gera_tudo_na_gpu(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(embeddings, "BLOCO", 2)
    maquina = Maquina(monkeypatch, vencedor="cuda")
    capsys.readouterr()

    df = gerar("e5-base", CINCO, tmp_path / "e5-base.parquet")

    _conferir_vetores(df, CINCO)
    assert maquina.verificacoes == 1
    assert len(maquina.gpus) == 1  # o mesmo modelo nos três blocos
    assert [len(lote) for lote in maquina.textos_gpu] == [2, 2, 1]
    assert maquina.cpu.textos == []
    assert maquina.vivas_ao_liberar == [0]
    assert "usando cuda (preferência: cuda)" in capsys.readouterr().out


def test_cuda_ausente_gera_na_cpu_sem_mudar_a_preferencia(tmp_path, monkeypatch, capsys):
    maquina = Maquina(monkeypatch, vencedor="cuda")
    antes = maquina.decisao()
    maquina.cuda_disponivel = False

    df = gerar("e5-base", CINCO, tmp_path / "e5-base.parquet")

    _conferir_vetores(df, CINCO)
    assert maquina.cpu.textos == _prefixados(CINCO) and maquina.gpus == []
    assert maquina.decisao() == antes
    saida = capsys.readouterr().out
    assert "usando cpu (preferência: cuda; CUDA indisponível no PyTorch instalado)" in saida


@pytest.mark.parametrize("dispositivo", ["auto", "cuda"])
def test_sem_memoria_no_segundo_bloco_refaz_so_esse_bloco_na_cpu(
    tmp_path, monkeypatch, capsys, dispositivo
):
    monkeypatch.setattr(embeddings, "BLOCO", 2)
    cache = tmp_path / "e5-base.parquet"
    maquina = Maquina(monkeypatch, vencedor="cuda")
    antes = maquina.decisao()

    class SemMemoria(Codificador):
        def encode(self, textos, **kwargs):
            if len(self.chamadas) == 1:
                self.chamadas.append(list(textos))
                assert list(pd.read_parquet(cache).trecho_id) == ["0:0", "1:0"]  # 1º bloco salvo
                raise FaltaMemoria("CUDA out of memory.\nPilha longa")
            return super().encode(textos, **kwargs)

    maquina.carregar_gpu = SemMemoria
    capsys.readouterr()

    df = gerar("e5-base", CINCO, cache, dispositivo=dispositivo)

    _conferir_vetores(df, CINCO)
    _conferir_vetores(pd.read_parquet(cache), CINCO)
    assert maquina.textos_gpu == [_prefixados(CINCO[:2]), _prefixados(CINCO[2:4])]
    assert maquina.cpu.chamadas == [_prefixados(CINCO[2:4]), _prefixados(CINCO[4:])]
    assert maquina.vivas_ao_liberar == [0]  # o modelo da GPU já tinha sido solto
    assert maquina.decisao() == antes
    preferencia = "cuda" if dispositivo == "auto" else "não consultada, modo manual"
    assert (
        "a GPU falhou (FaltaMemoria: CUDA out of memory.); usando cpu a partir deste bloco "
        f"(preferência: {preferencia})"
    ) in capsys.readouterr().out


def test_sem_memoria_ao_carregar_o_modelo_gera_tudo_na_cpu(tmp_path, monkeypatch):
    maquina = Maquina(monkeypatch, vencedor="cuda")

    def carregar():
        raise FaltaMemoria("CUDA out of memory")

    maquina.carregar_gpu = carregar

    df = gerar("e5-base", CINCO, tmp_path / "e5-base.parquet")

    _conferir_vetores(df, CINCO)
    assert maquina.cpu.textos == _prefixados(CINCO)


def test_erro_que_nao_e_da_gpu_e_propagado(tmp_path, monkeypatch):
    maquina = Maquina(monkeypatch, vencedor="cuda")
    maquina.carregar_gpu = lambda: Codificador(falhar_na_chamada=1)

    with pytest.raises(RuntimeError, match="codificador caiu"):
        gerar("e5-base", CINCO, tmp_path / "e5-base.parquet")

    assert maquina.cpu.textos == []


@pytest.mark.parametrize(
    ("dispositivo", "cuda", "usado", "saida"),
    [
        ("cpu", True, "cpu", "usando cpu (preferência: não consultada, modo manual)"),
        ("cuda", True, "cuda", "usando cuda (preferência: não consultada, modo manual)"),
        ("cuda", False, "cpu", "modo manual; CUDA indisponível no PyTorch instalado)"),
    ],
)
def test_modo_manual_nao_consulta_nem_altera_a_preferencia(
    tmp_path, monkeypatch, capsys, dispositivo, cuda, usado, saida
):
    # A medição gravada aponta sempre o outro dispositivo.
    maquina = Maquina(monkeypatch, vencedor="cuda" if dispositivo == "cpu" else "cpu")
    antes = maquina.decisao()
    maquina.cuda_disponivel = cuda
    monkeypatch.setattr(dispositivos, "escolher", lambda *a: pytest.fail("preferência consultada"))

    df = gerar("e5-base", CINCO, tmp_path / "e5-base.parquet", dispositivo=dispositivo)

    _conferir_vetores(df, CINCO)
    assert (maquina.cpu.textos == _prefixados(CINCO)) == (usado == "cpu")
    assert len(maquina.gpus) == (usado == "cuda")
    assert maquina.decisao() == antes
    assert saida in capsys.readouterr().out


def test_consulta_usa_a_cpu_sem_passar_pela_comparacao(monkeypatch):
    maquina = Maquina(monkeypatch, vencedor="cuda")
    monkeypatch.setattr(dispositivos, "escolher", lambda *a: pytest.fail("comparação na consulta"))

    codificar_consulta("e5-base", "licitação")

    assert maquina.cpu.textos == ["query: licitação"] and maquina.gpus == []


@pytest.mark.parametrize("dispositivo", ["cpu", "cuda"])
def test_carregar_usa_revisao_limite_e_precisao_iguais_nos_dois_dispositivos(
    monkeypatch, dispositivo
):
    pedidos = []

    def sentence_transformer(modelo, **kwargs):
        pedidos.append((modelo, kwargs))
        return SimpleNamespace()

    falso = SimpleNamespace(SentenceTransformer=sentence_transformer)
    monkeypatch.setitem(sys.modules, "sentence_transformers", falso)

    modelo = CARREGAR("bge-m3", dispositivo)

    assert modelo.max_seq_length == 8192
    assert CARREGAR("bge-m3", dispositivo) is not modelo  # nunca compartilhado
    assert pedidos[0] == (
        "BAAI/bge-m3",
        {
            "revision": "5617a9f61b028005a4858fdac845db406aefb181",
            "device": dispositivo,
            "model_kwargs": {"dtype": "float32"},
        },
    )


# Consulta codificada na GPU (feature 03, P1 GPU)


@pytest.fixture
def consultas(monkeypatch):
    """Máquina com GPU utilizável e nenhuma consulta feita; a semente do vetor diz quem o gerou."""
    monkeypatch.setattr(embeddings, "_gpu_consultas", {})
    maquina = Maquina(monkeypatch, vencedor="cpu")  # a medição gravada não é consultada
    maquina.carregar_gpu = lambda: Codificador(semente=1)
    return maquina


def _da_gpu(vetor, texto) -> None:
    np.testing.assert_allclose(vetor, _unit("query: " + texto, semente=1), atol=1e-6)


def _da_cpu(vetor, texto) -> None:
    np.testing.assert_allclose(vetor, _unit("query: " + texto), atol=1e-6)


def _linhas(capsys) -> list[str]:
    return [x for x in capsys.readouterr().out.splitlines() if x.startswith("e5-base: ")]


def test_consultas_na_gpu_com_uma_verificacao_e_uma_carga(consultas, monkeypatch, capsys):
    monkeypatch.setattr(dispositivos, "escolher", lambda *a: pytest.fail("comparação na consulta"))

    for texto in ("um", "dois", "três"):
        _da_gpu(codificar_consulta("e5-base", texto, "cuda"), texto)

    assert consultas.textos_gpu == [["query: um"], ["query: dois"], ["query: três"]]
    assert consultas.cpu.textos == []
    assert consultas.verificacoes == 1 and len(consultas.gpus) == 1
    assert _linhas(capsys) == ["e5-base: consultas usando cuda"]


def _cuda_ausente(maquina):
    maquina.cuda_disponivel = False
    return "CUDA indisponível no PyTorch instalado"


def _cuda_reprovada(maquina):
    def ones(formato, device):
        raise RuntimeError("no kernel image is available")

    maquina.torch.ones = ones
    return "RuntimeError: no kernel image is available"


@pytest.mark.parametrize("quebrar", [_cuda_ausente, _cuda_reprovada])
def test_consulta_sem_cuda_utilizavel_sai_da_cpu(consultas, capsys, quebrar):
    motivo = quebrar(consultas)

    _da_cpu(codificar_consulta("e5-base", "um", "cuda"), "um")
    consultas.cuda_disponivel = True
    consultas.torch.ones = consultas._ones
    _da_cpu(codificar_consulta("e5-base", "dois", "cuda"), "dois")  # não verifica de novo

    assert consultas.gpus == [] and consultas.verificacoes == 0
    assert _linhas(capsys) == [f"e5-base: consultas usando cpu ({motivo})"]


def test_consulta_com_falha_na_carga_da_gpu_fica_na_cpu(consultas, capsys):
    cargas = []

    def carregar():
        cargas.append(1)
        raise FaltaMemoria("CUDA out of memory.\nPilha longa")

    consultas.carregar_gpu = carregar

    for texto in ("um", "dois"):
        _da_cpu(codificar_consulta("e5-base", texto, "cuda"), texto)

    assert len(cargas) == 1 and consultas.verificacoes == 1
    assert consultas.vivas_ao_liberar == [0]
    assert _linhas(capsys) == [
        "e5-base: a GPU falhou (FaltaMemoria: CUDA out of memory.); consultas usando cpu"
    ]


def test_consulta_que_falha_na_gpu_e_refeita_na_cpu_que_segue(consultas, capsys):
    class SemMemoria(Codificador):
        def encode(self, textos, **kwargs):
            vetores = super().encode(textos, **kwargs)
            if len(self.chamadas) == 2:
                raise FaltaMemoria("CUDA out of memory.\nPilha longa")
            return vetores

    consultas.carregar_gpu = lambda: SemMemoria(semente=1)

    _da_gpu(codificar_consulta("e5-base", "um", "cuda"), "um")
    _da_cpu(codificar_consulta("e5-base", "dois", "cuda"), "dois")
    _da_cpu(codificar_consulta("e5-base", "três", "cuda"), "três")

    assert consultas.textos_gpu == [["query: um"], ["query: dois"]]
    assert consultas.cpu.chamadas == [["query: dois"], ["query: três"]]
    assert consultas.verificacoes == 1 and len(consultas.gpus) == 1
    assert consultas.vivas_ao_liberar == [0]  # o modelo da GPU já tinha sido solto
    assert _linhas(capsys) == [
        "e5-base: consultas usando cuda",
        "e5-base: a GPU falhou (FaltaMemoria: CUDA out of memory.); consultas usando cpu",
    ]


def test_erro_da_consulta_que_nao_e_da_gpu_e_propagado_sem_desligar_a_gpu(consultas):
    consultas.carregar_gpu = lambda: Codificador(semente=1, falhar_na_chamada=1)

    with pytest.raises(RuntimeError, match="codificador caiu"):
        codificar_consulta("e5-base", "um", "cuda")
    _da_gpu(codificar_consulta("e5-base", "dois", "cuda"), "dois")

    assert consultas.cpu.textos == [] and consultas.vivas_ao_liberar == []
    assert consultas.verificacoes == 1 and len(consultas.gpus) == 1


def test_erro_da_carga_que_nao_e_da_gpu_e_propagado_sem_desligar_a_gpu(consultas):
    def carregar():
        raise OSError("pesos ausentes")

    consultas.carregar_gpu = carregar
    with pytest.raises(OSError, match="pesos ausentes"):
        codificar_consulta("e5-base", "um", "cuda")
    consultas.carregar_gpu = lambda: Codificador(semente=1)

    _da_gpu(codificar_consulta("e5-base", "um", "cuda"), "um")
    assert consultas.cpu.textos == []


def test_cada_modelo_tem_a_sua_gpu_e_a_sua_falha(consultas, monkeypatch):
    cargas = []

    def carregar(slug, dispositivo):
        cargas.append((slug, dispositivo))
        if slug == "e5-base":
            raise FaltaMemoria("CUDA out of memory")
        return Codificador(semente=2)

    monkeypatch.setattr(embeddings, "_carregar", carregar)

    _da_cpu(codificar_consulta("e5-base", "um", "cuda"), "um")
    for _ in range(2):  # o bge-m3 não tem prefixo
        vetor = codificar_consulta("bge-m3", "um", "cuda")
        np.testing.assert_allclose(vetor, _unit("um", semente=2), atol=1e-6)

    assert cargas == [("e5-base", "cuda"), ("bge-m3", "cuda")]
    assert consultas.verificacoes == 2


def test_consultas_simultaneas_carregam_o_modelo_uma_vez(consultas):
    segunda_carga = threading.Event()

    def carregar():
        if consultas.gpus:
            segunda_carga.set()
        else:
            consultas.gpus.append(lambda: None)
            segunda_carga.wait(0.3)  # dá tempo de a outra thread carregar também, se puder
        return Codificador(semente=1)

    consultas.carregar_gpu = carregar
    threads = [
        threading.Thread(target=codificar_consulta, args=("e5-base", "um", "cuda"))
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not segunda_carga.is_set()
    assert consultas.textos_gpu == [["query: um"], ["query: um"]]


def test_consultas_simultaneas_carregam_o_modelo_da_cpu_uma_vez(monkeypatch):
    cod, cargas, segunda_carga = Codificador(), [], threading.Event()

    def carregar(slug, dispositivo):
        cargas.append((slug, dispositivo))
        if len(cargas) > 1:
            segunda_carga.set()
        segunda_carga.wait(0.3)  # dá tempo de a outra thread carregar também, se puder
        return cod

    monkeypatch.setattr(embeddings, "_carregar", carregar)
    cache_vazio = functools.cache(embeddings._modelo.__wrapped__)
    monkeypatch.setattr(embeddings, "_modelo", cache_vazio)
    threads = [
        threading.Thread(target=codificar_consulta, args=("e5-base", "um")) for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert cargas == [("e5-base", "cpu")]
    assert cod.chamadas == [["query: um"], ["query: um"]]


def test_consultas_simultaneas_na_cpu_sao_codificadas_uma_de_cada_vez(monkeypatch):
    em_curso, sobrepostas, segunda = [], [], threading.Event()

    class Lento(Codificador):
        def encode(self, textos, **kwargs):
            em_curso.append(textos)
            if len(em_curso) > 1:
                sobrepostas.append(textos)
                segunda.set()
            segunda.wait(0.3)  # dá tempo de a outra thread entrar também, se puder
            em_curso.remove(textos)
            return super().encode(textos, **kwargs)

    cod = Lento()
    monkeypatch.setattr(embeddings, "_modelo", lambda slug: cod)
    threads = [
        threading.Thread(target=codificar_consulta, args=("e5-base", t)) for t in ("um", "dois")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sobrepostas == []
    assert sorted(cod.chamadas) == [["query: dois"], ["query: um"]]


@pytest.mark.parametrize("argumentos", [(), ("cpu",)])
def test_consulta_sem_pedir_a_gpu_usa_a_cpu(consultas, argumentos):
    codificar_consulta("e5-base", "um", "cuda")  # nem com o modelo já carregado na GPU

    _da_cpu(codificar_consulta("e5-base", "dois", *argumentos), "dois")

    assert consultas.textos_gpu == [["query: um"]]
    assert consultas.cpu.textos == ["query: dois"]


def test_consulta_da_jina_ignora_o_dispositivo(consultas, monkeypatch, capsys):
    vetor = _unit("vetor da API")
    pedidos = []

    def codificar(textos, task):
        pedidos.append((textos, task))
        return [vetor], 3

    monkeypatch.setattr(jina, "codificar", codificar)
    capsys.readouterr()

    assert codificar_consulta("jina", "um", "cuda") is vetor
    assert pedidos == [(["um"], "retrieval.query")]
    assert consultas.verificacoes == 0 and consultas.gpus == []
    assert capsys.readouterr().out == ""
