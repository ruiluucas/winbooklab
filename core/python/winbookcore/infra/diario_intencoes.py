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

import errno
import json
import logging
import os
import re
import secrets
import time
from dataclasses import asdict
from pathlib import Path

from ..dominio.intencao import (
    SEQ_INICIAL,
    SEQ_MAX,
    Intencao,
    novo_id,
)

log = logging.getLogger("core.diario")

#: Erros de `fsync` que significam "este FS nao oferece a garantia" — e nao
#: "a garantia falhou". Sao aceitaveis no fsync de DIRETORIO: o arquivo ja
#: esta sincronizado e so a troca de nome fica sem garantia.
#: Qualquer outro (EIO, ENOSPC, EDQUOT) SOBE: nao se envia ordem sem rastro.
_EINVAL = getattr(errno, "EINVAL", 22)
_ENOTSUP = getattr(errno, "ENOTSUP", getattr(errno, "EOPNOTSUPP", 95))
_ENOSYS = getattr(errno, "ENOSYS", 38)
_EROFS = getattr(errno, "EROFS", 30)

#: Quantas intenções guardar. Reinício de processo é o caso de uso — isto não
#: é log. Teto para o arquivo não crescer sem fim num loop que falha sempre.
MAX_INTENCOES = 200

#: Prefixo do arquivo de arquivamento quando o JSON está corrompido.
_MARCA_QUEBRADO = ".quebrado."


