"""
rtp_server.py — Récepteur RTP UDP pour ARI ExternalMedia
Un port UDP par appel. Pool géré en asyncio.
"""
import asyncio
import logging
from app.config import RTPConfig

log = logging.getLogger(__name__)

_available_ports: set[int] = set(range(RTPConfig.PORT_START, RTPConfig.PORT_END))

RTP_HEADER_SIZE = 12


def allocate_port() -> int:
    if not _available_ports:
        raise RuntimeError("Pool de ports RTP épuisé")
    return _available_ports.pop()


def release_port(port: int):
    _available_ports.add(port)


def strip_rtp_header(packet: bytes) -> bytes:
    """Retire l'en-tête RTP (12 bytes min) pour obtenir le payload PCM."""
    if len(packet) <= RTP_HEADER_SIZE:
        return b""
    csrc_count  = packet[0] & 0x0F
    has_ext     = bool(packet[0] & 0x10)
    header_size = RTP_HEADER_SIZE + csrc_count * 4
    if has_ext and len(packet) >= header_size + 4:
        ext_len      = int.from_bytes(packet[header_size+2:header_size+4], 'big')
        header_size += 4 + ext_len * 4
    return packet[header_size:] if len(packet) > header_size else b""


class RTPReceiver(asyncio.DatagramProtocol):
    def __init__(self, on_pcm):
        self._on_pcm   = on_pcm
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr):
        payload = strip_rtp_header(data)
        if payload:
            self._on_pcm(payload)

    def error_received(self, exc):
        log.warning(f"RTP erreur : {exc}")


async def create_rtp_receiver(port: int, on_pcm) -> tuple:
    loop = asyncio.get_running_loop()
    transport, protocol = await loop.create_datagram_endpoint(
        lambda: RTPReceiver(on_pcm),
        local_addr=(RTPConfig.HOST, port)
    )
    log.debug(f"RTP écoute sur port {port}")
    return protocol, transport
