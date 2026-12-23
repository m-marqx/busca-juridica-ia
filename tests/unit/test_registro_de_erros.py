import shutil
import subprocess
import sys
from pathlib import Path

TESTE = """
import pytest

@pytest.fixture(params=[1, 2])
def banco(request):
    if request.param == 2:
        raise RuntimeError("servidor fechou a conexão")

def test_usa_o_banco(banco):
    pass
"""


def test_erro_de_fixture_fica_no_arquivo_quando_so_o_resumo_e_lido(tmp_path):
    (tmp_path / "tests").mkdir()
    shutil.copy(Path(__file__).parents[1] / "conftest.py", tmp_path / "tests")
    (tmp_path / "tests" / "test_x.py").write_text(TESTE, encoding="utf-8")
    comando = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
    for _ in range(2):  # a segunda rodada não apaga o registro da primeira
        saida = subprocess.run(comando, cwd=tmp_path, capture_output=True, text=True).stdout
        assert saida.splitlines()[-1].startswith("1 passed, 1 error in ")

    registro = (tmp_path / "erros-pytest.log").read_text(encoding="utf-8")
    assert registro.count(" setup tests/test_x.py::test_usa_o_banco[2]\n") == 2
    assert registro.count("RuntimeError: servidor fechou a conexão") == 2
    assert "test_usa_o_banco[1]" not in registro
