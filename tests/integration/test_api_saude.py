import runpy
import socket
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, exc, make_url, text

from projeto_b import api, dispositivos, embeddings
from projeto_b import db as db_mod

pytestmark = pytest.mark.integration

INDISPONIVEL = {"detail": "banco indisponível"}


def test_saude_com_o_banco_no_ar(cliente_api):
    r = cliente_api.get("/saude")

    assert (r.status_code, r.json()) == (200, {"status": "ok"})


def test_banco_fora_do_ar_da_503_sem_a_string_de_conexao(mini, url_teste, monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    url = make_url(url_teste).set(host="127.0.0.1", port=porta)
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))

    with TestClient(api.app) as cliente:
        api.app.state.pre_carga.join()
        r = cliente.get("/saude")

    assert (r.status_code, r.json()) == (503, INDISPONIVEL)


@pytest.mark.parametrize(
    "erro",
    [
        exc.InterfaceError("SELECT 1", {}, Exception("postgresql://usuario:segredo@host/banco")),
        exc.TimeoutError("QueuePool limit of size 5 overflow 10 reached"),
    ],
)
def test_outras_falhas_de_conexao_dao_503(cliente_api, monkeypatch, erro):
    def connect():
        raise erro

    monkeypatch.setattr(api.app.state.engine, "connect", connect)

    r = cliente_api.get("/saude")

    assert (r.status_code, r.json()) == (503, INDISPONIVEL)


def test_conexao_do_pool_derrubada_da_503_e_a_api_se_recupera(sem_esquema, cliente_api, db):
    # Sem a extensão, a falha aparece no checkout, ao procurar o tipo vector, e não no SELECT 1.
    with api.app.state.engine.connect() as conn:
        pid = conn.scalar(text("SELECT pg_backend_pid()"))
    with db.connect() as conn:
        conn.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid})

    r = cliente_api.get("/saude")

    assert (r.status_code, r.json()) == (503, INDISPONIVEL)
    assert cliente_api.get("/saude").status_code == 200


def test_api_inicia_sem_esquema_e_sem_ler_tabelas(sem_esquema, mini, monkeypatch):
    comandos, criar_engine = [], db_mod.engine

    def engine():
        eng = criar_engine()
        event.listen(eng, "before_cursor_execute", lambda *args: comandos.append(args[2]))
        return eng

    monkeypatch.setattr(db_mod, "engine", engine)

    with TestClient(api.app) as cliente:
        api.app.state.pre_carga.join()
        assert comandos == []
        r = cliente.get("/saude")
        assert (r.status_code, r.json()) == (200, {"status": "ok"})
        assert comandos == ["SELECT 1"]
        assert cliente.get("/docs").status_code == 200


def test_pre_carga_pede_o_bge_m3_na_gpu_sem_atrasar_a_api(mini, monkeypatch):
    pedidos, liberar = [], threading.Event()

    def carregar(slug, dispositivo):
        liberar.wait(10)
        pedidos.append((slug, dispositivo))
        return mini.codificadores[slug]

    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(embeddings, "_carregar", carregar)

    with TestClient(api.app) as cliente:
        assert cliente.get("/saude").status_code == 200
        assert pedidos == []  # a API já responde com a carga em andamento
        liberar.set()
        api.app.state.pre_carga.join()

    assert pedidos == [("bge-m3", "cuda")]
    assert len(mini.codificadores["bge-m3"].textos) == 1


def test_falha_na_pre_carga_vai_para_o_log_e_a_api_continua(mini, monkeypatch, caplog):
    def sem_pesos(slug):
        raise OSError("sem rede para baixar os pesos")

    monkeypatch.setattr(embeddings, "_modelo", sem_pesos)

    with TestClient(api.app) as cliente:
        api.app.state.pre_carga.join()
        assert cliente.get("/saude").status_code == 200

    assert "pré-carga do bge-m3 falhou" in caplog.text
    assert "sem rede para baixar os pesos" in caplog.text


@pytest.mark.parametrize(
    ("configurado", "aceitas"),
    [
        (None, ["http://localhost:3000"]),
        ("https://a.exemplo, https://b.exemplo", ["https://a.exemplo", "https://b.exemplo"]),
    ],
)
def test_cors_aceita_so_as_origens_configuradas(monkeypatch, configurado, aceitas):
    if configurado is None:
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("CORS_ORIGINS", configurado)
    # A variável é lida na importação: executa uma cópia do módulo, sem trocar a dos outros testes.
    cliente = TestClient(runpy.run_path(api.__file__)["app"])

    def origem_aceita(origem):
        cabecalhos = {"Origin": origem, "Access-Control-Request-Method": "POST"}
        r = cliente.options("/saude", headers=cabecalhos)
        return r.headers.get("access-control-allow-origin") if r.status_code == 200 else None

    assert [origem_aceita(o) for o in aceitas] == aceitas
    assert origem_aceita("https://outro.exemplo") is None
