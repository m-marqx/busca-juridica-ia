import shutil
from pathlib import Path

import bm25s
import pandas as pd
import pytest

from projeto_b import bm25
from projeto_b.bm25 import construir

# Termos por documento, sem stopwords ("com", "a", "pelo"): 4, 2 e 6. Média 4.
DOCS = pd.DataFrame(
    [
        ("3", "Diárias pagas a servidor", "viagem cancelada pelo órgão"),
        ("1", "Licitação com licitação deserta", "prazo"),
        ("2", "Licitação internacional", None),
    ],
    columns=["id", "enunciado", "excerto"],
)
OUTROS = pd.DataFrame(
    [("7", "Licitação de obra", "medição e pagamento"), ("8", "Prazo de viagem", "diárias")],
    columns=["id", "enunciado", "excerto"],
)
CONSULTAS = ["licitação", "Licitação", "diárias de viagem", "com", "prazo", "obra", "servidor"]


def _respostas(ref) -> list:
    return [ref.buscar(c) for c in CONSULTAS]


def _sem_cache(docs: pd.DataFrame, tmp_path: Path) -> list:
    """Respostas de um índice construído do zero, em diretório próprio."""
    limpo = tmp_path / "limpo"
    shutil.rmtree(limpo, ignore_errors=True)
    return _respostas(construir(docs, limpo))


def _gravar_marcado(docs: pd.DataFrame, cache: Path, monkeypatch) -> None:
    """Grava um cache válido com scores dobrados: quem o lê se denuncia pelo score."""
    original = bm25s.BM25.index

    def index(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.scores["data"] = self.scores["data"] * 2

    with monkeypatch.context() as m:
        m.setattr(bm25s.BM25, "index", index)
        construir(docs, cache)


def _estado(cache: Path) -> dict:
    return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in cache.iterdir()}


def test_termo_exclusivo_poe_o_documento_em_primeiro(tmp_path):
    ref = construir(DOCS, tmp_path)

    # "deserta" só existe no enunciado do 1 e "viagem" só no excerto do 3.
    assert [r.documento_id for r in ref.buscar("licitação deserta")] == ["1", "2"]
    assert [r.documento_id for r in ref.buscar("licitação em viagem cancelada")] == ["3", "1", "2"]


def test_score_do_bm25_lucene_calculado_a_mao(tmp_path):
    achados = construir(DOCS, tmp_path).buscar("licitação")

    # idf = ln(1 + (3 - 2 + 0,5) / (2 + 0,5)) = ln 1,6 = 0,4700036
    # doc 1: tf 2, 4 termos: 2 / (2 + 1,2 * (0,25 + 0,75 * 4/4)) = 0,625
    # doc 2: tf 1, 2 termos: 1 / (1 + 1,2 * (0,25 + 0,75 * 2/4)) = 0,5714286
    assert [(r.documento_id, r.posicao) for r in achados] == [("1", 1), ("2", 2)]
    assert [r.score for r in achados] == pytest.approx([0.2937523, 0.2685735], abs=1e-6)


def test_construtor_recebe_k1_b_e_variante_explicitos(tmp_path, monkeypatch):
    recebidos = []

    class Espiao(bm25s.BM25):
        def __init__(self, *args, **kwargs):
            recebidos.append((args, kwargs))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(bm25s, "BM25", Espiao)
    construir(DOCS, tmp_path)

    assert recebidos == [((), {"k1": 1.2, "b": 0.75, "method": "lucene"})]


def test_segunda_construcao_le_o_cache_sem_reindexar(tmp_path, monkeypatch):
    cache = tmp_path / "bm25"
    _gravar_marcado(DOCS, cache, monkeypatch)
    antes = _estado(cache)

    # O score dobrado só existe no arquivo: reindexar devolveria 0,2937523 e 0,2685735.
    ref = construir(DOCS, cache)

    assert [r.score for r in ref.buscar("licitação")] == pytest.approx([0.5875045, 0.5371470])
    assert _estado(cache) == antes


def test_cache_lido_responde_igual_ao_indice_recem_construido(tmp_path):
    cache = tmp_path / "bm25"

    assert _respostas(construir(DOCS, cache)) == _respostas(construir(DOCS, cache))