def id_agora(etapa: str) -> str:
    """`novo_id` ligado ao relógio e ao aleatório — o domínio não faz isso."""
    # 6 hex = 24 bits, e e o MAXIMO que cabe no limite de 31 chars:
    #   `a9-entrada-<epoch13>-` = 25 chars, sobram 6.
    # MEDIDO (02/12/2026): com o mesmo milissegundo e n ordens,
    #   n=10  -> P(colisao) 3,0e-06   (4 hex dava 7,6e-04, 253x pior)
    #   n=1000-> 2,9e-02
    # Nao aumentar sem encurtar o epoch: o epoch e o que localiza no tempo.
    return novo_id(etapa, int(time.time() * 1000), secrets.token_hex(3))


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
    def _carrega_container(self) -> dict:
        """Lê o container `{"proximo_seq": N, "intencoes": [...]}`.

        COMPATIBILIDADE COM O FORMATO ANTIGO (02/12/2026)
            A versao anterior gravava uma LISTA pura. Arquivos existentes
            continuam legiveis: lista vira `{"intencoes": lista}` com o
            contador reconstruido a partir dos ids. Migrar em silencio
            apagando o historico seria o oposto do proposito do arquivo.
        """
        try:
            texto = self.caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"proximo_seq": SEQ_INICIAL, "intencoes": []}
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
            return {"proximo_seq": SEQ_INICIAL, "intencoes": []}

        if isinstance(dados, list):
            # FORMATO ANTIGO: lista pura.
            return {"proximo_seq": _seq_de(dados), "intencoes": dados}
        if isinstance(dados, dict):
            itens = dados.get("intencoes")
            return {
                "proximo_seq": int(dados.get("proximo_seq") or _seq_de(itens or [])),
                "intencoes": itens if isinstance(itens, list) else [],
            }
        return {"proximo_seq": SEQ_INICIAL, "intencoes": []}

    def _grava_container(self, dados: dict) -> None:
        """Grava o container, com o teto aplicado só à lista de intenções."""
        itens = dados.get("intencoes") or []
        self._grava({
            "proximo_seq": int(dados.get("proximo_seq") or SEQ_INICIAL),
            "intencoes": itens[-MAX_INTENCOES:],
        })

    def _grava(self, dados: dict) -> None:
        """Escreve o container, SINCRONIZA e só então troca o arquivo.

        DURABILIDADE REAL (02/12/2026 — ressalva do usuário)
            `os.replace` é atômico: quem lê vê o arquivo velho OU o novo,
            nunca metade. Mas atômico não é durável. Depois de `write`, os
            bytes estão no cache do kernel; uma queda de energia antes do
            flush deixa o arquivo vazio ou pela metade no disco.

            Para o diário de intenções isso é justamente o cenário ruim: o
            registro existe para dizer "há ordem em voo" DEPOIS de um crash.
            Sem `fsync` ele pode não existir.

            Sequência correta, e a ordem importa:
              1. `f.write` + `f.flush` -> bytes saem do buffer do Python
              2. `os.fsync(f.fileno())` -> kernel manda para o dispositivo
              3. `os.replace`           -> troca atomica do nome
              4. `fsync` do DIRETÓRIO   -> a troca em si vai para o disco

            O passo 4 é o que quase todo mundo esquece: sem ele, depois de
            uma queda o arquivo pode estar inteiro com o nome antigo (ou o
            nome novo apontando para bloco invisível), dependendo do FS.

        FALHA FECHA (02/12/2026 — segunda ressalva do usuário)
            `EIO` no `fsync` significa "os dados podem NÃO estar no disco".
            Tratar como sucesso e enviar a ordem é exatamente o caminho que
            produz ordem sem rastro. Aqui `EIO`/`ENOSPC`/`EDQUOT` sobem como
            `OSError`: quem chamou decide não enviar.

            A exceção são `EINVAL`/`ENOTSUP`/`ENOSYS`/`EROFS` no fsync do
            DIRETÓRIO: significam "este FS não oferece a garantia", não "a
            garantia falhou". O arquivo já está sincronizado; só a troca de
            nome fica em risco — aceitável, e registrado.
        """
        self._garante_dir()
        tmp = self.caminho.with_name(self.caminho.name + ".tmp")
        texto = json.dumps(dados, indent=1)
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.caminho)
        except BaseException:
            # `.tmp` parcial não pode sobrar: ele confunde diagnóstico
            # ("existe arquivo, então gravou") e na próxima escrita seria
            # sobrescrito de qualquer forma.
            try:
                tmp.unlink()
            except OSError:
                pass
            raise

        # fsync do diretório: garante que a TROCA do nome persiste.
        # Em alguns FS (ext4 com `data=writeback`) sem isso a entrada do
        # diretório pode não estar no disco quando a energia cai.
        try:
            fd_dir = os.open(self.caminho.parent, os.O_RDONLY)
        except OSError as e:
            # Não é falha de durabilidade do ARQUIVO (já sincronizado), só
            # perda da garantia sobre o NOME. Registra e segue.
            log.warning("[diario] nao consegui abrir o diretorio para fsync "
                        "(%s) — troca de nome sem garantia", e)
            return
        try:
            os.fsync(fd_dir)
        except OSError as e:
            if e.errno not in (_EINVAL, _ENOTSUP, _ENOSYS, _EROFS):
                # EIO/ENOSPC/EDQUOT no diretório: a troca pode não persistir
                # e não há como saber. Sobe — quem chamou NÃO envia ordem.
                raise
            log.warning("[diario] fsync de diretorio nao suportado (%s): "
                        "arquivo sincronizado, nome sem garantia", e)
        finally:
            os.close(fd_dir)

    # ---------------------------------------------------------- escrita
    def proximo_seq(self) -> int:
        """Aloca o próximo número de sequência e PERSISTE antes de devolver.

        POR QUE PERSISTE ANTES (02/12/2026 — terceira ressalva)
            Se o número fosse alocado em memória e só gravado junto com a
            intenção, um crash entre alocar e gravar faria o reinício
            reutilizar o número — colidindo com uma ordem que talvez tenha
            sido enviada. Persistir o contador PRIMEIRO garante que um número
            nunca volta, abortando ou não.

            Custo: uma escrita a mais por ordem. Ordens são raras; o
            identificador de uma ordem é exatamente o dado que não pode
            repetir.

        FAIL-CLOSED: se a escrita do contador falhar, levanta. Quem chamou não
        envia ordem — sem número garantido não há id confiável.
        """
        dados = self._carrega_container()
        seq = int(dados.get("proximo_seq") or SEQ_INICIAL)
        novo_seq = seq
        # O contador nunca anda para trás, mesmo se o arquivo tiver sido
        # restaurado de backup com intenções de seq maior.
        for it in dados.get("intencoes", []):
            m = re.search(r"-(\d+)$", str(it.get("id") or ""))
            if m:
                novo_seq = max(novo_seq, int(m.group(1)) + 1)
        if novo_seq > SEQ_MAX:
            raise ValueError(
                f"contador passou de {SEQ_MAX} — arquivar o diario antes de "
                f"continuar; reutilizar numeros colidiria com ordens antigas")
        dados["proximo_seq"] = novo_seq + 1
        self._grava_container(dados)
        return novo_seq

    def registrar(self, it: Intencao) -> None:
        """Grava a intenção. Chamado ANTES do envio — é o propósito do módulo."""
        dados = self._carrega_container()
        dados.setdefault("intencoes", []).append(asdict(it))
        self._grava_container(dados)

    def atualizar(self, it: Intencao) -> None:
        """Reescreve a entrada com o novo estado (casado por `id`)."""
        dados = self._carrega_container()
        itens = dados.setdefault("intencoes", [])
        for i, d in enumerate(itens):
            if d.get("id") == it.id:
                itens[i] = asdict(it)
                break
        else:
            itens.append(asdict(it))
        self._grava_container(dados)

    # ---------------------------------------------------------- consulta
    def pendentes(self) -> list[Intencao]:
        """O que o boot consulta: ordens sem desfecho conhecido."""
        return [self._de_dict(d) for d in self._carrega_container().get("intencoes", [])
                if d.get("estado") in ("criada", "indeterminada")]

    def todas(self) -> list[Intencao]:
        return [self._de_dict(d)
                for d in self._carrega_container().get("intencoes", [])]

    @staticmethod
    def _de_dict(d: dict) -> Intencao:
        """Reconstrói tolerando campo faltando (arquivo de versão anterior)."""
        campos = {k: d[k] for k in Intencao.__dataclass_fields__ if k in d}
        return Intencao(**campos)


def _seq_de(itens: list) -> int:
    """Reconstroi o contador a partir dos ids ja gravados.

    Usado ao migrar do formato antigo (lista pura) para o container e quando
    o campo `proximo_seq` estiver ausente. Nunca devolve algo MENOR que o
    maior seq ja visto — reutilizar numero colidiria com ordem antiga.
    """
    maior = SEQ_INICIAL - 1
    for it in itens:
        if not isinstance(it, dict):
            continue
        m = re.search(r"-(\d+)$", str(it.get("id") or ""))
        if m:
            maior = max(maior, int(m.group(1)))
    return maior + 1 if maior >= SEQ_INICIAL else SEQ_INICIAL
