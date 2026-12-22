"""T6 da feature 02: provedores, dispositivos e modelo_emb, dirigidos pela CLI."""

import hashlib
import json
from types import SimpleNamespace

import httpx
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest
from sqlalchemy import text

from projeto_b import busca, config, dados, dispositivos, embeddings, ingestao, jina, modelos
from projeto_b import db as db_mod
from projeto_b.__main__ import main
from projeto_b.fatiamento import fatiar

pytestmark = pytest.mark.integration

TRECHOS, TEXTOS = 33, 32  # o mini-corpus tem um texto repetido
LOTE = 8  # 32 textos em 4 lotes
TOKENS_POR_TEXTO = 3
BGE = {
    "versao_formato": 1,
    "modelo_id": "BAAI/bge-m3",
    "revisao": "5617a9f61b028005a4858fdac845db406aefb181",
    "dim": 1024,
    "parametros": {
        "prefixo_consulta": "",
        "prefixo_trecho": "",
        "normalizar": True,
        "max_tokens": 8192,
    },
}
JINA_A = {
    "versao_formato": 1,
    "modelo_id": "jina-a",
    "revisao": None,
    "dim": 1024,
    "parametros": {
        "task_consulta": "retrieval.query",
        "task_trecho": "retrieval.passage",
        "normalizar": True,
        "truncar": True,
    },
}
JINA_B = JINA_A | {"modelo_id": "jina-b"}


class ApiJina:
    """API falsa: o vetor depende do modelo pedido, e `falhar_apos` lotes tudo vira 503."""

    def __init__(self, vetor):
        self.vetor = vetor
        self.pedidos: list[dict] = []
        self.falhar_apos: int | None = None

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        if self.falhar_apos is not None and len(self.pedidos) >= self.falhar_apos:
            return httpx.Response(503, text="fora do ar")
        corpo = json.loads(pedido.content)
        self.pedidos.append(corpo)
        itens = [
            {"index": i, "embedding": self.esperado(corpo["model"], t, corpo["dimensions"])}
            for i, t in enumerate(corpo["input"])
        ]
        uso = {"total_tokens": TOKENS_POR_TEXTO * len(itens)}
        return httpx.Response(200, json={"data": itens, "usage": uso})

    def esperado(self, modelo: str, texto: str, dim: int = 1024) -> list[float]:
        return self.vetor(f"{modelo} {texto}", dim).tolist()

    @property
    def textos(self) -> list[str]:
        return [t for corpo in self.pedidos for t in corpo["input"]]


@pytest.fixture
def api(mini, monkeypatch) -> ApiJina:
    api = ApiJina(mini.vetor)
    cliente = httpx.Client(transport=httpx.MockTransport(api))
    monkeypatch.setattr(jina, "_cliente", lambda: cliente)
    monkeypatch.setattr(jina.time, "sleep", lambda s: None)
    monkeypatch.setattr(jina, "LOTE", LOTE)
    monkeypatch.setenv("JINA_MODEL", "jina-a")
    return api


def _cache(slug: str):
    return config.DATA_DIR / "cache" / "emb" / f"{slug}.parquet"


def _sha1(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def _identidade(slug: str) -> dict:
    return json.loads(pq.read_schema(_cache(slug)).metadata[embeddings.CHAVE])


def _uso() -> dict:
    return json.loads((config.DATA_DIR / "resultados" / "jina_uso.json").read_text("utf-8"))


def _alterar_doc(mini, chave="10001", texto="Enunciado alterado.") -> None:
    caminho = mini.raw / "doc.csv"
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    df.loc[df.KEY == chave, "ENUNCIADO"] = texto
    df.to_csv(caminho, index=False, lineterminator="\n")


def _trechos(eng) -> dict[str, str]:
    with eng.connect() as conn:
        return dict(conn.execute(text("SELECT id, texto FROM trecho")).all())


def _registros(eng) -> dict[str, tuple[dict, bool]]:
    with eng.connect() as conn:
        linhas = conn.execute(text("SELECT slug, identidade, disponivel FROM modelo_emb"))
        return {slug: (identidade, disponivel) for slug, identidade, disponivel in linhas}


def _vetores(eng, slug: str) -> dict[str, np.ndarray]:
    with eng.connect() as conn:
        linhas = conn.execute(text(f"SELECT trecho_id, vetor FROM {modelos.tabela(slug)}"))
        return {tid: v.to_numpy() for tid, v in linhas}


def _tipo_e_indice(eng, slug: str) -> tuple[str, list[str]]:
    tabela = modelos.tabela(slug)
    with eng.connect() as conn:
        tipo = conn.scalar(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = to_regclass(:t) AND attname = 'vetor'"
            ),
            {"t": tabela},
        )
        indices = conn.scalars(
            text("SELECT indexdef FROM pg_indexes WHERE tablename = :t ORDER BY 1"), {"t": tabela}
        ).all()
    return tipo, indices