def test_ordem_das_linhas_nao_muda_a_identidade(tmp_path, monkeypatch):
    cache = tmp_path / "bm25"
    _gravar_marcado(DOCS, cache, monkeypatch)
    antes = _estado(cache)

    achados = construir(DOCS.iloc[::-1], cache).buscar("licitação")

    assert [r.documento_id for r in achados] == ["1", "2"]
    assert _estado(cache) == antes


@pytest.mark.parametrize(
    "alterar",
    [
        lambda d: d.assign(enunciado=d.enunciado.str.replace("pagas", "obra")),
        lambda d: d.assign(excerto=d.excerto.fillna("obra")),
        lambda d: d.assign(id=d.id.replace("3", "4")),  # mesma ordem: só o id muda
        lambda d: pd.concat([d, OUTROS]),
        lambda d: d[d.id != "2"],
    ],
    ids=["enunciado", "excerto", "id", "documento novo", "documento removido"],
)
def test_corpus_alterado_reindexa(tmp_path, monkeypatch, alterar):
    cache = tmp_path / "bm25"
    _gravar_marcado(DOCS, cache, monkeypatch)
    alterado = alterar(DOCS)

    assert _respostas(construir(alterado, cache)) == _sem_cache(alterado, tmp_path)


def test_conteudo_novo_fica_pesquisavel(tmp_path):
    assert construir(DOCS, tmp_path).buscar("sobrepreço") == []

    alterado = DOCS.assign(excerto=DOCS.excerto.str.replace("prazo", "sobrepreço"))
    ref = construir(alterado, tmp_path)

    assert [r.documento_id for r in ref.buscar("sobrepreço")] == ["1"]
    assert ref.buscar("prazo") == []


@pytest.mark.parametrize(
    ("alvo", "chave", "valor"),
    [
        ("PONTUACAO", "k1", 1.5),
        ("PONTUACAO", "b", 0.5),
        ("PONTUACAO", "method", "atire"),
        ("TOKENIZACAO", "lower", False),
        ("TOKENIZACAO", "token_pattern", r"\w{6,}"),
        ("TOKENIZACAO", "stopwords", ["de"]),
    ],
)
def test_parametro_ou_tokenizacao_diferente_invalida_o_cache(
    tmp_path, monkeypatch, alvo, chave, valor
):
    cache = tmp_path / "bm25"
    _gravar_marcado(DOCS, cache, monkeypatch)
    originais = _sem_cache(DOCS, tmp_path)
    monkeypatch.setitem(getattr(bm25, alvo), chave, valor)

    novas = _respostas(construir(DOCS, cache))

    assert novas == _sem_cache(DOCS, tmp_path)
    assert novas != originais  # a mudança chegou ao índice, não só à identidade


@pytest.mark.parametrize(
    ("modulo", "nome", "valor"),
    [(bm25s, "__version__", "0.0.1"), (bm25, "FORMA_UNICODE", "NFKC")],
)
def test_outra_versao_do_bm25s_ou_forma_unicode_invalida_o_cache(
    tmp_path, monkeypatch, modulo, nome, valor
):
    cache = tmp_path / "bm25"
    _gravar_marcado(DOCS, cache, monkeypatch)
    monkeypatch.setattr(modulo, nome, valor)

    assert _respostas(construir(DOCS, cache)) == _sem_cache(DOCS, tmp_path)


@pytest.mark.parametrize(
    "danificar",
    [
        lambda arquivo, outro: arquivo.unlink(),
        lambda arquivo, outro: arquivo.write_bytes(b""),
        lambda arquivo, outro: arquivo.write_bytes(arquivo.read_bytes()[:-1]),
        # Arquivo íntegro, mas de outro corpus: carrega sem erro e daria resposta errada.
        lambda arquivo, outro: shutil.copy(outro, arquivo),
    ],
    ids=["ausente", "vazio", "truncado", "de outro índice"],
)
def test_cache_danificado_e_reconstruido(tmp_path, danificar):
    cache = tmp_path / "bm25"
    outro = tmp_path / "outro"
    construir(OUTROS, outro)
    esperado = _sem_cache(DOCS, tmp_path)
    construir(DOCS, cache)
    nomes = sorted(p.name for p in cache.iterdir())
    assert len(nomes) == 6  # identidade + cinco arquivos do bm25s

    for nome in nomes:
        danificar(cache / nome, outro / nome)
        assert _respostas(construir(DOCS, cache)) == esperado, nome


