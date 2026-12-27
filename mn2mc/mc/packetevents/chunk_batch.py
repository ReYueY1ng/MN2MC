"""Acknowledge Minecraft chunk batches so the server keeps sending terrain."""

from loguru import logger

from mn2mc.mc.client import MCClient
from mn2mc.mc.packet import add_event

CHUNKS_PER_TICK = 8.0
_ack_count = 0


def on_recv(client: MCClient, jsondata: dict, metadata: dict) -> None:
    """Tell the MC server how many chunks per tick we are ready to receive."""
    global _ack_count
    _ack_count += 1
    client.client.write("chunk_batch_received", {"chunksPerTick": CHUNKS_PER_TICK})
    if _ack_count == 1 or _ack_count % 20 == 0:
        logger.debug(f"Sent chunk_batch_received ack #{_ack_count} (chunksPerTick={CHUNKS_PER_TICK})")


add_event("chunk_batch_finished", on_recv)
