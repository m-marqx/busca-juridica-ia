import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parents[2]
# scripts/ não faz parte do pacote instalado.
sys.path.append(str(RAIZ / "scripts"))
checar_artefatos = importlib.import_module("checar_artefatos")
main, motivos = checar_artefatos.main, checar_artefatos.motivos
permitidos = checar_artefatos.permitidos

AUTORIZADOS = permitidos((RAIZ / ".gitignore").read_text("utf-8"))

# Sintéticas: a sentinela tem 13 palavras, e a consulta, 4.
SENTINELA = "o jabuti roxo auditou a ponte de marmelada sem licença do conselho lunar"
CONSULTA = "jabuti pode auditar ponte"

# Montadas em partes: escritas inteiras, este arquivo violaria a própria regra.
CHAVES = ["sk-or-" + "v1-" + "0a" * 32, "jina" + "_" + "0a" * 30, "hf" + "_" + "aB" * 17]


def _notebook(saidas: list) -> bytes:
    celulas = [
        {"cell_type": "markdown", "source": ["# Título"]},
        {"cell_type": "code", "source": ["tabela"], "outputs": saidas},
    ]
    return json.dumps({"cells": celulas}).encode()


@pytest.mark.parametrize(
    ("caminho", "motivo"),
    [
        (".env", "arquivo de ambiente"),
        ("web/.env.local", "arquivo de ambiente"),
        (".env.example.bak", "arquivo de ambiente"),
        ("prod.env", "arquivo de ambiente"),
        ("data/raw/qrel.json", "arquivo em data/"),
        ("data/cache/llm.sqlite", "arquivo em data/"),
        ("notebooks/e5-base.parquet", "arquivo de dados"),
        ("tests/fixtures/e5-base.parquet", "arquivo de dados"),
        ("doc.csv", "arquivo de dados"),
        ("notebooks/respostas.jsonl", "arquivo de dados"),
        ("notebooks/qrel.tsv", "arquivo de dados"),
        ("tests/fixtures/vetores.npy", "arquivo de dados"),
        ("cache.sqlite", "arquivo de dados"),
        ("notebooks/doc.csv.gz", "arquivo de dados"),
        ("notebooks/vetores.npz", "arquivo de dados"),
        ("notebooks/indice.pkl", "arquivo de dados"),
        ("notebooks/cache.sqlite3", "arquivo de dados"),
        ("notebooks/cache.db", "arquivo de dados"),
        ("notebooks/raw.zip", "arquivo de dados"),
        ("docs/manifesto.json", "revisão ou resposta individual"),
        ("results/revisao_julgados.csv", "revisão ou resposta individual"),
        ("results/rag_revisao.csv", "revisão ou resposta individual"),
        ("results/rag_revisao_2.md", "revisão ou resposta individual"),
        ("results/rag_respostas.jsonl", "revisão ou resposta individual"),
        ("tests/fixtures/rag_respostas.jsonl", "revisão ou resposta individual"),
        ("results/novo.csv", "fora da lista de results/ no .gitignore"),
        ("results/sub/metricas.csv", "fora da lista de results/ no .gitignore"),
    ],
)
def test_arquivo_proibido_e_barrado(caminho, motivo):
    assert motivo in motivos(caminho, b"", AUTORIZADOS)


def test_revisao_na_lista_do_gitignore_continua_barrada():
    nome = "results/rag_revisao.csv"

    assert motivos(nome, b"", permitidos(f"!{nome}\n")) == ["revisão ou resposta individual"]


@pytest.mark.parametrize(
    "caminho",
    [
        ".env.example",
        "results/artigo.csv",
        "results/comparacao.md",
        "results/latencia_api.csv",
        "results/ndcg10.png",
        "tests/fixtures/mini/doc.csv",
        "tests/fixtures/respostas.jsonl",
        "src/projeto_b/dados.py",
    ],
)
def test_referencia_autorizada_e_fixture_sintetica_passam(caminho):
    assert motivos(caminho, b"", AUTORIZADOS) == []


def test_notebook_so_passa_sem_saida_de_celula():
    saida = {"output_type": "stream", "name": "stdout", "text": ["um enunciado"]}

    assert motivos("notebooks/a.ipynb", _notebook([]), AUTORIZADOS) == []
    assert motivos("notebooks/a.ipynb", _notebook([saida]), AUTORIZADOS) == [
        "notebook com saída de célula"
    ]


@pytest.mark.parametrize("chave", CHAVES)
def test_chave_de_api_e_barrada(chave):
    assert motivos("README.md", f"use {chave} aqui".encode(), AUTORIZADOS) == [
        "texto com formato de chave de API"
    ]


@pytest.mark.parametrize("texto", ["jina_chave_falsa_123", "hf_hub_download", "sk-or-v1-..."])
def test_chave_falsa_e_nome_de_funcao_passam(texto):
    assert motivos("tests/unit/test_jina.py", texto.encode(), AUTORIZADOS) == []


