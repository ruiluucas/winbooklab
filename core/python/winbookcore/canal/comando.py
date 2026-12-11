"""Canal de COMANDO por arquivo em /dev/shm — app escreve, core lê.

POR QUE ELE EXISTE

    Com a saída do TCP, o app perdeu o único caminho para pedir `ligar`,
    `parar`, `ping`. O canal de ESTADO (`canal/shm.py`) é mão única: o core
    publica frames, o app lê. Este é o caminho contrário, e o desenho é
    espelhado de propósito para a mesma máquina de slots:

        ESTADO   core  -> /dev/shm/winbooklab         app lê por polling
        COMANDO  app   -> /dev/shm/winbooklab.cmd     core lê por polling
        RESPOSTA core  -> /dev/shm/winbooklab.rsp     app lê por polling

    Três arquivos, três anéis. Nenhum socket. O que liga pedido e resposta é
    o `id` que o app escolhe (contador dele), não a posição no anel.

POR QUE NÃO UM SOQUETE UNIX

    Um socket Unix (`SOCK_SEQPACKET` em /tmp) seria MENOS código e o kernel
    cuidaria de fila, backpressure e `close` — mas o desenho escolhido é
    arquivo em /dev/shm, então o anel resolve o mesmo problema à mão. O
    preço: o core precisa comparar `seq` do cliente para não reexecutar um
    comando que já leu, e o app precisa de timeout próprio.

FORMATO (little-endian, IDÊNTICO ao de `shm.py`)

    cabecalho, 64 bytes
        0   u32  versao (1)
        4   u32  tamanho do slot
        8   u32  numero de slots
        12  u32  reservado
        16  u64  sequencia do ultimo frame publicado
        24..32B  reservado

    slots: [u64 sequencia][u32 tamanho][corpo JSON UTF-8...]

CUSTO

    O polling do core roda no MESMO laço assíncrono do push (0,1 s). Uma
    leitura de cabecalho por volta: 64 bytes em /dev/shm, que o kernel já
    mantém em RAM. Não acorda disco.

REGRA DE ID

    O app escreve `{"id": <int>, ...}`. O id é um contador MONOTÔNICO dele,
    e o core guarda o último executado por nome de arquivo do canal. Isso
    torna `reabrir()` seguro: se o core reiniciar e o arquivo sumir, o
    contador do app continua de onde estava e nenhum comando é perdido —
    ou, se o app reiniciar, o id dele volta a 1 e o core executaria o que já
    executou. Por isso o id carrega também um `epoch` (o ms de arranque do
    app): `{"epoch": 1_796_004_000_000, "id": 1}`. O core guarda o último
    `(epoch, id)` e só reexecuta quando o par é maior.
"""
from __future__ import annotations

import json
import logging
import os
import struct
from pathlib import Path

log = logging.getLogger("core.canal.comando")

VERSAO = 1
CABECALHO = 64
#: cabeçalho do ANEL DE ESTADO (formato de `shm.py`): dezesseis bytes de
#: versao/tamanho/slots/reservado, DEPOIS a sequência. 8 slots de 64 KB.
CABECALHO_E = CABECALHO
_CAB_E = struct.Struct("<IIIIQQ32x")
#: cabeçalho do ANEL DE COMANDO (o `CanalArquivo` daqui): o mesmo prefixo,
#: 32 slots de 16 KB. Vem DEPOIS da sequência (offset 16), então o
#: desempacotador termina nela.
CAB_SEQ_OFF = 16
_PREFIXO_SLOT = struct.Struct("<QI")
_CAB_SEQ = struct.Struct("<Q")
_CAB_C = struct.Struct("<IIIIQQ")
if _CAB_E.size != _CAB_C.size + 32:
    raise AssertionError(
        "cabeçalhos divergiram: o de estado tem 32 B reservados a mais")