def _estado(eng, slug: str) -> tuple:
    """Tudo o que uma falha tem de devolver como estava."""
    with eng.connect() as conn:
        registro = conn.execute(text("SELECT * FROM modelo_emb ORDER BY slug")).all()
        linhas = conn.execute(
            text(f"SELECT trecho_id, vetor::text FROM {modelos.tabela(slug)} ORDER BY 1")
        ).all()
    return registro, linhas, _tipo_e_indice(eng, slug), _trechos(eng)


def _conferir_vetores_jina(eng, api, modelo: str, dim: int = 1024) -> None:
    trechos, vetores = _trechos(eng), _vetores(eng, "jina")
    assert vetores.keys() == trechos.keys()
    for tid, v in vetores.items():
        np.testing.assert_allclose(v, api.esperado(modelo, trechos[tid], dim), atol=1e-6)


def _falhar_apos_gravar(monkeypatch, slug: str) -> None:
    original = ingestao._carregar_vetores

    def falhar(conn, s, vetores):
        original(conn, s, vetores)
        if s == slug:
            raise RuntimeError("falha injetada após gravar os vetores")

    monkeypatch.setattr(ingestao, "_carregar_vetores", falhar)


# bge-m3 e cache local


def test_parquet_de_outro_ambiente_carrega_sem_recodificar_nem_calibrar(mini, db, monkeypatch):
    assert main(["embeddar", "--modelo", "bge-m3"]) == 0
    assert main(["embeddar"]) == 0
    bge = mini.codificadores["bge-m3"]
    bge.textos.clear()
    mini.codificador.textos.clear()

    def _proibido(*args):
        raise AssertionError("calibração com o cache completo")

    monkeypatch.setattr(dispositivos, "escolher", _proibido)

    assert main(["ingerir", "--modelos", "e5-base,bge-m3"]) == 0

    assert bge.textos == [] and mini.codificador.textos == []
    trechos, vetores = _trechos(db), _vetores(db, "bge-m3")
    assert len(trechos) == TRECHOS and vetores.keys() == trechos.keys()
    for tid, v in vetores.items():
        np.testing.assert_allclose(v, mini.vetor(trechos[tid], 1024), atol=1e-6)
    tipo, indices = _tipo_e_indice(db, "bge-m3")
    assert tipo == "vector(1024)"
    assert any("USING hnsw (vetor vector_cosine_ops)" in i for i in indices)
    assert _registros(db)["bge-m3"] == (BGE, True)
    assert _registros(db)["e5-base"][1] is True
    with db.connect() as conn:
        modelo_id, dim, gerado_em = conn.execute(
            text("SELECT modelo_id, dim, gerado_em FROM modelo_emb WHERE slug = 'bge-m3'")
        ).one()
    assert (modelo_id, dim) == ("BAAI/bge-m3", 1024) and gerado_em is not None


def test_sha1_diferente_recodifica_so_esse_trecho_e_registra_a_quantidade(mini, db, capsys):
    assert main(["embeddar", "--modelo", "bge-m3"]) == 0
    mini.codificadores["bge-m3"].textos.clear()
    _alterar_doc(mini)
    capsys.readouterr()

    assert main(["ingerir", "--modelos", "bge-m3"]) == 0

    assert mini.codificadores["bge-m3"].textos == [_trechos(db)["10001:0"]]
    assert f"bge-m3: {TRECHOS} trechos, 1 textos a codificar" in capsys.readouterr().out


