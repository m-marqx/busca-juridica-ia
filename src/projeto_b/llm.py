"""Cliente do OpenRouter com cache em disco e modelo reserva (RF11, AD-002)."""

import copy
import hashlib
import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import openai

from projeto_b import config

URL = "https://openrouter.ai/api/v1"
TIMEOUT = 60.0
INTERVALO = 4.0  # segundos entre inícios de tentativas remotas: até 15 por minuto, de 20 permitidas
VERSAO_FORMATO = 1  # entra na identidade: mudar descarta o cache anterior

VARIAVEIS = {"principal": "OPENROUTER_MODEL", "fallback": "OPENROUTER_MODEL_FALLBACK"}
PARAMETROS = {"temperature": 0, "max_tokens": 600, "reasoning": {"enabled": False}}
# O GLM 5.3 recusa o raciocínio desligado (HTTP 400), e o raciocínio consome max_tokens.
PARAMETROS_POR_MODELO = {
    "z-ai/glm-5.3:free": {"temperature": 0, "max_tokens": 4000, "reasoning": {"effort": "low"}}
}
DICAS = {
    401: "confira OPENROUTER_API_KEY",
    404: "confira se o modelo ainda existe em https://openrouter.ai/models",
    429: "limite de uso atingido; espere e tente de novo",
}

_trava = threading.Lock()
_inicio_anterior: float | None = None


class LLMIndisponivel(Exception):
    """Nenhuma resposta do LLM; a mensagem nunca contém a chave.

    `status` é o HTTP da última tentativa, ou None em erro de configuração, timeout e conexão.
    """

    def __init__(self, mensagem: str, status: int | None = None):
        super().__init__(mensagem)
        self.status = status


@dataclass(frozen=True)
class Geracao:
    texto: str
    modelo: str  # slug pedido, não o nome canônico que o provedor devolve
    tokens_entrada: int
    tokens_saida: int
    do_cache: bool
    geracao_id: str


def _cliente() -> openai.OpenAI:
    # Ponto de injeção dos testes.
    return openai.OpenAI(base_url=URL, api_key=_chave(), timeout=TIMEOUT, max_retries=0)


def _variavel(nome: str) -> str:
    valor = os.environ.get(nome, "").strip()
    if not valor:
        raise LLMIndisponivel(f"{nome} não definida; defina no ambiente (veja .env.example)")
    return valor


def _chave() -> str:
    chave = _variavel("OPENROUTER_API_KEY")
    # Um cabeçalho inválido faria o cliente HTTP citar a chave inteira na mensagem da exceção.
    if not re.fullmatch(r"[!-~]+", chave):
        raise LLMIndisponivel("OPENROUTER_API_KEY contém espaço ou caractere não ASCII")
    return chave


def _validar(modelo: str, origem: str) -> str:
    # Um só ":" impede variantes cobradas à parte, como "x:online:free".
    modelo = modelo.strip()
    if not re.fullmatch(r"([^\s:/]+/)*[^\s:/]+:free", modelo):
        raise LLMIndisponivel(
            f"{origem} inválido: só são aceitos modelos gratuitos, com o sufixo :free"
        )
    return modelo


def resolver_modelo(papel: Literal["principal", "fallback"]) -> str:
    """Slug validado da variável de ambiente do papel."""
    nome = VARIAVEIS[papel]
    return _validar(_variavel(nome), nome)


def parametros_do_modelo(modelo: str, parametros: dict | None = None) -> dict:
    """Padrões do modelo, com os parâmetros explícitos por cima."""
    padrao = PARAMETROS_POR_MODELO.get(modelo, PARAMETROS)
    return copy.deepcopy({**padrao, **(parametros or {})})


def _identidade(modelo: str, sistema: str, usuario: str, parametros: dict) -> dict:
    return {
        "versao_formato": VERSAO_FORMATO,
        "modelo": modelo,
        "sistema": sistema,
        "usuario": usuario,
        "parametros": parametros,
    }


def identidade_geracao(modelo: str, sistema: str, usuario: str, parametros: dict) -> str:
    """sha256 do que determina a resposta; `parametros` já resolvidos por parametros_do_modelo."""
    canonico = json.dumps(
        _identidade(modelo, sistema, usuario, parametros),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonico.encode()).hexdigest()


def _ler_cache(arquivo: Path, identidade: dict) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # ausente ou ilegível: pergunta de novo
        return None
    tipos = {"texto": str, "tokens_entrada": int, "tokens_saida": int}
    valido = (
        isinstance(dados, dict)
        and all(dados.get(campo) == valor for campo, valor in identidade.items())
        and all(isinstance(dados.get(campo), tipo) for campo, tipo in tipos.items())
    )
    return dados if valido else None