class CanalArquivo:
    """Um anel em /dev/shm: escrever num lado, ler no outro.

    `lado` é `"escrita"` (o processo que publica) ou `"leitura"` (o que
    consome). O escritor cria e trunca; o leitor só abre e devolve `None`
    enquanto o arquivo não existir — arquivo ausente é "canal fechado",
    não erro.
    """

    def __init__(self, caminho: str | Path, lado: str, *,
                 n_slots: int = 32, tamanho_slot: int = 16 * 1024):
        if lado not in ("escrita", "leitura"):
            raise ValueError(f"lado invalido: {lado!r}")
        self.caminho = Path(caminho)
        self.lado = lado
        self.n_slots = n_slots
        self.tamanho_slot = tamanho_slot
        self.sequencia = 0
        self.publicados = 0
        self.descartados = 0
        self.erro: str | None = None
        self._fd = -1

    # ---------------------------------------------------------------- ciclo
    @property
    def total(self) -> int:
        return CABECALHO + self.n_slots * self.tamanho_slot

    def abrir(self) -> "CanalArquivo":
        try:
            if self.lado == "escrita":
                self.caminho.parent.mkdir(parents=True, exist_ok=True)
                self._fd = os.open(self.caminho,
                                   os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o600)
                os.ftruncate(self._fd, self.total)
                cab = struct.pack("<IIIIQQ32x", VERSAO, self.tamanho_slot,
                                  self.n_slots, 0, 0, 0)
                os.pwrite(self._fd, cab, 0)
            else:
                self._fd = os.open(self.caminho, os.O_RDONLY)
            self.erro = None
        except FileNotFoundError:
            self._fd = -1
            self.erro = "arquivo ausente"
        except OSError as e:
            self._fd = -1
            self.erro = str(e)
        return self

    def fechar(self) -> None:
        if self._fd >= 0:
            try:
                os.close(self._fd)
            finally:
                self._fd = -1
        if self.lado == "escrita":
            try:
                self.caminho.unlink()
            except FileNotFoundError:
                pass

    @property
    def aberto(self) -> bool:
        return self._fd >= 0

    # ------------------------------------------------------------- escrita
    def publicar(self, corpo: bytes | str | dict) -> bool:
        if self._fd < 0:
            return False
        if isinstance(corpo, dict):
            corpo = json.dumps(corpo, separators=(",", ":")).encode()
        elif isinstance(corpo, str):
            corpo = corpo.encode()
        limite = self.tamanho_slot - _PREFIXO_SLOT.size
        if len(corpo) > limite:
            self.descartados += 1
            log.warning("canal %s: corpo %dB excede o slot %dB",
                        self.caminho, len(corpo), limite)
            return False
        self.sequencia += 1
        slot = (self.sequencia - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        try:
            os.pwrite(self._fd, _PREFIXO_SLOT.pack(self.sequencia, len(corpo)), base)
            os.pwrite(self._fd, corpo, base + _PREFIXO_SLOT.size)
            os.pwrite(self._fd, _CAB_SEQ.pack(self.sequencia), CAB_SEQ_OFF)
        except OSError as e:
            self.erro = str(e)
            self.descartados += 1
            return False
        self.publicados += 1
        return True

    # -------------------------------------------------------------- leitura
    def ler(self) -> bytes | None:
        """Último frame ainda não consumido, ou None.

        CABEÇALHO INTEIRO, NÃO OS 8 BYTES DA SEQUÊNCIA
            A primeira versão lia 8 bytes no offset 16 e desempacotava. O
            valor coincidia com o de um layout só — e o de estado tem `seq`
            no MESMO offset, o que mascarou o desalinhamento. Agora o
            cabeçalho é lido inteiro e cada anel usa o seu desempacotador
            (`_CAB_E` para estado, `_CAB_C` para comando). `nSlots` e
            `tamanhoSlot` vêm do ARQUIVO: um leitor nunca presume o anel do
            outro processo.

        Não avança nada: `consumir()` marca o que já foi lido. Quem chama
        decide a ordem — o core reexecutar um comando é pior que perdê-lo
        (executar `real` duas vezes abre posição dobrada), então ele marca
        ANTES de executar e o `id` do próprio comando cobre o resto.
        """
        if self._fd < 0:
            return None
        try:
            cab = os.pread(self._fd, CABECALHO, 0)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(cab) < _CAB_C.size:
            return None
        _v, tam_slot, n_slots, _r, seq_global, _r2 = _CAB_C.unpack_from(cab, 0)
        if tam_slot:
            self.tamanho_slot = tam_slot
        if n_slots:
            self.n_slots = n_slots
        if not seq_global or seq_global == self.sequencia:
            return None
        slot = (seq_global - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        try:
            pre = os.pread(self._fd, _PREFIXO_SLOT.size, base)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(pre) < _PREFIXO_SLOT.size:
            return None
        seq_slot, tamanho = _PREFIXO_SLOT.unpack(pre)
        if seq_slot != seq_global or tamanho == 0 \
                or tamanho > self.tamanho_slot - _PREFIXO_SLOT.size:
            # escritor no meio do slot: tenta de novo na próxima volta
            self.descartados += 1
            return None
        try:
            corpo = os.pread(self._fd, tamanho, base + _PREFIXO_SLOT.size)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(corpo) < tamanho:
            return None
        return corpo

    def consumir(self) -> None:
        """Marca o `seq` corrente do cabeçalho como lido."""
        if self._fd < 0:
            return
        try:
            self.sequencia = _CAB_SEQ.unpack(
                os.pread(self._fd, 8, CAB_SEQ_OFF))[0]
        except OSError:
            pass

    def stats(self) -> dict:
        return {"lado": self.lado, "caminho": str(self.caminho),
                "aberto": self.aberto, "publicados": self.publicados,
                "descartados": self.descartados, "erro": self.erro}


class CanalComando:
    """Os três anéis do canal de comando, do ponto de vista do CORE.

    `iniciar()` abre `cmd` (leitura) e `rsp` (escrita). `despachar(tratar)`
    é o passo de polling: lê um comando, executa `tratar(msg)` e publica a
    resposta com o mesmo `id`. Devolve o comando executado (ou None).
    """

    __slots__ = ("cmd", "rsp", "_ultimo", "_ultimo_app", "executados")

    def __init__(self, dir_shm: str = "/dev/shm", nome: str = "winbooklab"):
        base = Path(dir_shm)
        self.cmd = CanalArquivo(base / f"{nome}.cmd", "leitura",
                                n_slots=32, tamanho_slot=16 * 1024)
        self.rsp = CanalArquivo(base / f"{nome}.rsp", "escrita",
                                n_slots=32, tamanho_slot=64 * 1024)
        #: último `id` executado (epoch, id) — ver docstring do módulo
        self._ultimo: tuple[int, int] = (0, 0)
        self._ultimo_app: str | None = None
        self.executados = 0

    def iniciar(self) -> "CanalComando":
        self.cmd.abrir()
        self.rsp.abrir()
        if not self.cmd.aberto:
            log.info("canal de comando: ainda sem %s (app não escreveu)", self.cmd.caminho)
        return self

    def parar(self) -> None:
        self.cmd.fechar()
        self.rsp.fechar()

    def _abre_lado_leitura_se_preciso(self) -> None:
        """O app cria o `cmd` quando arranca; antes disso não há o que ler."""
        if not self.cmd.aberto:
            self.cmd.abrir()

    def despachar(self, tratar) -> dict | None:
        """Um passo: lê, executa, responde. Erro de execução vira ACK de erro.

        A RESPOSTA É PUBLICADA ANTES DO `consumir()`. Se o processo cair
        entre os dois, a próxima volta relê o mesmo comando — e o `id` já
        executado impede a reexecução (ver `_ja_executado`).
        """
        self._abre_lado_leitura_se_preciso()
        if not self.cmd.aberto:
            return None
        corpo = self.cmd.ler()
        if corpo is None:
            return None
        try:
            msg = json.loads(corpo)
        except (ValueError, TypeError):
            self.cmd.consumir()
            return None
        if not isinstance(msg, dict):
            self.cmd.consumir()
            return None

        ident = (int(msg.get("epoch") or 0), int(msg.get("id") or 0))
        if self._ja_executado(ident):
            self.cmd.consumir()
            return None

        self._ultimo = ident
        rsp = self._resposta(msg, tratar)
        self.rsp.publicar(rsp)
        self.cmd.consumir()
        self.executados += 1
        return rsp

    def _ja_executado(self, ident: tuple[int, int]) -> bool:
        """(epoch, id) não maior que o último executado = repetição."""
        return ident <= self._ultimo and ident != (0, 0)

    def _resposta(self, msg: dict, tratar) -> dict:
        cmd = str(msg.get("cmd", "")).lower()
        base = {"id": msg.get("id"), "epoch": msg.get("epoch"),
                "cmd": cmd, "ts": _agora()}
        if cmd == "ping":
            return {**base, "tipo": "pong", "ok": True}
        try:
            r = tratar(msg)
        except Exception as e:  # noqa: BLE001
            log.exception("comando falhou: %s", msg)
            return {**base, "tipo": "ack", "ok": False,
                    "msg": f"erro: {str(e)[:120]}"}
        return {**base, "tipo": "ack", **(r or {})}

    def stats(self) -> dict:
        return {"executados": self.executados, "cmd": self.cmd.stats(),
                "rsp": self.rsp.stats()}


def _agora() -> float:
    import time
    return time.time()


__all__ = ["CanalArquivo", "CanalComando"]
