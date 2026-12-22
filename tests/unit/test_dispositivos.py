import gc
import hashlib
import json
import random
import subprocess
import weakref
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from projeto_b import dispositivos
from projeto_b.dispositivos import Escolha, VetoresInvalidos, comparar, escolher, falha_cuda

IDENTIDADE = {
    "versao_formato": 1,
    "modelo_id": "org/modelo",
    "revisao": "a" * 40,
    "dim": 4,
    "parametros": {"prefixo_trecho": "passage: ", "normalizar": True, "max_tokens": 512},
}
AQUECIMENTO = 9000  # ms: contado por engano, mudaria qualquer mediana
CPU = [80, 120, 100]
GPU = [60, 50, 40]
PASTA = "data/cache/dispositivos"
LER_CPU = dispositivos._cpu  # a fixture _isolar troca a função do módulo


class FaltaMemoria(RuntimeError):
    pass


class ErroAcelerador(RuntimeError):
    pass


class ErroInicializacao(Exception):
    pass


class Maquina:
    """Relógio, PyTorch e codificadores falsos; `eventos` guarda a ordem das chamadas.

    A GPU é assíncrona como a real: `encode` só enfileira o tempo e `synchronize` espera por ele.
    """

    def __init__(self, cpu=CPU, gpu=GPU, cuda=True):
        self.tempos = {"cpu": cpu, "cuda": gpu}
        self.cuda_disponivel = cuda
        self.erro_operacao: Exception | None = None  # CUDA visível, mas a operação real falha
        self.erro_carga: dict[str, Exception] = {}
        self.erro_encode: dict[str, tuple[int, Exception]] = {}  # dispositivo -> (chamada, erro)
        self.estragar: dict[str, tuple[int, object]] = {}  # dispositivo -> (chamada, função)
        self.agora = 0
        self.fila = 0
        self.eventos: list[str] = []
        self.chamadas: list[tuple[str, list[str], dict]] = []
        self.vivos: list[weakref.ref] = []
        self.vivos_ao_carregar: list[int] = []
        self.vivos_ao_liberar: list[int] = []
        self.operacoes_cuda = 0
        self.driver = "610.88"
        self.placa = SimpleNamespace(name="GPU A", total_memory=8 * 2**30)
        self.torch = SimpleNamespace(
            __version__="2.16.0+cu130",
            version=SimpleNamespace(cuda="13.0"),
            get_num_threads=lambda: 24,
            ones=self._ones,
            cuda=SimpleNamespace(
                is_available=lambda: self.cuda_disponivel,
                synchronize=self._sincronizar,
                empty_cache=self._liberar,
                get_device_properties=lambda: self.placa,
                OutOfMemoryError=FaltaMemoria,
                AcceleratorError=ErroAcelerador,
                DeferredCudaCallError=ErroInicializacao,
            ),
        )

    def _ones(self, formato, device):
        assert device == "cuda"
        self.operacoes_cuda += 1
        return TensorFalso(self)

    def _sincronizar(self):
        self.eventos.append("sincronizar")
        self.agora += self.fila
        self.fila = 0

    def _liberar(self):
        self.vivos_ao_liberar.append(self._contar_vivos())

    def _contar_vivos(self):
        return sum(ref() is not None for ref in self.vivos)

    def relogio(self) -> int:
        self.eventos.append("relogio")
        return self.agora

    def carregar(self, dispositivo):
        self.vivos_ao_carregar.append(self._contar_vivos())
        self.eventos.append(f"carregar {dispositivo}")
        self.agora += 10**12  # a carga demora muito e não pode entrar nas medições
        if dispositivo in self.erro_carga:
            raise self.erro_carga[dispositivo]
        modelo = Codificador(self, dispositivo)
        self.vivos.append(weakref.ref(modelo))
        return modelo

    @property
    def carregados(self) -> list[str]:
        return [e.split()[1] for e in self.eventos if e.startswith("carregar")]

    def textos(self, dispositivo) -> list[list[str]]:
        return [t for d, t, _ in self.chamadas if d == dispositivo]