@pytest.mark.parametrize("gravada", [None, BGE | {"revisao": "0" * 40}], ids=["ausente", "outra"])
def test_parquet_local_sem_identidade_valida_e_rejeitado(mini, db, capsys, gravada):
    assert main(["embeddar", "--modelo", "bge-m3"]) == 0
    metadados = gravada and {embeddings.CHAVE: json.dumps(gravada)}
    pq.write_table(
        pq.read_table(_cache("bge-m3")).replace_schema_metadata(metadados), _cache("bge-m3")
    )
    mini.codificadores["bge-m3"].textos.clear()

    assert main(["ingerir", "--modelos", "bge-m3"]) == 1

    assert "embeddar --modelo bge-m3 --regenerar`" in capsys.readouterr().err
    assert mini.codificadores["bge-m3"].textos == []
    assert _registros(db) == {} and _trechos(db) == {}


# Flags de dispositivo


@pytest.mark.parametrize("comando", [["embeddar"], ["ingerir", "--modelos", "e5-base"]])
def test_dispositivo_manual_chega_a_geracao(mini, monkeypatch, comando):
    gpu = type(mini.codificador)(768)
    carregados = []

    def carregar(slug, dispositivo):
        carregados.append((slug, dispositivo))
        return gpu

    monkeypatch.setattr(embeddings, "_carregar", carregar)
    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(dispositivos, "liberar_cuda", lambda: None)

    assert main([*comando, "--dispositivo", "cuda"]) == 0

    assert carregados == [("e5-base", "cuda")]
    assert len(gpu.textos) == TEXTOS and mini.codificador.textos == []


def test_comparar_dispositivos_so_mede_mesmo_com_cache_completo(mini, db, monkeypatch, capsys):
    assert main(["embeddar"]) == 0
    antes = _cache("e5-base").read_bytes()
    mini.codificador.textos.clear()
    monkeypatch.delenv("DATABASE_URL")
    torch = SimpleNamespace(
        __version__="2",
        version=SimpleNamespace(cuda=None),
        get_num_threads=lambda: 1,
        cuda=SimpleNamespace(is_available=lambda: False),
    )
    monkeypatch.setattr(dispositivos, "_torch", lambda: torch)
    medidor = type(mini.codificador)(768)
    monkeypatch.setattr(embeddings, "_carregar", lambda slug, dispositivo: medidor)

    assert main(["embeddar", "--comparar-dispositivos", "--batch-size", "4"]) == 0

    assert _cache("e5-base").read_bytes() == antes
    assert mini.codificador.textos == []
    assert len(medidor.textos) == 4 * 32  # aquecimento e três rodadas
    assert all(t.startswith("passage: ") for t in medidor.textos)
    (arquivo,) = (config.DATA_DIR / "cache" / "dispositivos").glob("*.json")
    decisao = json.loads(arquivo.read_text("utf-8"))
    assert decisao["preferencia"] == "cpu" and decisao["configuracao"]["batch_size"] == 4
    assert "preferência: cpu" in capsys.readouterr().out
    assert _registros(db) == {}  # não ingeriu


@pytest.mark.parametrize(
    "opcoes",
    [
        ["--comparar-dispositivos", "--dispositivo", "cpu"],
        ["--comparar-dispositivos", "--regenerar"],
        ["--modelo", "jina", "--comparar-dispositivos"],
        ["--modelo", "jina", "--dispositivo", "cuda"],
        ["--modelo", "e5-base", "--estimar"],
        ["--modelo", "e5-base", "--confirmar"],
        ["--modelo", "jina", "--estimar", "--confirmar"],
    ],
)
def test_combinacao_sem_sentido_e_uso_invalido(mini, api, opcoes):
    with pytest.raises(SystemExit) as e:
        main(["embeddar", *opcoes])

    assert e.value.code == 2
    assert mini.codificador.textos == [] and api.pedidos == []


# Geração com a Jina


@pytest.mark.parametrize("opcoes", [["--estimar"], [], ["--regenerar"]])
def test_sem_confirmar_so_imprime_a_estimativa(mini, api, capsys, opcoes):
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    antes = _cache("jina").read_bytes()
    capsys.readouterr()

    assert main(["embeddar", "--modelo", "jina", *opcoes]) == 0

    saida = capsys.readouterr().out
    assert f"cerca de {TRECHOS * TOKENS_POR_TEXTO} tokens" in saida and "--confirmar" in saida
    assert _cache("jina").read_bytes() == antes

    _cache("jina").unlink()
    assert main(["embeddar", "--modelo", "jina", *opcoes]) == 0
    assert not _cache("jina").exists()