def _gravar_cache(arquivo: Path, dados: dict) -> None:
    # Escreve ao lado e troca com os.replace: uma falha nunca deixa um arquivo pela metade.
    # Nome único: a API pode responder a mesma pergunta em duas threads.
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    tmp = arquivo.with_name(f"{arquivo.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, arquivo)
    finally:
        tmp.unlink(missing_ok=True)


def _esperar_vez() -> None:
    # Dorme com a trava: quem chega depois conta o intervalo a partir desta tentativa.
    global _inicio_anterior
    with _trava:
        if _inicio_anterior is not None:
            falta = _inicio_anterior + INTERVALO - time.monotonic()
            if falta > 0:
                time.sleep(falta)
        _inicio_anterior = time.monotonic()


def _passageira(status: int | None) -> bool:
    # None é timeout, conexão perdida ou falha sem código.
    return status is None or status == 429 or status >= 500


def _erro_no_corpo(resposta) -> tuple[int | None, str] | None:
    """Status e motivo quando um HTTP 200 traz uma falha; None quando há resposta."""
    escolhas = getattr(resposta, "choices", None)  # corpo que não é JSON chega como str
    escolha = escolhas[0] if escolhas else None
    erro = getattr(resposta, "error", None)
    if erro is None:
        erro = getattr(escolha, "error", None)
    mensagem = getattr(escolha, "message", None)
    if erro is None and mensagem and getattr(escolha, "finish_reason", None) != "error":
        return None
    erro = erro if isinstance(erro, dict) else {}
    codigo = erro.get("code")
    return codigo if type(codigo) is int else None, str(erro.get("message") or "sem resposta")


def _chamar(modelo: str, sistema: str, usuario: str, parametros: dict) -> dict:
    chave, falha = _chave(), None
    corpo = dict(parametros)
    extra = {"reasoning": corpo.pop("reasoning")}  # campo do OpenRouter, fora do SDK
    mensagens = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    cliente = _cliente()
    _esperar_vez()
    try:
        resposta = cliente.chat.completions.create(
            model=modelo, messages=mensagens, extra_body=extra, **corpo
        )
    except openai.APIStatusError as e:
        falha = e.status_code, e.message
    except openai.APITimeoutError:
        falha = None, f"tempo esgotado ({TIMEOUT:.0f} s)"
    except openai.APIConnectionError:
        falha = None, "conexão perdida"
    except (openai.OpenAIError, ValueError):  # ValueError: JSON cortado no meio
        falha = None, "resposta ilegível"
    else:
        falha = _erro_no_corpo(resposta)
    if falha:  # fora do except, para a exceção do SDK não ficar encadeada em __context__
        status, motivo = falha
        motivo = motivo.replace(chave, "***")[:300]
        padrao = "tente de novo mais tarde" if _passageira(status) else "confira conta e parâmetros"
        dica = DICAS.get(status, padrao)
        causa = f"HTTP {status}" if status is not None else "sem status HTTP"
        raise LLMIndisponivel(f"{modelo} falhou ({causa}): {motivo}. Dica: {dica}", status)
    uso = getattr(resposta, "usage", None)
    return {
        "texto": (resposta.choices[0].message.content or "").replace(chave, "***"),
        "tokens_entrada": getattr(uso, "prompt_tokens", None) or 0,
        "tokens_saida": getattr(uso, "completion_tokens", None) or 0,
    }


def _tentar(modelo: str, sistema: str, usuario: str, parametros: dict | None) -> Geracao:
    resolvidos = parametros_do_modelo(modelo, parametros)
    identidade = _identidade(modelo, sistema, usuario, resolvidos)
    geracao_id = identidade_geracao(modelo, sistema, usuario, resolvidos)
    arquivo = config.DATA_DIR / "cache" / "llm" / f"{geracao_id}.json"
    dados = _ler_cache(arquivo, identidade)
    do_cache = dados is not None
    if not do_cache:
        dados = _chamar(modelo, sistema, usuario, resolvidos)
        criado_em = datetime.now(UTC).isoformat(timespec="seconds")
        _gravar_cache(arquivo, {**identidade, **dados, "criado_em": criado_em})
    return Geracao(
        dados["texto"],
        modelo,
        dados["tokens_entrada"],
        dados["tokens_saida"],
        do_cache,
        geracao_id,
    )


def gerar(
    sistema: str,
    usuario: str,
    modelo: str | None = None,
    permitir_fallback: bool = True,
    parametros: dict | None = None,
) -> Geracao:
    """Resposta do modelo (padrão: OPENROUTER_MODEL), do cache quando já houver.

    429, 5xx, timeout e conexão perdida passam uma vez para OPENROUTER_MODEL_FALLBACK, se definido
    e permitido. Qualquer outra falha é LLMIndisponivel.
    """
    _chave()  # exigida mesmo quando a resposta está no cache
    alvo = resolver_modelo("principal") if modelo is None else _validar(modelo, "modelo")
    try:
        return _tentar(alvo, sistema, usuario, parametros)
    except LLMIndisponivel as e:
        falha = e
    definida = os.environ.get(VARIAVEIS["fallback"], "").strip()
    if permitir_fallback and definida and _passageira(falha.status):
        reserva = resolver_modelo("fallback")
        if reserva != alvo:
            return _tentar(reserva, sistema, usuario, parametros)
    raise falha
