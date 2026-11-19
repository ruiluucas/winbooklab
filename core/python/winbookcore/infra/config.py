"""Configuração do core — lida UMA vez, num objeto explícito.

POR QUE NÃO `os.getenv` NO TOPO DOS MÓDULOS (violação V9 da auditoria)
    Ler ambiente no import torna impossível rodar dois servidores com portas
    diferentes no mesmo processo e esconde a dependência. Aqui a configuração
    é um `dataclass` que o entrypoint constrói e passa adiante — testável com
    valores explícitos, sem `monkeypatch.setenv`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    """Tudo que o processo precisa saber do ambiente."""

    simbolo: str = "WINZ26"
    mt5_host: str = "mt5"
    mt5_port: int = 8001
    # O WS escuta em 0.0.0.0 dentro do container: escutar em 127.0.0.1
    # deixaria a porta mapeada pelo compose inútil.
    ws_host: str = "0.0.0.0"
    ws_port: int = 8765
    ws_max_msg_mb: int = 4
    dsn: str | None = None
    passo_s: float = 0.1
    log_level: str = "INFO"
    allow_trading: bool = False
    # Modo com que o BOOT liga a ponta a sistema (paper|real). Em `real`, o
    # container já carrega capacidade (`MT5_ALLOW_TRADING=1`) vinda do .env,
    # então a autorização não pode ser só do botão: quem liga precisa pedir
    # `real` explicitamente. `main.py` só aceita `real` com as DUAS travas
    # (este modo + allow_trading); qualquer outra coisa vira paper.
    boot_modo: str = "paper"

    @classmethod
    def do_ambiente(cls, env: dict | None = None) -> "Config":
        e = os.environ if env is None else env
        return cls(
            simbolo=e.get("WBL_SIMBOLO", "WINZ26"),
            mt5_host=e.get("MT5_HOST", "mt5"),
            mt5_port=int(e.get("MT5_PORT", "8001")),
            ws_host=e.get("WBL_WS_HOST", "0.0.0.0"),
            ws_port=int(e.get("WBL_WS_PORT_CONTAINER", "8765")),
            ws_max_msg_mb=int(e.get("WBL_WS_MAX_MSG", "4")),
            dsn=(e.get("DATABASE_URL") or e.get("DSN") or None),
            passo_s=float(e.get("WBL_PASSO_S", "0.1")),
            log_level=e.get("LOG_LEVEL", "INFO").upper(),
            allow_trading=e.get("MT5_ALLOW_TRADING", "0") == "1",
            boot_modo=("real" if e.get("WBL_BOOT_MODO", "paper").lower() == "real"
                       else "paper"),
        )

    @property
    def dsn_seguro(self) -> str:
        """DSN sem senha, para log."""
        import re
        d = self.dsn or ""
        return re.sub(r"://[^:/]+:[^@]+@", "://***@", d)


__all__ = ["Config"]