@pytest.mark.parametrize("variavel", ["JINA_API_KEY", "JINA_MODEL"])
@pytest.mark.parametrize("opcao", ["--estimar", "--confirmar"])
def test_variavel_da_jina_ausente_falha_antes_de_tudo(
    mini, api, monkeypatch, capsys, variavel, opcao
):
    monkeypatch.delenv(variavel)
    monkeypatch.setattr(dados, "baixar", lambda raw: pytest.fail("baixou sem configuração"))

    assert main(["embeddar", "--modelo", "jina", opcao]) == 1

    assert capsys.readouterr().err == f"{variavel} não definida\n"
    assert api.pedidos == []


def test_falha_no_meio_mantem_os_lotes_e_a_retomada_codifica_so_o_resto(
    mini, api, monkeypatch, capsys
):
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(dispositivos, "escolher", lambda *a: pytest.fail("Jina na comparação"))
    api.falhar_apos = 2

    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 1

    assert capsys.readouterr().err == (
        "API Jina falhou após 5 novas tentativas: HTTP 503: fora do ar\n"
    )
    feitos = api.textos
    assert len(feitos) == 2 * LOTE
    parcial = pq.read_table(_cache("jina")).to_pandas()
    assert set(parcial.sha1) == {_sha1(t) for t in feitos}
    assert _identidade("jina") == JINA_A
    assert _uso() == {
        "modelo": "jina-a",
        "dim": 1024,
        "trechos": len(parcial),
        "tokens": 2 * LOTE * TOKENS_POR_TEXTO,
    }

    # Interrupção entre a gravação do parquet e a do relatório: a conta não se perde.
    (config.DATA_DIR / "resultados" / "jina_uso.json").unlink()
    api.falhar_apos = None
    api.pedidos.clear()
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0

    assert len(api.textos) == TEXTOS - 2 * LOTE
    assert set(api.textos).isdisjoint(feitos)
    assert {corpo["task"] for corpo in api.pedidos} == {"retrieval.passage"}
    df = pq.read_table(_cache("jina")).to_pandas()
    assert len(df) == TRECHOS and {len(v) for v in df.vetor} == {1024}
    total = TEXTOS * TOKENS_POR_TEXTO
    assert _uso() == {"modelo": "jina-a", "dim": 1024, "trechos": TRECHOS, "tokens": total}
    agora = total - 2 * LOTE * TOKENS_POR_TEXTO
    assert f"jina: {agora} tokens usados agora, {total} no cache" in capsys.readouterr().out


def test_regeneracao_interrompida_guarda_so_vetores_novos_e_retoma_sem_regenerar(
    mini, api, monkeypatch
):
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    monkeypatch.setenv("JINA_MODEL", "jina-b")
    api.pedidos.clear()
    api.falhar_apos = 0
    antes = _cache("jina").read_bytes()
    assert main(["embeddar", "--modelo", "jina", "--regenerar", "--confirmar"]) == 1
    assert _cache("jina").read_bytes() == antes  # nenhum lote novo: o cache A continua inteiro

    api.falhar_apos = 1
    assert main(["embeddar", "--modelo", "jina", "--regenerar", "--confirmar"]) == 1

    assert _identidade("jina") == JINA_B
    lote_b = {_sha1(t): t for t in api.textos}
    parcial = pq.read_table(_cache("jina")).to_pandas()
    assert set(parcial.sha1) == set(lote_b)  # nada do cache A
    for sha1, vetor in zip(parcial.sha1, parcial.vetor, strict=True):
        np.testing.assert_allclose(vetor, api.esperado("jina-b", lote_b[sha1]), atol=1e-6)
    assert _uso()["tokens"] == LOTE * TOKENS_POR_TEXTO  # a conta recomeça

    api.falhar_apos = None
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0

    assert len(api.textos) == TEXTOS == len(set(api.textos))
    assert _identidade("jina") == JINA_B
    assert _uso() == {
        "modelo": "jina-b",
        "dim": 1024,
        "trechos": TRECHOS,
        "tokens": TEXTOS * TOKENS_POR_TEXTO,
    }


