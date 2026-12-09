"""Configuração do core — lida UMA vez, num objeto explícito e VALIDADO.

POR QUE NÃO `os.getenv` NO TOPO DOS MÓDULOS (violação V9 da auditoria)
    Ler ambiente no import torna impossível rodar dois servidores com portas
    diferentes no mesmo processo e esconde a dependência. A configuração é um
    objeto que o entrypoint constrói e passa adiante — testável com valores
    explícitos, sem `monkeypatch.setenv`.

O QUE O `pydantic-settings` TROUXE (antes era `do_ambiente()` com 12 `e.get`)
    1. COERÇÃO declarada pelo tipo: `mt5_port: int` já converte "8001". Antes
       era `int(e.get("MT5_PORT", "8001"))` em cada campo, e um esquecimento
       deixava a string passar.
    2. VALIDAÇÃO que antes NÃO EXISTIA: `MT5_PORT=abc` agora levanta
       `ValidationError` no boot, apontando o campo — em vez de estourar
       minutos depois no primeiro `connect`.
    3. Os nomes do ambiente ficam em `alias=`, ao lado do campo. Antes o mapa
       campo→variável só existia na ordem dos argumentos do construtor.

    O `log_level` era `.upper()` na mão; virou `field_validator`.

CUIDADO QUE A DOC AVISA E VALE REPETIR
    `extra="ignore"` NÃO detecta variável de ambiente com nome errado: `extra`
    valida o que é passado AO MODELO, não o que está em `os.environ`. Se algum
    dia for preciso pegar `MT5_POTR` digitado errado, é verificação própria.

ONDE PODE E ONDE NÃO PODE SER USADO
    Instanciar `BaseSettings` custa microssegundos (scan de `os.environ` + core
    em Rust). Aqui isso é irrelevante: `do_ambiente()` roda UMA vez, no boot.
    NÃO chamar dentro de loop de captura.

`WHITELIST` DE PRODUÇÃO
    `boot_modo` só vira "real" com a palavra exata; qualquer outro valor cai em
    "paper". Isso é trava de dinheiro e continua explícito aqui — não delego ao
    pydantic, que aceitaria "REAL" ou " real " se o tipo fosse `str` puro e eu
    confiasse só na coerção.
"""
from __future__ import annotations