class TensorFalso:
    """Assíncrono: a falha da operação só aparece quando o resultado é lido."""

    def __init__(self, maquina):
        self.maquina = maquina

    def __matmul__(self, outro):
        return self

    def __getitem__(self, indice):
        return self

    def item(self):
        if self.maquina.erro_operacao:
            raise self.maquina.erro_operacao


class Codificador:
    def __init__(self, maquina, dispositivo):
        self.maquina, self.dispositivo = maquina, dispositivo
        self.duracoes = [AQUECIMENTO, *maquina.tempos[dispositivo]]
        self.ciclo = self  # como um módulo real, só o coletor de ciclos o libera

    def encode(self, textos, **parametros):
        m, d = self.maquina, self.dispositivo
        m.eventos.append(f"encode {d}")
        m.chamadas.append((d, list(textos), parametros))
        chamada = len(m.textos(d))
        if m.erro_encode.get(d, (0,))[0] == chamada:
            erro = m.erro_encode[d][1]
            raise type(erro)(*erro.args)  # instância nova: a guardada prenderia este quadro
        duracao = self.duracoes[chamada - 1] * 10**6
        if d == "cuda":
            m.fila += duracao
        else:
            m.agora += duracao
        v = np.ones((len(textos), 4), dtype=np.float32)
        if parametros.get("normalize_embeddings"):
            v /= 2
        if m.estragar.get(d, (0,))[0] == chamada:
            v = m.estragar[d][1](v)
        return v


@pytest.fixture(autouse=True)
def _isolar(monkeypatch):
    # O conftest já troca o cwd: a decisão vai para data/ de um diretório temporário.
    monkeypatch.setattr(dispositivos, "_cpu", lambda: "CPU A")


def _usar(monkeypatch, maquina: Maquina) -> Maquina:
    monkeypatch.setattr(dispositivos, "_torch", lambda: maquina.torch)
    monkeypatch.setattr(dispositivos, "_driver", lambda: maquina.driver)
    return maquina


def _textos(n: int) -> list[str]:
    return [f"passage: sigilo {i}" for i in range(n)]


def _comparar(m: Maquina, textos=None, identidade=IDENTIDADE, batch_size=32):
    return comparar(identidade, batch_size, textos or _textos(7), m.carregar, m.relogio)


def _escolher(m: Maquina, identidade=IDENTIDADE, batch_size=32) -> Escolha:
    return escolher(identidade, batch_size, _textos(7), m.carregar, m.relogio)


def _decisoes(cwd) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in (cwd / PASTA).glob("*")]


@pytest.fixture
def cwd():
    return Path.cwd()


# --- amostra -------------------------------------------------------------------------------------


@pytest.mark.parametrize(("distintos", "esperados"), [(7, 7), (32, 32), (50, 32)])
def test_os_dois_dispositivos_codificam_a_mesma_amostra_com_a_cpu_primeiro(
    monkeypatch, distintos, esperados
):
    m = _usar(monkeypatch, Maquina())
    textos = _textos(distintos)

    decisao = _comparar(m, [*textos, *textos[:5]], batch_size=8)

    assert [d for d, _, _ in m.chamadas] == ["cpu"] * 4 + ["cuda"] * 4
    amostra = m.chamadas[0][1]
    assert len(amostra) == len(set(amostra)) == esperados
    assert set(amostra) <= set(textos)
    for _, recebidos, parametros in m.chamadas:
        assert recebidos == amostra
        assert parametros == {"batch_size": 8, "normalize_embeddings": True}
    assert decisao["amostra"]["quantidade"] == esperados