# Ingestão da Jina


def test_ingestao_da_jina_importa_o_cache_sem_chave_nem_requisicao(mini, api, db, monkeypatch):
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    api.pedidos.clear()
    monkeypatch.delenv("JINA_API_KEY")

    assert main(["ingerir", "--modelos", "jina"]) == 0

    assert api.pedidos == []
    assert _registros(db) == {"jina": (JINA_A, True)}
    _conferir_vetores_jina(db, api, "jina-a")


@pytest.mark.parametrize("lotes", [0, 2], ids=["sem-cache", "parcial"])
def test_cache_incompleto_e_rejeitado_sem_requisicao_nem_codificar_os_locais(
    mini, api, db, capsys, lotes
):
    api.falhar_apos = lotes
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 1
    assert _cache("jina").exists() == (lotes > 0)
    api.falhar_apos = None
    api.pedidos.clear()
    capsys.readouterr()

    assert main(["ingerir", "--modelos", "e5-base,jina"]) == 1

    assert api.pedidos == [] and mini.codificador.textos == []
    erro = capsys.readouterr().err
    assert f"faltam {TEXTOS - lotes * LOTE} de {TEXTOS} textos" in erro
    assert "`python -m projeto_b embeddar --modelo jina --confirmar`" in erro
    assert _registros(db) == {} and _trechos(db) == {}


def test_ingestao_da_jina_exige_jina_model(mini, api, monkeypatch, capsys):
    monkeypatch.delenv("JINA_MODEL")

    assert main(["ingerir", "--modelos", "jina"]) == 1

    assert capsys.readouterr().err == "JINA_MODEL não definida\n"


@pytest.mark.parametrize("sem_metadados", [False, True])
def test_cache_de_outra_configuracao_e_rejeitado_sem_banco_e_na_primeira_carga(
    mini, api, db, monkeypatch, capsys, sem_metadados
):
    # Mesmos textos e mesma dimensão: só a identidade gravada no parquet denuncia a origem.
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    if sem_metadados:
        pq.write_table(pq.read_table(_cache("jina")).replace_schema_metadata(None), _cache("jina"))
    else:
        monkeypatch.setenv("JINA_MODEL", "jina-b")
    antes = _cache("jina").read_bytes()
    api.pedidos.clear()
    comando = "`python -m projeto_b embeddar --modelo jina --regenerar --confirmar`"

    assert main(["ingerir", "--modelos", "jina"]) == 1
    assert comando in capsys.readouterr().err
    assert _registros(db) == {} and _trechos(db) == {}

    monkeypatch.delenv("DATABASE_URL")
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 1
    assert comando in capsys.readouterr().err
    assert api.pedidos == []
    assert _cache("jina").read_bytes() == antes


# Identidade publicada


def _publicar_a_e_gerar_b(api, monkeypatch, dim: int = 1024) -> dict:
    """Banco com a Jina A completa e cache da B validado; devolve a identidade B."""
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "jina"]) == 0
    monkeypatch.setenv("JINA_MODEL", "jina-b")
    monkeypatch.setitem(modelos.MODELOS, "jina", modelos.MODELOS["jina"]._replace(dim=dim))
    assert main(["embeddar", "--modelo", "jina", "--regenerar", "--confirmar"]) == 0
    api.pedidos.clear()
    return JINA_B | {"dim": dim}


