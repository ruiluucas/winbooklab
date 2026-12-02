"""Diário de intenções de ordem: persistência sobrevivente a crash.

POR QUE ESTE MÓDULO EXISTE (02/12/2026 — P0.1 da revisão)
    A reconciliação por consulta (P0) resolveu "exceção no envio". Sobrava um
    buraco: processO MORTO entre criar a intenção e receber a resposta. Ao
    reiniciar, ninguém sabia que havia ordem tentada — e a primeira coisa que
    o sistema faz é procurar sinal novo, sem conferir se já está posicionado.

    Em memória não serve: `kill -9` é exatamente o cenário. O registro tem de
    existir em disco ANTES da chamada que pode executar.

POR QUE JSON E NÃO SQLITE
    São dezenas de registros, lidos uma vez no boot. SQLite traz arquivo +
    WAL + lock para resolver o que um `os.replace` já resolve. O gravador do
    banco principal continua sendo o caminho sério para dado de mercado;
    aqui é a intenção de ORDEM, que é rara.

POR QUE FICA EM `infra/` E NÃO NO DOMÍNIO
    `test_arquitetura.py` proíbe `json`/`os`/`time` no domínio, e com razão:
    o domínio tem de ser testável sem disco nem relógio. A parte pura
    (`Intencao`, `novo_id`) está em `dominio/intencao.py`; o I/O fica aqui.
"""
from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path

from ..dominio.intencao import Intencao, novo_id

#: Quantas intenções guardar. Reinício de processo é o caso de uso — isto não
#: é log. Teto para o arquivo não crescer sem fim num loop que falha sempre.
MAX_INTENCOES = 200

#: Prefixo do arquivo de arquivamento quando o JSON está corrompido.
_MARCA_QUEBRADO = ".quebrado."


def id_agora(etapa: str) -> str:
    """`novo_id` ligado ao relógio e ao aleatório — o domínio não faz isso."""
    return novo_id(etapa, int(time.time() * 1000), secrets.token_hex(2))


class DiarioDeIntencoes:
    """Registra e atualiza intenções em JSON, com escrita atômica.

    ESCRITA ATÔMICA (o ponto crítico)
        Escreve num temporário e troca com `os.replace` — atômico em POSIX.
        Escrever direto no alvo cria a janela em que um crash deixa JSON pela
        metade, que é PIOR que não ter registro: na releitura o parser falha
        e o pendente se perde em silêncio.
    """

    def __init__(self, caminho: str | Path, relogio=None) -> None:
        self.caminho = Path(caminho)
        #: Injetável para teste; produção usa `time.time`.
        self._relogio = relogio or time.time
        # NÃO cria o diretório aqui (02/12/2026).
        #   O wiring é chamado no boot e em testes de fumaça; `mkdir` no
        #   construtor fazia `/[app]/dados` explodir com PermissionError fora
        #   do container, derrubando o processo antes de servir estado.
        #   Criar na PRIMEIRA escrita é o momento em que o caminho importa de
        #   verdade, e aí o OSError é tratado por quem decide não enviar.

    def _garante_dir(self) -> None:
        """Cria o diretório na primeira escrita. Pode levantar `OSError` —
        quem chama (`DecidirEntrada`) trata como "não dá para registrar, não
        envia a ordem"."""
        self.caminho.parent.mkdir(parents=True, exist_ok=True)

    # ----------------------------------------------------------- leitura
    def _carrega(self) -> list[dict]:
        try:
            texto = self.caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError:
            # Arquivo corrompido (crash em escrita antiga, edição manual).
            # NÃO apagar: renomeia e segue. Perder o histórico de ordens em
            # silêncio é exatamente o que não pode acontecer.
            quebrado = self.caminho.with_name(
                self.caminho.name + _MARCA_QUEBRADO + str(int(self._relogio())))
            try:
                self.caminho.replace(quebrado)
            except OSError:
                pass
            return []
        return dados if isinstance(dados, list) else []

    def _grava(self, itens: list[dict]) -> None:
        self._garante_dir()
        tmp = self.caminho.with_name(self.caminho.name + ".tmp")
        tmp.write_text(json.dumps(itens[-MAX_INTENCOES:], indent=1),
                       encoding="utf-8")
        os.replace(tmp, self.caminho)

    # ---------------------------------------------------------- escrita
    def registrar(self, it: Intencao) -> None:
        """Grava a intenção. Chamado ANTES do envio — é o propósito do módulo."""
        itens = self._carrega()
        itens.append(_para_dict(it))
        self._grava(itens)

    def atualizar(self, it: Intencao) -> None:
        """Reescreve a entrada com o novo estado (casado por `id`)."""
        itens = self._carrega()
        for i, d in enumerate(itens):
            if d.get("id") == it.id:
                itens[i] = _para_dict(it)
                break
        else:
            itens.append(_para_dict(it))
        self._grava(itens)

    # ---------------------------------------------------------- consulta
    def pendentes(self) -> list[Intencao]:
        """O que o boot consulta: ordens sem desfecho conhecido."""
        return [self._de_dict(d) for d in self._carrega()
                if d.get("estado") in ("criada", "indeterminada")]

    def todas(self) -> list[Intencao]:
        return [self._de_dict(d) for d in self._carrega()]

    @staticmethod
    def _de_dict(d: dict) -> Intencao:
        """Reconstrói tolerando campo faltando (arquivo de versão anterior)."""
        campos = {k: d[k] for k in Intencao.__dataclass_fields__ if k in d}
        return Intencao(**campos)


def _para_dict(it: Intencao) -> dict:
    from dataclasses import asdict  # noqa: PLC0415 — uso local

    return asdict(it)
