from __future__ import annotations

import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Config(BaseSettings):

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    simbolo: str = Field(default="WINZ26", alias="WBL_SIMBOLO")

    estrategia: str = Field(default="a9", alias="WBL_ESTRATEGIA")
    mt5_host: str = Field(default="mt5", alias="MT5_HOST")
    mt5_port: int = Field(default=8001, alias="MT5_PORT")
    caminho_intencoes: str = Field(
        default="/app/dados/intencoes.json", alias="WBL_INTENCOES")

    ws_host: str = Field(default="127.0.0.1", alias="WBL_WS_HOST")
    ws_port: int = Field(default=8765, alias="WBL_WS_PORT_CONTAINER")
    ws_max_msg_mb: int = Field(default=4, alias="WBL_WS_MAX_MSG")

    dsn: str | None = Field(default=None, alias="DSN")
    passo_s: float = Field(default=0.1, alias="WBL_PASSO_S")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    allow_trading: bool = Field(default=False, alias="MT5_ALLOW_TRADING")

    boot_modo: str = Field(default="paper", alias="WBL_BOOT_MODO")

    @field_validator("log_level")
    @classmethod
    def _sobe_caixa(cls, v: str) -> str:
        return v.upper()

    @field_validator("allow_trading", mode="before")
    @classmethod
    def _so_um_liga(cls, v: object) -> bool:
        if isinstance(v, bool):
            return v
        return str(v).strip() == "1"

    @field_validator("boot_modo")
    @classmethod
    def _so_paper_ou_real(cls, v: str) -> str:
        return "real" if v.strip().lower() == "real" else "paper"

    @classmethod
    def do_ambiente(cls, env: dict | None = None) -> "Config":
        if env is None:
            return cls()
        return cls.model_validate(env)

    @property
    def dsn_seguro(self) -> str:
        import re
        d = self.dsn or ""
        return re.sub(r"://[^:/]+:[^@]+@", "://***@", d)

__all__ = ["Config"]