import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Tudo que o processo precisa saber do ambiente."""

    # `extra="ignore"` de propósito: o ambiente do container tem dezenas de
    # variáveis que não são nossas (PATH, HOSTNAME, …). Ver o aviso no topo:
    # isso NÃO pega nome de variável digitado errado.
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    simbolo: str = Field(default="WINZ26", alias="WBL_SIMBOLO")

    #: ESTRATEGIA ACOPLADA AO COLETOR (09/12/2026)
    #:
    #:   `"a9"`       -> o baseline histórico (comportamento de antes)
    #:   `"nenhuma"`  -> COLETA PURA: grava tick/book e publica estado, sem
    #:                   nenhuma decisão de trade
    #:
    #:   O ponto da chave: trocar ou desligar a estratégia passa a ser mudança
    #:   de ambiente, não de processo. Antes, `SessaoA9` era instanciada no
    #:   composition root e qualquer ajuste de regra exigia reiniciar o
    #:   `wbl-core` — e reiniciar o core é parar de gravar tick e book.
    #:
    #:   O default preserva o comportamento medido: `a9`.
    estrategia: str = Field(default="a9", alias="WBL_ESTRATEGIA")
    mt5_host: str = Field(default="mt5", alias="MT5_HOST")
    mt5_port: int = Field(default=8001, alias="MT5_PORT")
    #: Onde fica o diário de intenções de ordem (02/12/2026, P0.1).
    #: Tem de ser um caminho que SOBREVIVA ao processo: é o registro que
    #: permite, no boot, descobrir que uma ordem foi tentada e nunca teve
    #: desfecho conhecido.
    caminho_intencoes: str = Field(
        default="/app/dados/intencoes.json", alias="WBL_INTENCOES")

    # ESCUTA EM LOOPBACK POR PADRÃO (04/12/2026 — achado I2 da auditoria)
    #
    #   Antes o default era `0.0.0.0`, com o argumento de que "o compose
    #   publica só em loopback". O argumento vale DENTRO do compose — mas o
    #   serviço `core` roda com `network_mode: host`, onde não existe
    #   mapeamento: o bind do processo é o bind real da máquina.
    #
    #   E `wiring.py` monta o servidor com `host=config.ws_host`, então o
    #   default que vale é ESTE, não o do `servidor_ws.py` (que já era
    #   127.0.0.1 desde a auditoria de 02/12). Os dois discordavam: o caminho
    #   testado (compose injeta `WBL_WS_HOST`) escondia o caminho errado
    #   (rodar o core no host), onde o WS ia para a LAN aceitando
    #   `ligar`/`parar` sem autenticação.
    #
    #   Agora os dois concordam e falham fechado. Quem quer expor define
    #   `WBL_WS_HOST=0.0.0.0` explicitamente — o cadeado é no default, não na
    #   possibilidade.
    ws_host: str = Field(default="127.0.0.1", alias="WBL_WS_HOST")
    ws_port: int = Field(default=8765, alias="WBL_WS_PORT_CONTAINER")
    ws_max_msg_mb: int = Field(default=4, alias="WBL_WS_MAX_MSG")

    dsn: str | None = Field(default=None, alias="DSN")
    passo_s: float = Field(default=0.1, alias="WBL_PASSO_S")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    allow_trading: bool = Field(default=False, alias="MT5_ALLOW_TRADING")

    # Modo com que o BOOT liga a ponta a sistema (paper|real). Em `real`, o
    # container já carrega capacidade (`MT5_ALLOW_TRADING=1`) vinda do `.env`,
    # então a autorização não pode ser só do botão: quem liga precisa pedir
    # `real` explicitamente. `main.py` só aceita `real` com as DUAS travas
    # (este modo + allow_trading); qualquer outra coisa vira paper.
    boot_modo: str = Field(default="paper", alias="WBL_BOOT_MODO")

    @field_validator("log_level")
    @classmethod
    def _sobe_caixa(cls, v: str) -> str:
        return v.upper()

    @field_validator("allow_trading", mode="before")
    @classmethod
    def _so_um_liga(cls, v: object) -> bool:
        """TRAVA DE DINHEIRO: só "1" liga.

        O pydantic aceita "true", "yes", "on" e "t" para `bool` — o que AMPLIA o
        que liga o modo real, comparado com o `== "1"` de antes. Numa trava de
        capital, ampliar sem pedir é errado: quem tinha `MT5_ALLOW_TRADING=true`
        no `.env` passaria a habilitar ordem sem saber. Restrinjo ao "1" exato.
        """
        if isinstance(v, bool):
            return v
        return str(v).strip() == "1"

    @field_validator("boot_modo")
    @classmethod
    def _so_paper_ou_real(cls, v: str) -> str:
        """Whitelist de dinheiro: só `real` exato passa; o resto vira paper.

        Não uso `Literal["paper","real"]` porque aí um typo (`WBL_BOOT_MODO=reall`)
        DERRUBA o core no boot. Trava de segurança deve falhar para o lado seguro
        (paper), não impedir o processo de subir.
        """
        return "real" if v.strip().lower() == "real" else "paper"

    @classmethod
    def do_ambiente(cls, env: dict | None = None) -> "Config":
        """Lê o ambiente. `env` explícito permite testar sem `monkeypatch`."""
        if env is None:
            return cls()
        # `extra="ignore"` no model_config faria o pydantic ignorar `env`; aqui
        # o dicionário É a fonte, então validamos com ele direto.
        return cls.model_validate(env)

    @property
    def dsn_seguro(self) -> str:
        """DSN sem senha, para log."""
        import re
        d = self.dsn or ""
        return re.sub(r"://[^:/]+:[^@]+@", "://***@", d)


__all__ = ["Config"]
