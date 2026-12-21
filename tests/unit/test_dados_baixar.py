from pathlib import Path

import pytest

from projeto_b import dados
from projeto_b.dados import DATASET, REVISAO, baixar

NOMES = ["doc.csv", "qrel.csv", "query.csv"]


def _hub_falso(chamadas: list[dict], falhar_em: str | None = None):
    # Imita hf_hub_download com local_dir: grava local_dir/filename e devolve o caminho.
    def hf_hub_download(repo_id, filename, *, local_dir, **kwargs):
        chamadas.append({"repo_id": repo_id, "filename": filename, **kwargs})
        alvo = Path(local_dir) / filename
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if filename == falhar_em:
            alvo.write_text("ID,SOU", encoding="utf-8")
            raise ConnectionError(f"https://huggingface.co/{repo_id}/{filename}: conexão caiu")
        alvo.write_text(f"conteudo de {filename}", encoding="utf-8")
        return str(alvo)

    return hf_hub_download


def test_arquivos_existentes_nao_sao_baixados(tmp_path, monkeypatch):
    for nome in NOMES:
        (tmp_path / nome).write_text(f"local {nome}", encoding="utf-8")

    def nao_chamar(*args, **kwargs):
        raise AssertionError("download chamado com arquivo local presente")

    monkeypatch.setattr(dados, "hf_hub_download", nao_chamar)

    caminhos = baixar(tmp_path)

    assert caminhos == {
        "doc.csv": tmp_path / "doc.csv",
        "query.csv": tmp_path / "query.csv",
        "qrel.csv": tmp_path / "qrel.csv",
    }
    for nome in NOMES:
        assert (tmp_path / nome).read_text(encoding="utf-8") == f"local {nome}"
    assert sorted(p.name for p in tmp_path.iterdir()) == NOMES


def test_diretorio_vazio_baixa_os_tres_na_revisao_fixada(tmp_path, monkeypatch):
    chamadas: list[dict] = []
    monkeypatch.setattr(dados, "hf_hub_download", _hub_falso(chamadas))
    destino = tmp_path / "raw"

    caminhos = baixar(destino)

    assert caminhos == {nome: destino / nome for nome in ["doc.csv", "query.csv", "qrel.csv"]}
    assert sorted(p.name for p in destino.iterdir()) == NOMES
    for nome in NOMES:
        assert (destino / nome).read_text(encoding="utf-8") == f"conteudo de {nome}"
    assert sorted(c["filename"] for c in chamadas) == NOMES
    for c in chamadas:
        assert (c["repo_id"], c["repo_type"], c["revision"]) == (DATASET, "dataset", REVISAO)


def test_falha_no_meio_nao_deixa_arquivo_final_nem_part(tmp_path, monkeypatch):
    chamadas: list[dict] = []
    monkeypatch.setattr(dados, "hf_hub_download", _hub_falso(chamadas, falhar_em="query.csv"))

    with pytest.raises(ConnectionError, match="query.csv"):
        baixar(tmp_path)

    assert not (tmp_path / "query.csv").exists()
    assert not (tmp_path / "query.csv.part").exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith("query")] == []


def test_arquivo_parcial_nao_vira_copia_local_na_proxima_execucao(tmp_path, monkeypatch):
    chamadas: list[dict] = []
    monkeypatch.setattr(dados, "hf_hub_download", _hub_falso(chamadas, falhar_em="query.csv"))
    with pytest.raises(ConnectionError):
        baixar(tmp_path)

    chamadas.clear()
    monkeypatch.setattr(dados, "hf_hub_download", _hub_falso(chamadas))
    baixar(tmp_path)

    assert sorted(c["filename"] for c in chamadas) == ["qrel.csv", "query.csv"]
    assert (tmp_path / "query.csv").read_text(encoding="utf-8") == "conteudo de query.csv"
    assert sorted(p.name for p in tmp_path.iterdir()) == NOMES