def test_amostra_nao_depende_da_ordem_nem_das_repeticoes_da_entrada(monkeypatch):
    textos = _textos(50)
    m1, m2, m3 = Maquina(), Maquina(), Maquina()

    d1 = _comparar(_usar(monkeypatch, m1), textos)
    d2 = _comparar(_usar(monkeypatch, m2), [*reversed(textos), *textos[:9]])
    d3 = _comparar(_usar(monkeypatch, m3), [f"{t}!" for t in textos])

    assert m1.chamadas[0][1] == m2.chamadas[0][1]
    assert d1["amostra"] == d2["amostra"]
    assert d1["amostra"]["hash"] != d3["amostra"]["hash"]
    # Spec RF03.6 e design "Amostra": distintos em ordem de hash, sorteio com semente 42.
    por_hash = sorted(textos, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
    assert m1.chamadas[0][1] == random.Random(42).sample(por_hash, 32)


def test_codificador_que_altera_a_lista_recebida_nao_muda_a_amostra(monkeypatch):
    m = _usar(monkeypatch, Maquina())
    original = Codificador.encode

    def encode(self, textos, **parametros):
        saida = original(self, textos, **parametros)
        textos.clear()
        return saida

    monkeypatch.setattr(Codificador, "encode", encode)

    _comparar(m)

    assert all(recebidos == m.chamadas[0][1] for _, recebidos, _ in m.chamadas)
    assert len(m.chamadas[0][1]) == 7


def test_sem_textos_informa_sem_medir_nem_gravar(monkeypatch, cwd, capsys):
    m = _usar(monkeypatch, Maquina())

    assert comparar(IDENTIDADE, 32, [], m.carregar, m.relogio) is None

    assert m.eventos == []
    assert not (cwd / PASTA).exists()
    saida = capsys.readouterr().out
    assert "sem textos" in saida
    assert "preferência:" not in saida


def test_comparacao_ignora_o_cache_de_vetores_e_nao_o_altera(monkeypatch, cwd):
    parquet = cwd / "data" / "cache" / "emb" / "modelo.parquet"
    parquet.parent.mkdir(parents=True)
    parquet.write_bytes(b"conteudo que nem parquet e")
    m = _usar(monkeypatch, Maquina())

    _comparar(m)

    assert parquet.read_bytes() == b"conteudo que nem parquet e"
    arquivos = [p for p in (cwd / "data").rglob("*") if p.is_file()]
    assert [p.parent.name for p in arquivos if p != parquet] == ["dispositivos"]


# --- medição e regra -----------------------------------------------------------------------------


def test_medianas_vazao_e_aceleracao_sem_o_aquecimento(monkeypatch):
    m = _usar(monkeypatch, Maquina(CPU, GPU))

    decisao = _comparar(m, _textos(32))

    assert decisao["tempos_ms"] == {"cpu": [80, 120, 100], "cuda": [60, 50, 40]}
    assert decisao["mediana_ms"] == {"cpu": 100, "cuda": 50}
    assert decisao["trechos_s"] == {"cpu": 320, "cuda": 640}
    assert decisao["aceleracao"] == 2
    assert decisao["preferencia"] == "cuda"
    assert decisao["motivo"] is None


def test_um_tempo_extremo_nao_muda_o_vencedor(monkeypatch):
    # Pela média, a GPU (200 ms) perderia da CPU (100 ms).
    m = _usar(monkeypatch, Maquina([100, 90, 110], [50, 500, 50]))

    decisao = _comparar(m)

    assert decisao["mediana_ms"] == {"cpu": 100, "cuda": 50}
    assert decisao["preferencia"] == "cuda"


@pytest.mark.parametrize(
    ("gpu", "aceleracao"),
    [([200, 210, 190], 0.5), ([100, 90, 110], 1)],
    ids=["cpu-mais-rapida", "empate"],
)
def test_cpu_vence_se_a_gpu_nao_for_estritamente_mais_rapida(monkeypatch, gpu, aceleracao):
    m = _usar(monkeypatch, Maquina(CPU, gpu))

    decisao = _comparar(m)

    assert decisao["preferencia"] == "cpu"
    assert decisao["aceleracao"] == aceleracao
    assert decisao["motivo"] is None


def test_sincroniza_cuda_nas_fronteiras_e_carrega_fora_do_relogio(monkeypatch):
    m = _usar(monkeypatch, Maquina())

    _comparar(m)

    rodada_cpu = ["relogio", "encode cpu", "relogio"]
    rodada_gpu = ["sincronizar", "relogio", "encode cuda", "sincronizar", "relogio"]
    assert m.eventos == ["carregar cpu", *rodada_cpu * 4, "carregar cuda", *rodada_gpu * 4]


def test_um_modelo_carregado_por_vez(monkeypatch):
    m = _usar(monkeypatch, Maquina())
    gc.disable()  # a liberação tem de ser pedida pelo código, não acontecer por acaso
    try:
        _comparar(m)
    finally:
        gc.enable()

    assert m.vivos_ao_carregar == [0, 0]
    assert m.vivos_ao_liberar == [0]


# --- falhas --------------------------------------------------------------------------------------


def _sem_cuda(m):
    m.cuda_disponivel = False


def _gpu_incompativel(m):
    m.erro_operacao = ErroAcelerador("CUDA error: no kernel image is available\npilha longa")


def _falha_ao_carregar(m):
    m.erro_carga["cuda"] = ErroInicializacao("CUDA call failed lazily at initialization")


def _sem_memoria_na_ultima_rodada(m):
    m.erro_encode["cuda"] = (4, FaltaMemoria("CUDA out of memory."))


def _nao_finito(v):
    v[2, 1] = np.nan
    return v


def _estragar(chamada, funcao):
    def preparar(m):
        m.estragar["cuda"] = (chamada, funcao)

    return preparar


@pytest.mark.parametrize(
    ("preparar", "motivo"),
    [
        (_sem_cuda, "CUDA indisponível"),
        (_gpu_incompativel, "no kernel image"),
        (_falha_ao_carregar, "failed lazily"),
        (_sem_memoria_na_ultima_rodada, "out of memory"),
        (_estragar(2, _nao_finito), "não finitos"),
        (_estragar(3, lambda v: v * 2), "norma"),
        (_estragar(4, lambda v: v[:-1]), "formato"),
        (_estragar(1, lambda v: v[:, :3]), "formato"),
    ],
    ids=[
        "cuda-ausente",
        "operacao-real-falha",
        "inicializacao",
        "sem-memoria",
        "nao-finito",
        "sem-norma-1",
        "quantidade",
        "dimensao",
    ],
)
def test_gpu_inutilizavel_leva_a_cpu_com_motivo_e_medidas_nulas(monkeypatch, cwd, preparar, motivo):
    m = _usar(monkeypatch, Maquina())
    preparar(m)

    decisao = _comparar(m)

    assert decisao["preferencia"] == "cpu"
    assert motivo in decisao["motivo"]
    assert "\n" not in decisao["motivo"]
    assert decisao["mediana_ms"] == {"cpu": 100, "cuda": None}
    assert decisao["tempos_ms"] == {"cpu": [80, 120, 100], "cuda": None}
    assert decisao["trechos_s"]["cuda"] is None
    assert decisao["aceleracao"] is None
    assert _decisoes(cwd) == [decisao]


def test_falta_de_memoria_libera_o_modelo_da_gpu(monkeypatch):
    m = _usar(monkeypatch, Maquina())
    _sem_memoria_na_ultima_rodada(m)

    _comparar(m)

    assert m.vivos_ao_liberar == [0]


@pytest.mark.parametrize(
    ("preparar", "erro"),
    [
        (lambda m: m.erro_carga.update(cpu=OSError("pesos ausentes")), OSError),
        (lambda m: m.erro_encode.update(cpu=(3, ValueError("texto ruim"))), ValueError),
        # Na CPU, nem um erro com cara de CUDA vira escolha de dispositivo.
        (lambda m: m.erro_encode.update(cpu=(1, FaltaMemoria("CUDA"))), FaltaMemoria),
        (lambda m: m.estragar.update(cpu=(4, _nao_finito)), VetoresInvalidos),
        (lambda m: m.estragar.update(cpu=(1, lambda v: v * 2)), VetoresInvalidos),
    ],
    ids=["carga", "encode", "erro-cuda-na-cpu", "vetor-invalido", "aquecimento-invalido"],
)
def test_erro_da_cpu_interrompe_a_comparacao(monkeypatch, cwd, preparar, erro):
    m = _usar(monkeypatch, Maquina())
    preparar(m)

    with pytest.raises(erro):
        _comparar(m)

    assert m.carregados == ["cpu"]
    assert not (cwd / PASTA).exists()


def test_erro_de_dados_ou_modelo_durante_a_gpu_e_propagado(monkeypatch, cwd):
    m = _usar(monkeypatch, Maquina())
    m.erro_encode["cuda"] = (2, RuntimeError("expected Long but found Float on cuda:0"))

    with pytest.raises(RuntimeError, match="expected Long"):
        _comparar(m)

    assert not (cwd / PASTA).exists()


@pytest.mark.parametrize(
    ("erro", "esperado"),
    [
        (FaltaMemoria("sem espaço"), True),
        (ErroAcelerador("falha no dispositivo"), True),
        (ErroInicializacao("falha tardia"), True),
        (RuntimeError("No CUDA GPUs are available"), True),
        (RuntimeError("cuDNN error: CUDNN_STATUS_NOT_INITIALIZED"), True),
        (RuntimeError("Found no NVIDIA driver on your system."), True),
        (AssertionError("Torch not compiled with CUDA enabled"), True),
        (RuntimeError("Expected all tensors on the same device, found cuda:0 and cpu!"), False),
        (ValueError("texto que cita CUDA"), False),
        (MemoryError(), False),
    ],
)
def test_falha_cuda_separa_erros_da_gpu_dos_comuns(monkeypatch, erro, esperado):
    _usar(monkeypatch, Maquina())

    assert falha_cuda(erro) is esperado


# --- persistência e reutilização -----------------------------------------------------------------


def test_relatorio_gravado_tem_os_metadados_e_nenhum_texto_da_amostra(monkeypatch, cwd, capsys):
    monkeypatch.setattr(dispositivos.metadata, "version", lambda pacote: f"{pacote} 1.0")
    m = _usar(monkeypatch, Maquina())

    decisao = _comparar(m, _textos(32), batch_size=16)

    (gravada,) = _decisoes(cwd)
    assert gravada == decisao
    sha1s = "".join(hashlib.sha1(t.encode()).hexdigest() for t in m.chamadas[0][1])
    assert gravada == {
        "configuracao": {
            "versao_protocolo": 1,
            "identidade": IDENTIDADE,
            "batch_size": 16,
            "precisao": "float32",
            "cpu": "CPU A",
            "threads": 24,
            "runtime": {
                "torch": "2.16.0+cu130",
                "cuda": "13.0",
                "sentence-transformers": "sentence-transformers 1.0",
                "transformers": "transformers 1.0",
            },
        },
        "gpu": {"nome": "GPU A", "memoria_total_bytes": 8 * 2**30, "driver": "610.88"},
        "amostra": {"hash": hashlib.sha256(sha1s.encode()).hexdigest(), "quantidade": 32},
        "tempos_ms": {"cpu": [80, 120, 100], "cuda": [60, 50, 40]},
        "mediana_ms": {"cpu": 100, "cuda": 50},
        "trechos_s": {"cpu": 320, "cuda": 640},
        "aceleracao": 2,
        "preferencia": "cuda",
        "motivo": None,
    }
    saida = capsys.readouterr().out
    for trecho in (
        decisao["amostra"]["hash"][:12],
        "32 textos",
        "cpu: mediana 100.0 ms, 320.0 trechos/s",
        "cuda: mediana 50.0 ms, 640.0 trechos/s",
        "CPU/GPU: 2.00x",
        "preferência: cuda",
    ):
        assert trecho in saida
    (arquivo,) = (cwd / PASTA).iterdir()
    assert "sigilo" not in arquivo.read_text(encoding="utf-8") + saida


def test_falha_na_gravacao_preserva_a_decisao_anterior(monkeypatch, cwd):
    m = _usar(monkeypatch, Maquina())
    _comparar(m)
    antes = _decisoes(cwd)

    def replace(origem, destino):
        raise OSError("disco cheio")

    monkeypatch.setattr(dispositivos.os, "replace", replace)
    with pytest.raises(OSError, match="disco cheio"):
        _comparar(_usar(monkeypatch, Maquina(CPU, [200, 200, 200])))

    assert _decisoes(cwd) == antes


@pytest.mark.parametrize(
    ("gpu", "escolha"),
    [(GPU, Escolha("cuda", "cuda", None)), ([200, 200, 200], Escolha("cpu", "cpu", None))],
    ids=["gpu-venceu", "cpu-venceu"],
)
def test_decisao_compativel_e_reutilizada_sem_medir(monkeypatch, gpu, escolha):
    m = _usar(monkeypatch, Maquina(CPU, gpu))

    assert _escolher(m) == escolha
    assert m.carregados == ["cpu", "cuda"]
    m.operacoes_cuda = 0
    assert _escolher(m) == escolha

    assert m.carregados == ["cpu", "cuda"]
    # Preferência CPU válida dispensa a GPU; preferência GPU exige conferir antes de gerar.
    assert m.operacoes_cuda == (1 if escolha.dispositivo == "cuda" else 0)


def _mudar(alvo, campo, valor):
    return lambda monkeypatch, m: monkeypatch.setattr(alvo(m), campo, valor)


@pytest.mark.parametrize(
    "mudar",
    [
        _mudar(lambda m: m.placa, "name", "GPU B"),
        _mudar(lambda m: m.placa, "total_memory", 24 * 2**30),
        _mudar(lambda m: m, "driver", "611.00"),
        _mudar(lambda m: m.torch, "__version__", "2.17.0+cu130"),
        _mudar(lambda m: m.torch.version, "cuda", "13.1"),
        _mudar(lambda m: m.torch, "get_num_threads", lambda: 4),
        _mudar(lambda m: dispositivos, "_cpu", lambda: "CPU B"),
        _mudar(lambda m: dispositivos.metadata, "version", lambda pacote: "99"),
        _mudar(lambda m: dispositivos, "PRECISAO", "float16"),
        _mudar(lambda m: dispositivos, "VERSAO_PROTOCOLO", 2),
    ],
    ids=[
        "gpu",
        "memoria",
        "driver",
        "torch",
        "cuda",
        "threads",
        "cpu",
        "bibliotecas",
        "precisao",
        "protocolo",
    ],
)
def test_mudanca_de_ambiente_ou_protocolo_exige_nova_comparacao(monkeypatch, mudar):
    m = _usar(monkeypatch, Maquina())
    _escolher(m)

    mudar(monkeypatch, m)
    m.chamadas.clear()
    _escolher(m)

    assert m.carregados == ["cpu", "cuda"] * 2


@pytest.mark.parametrize(
    "outra",
    [
        {"identidade": IDENTIDADE | {"modelo_id": "org/outro"}},
        {"identidade": IDENTIDADE | {"revisao": "b" * 40}},
        {"batch_size": 16},
    ],
    ids=["modelo", "revisao", "lote"],
)
def test_outro_modelo_ou_lote_mede_a_parte_sem_perder_a_decisao_anterior(monkeypatch, outra):
    m = _usar(monkeypatch, Maquina())
    _escolher(m)
    m.chamadas.clear()
    _escolher(m, **outra)
    assert m.carregados == ["cpu", "cuda"] * 2

    _escolher(m)
    _escolher(m, **outra)

    assert m.carregados == ["cpu", "cuda"] * 2


@pytest.mark.parametrize("queda", [_sem_cuda, _gpu_incompativel], ids=["ausente", "inutilizavel"])
def test_preferencia_gpu_sobrevive_a_uma_queda_temporaria(monkeypatch, cwd, queda):
    m = _usar(monkeypatch, Maquina())
    _escolher(m)
    antes = _decisoes(cwd)

    queda(m)
    durante = _escolher(m)

    assert (durante.dispositivo, durante.preferencia) == ("cpu", "cuda")
    assert "CUDA" in durante.motivo
    assert m.carregados == ["cpu", "cuda"]
    assert _decisoes(cwd) == antes

    m.cuda_disponivel, m.erro_operacao = True, None
    assert _escolher(m) == Escolha("cuda", "cuda", None)
    assert m.carregados == ["cpu", "cuda"]


@pytest.mark.parametrize(
    "falha", [_sem_cuda, _gpu_incompativel, _sem_memoria_na_ultima_rodada, _falha_ao_carregar]
)
def test_nova_medicao_com_falha_da_gpu_nao_substitui_a_decisao_valida(
    monkeypatch, cwd, capsys, falha
):
    m = _usar(monkeypatch, Maquina())
    _comparar(m)
    antes = _decisoes(cwd)
    m.chamadas.clear()
    falha(m)

    decisao = _comparar(m)

    assert decisao["mediana_ms"]["cuda"] is None
    assert _decisoes(cwd) == antes
    assert "mantida a decisão anterior" in capsys.readouterr().out


@pytest.mark.parametrize("cuda", [True, False], ids=["com-gpu", "sem-gpu"])
def test_nova_medicao_substitui_a_anterior_do_mesmo_tipo(monkeypatch, cwd, cuda):
    _comparar(_usar(monkeypatch, Maquina(CPU, GPU, cuda)))

    decisao = _comparar(_usar(monkeypatch, Maquina([30, 30, 30], [200, 200, 200], cuda)))

    assert decisao["mediana_ms"]["cpu"] == 30
    assert _decisoes(cwd) == [decisao]


def test_falha_de_outra_gpu_substitui_a_decisao_da_gpu_retirada(monkeypatch, cwd):
    m = _usar(monkeypatch, Maquina())
    _comparar(m)
    m.placa = SimpleNamespace(name="GPU B", total_memory=2**30)
    _gpu_incompativel(m)
    m.chamadas.clear()

    decisao = _comparar(m)

    assert decisao["gpu"]["nome"] == "GPU B"
    assert _decisoes(cwd) == [decisao]


@pytest.mark.parametrize("queda", [_sem_cuda, _gpu_incompativel], ids=["ausente", "inutilizavel"])
def test_gpu_que_aparece_depois_da_decisao_sem_gpu_e_medida(monkeypatch, queda):
    m = _usar(monkeypatch, Maquina())
    queda(m)

    primeira, segunda = _escolher(m), _escolher(m)

    assert primeira == segunda
    assert (primeira.dispositivo, primeira.preferencia) == ("cpu", "cpu")
    assert "CUDA" in primeira.motivo
    assert m.carregados == ["cpu"]  # sem GPU utilizável, a decisão CPU vale e não é medida de novo

    m.cuda_disponivel, m.erro_operacao = True, None
    m.chamadas.clear()
    assert _escolher(m) == Escolha("cuda", "cuda", None)
    assert m.carregados == ["cpu", "cpu", "cuda"]


@pytest.mark.parametrize(
    "falha", [_sem_memoria_na_ultima_rodada, _estragar(2, _nao_finito)], ids=["memoria", "vetores"]
)
def test_gpu_que_falhou_ao_medir_e_tentada_de_novo_na_proxima_geracao(monkeypatch, falha):
    m = _usar(monkeypatch, Maquina())
    falha(m)
    assert _escolher(m)[:2] == ("cpu", "cpu")
    m.chamadas.clear()
    assert _escolher(m)[:2] == ("cpu", "cpu")
    assert m.carregados == ["cpu", "cuda"] * 2

    m.erro_encode.clear()
    m.estragar.clear()
    m.chamadas.clear()

    assert _escolher(m) == Escolha("cuda", "cuda", None)


@pytest.mark.parametrize("ausente", ["agora", "na-medicao"])
def test_driver_ilegivel_nao_conta_como_outra_gpu(monkeypatch, cwd, ausente):
    m = _usar(monkeypatch, Maquina())
    m.driver = None if ausente == "na-medicao" else "610.88"
    _escolher(m)
    antes = _decisoes(cwd)

    m.driver = None if ausente == "agora" else "610.88"

    assert _escolher(m) == Escolha("cuda", "cuda", None)
    assert m.carregados == ["cpu", "cuda"]
    m.chamadas.clear()
    _sem_memoria_na_ultima_rodada(m)
    _comparar(m)
    assert _decisoes(cwd) == antes


def test_gpu_vencedora_e_conferida_de_novo_antes_de_gerar(monkeypatch, capsys):
    m = _usar(monkeypatch, Maquina())
    liberar = m.torch.cuda.empty_cache

    def cair():
        liberar()
        m.cuda_disponivel = False  # a GPU some entre a medição e a geração

    m.torch.cuda.empty_cache = cair

    escolha = _escolher(m)

    assert (escolha.dispositivo, escolha.preferencia) == ("cpu", "cuda")
    saida = capsys.readouterr().out
    assert "usando cpu (preferência: cuda; CUDA indisponível" in saida


def test_liberar_cuda_tolera_contexto_quebrado(monkeypatch):
    m = _usar(monkeypatch, Maquina())
    _sem_memoria_na_ultima_rodada(m)

    def quebrado():
        raise ErroAcelerador("CUDA error: device-side assert triggered")

    m.torch.cuda.empty_cache = quebrado

    assert _comparar(m)["preferencia"] == "cpu"


@pytest.mark.parametrize(
    ("resultado", "esperado"),
    [
        (subprocess.CompletedProcess([], 0, stdout="610.88\n610.88\n"), "610.88"),
        (FileNotFoundError("nvidia-smi"), None),
        (subprocess.TimeoutExpired("nvidia-smi", 10), None),
        (subprocess.CalledProcessError(9, "nvidia-smi"), None),
    ],
    ids=["duas-gpus", "sem-nvidia-smi", "tempo-esgotado", "sem-driver"],
)
def test_versao_do_driver_tolera_a_falta_do_nvidia_smi(monkeypatch, resultado, esperado):
    def run(comando, **opcoes):
        assert opcoes["check"] and opcoes["timeout"]
        if isinstance(resultado, Exception):
            raise resultado
        return resultado

    monkeypatch.setattr(dispositivos.subprocess, "run", run)

    assert dispositivos._driver() == esperado


@pytest.mark.parametrize(
    ("cpuinfo", "esperado"),
    [
        ("processor\t: 0\nmodel name\t: Xeon @ 2.20GHz\nflags\t: fpu\n", "Xeon @ 2.20GHz"),
        ("processor\t: 0\nBogoMIPS\t: 50.00\n", "x86_64"),
        (None, "x86_64"),
    ],
    ids=["linux", "sem-modelo", "sem-cpuinfo"],
)
def test_modelo_da_cpu_vem_do_cpuinfo_quando_existe(monkeypatch, tmp_path, cpuinfo, esperado):
    arquivo = tmp_path / "cpuinfo"
    if cpuinfo:
        arquivo.write_text(cpuinfo, encoding="utf-8")
    monkeypatch.setattr(dispositivos, "Path", lambda caminho: arquivo)
    monkeypatch.setattr(dispositivos.platform, "processor", lambda: "x86_64")

    assert LER_CPU() == esperado