@pytest.mark.parametrize("dim", [1024, 512])
def test_troca_de_identidade_exige_substituicao_explicita(mini, api, db, monkeypatch, capsys, dim):
    identidade_b = _publicar_a_e_gerar_b(api, monkeypatch, dim)
    antes = _estado(db, "jina")
    comando = "`python -m projeto_b ingerir --modelos jina --substituir-modelo`"

    assert main(["ingerir", "--modelos", "jina"]) == 1

    assert comando in capsys.readouterr().err
    assert _estado(db, "jina") == antes
    with db.connect() as conn, pytest.raises(db_mod.ModeloIndisponivel, match="--substituir-mod"):
        busca.densa(conn, "licitação", "jina")
    assert api.pedidos == []  # rejeitada antes de codificar a consulta

    assert main(["ingerir", "--modelos", "jina", "--substituir-modelo"]) == 0

    assert api.pedidos == []
    assert _registros(db) == {"jina": (identidade_b, True)}
    _conferir_vetores_jina(db, api, "jina-b", dim)
    tipo, indices = _tipo_e_indice(db, "jina")
    assert tipo == f"vector({dim})"
    assert any("USING hnsw (vetor vector_cosine_ops)" in i for i in indices)
    with db.connect() as conn:
        assert conn.scalar(text("SELECT dim FROM modelo_emb")) == dim
        assert conn.scalar(text("SELECT modelo_id FROM modelo_emb")) == "jina-b"


def test_registro_de_outra_identidade_sem_tabela_exige_substituicao(
    mini, api, db, monkeypatch, capsys
):
    # Só a ausência simultânea de tabela e registro é primeira carga.
    identidade_b = _publicar_a_e_gerar_b(api, monkeypatch)
    with db.begin() as conn:
        conn.exec_driver_sql("DROP TABLE emb_jina")

    assert main(["ingerir", "--modelos", "jina"]) == 1

    comando = "`python -m projeto_b ingerir --modelos jina --substituir-modelo`"
    assert comando in capsys.readouterr().err
    assert _registros(db) == {"jina": (JINA_A, True)}
    assert _tipo_e_indice(db, "jina") == (None, [])

    assert main(["ingerir", "--modelos", "jina", "--substituir-modelo"]) == 0
    assert _registros(db) == {"jina": (identidade_b, True)}
    _conferir_vetores_jina(db, api, "jina-b")


@pytest.mark.parametrize("dim", [1024, 512])
def test_falha_na_substituicao_mantem_o_modelo_anterior_completo(mini, api, db, monkeypatch, dim):
    _publicar_a_e_gerar_b(api, monkeypatch, dim)
    antes = _estado(db, "jina")
    _falhar_apos_gravar(monkeypatch, "jina")

    with pytest.raises(RuntimeError, match="falha injetada"):
        main(["ingerir", "--modelos", "jina", "--substituir-modelo"])

    assert _estado(db, "jina") == antes
    assert _registros(db) == {"jina": (JINA_A, True)}


def test_cache_e_conferido_antes_da_identidade_publicada(mini, api, db, monkeypatch, capsys):
    # Banco A, cache A, configuração B: o primeiro passo é regenerar, não substituir.
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "jina"]) == 0
    monkeypatch.setenv("JINA_MODEL", "jina-b")

    assert main(["ingerir", "--modelos", "jina", "--substituir-modelo"]) == 1

    assert "--regenerar --confirmar`" in capsys.readouterr().err
    assert _registros(db) == {"jina": (JINA_A, True)}


def test_substituir_nao_refaz_modelo_de_mesma_identidade(mini, db):
    assert main(["ingerir"]) == 0
    antes = _estado(db, "e5-base")

    assert main(["ingerir", "--substituir-modelo"]) == 0

    assert _estado(db, "e5-base") == antes  # inclusive gerado_em


def test_dimensao_no_limite_e_aceita(mini, api, db, monkeypatch):
    monkeypatch.setitem(modelos.MODELOS, "jina", modelos.MODELOS["jina"]._replace(dim=2000))

    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "jina"]) == 0

    tipo, indices = _tipo_e_indice(db, "jina")
    assert tipo == "vector(2000)"
    assert any("USING hnsw (vetor vector_cosine_ops)" in i for i in indices)


def test_dimensao_acima_do_limite_e_rejeitada_antes_de_publicar(mini, api, db, monkeypatch, capsys):
    monkeypatch.setitem(modelos.MODELOS, "jina", modelos.MODELOS["jina"]._replace(dim=2001))

    for comando in (
        ["embeddar", "--modelo", "jina", "--confirmar"],
        ["ingerir", "--modelos", "jina"],
    ):
        assert main(comando) == 1
        assert "2001" in (erro := capsys.readouterr().err) and "2000" in erro
    assert api.pedidos == []

    # Mesmo chamada sem a CLI e com um cache completo dessa dimensão.
    trechos = [
        t
        for d in dados.ler(mini.raw).docs.itertuples()
        for t in fatiar(d.id, d.enunciado, None if pd.isna(d.excerto) else d.excerto)
    ]
    embeddings.gerar("jina", trechos, _cache("jina"))
    with pytest.raises(ValueError, match="2001"):
        ingestao.ingerir(["jina"])
    assert _tipo_e_indice(db, "jina") == (None, [])
    assert _registros(db) == {} and _trechos(db) == {}


