import pytest
from sqlalchemy import text

from projeto_b import busca

pytestmark = pytest.mark.integration

# Mini-corpus: 10005 tem "licitação" e "dispensa"; 10004 só "dispensa"; os demais só "licitação".
LICITACAO = ["10001", "10005", "10006", "10007", "10014", "10029"]
LICITACAO_DISPENSA = ["10005", "10001", "10004", "10006", "10007", "10014", "10029"]


def _buscar(db, consulta, k=50):
    with db.connect() as conn:
        return busca.lexical(conn, consulta, k)


def _ids(resultados):
    return [r.documento_id for r in resultados]


def test_termos_combinados_com_ou(corpus_mini, db):
    res = _buscar(db, "licitação dispensa")

    assert _ids(res) == LICITACAO_DISPENSA  # 10004 (só "dispensa") aparece
    por_id = {r.documento_id: r.score for r in res}
    assert por_id["10005"] > por_id["10004"]  # os dois termos pontuam acima de um só


def test_consulta_sem_acento_igual_com_acento(corpus_mini, db):
    com_acento = _buscar(db, "licitação")

    assert _ids(com_acento) == LICITACAO
    assert _buscar(db, "licitacao") == com_acento


@pytest.mark.parametrize("consulta", ["de a o que", "!!! ?"])
def test_so_stopwords_ou_pontuacao_retorna_vazio(corpus_mini, db, consulta):
    assert _buscar(db, consulta) == []


class _ConexaoProibida:
    def __getattr__(self, nome):
        raise AssertionError(f"consulta vazia não deve usar o banco ({nome})")


@pytest.mark.parametrize("consulta", ["", "   "])
def test_consulta_vazia_retorna_vazio_sem_banco(consulta):
    assert busca.lexical(_ConexaoProibida(), consulta) == []


@pytest.mark.parametrize(
    ("consulta", "esperado"),
    [("sub-rogação", ["10003"]), ("pregão-eletrônico", ["10002", "10001"])],
)
def test_termo_hifenizado_e_encontrado(corpus_mini, db, consulta, esperado):
    assert _ids(_buscar(db, consulta)) == esperado


def test_empate_desempatado_por_id(corpus_mini, db):
    res = _buscar(db, "superfaturamento")

    # 10021 vem antes de 10020 no arquivo: só o desempate por id dá esta ordem.
    assert _ids(res) == ["10020", "10021"]
    assert res[0].score == res[1].score


def test_ordem_posicao_e_limite_k(corpus_mini, db):
    res = _buscar(db, "licitação dispensa", k=3)

    assert _ids(res) == LICITACAO_DISPENSA[:3]
    assert [r.posicao for r in res] == [1, 2, 3]
    assert all(a.score >= b.score for a, b in zip(res, res[1:], strict=False))
    assert len(set(_ids(_buscar(db, "licitação dispensa")))) == len(LICITACAO_DISPENSA)


def test_score_e_ts_rank_cd_da_consulta_com_ou(corpus_mini, db):
    res = _buscar(db, "licitação dispensa")

    with db.connect() as conn:
        esperado = dict(
            conn.execute(
                text(
                    "SELECT id, ts_rank_cd(tsv, to_tsquery('pt_unaccent', 'licitação | dispensa')) "
                    "FROM documento WHERE id = ANY(:ids)"
                ),
                {"ids": _ids(res)},
            ).all()
        )
    assert {r.documento_id: r.score for r in res} == pytest.approx(esperado, abs=1e-6)
