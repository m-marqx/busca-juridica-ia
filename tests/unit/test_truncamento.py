import numpy as np

from projeto_b import config, embeddings
from projeto_b.embeddings import gerar, relatorio_truncamento
from projeto_b.fatiamento import Trecho
from projeto_b.modelos import MODELOS

# O tokenizer falso do conftest conta uma palavra por token no texto que recebe; o modelo vê
# "passage: " + texto, então estes trechos têm 3 e 8 tokens.
TRES = Trecho("1:0", "1", 0, "dispensa licitação", 2)
OITO = Trecho("2:0", "2", 0, "contrato obra pública com valor acima do", 7)
PASTA = config.DATA_DIR / "resultados"  # relativa: o conftest troca o cwd de cada teste
CABECALHO = "modelo,trechos,acima_limite,percentual,maximo_tokens,limite_tokens\n"


def _csv() -> str:
    return (PASTA / "truncamento_e5-base.csv").read_bytes().decode("utf-8")


class Codificador:
    def __init__(self):
        self.textos: list[str] = []

    def encode(self, textos, batch_size=32, normalize_embeddings=False):
        self.textos += textos
        return np.ones((len(textos), 768), dtype=np.float32) / np.sqrt(768)


def test_conta_trechos_acima_do_limite_e_grava_csv(monkeypatch):
    monkeypatch.setitem(MODELOS, "e5-base", MODELOS["e5-base"]._replace(max_tokens=5))

    relatorio = relatorio_truncamento("e5-base", [TRES, OITO])

    assert relatorio == {
        "modelo": "e5-base",
        "trechos": 2,
        "acima_limite": 1,
        "percentual": 50.0,
        "maximo_tokens": 8,
        "limite_tokens": 5,
    }
    assert _csv() == CABECALHO + "e5-base,2,1,50.0,8,5\n"


def test_gerar_grava_relatorio_e_atualiza_quando_os_trechos_mudam_sem_recodificar(
    tmp_path, monkeypatch
):
    monkeypatch.setitem(MODELOS, "e5-base", MODELOS["e5-base"]._replace(max_tokens=5))
    cache = tmp_path / "e5-base.parquet"
    curto = Trecho("3:0", "3", 0, "enunciado do acórdão tcu", 4)  # 5 tokens: no limite, não acima
    cod = Codificador()
    monkeypatch.setattr(embeddings, "_modelo", lambda slug: cod)

    gerar("e5-base", [TRES, OITO, curto], cache)

    assert len(cod.textos) == 3
    assert _csv() == CABECALHO + "e5-base,3,1,33.3,8,5\n"

    def _proibido(slug):
        raise AssertionError("modelo carregado quando não devia codificar nada")

    monkeypatch.setattr(embeddings, "_modelo", _proibido)

    gerar("e5-base", [TRES, curto], cache)

    assert _csv() == CABECALHO + "e5-base,2,0,0.0,5,5\n"


def test_jina_sem_tokenizer_local_marca_nd(monkeypatch):
    def _proibido(slug):
        raise AssertionError("tokenizer carregado para um modelo remoto")

    monkeypatch.setattr(embeddings, "_tokenizador", _proibido)

    relatorio_truncamento("jina", [TRES, OITO])

    assert (PASTA / "truncamento_jina.csv").read_text(encoding="utf-8") == (
        CABECALHO + "jina,2,n/d,n/d,n/d,n/d\n"
    )