@pytest.mark.parametrize("gravados", range(6))
def test_gravacao_interrompida_nunca_deixa_indice_valido(tmp_path, monkeypatch, gravados):
    cache = tmp_path / "bm25"
    construir(DOCS, cache)
    original = bm25s.BM25.save

    def save(self, destino, **kwargs):
        # Só os primeiros arquivos do índice novo chegam ao cache, por cima dos antigos.
        original(self, tmp_path / "parcial", **kwargs)
        for arquivo in sorted((tmp_path / "parcial").iterdir())[:gravados]:
            shutil.copy(arquivo, Path(destino) / arquivo.name)
        raise OSError("processo interrompido")

    with monkeypatch.context() as m:
        m.setattr(bm25s.BM25, "save", save)
        with pytest.raises(OSError, match="processo interrompido"):
            construir(OUTROS, cache)

    # Nem o corpus antigo nem o novo podem ler a mistura.
    assert _respostas(construir(DOCS, cache)) == _sem_cache(DOCS, tmp_path)
    assert _respostas(construir(OUTROS, cache)) == _sem_cache(OUTROS, tmp_path)


def test_empate_sai_por_id_inclusive_no_corte_de_k(tmp_path):
    ids = [str(i) for i in range(40, 9, -1)]
    docs = pd.DataFrame({"id": ids, "enunciado": "Dano ao erário", "excerto": None})
    melhor = pd.DataFrame({"id": ["99"], "enunciado": "dano dano dano", "excerto": None})

    achados = construir(pd.concat([docs, melhor]), tmp_path).buscar("dano", k=5)

    assert [r.documento_id for r in achados] == ["99", "10", "11", "12", "13"]
    assert [r.posicao for r in achados] == [1, 2, 3, 4, 5]
    assert achados[0].score > achados[1].score == achados[4].score


def test_documento_sem_termo_da_consulta_nao_aparece(tmp_path):
    # k maior que o corpus: só os dois documentos que casam, sem completar com score 0.
    achados = construir(DOCS, tmp_path).buscar("licitação inexistente", k=50)

    assert [r.documento_id for r in achados] == ["1", "2"]


@pytest.mark.parametrize("consulta", ["", "  \n", "?!", "com a de", "inexistente"])
def test_consulta_sem_termo_no_indice_devolve_vazio(tmp_path, consulta):
    assert construir(DOCS, tmp_path).buscar(consulta) == []


@pytest.mark.parametrize(
    ("consulta", "esperado"),
    [
        ("SISTEMA", ["1"]),  # minúsculas nos dois lados
        ("para", []),  # stopword
        ("não", []),  # "não" está na lista de stopwords
        ("licitações", ["1"]),
        ("licitação", ["2"]),  # sem stemming: plural e singular são termos distintos
        ("licitacao", []),  # o acento é preservado
        ("licitac\u0327a\u0303o", ["2"]),  # forma decomposta equivale à composta
        ("gestão", ["2"]),  # também quando a forma decomposta está no documento
        ("s", ["1"]),  # termo de uma letra não é descartado
        ("666", ["2"]),  # pontuação separa os termos: 8.666/93 vira 8, 666 e 93
    ],
)
def test_tokenizacao_documentada(tmp_path, consulta, esperado):
    docs = pd.DataFrame(
        [
            ("1", "Licitações para o Sistema S", "não"),
            ("2", "Licitação regida pela Lei 8.666/93", "gesta\u0303o"),
        ],
        columns=["id", "enunciado", "excerto"],
    )

    assert [r.documento_id for r in construir(docs, tmp_path).buscar(consulta)] == esperado


def test_nao_mostra_barra_de_progresso(tmp_path, capfd):
    construir(DOCS, tmp_path).buscar("licitação")
    construir(DOCS, tmp_path).buscar("licitação")

    assert capfd.readouterr() == ("", "")