# Modelo incompleto, tabela órfã e migração


@pytest.fixture
def bge_inativo(mini, db):
    """e5-base e bge-m3 carregados; depois um texto muda e só o e5-base é atualizado."""
    assert main(["ingerir", "--modelos", "e5-base,bge-m3"]) == 0
    assert [ativo for _, ativo in _registros(db).values()] == [True, True]
    _alterar_doc(mini)
    assert main(["ingerir", "--modelos", "e5-base"]) == 0
    return mini


def test_modelo_nao_atualizado_fica_inativo_e_volta_ao_completar(bge_inativo, db, capsys):
    registros = _registros(db)
    assert registros["bge-m3"] == (BGE, False)
    assert registros["e5-base"][1] is True
    assert "10001:0" not in _vetores(db, "bge-m3")
    bge = bge_inativo.codificadores["bge-m3"]
    bge.textos.clear()
    with (
        db.connect() as conn,
        pytest.raises(db_mod.ModeloIndisponivel, match="ingerir --modelos bge-m3`"),
    ):
        busca.densa(conn, "licitação", "bge-m3")
    assert bge.textos == []

    assert main(["ingerir", "--modelos", "bge-m3"]) == 0

    assert bge.textos == [_trechos(db)["10001:0"]]
    assert _registros(db)["bge-m3"] == (BGE, True)
    assert _vetores(db, "bge-m3").keys() == _trechos(db).keys()
    with db.connect() as conn:
        assert busca.densa(conn, "licitação", "bge-m3", k=1)


def test_trecho_novo_tambem_deixa_incompleto_o_modelo_nao_solicitado(mini, db):
    assert main(["ingerir", "--modelos", "e5-base,bge-m3"]) == 0
    caminho = mini.raw / "doc.csv"
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    novo = df[df.KEY == "10001"].assign(KEY="10099")
    pd.concat([df, novo]).to_csv(caminho, index=False, lineterminator="\n")

    assert main(["ingerir", "--modelos", "e5-base"]) == 0

    assert len(_vetores(db, "bge-m3")) == TRECHOS < len(_trechos(db))
    assert {s: ativo for s, (_, ativo) in _registros(db).items()} == {
        "e5-base": True,
        "bge-m3": False,
    }


@pytest.mark.parametrize("dim", [1024, 512])
def test_trocar_identidade_de_modelo_inativo_exige_substituicao(
    bge_inativo, db, monkeypatch, capsys, dim
):
    antes = _estado(db, "bge-m3")
    novo = modelos.MODELOS["bge-m3"]._replace(revisao="b" * 40, dim=dim)
    monkeypatch.setitem(modelos.MODELOS, "bge-m3", novo)
    bge_inativo.codificadores["bge-m3"].dim = dim
    assert main(["embeddar", "--modelo", "bge-m3", "--regenerar"]) == 0

    assert main(["ingerir", "--modelos", "bge-m3"]) == 1
    assert "ingerir --modelos bge-m3 --substituir-modelo`" in capsys.readouterr().err
    assert _estado(db, "bge-m3") == antes

    with monkeypatch.context() as mp:
        _falhar_apos_gravar(mp, "bge-m3")
        with pytest.raises(RuntimeError, match="falha injetada"):
            main(["ingerir", "--modelos", "bge-m3", "--substituir-modelo"])
    assert _estado(db, "bge-m3") == antes
    assert _registros(db)["bge-m3"] == (BGE, False)

    assert main(["ingerir", "--modelos", "bge-m3", "--substituir-modelo"]) == 0
    assert _registros(db)["bge-m3"] == (BGE | {"revisao": "b" * 40, "dim": dim}, True)
    assert _tipo_e_indice(db, "bge-m3")[0] == f"vector({dim})"