def _git(*args: str) -> None:
    autor = ["-c", "user.name=teste", "-c", "user.email=teste@exemplo.com"]
    subprocess.run(
        ["git", *autor, "-c", "commit.gpgsign=false", *args],
        cwd=checar_artefatos.RAIZ,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Repositório git temporário com um commit; devolve a função que publica um arquivo."""
    monkeypatch.setattr(checar_artefatos, "RAIZ", tmp_path)

    def publicar(caminho: str, texto: str) -> None:
        arquivo = tmp_path / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
        _git("add", "-f", caminho)
        _git("commit", "-m", caminho)

    _git("init")
    publicar(".gitignore", ".env\nresults/*\n!results/comparacao.md\n")
    return publicar


@pytest.fixture
def corpus(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("corpus")
    html = SENTINELA.replace("jabuti", "<b>Jabuti</b>").replace("licença", "licen&ccedil;a")
    (pasta / "doc.csv").write_text(
        f'KEY,ENUNCIADO,EXCERTO\n70001,Outro enunciado.,"<p>Voto:</p><p>{html}.</p>"\n', "utf-8"
    )
    (pasta / "query.csv").write_text(
        f"ID,TEXT\n901,{CONSULTA}?\n902,ponte de marmelada\n", encoding="utf-8"
    )
    return pasta


def test_arquivo_adicionado_a_forca_e_barrado(repo, capsys):
    repo(".env", "CHAVE=1")

    assert main([]) == 1
    assert ".env: arquivo de ambiente" in capsys.readouterr().out


@pytest.mark.parametrize("caminho", ["results/comparacao.md", "README.md"])
def test_publicacao_com_sentinela_do_corpus_falha_e_sem_ela_passa(repo, corpus, capsys, caminho):
    repo(caminho, "nDCG@10 por modelo\n")
    assert main(["--corpus", str(corpus)]) == 0

    repo(caminho, f"Exemplo:\n{SENTINELA.upper().replace(' ponte', ',\n**ponte**')}\n")
    capsys.readouterr()
    assert main(["--corpus", str(corpus)]) == 1

    saida = capsys.readouterr().out
    assert f"{caminho}: texto do documento 70001" in saida
    assert "marmelada" not in saida.lower()


def test_sentinela_com_acentos_escapados_em_json_falha(repo, corpus):
    repo("saida.json", json.dumps({"texto": SENTINELA}))

    assert main(["--corpus", str(corpus)]) == 1


def test_doze_palavras_seguidas_do_corpus_falham_e_onze_passam(repo, corpus):
    palavras = SENTINELA.split()

    repo("README.md", f"antes {' '.join(palavras[:11])} depois")
    assert main(["--corpus", str(corpus)]) == 0
    repo("README.md", f"antes {' '.join(palavras[:12])} depois")
    assert main(["--corpus", str(corpus)]) == 1


def test_consulta_inteira_de_quatro_palavras_falha_e_de_tres_passa(repo, corpus, capsys):
    repo("README.md", "sobre a ponte de marmelada; o jabuti pode auditar pontes")
    assert main(["--corpus", str(corpus)]) == 0
    capsys.readouterr()

    repo("README.md", f"a consulta '{CONSULTA}' foi mal")
    assert main(["--corpus", str(corpus)]) == 1
    assert "README.md: texto da consulta 901" in capsys.readouterr().out


def test_intervalo_acha_o_que_um_commit_trouxe_e_outro_apagou(repo, corpus, capsys):
    repo("README.md", SENTINELA)
    repo("README.md", "limpo")
    assert main(["--corpus", str(corpus)]) == 0
    assert main(["--corpus", str(corpus), "--commits", "HEAD~1..HEAD"]) == 0
    capsys.readouterr()

    assert main(["--corpus", str(corpus), "--commits", "HEAD~2..HEAD"]) == 1
    assert "README.md: texto do documento 70001" in capsys.readouterr().out


def _demo(licenca="CC BY 4.0", **extra) -> str:
    return json.dumps({"metadados": {"atribuicao": {"licenca": licenca}}, "t": SENTINELA} | extra)


def test_so_o_arquivo_da_demonstracao_pode_ter_texto_do_corpus(repo, corpus, capsys):
    repo("web/demo/juristcu.json", _demo(consulta=CONSULTA))
    assert main([]) == 0
    assert main(["--corpus", str(corpus)]) == 0
    assert main(["--corpus", str(corpus), "--commits", "HEAD~1..HEAD"]) == 0

    vizinhos = ["web/demo/outro.json", "web/demo/juristcu.json.bak", "demo/juristcu.json"]
    for vizinho in vizinhos:
        repo(vizinho, _demo())
    capsys.readouterr()
    assert main(["--corpus", str(corpus)]) == 1
    saida = capsys.readouterr().out
    assert [f"{v}: texto do documento 70001" in saida for v in vizinhos] == [True] * 3
    assert "web/demo/juristcu.json: " not in saida


@pytest.mark.parametrize(
    "conteudo",
    [
        _demo(licenca="MIT"),
        _demo(licenca="MIT", nota="CC BY 4.0"),
        _demo(metadados={"licenca": "CC BY 4.0"}),
        "[]",
        "não é JSON",
        "",
    ],
)
def test_demonstracao_sem_a_licenca_e_barrada(conteudo):
    assert motivos("web/demo/juristcu.json", conteudo.encode(), AUTORIZADOS) == [
        "demonstração sem a licença CC BY 4.0"
    ]


def test_demonstracao_com_chave_de_api_e_barrada():
    conteudo = _demo(resposta=CHAVES[0]).encode()

    assert motivos("web/demo/juristcu.json", conteudo, AUTORIZADOS) == [
        "texto com formato de chave de API"
    ]


def test_arquivos_rastreados_do_repositorio_passam():
    assert main([]) == 0
