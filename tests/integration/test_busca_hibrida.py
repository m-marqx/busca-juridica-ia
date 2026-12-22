from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import text

from projeto_b import busca, dispositivos, embeddings
from projeto_b import db as db_mod

pytestmark = pytest.mark.integration

# As duas listas reais de "licitação" no mini-corpus, das quais saem os scores calculados à mão.
LEXICAL = ["10001", "10005", "10006", "10007", "10014", "10029"]
DENSA_6 = ["10014", "10027", "10025", "10011", "10016", "10006"]


def _ids(resultados):
    return [r.documento_id for r in resultados]


def _buscar(db, consulta, modelo="e5-base", **kw):
    with db.connect() as conn:
        return busca.hibrida(conn, consulta, modelo, **kw)


def _conferir(resultados, esperado):
    assert _ids(resultados) == [id_ for id_, _ in esperado]
    assert [r.score for r in resultados] == pytest.approx([s for _, s in esperado], abs=1e-12)
    assert [r.posicao for r in resultados] == list(range(1, len(esperado) + 1))


def test_funde_as_duas_listas_e_traz_o_que_so_uma_achou(corpus_mini, db):
    with db.connect() as conn:
        assert _ids(busca.lexical(conn, "licitação", 100)) == LEXICAL
        assert _ids(busca.densa(conn, "licitação", "e5-base", 6)) == DENSA_6

    # Só a lexical acha 10001 e 10005; só a densa acha 10027 e 10025. 10005 e 10027 empatam.
    _conferir(
        _buscar(db, "licitação", k=6, n_lex=6, n_densa=6),
        [
            ("10014", 1 / 65 + 1 / 61),
            ("10006", 1 / 63 + 1 / 66),
            ("10001", 1 / 61),
            ("10005", 1 / 62),
            ("10027", 1 / 62),
            ("10025", 1 / 63),
        ],
    )


@pytest.mark.parametrize(
    ("parametros", "esperado"),
    [
        # 10014 (5º na lexical) fica só com a parcela da densa.
        (
            {"n_lex": 4, "n_densa": 6},
            [
                ("10006", 1 / 63 + 1 / 66),
                ("10001", 1 / 61),
                ("10014", 1 / 61),
                ("10005", 1 / 62),
            ],
        ),
        # 10006 (6º na densa) fica só com a parcela da lexical.
        (
            {"n_lex": 6, "n_densa": 4},
            [
                ("10014", 1 / 65 + 1 / 61),
                ("10001", 1 / 61),
                ("10005", 1 / 62),
                ("10027", 1 / 62),
            ],
        ),
        # Com k_rrf=1, o 1º lugar de 10001 numa lista vale mais que as duas parcelas de 10006.
        (
            {"n_lex": 6, "n_densa": 6, "k_rrf": 1},
            [
                ("10014", 1 / 6 + 1 / 2),
                ("10001", 1 / 2),
                ("10006", 1 / 4 + 1 / 7),
                ("10005", 1 / 3),
            ],
        ),
    ],
)
def test_n_lex_n_densa_e_k_rrf_sao_respeitados(corpus_mini, db, parametros, esperado):
    _conferir(_buscar(db, "licitação", k=4, **parametros), esperado)


def test_lexical_vazia_retorna_a_ordem_da_densa(corpus_mini, db):
    consulta = "de a o que"
    with db.connect() as conn:
        assert busca.lexical(conn, consulta) == []
        densa = busca.densa(conn, consulta, "e5-base", 10)
    assert len(densa) == 10

    # Também confere os padrões k=10 e k_rrf=60.
    _conferir(_buscar(db, consulta), [(r.documento_id, 1 / (60 + r.posicao)) for r in densa])


def test_densa_com_menos_de_n_densa_documentos(corpus_mini, db):
    with db.begin() as conn:
        # Restam 5 trechos de 2 documentos: menos documentos que n_densa e que k.
        conn.exec_driver_sql(
            "DELETE FROM emb_e5_base WHERE split_part(trecho_id, ':', 1) NOT IN ('10026', '10027')"
        )
        assert conn.scalar(text("SELECT count(*) FROM emb_e5_base")) == 5
        assert _ids(busca.densa(conn, "licitação", "e5-base", 100)) == ["10027", "10026"]

    _conferir(
        _buscar(db, "licitação"),
        [
            ("10001", 1 / 61),
            ("10027", 1 / 61),
            ("10005", 1 / 62),
            ("10026", 1 / 62),
            ("10006", 1 / 63),
            ("10007", 1 / 64),
            ("10014", 1 / 65),
            ("10029", 1 / 66),
        ],
    )


class _ConexaoProibida:
    def __getattr__(self, nome):
        raise AssertionError(f"conexão usada: {nome}")


@pytest.mark.parametrize(
    "parametros",
    [
        {"k": 10, "n_lex": 9},
        {"k": 10, "n_densa": 9},
        {"k": 101, "n_lex": 101},  # n_densa padrão = 100
        {"k": 101, "n_densa": 101},  # n_lex padrão = 100
        {"k": -1},
    ],
)
def test_lista_menor_que_k_e_rejeitada_antes_de_buscar(parametros):
    with pytest.raises(ValueError, match=f"k={parametros['k']} .*n_lex=.*n_densa="):
        busca.hibrida(_ConexaoProibida(), "licitação", "e5-base", **parametros)


def test_k_igual_ao_tamanho_padrao_das_listas_e_aceito(corpus_mini, db):
    assert len(_buscar(db, "licitação", k=100)) == 30  # o mini-corpus inteiro


@pytest.mark.parametrize("consulta", ["", "   \t\n"])
def test_consulta_vazia_retorna_vazio_sem_codificar_nem_consultar(corpus_mini, consulta):
    antes = list(corpus_mini.codificador.textos)

    assert busca.hibrida(_ConexaoProibida(), consulta, "e5-base") == []
    assert corpus_mini.codificador.textos == antes


def test_modelo_indisponivel_nao_vira_busca_so_lexical(corpus_mini, db):
    # A lexical acha "licitação"; bge-m3 não foi ingerido.
    with pytest.raises(db_mod.ModeloIndisponivel, match="bge-m3"):
        _buscar(db, "licitação", modelo="bge-m3")


def test_dispositivo_cuda_funde_a_densa_da_gpu_e_o_padrao_a_da_cpu(corpus_mini, db, monkeypatch):
    # Só stopwords: a lexical é vazia e vale a ordem densa. A GPU falsa devolve o vetor de `alvo`.
    consulta = "de a o que"
    with db.connect() as conn:
        alvo = conn.scalar(text("SELECT texto FROM trecho WHERE id = '10027:1'"))
        da_cpu = _ids(busca.densa(conn, consulta, "e5-base", 10))
        da_gpu = _ids(busca.densa(conn, alvo, "e5-base", 10))
    assert da_gpu[0] == "10027" and da_gpu != da_cpu
    recebidos = []

    def encode(textos, **kwargs):
        recebidos.extend(textos)
        return np.stack([corpus_mini.vetor(alvo)])

    monkeypatch.setattr(embeddings, "_gpu_consultas", {})
    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(embeddings, "_carregar", lambda *args: SimpleNamespace(encode=encode))

    assert _ids(_buscar(db, consulta)) == da_cpu
    assert recebidos == []
    assert _ids(_buscar(db, consulta, dispositivo="cuda")) == da_gpu
    assert recebidos == ["query: " + consulta]