def test_tabela_orfa_exige_reconstrucao_explicita(mini, db, capsys):
    # Estado do banco carregado na feature 01: emb_e5_base completa e nenhuma modelo_emb.
    assert main(["ingerir"]) == 0
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE emb_e5_base SET vetor = '[1" + ",0" * 767 + "]'")
        conn.exec_driver_sql("DROP TABLE modelo_emb")
    mini.codificador.textos.clear()
    comando = "`python -m projeto_b ingerir --modelos e5-base --substituir-modelo`"

    with db.connect() as conn:
        with pytest.raises(db_mod.ModeloIndisponivel, match="sem identidade registrada") as e:
            busca.densa(conn, "licitação", "e5-base")
        assert comando in str(e.value)
        assert conn.scalar(text("SELECT count(*) FROM trecho")) == TRECHOS  # transação intacta
    capsys.readouterr()
    assert main(["ingerir"]) == 1
    assert comando in capsys.readouterr().err

    assert main(["ingerir", "--substituir-modelo"]) == 0

    assert mini.codificador.textos == []  # reconstruída do cache
    assert _registros(db) == {"e5-base": (embeddings.identidade_atual("e5-base"), True)}
    trechos = _trechos(db)
    for tid, v in _vetores(db, "e5-base").items():
        np.testing.assert_allclose(v, mini.vetor(trechos[tid]), atol=1e-6)


@pytest.mark.parametrize("completo", [True, False])
def test_migracao_preserva_a_identidade_e_so_ativa_com_cobertura(mini, db, completo):
    assert main(["ingerir", "--modelos", "e5-base,bge-m3"]) == 0
    with db.begin() as conn:
        # Layout da primeira versão do design: sem disponivel e gerado_em sem valor padrão.
        conn.exec_driver_sql(
            "ALTER TABLE modelo_emb DROP COLUMN disponivel;"
            "ALTER TABLE modelo_emb ALTER COLUMN gerado_em DROP DEFAULT"
        )
        if not completo:
            conn.exec_driver_sql("DELETE FROM emb_bge_m3 WHERE trecho_id = '10001:0'")
        db_mod.criar_esquema(conn)
        linhas = conn.execute(text("SELECT slug, disponivel FROM modelo_emb ORDER BY 1")).all()
        assert linhas == [("bge-m3", False), ("e5-base", False)]  # nada ativo sem conferir

    assert main(["ingerir", "--modelos", "e5-base"]) == 0

    assert _registros(db) == {
        "e5-base": (embeddings.identidade_atual("e5-base"), True),
        "bge-m3": (BGE, completo),
    }


# Disponibilidade para a busca


def test_motivo_indisponivel_por_modelo(mini, api, db, monkeypatch):
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "e5-base,jina"]) == 0
    with db.connect() as conn:
        assert db_mod.motivo_indisponivel(conn, "e5-base") is None
        assert db_mod.motivo_indisponivel(conn, "jina") is None
        assert "ingerir --modelos bge-m3`" in db_mod.motivo_indisponivel(conn, "bge-m3")

        monkeypatch.delenv("JINA_MODEL")
        assert "JINA_MODEL não definida" in db_mod.motivo_indisponivel(conn, "jina")
        assert db_mod.motivo_indisponivel(conn, "e5-base") is None

        monkeypatch.setenv("JINA_MODEL", "jina-a")
        conn.exec_driver_sql("DROP TABLE emb_jina")  # desfeito no fim da conexão
        assert "ingerir --modelos jina`" in db_mod.motivo_indisponivel(conn, "jina")


def test_busca_com_a_jina_codifica_a_consulta_como_query(mini, api, db):
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "jina"]) == 0
    api.pedidos.clear()
    consulta = _trechos(db)["10027:1"]

    with db.connect() as conn:
        (primeiro,) = busca.densa(conn, consulta, "jina", k=1)

    assert primeiro.documento_id == "10027" and primeiro.score == pytest.approx(1, abs=1e-5)
    (corpo,) = api.pedidos
    assert (corpo["task"], corpo["input"], corpo["dimensions"]) == (
        "retrieval.query",
        [consulta],
        1024,
    )
