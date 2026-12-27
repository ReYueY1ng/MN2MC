import json

import aiorak
from loguru import logger

import mn2mc
import mn2mc.config as config
import mn2mc.mini.auth
import mn2mc.mini.proto as proto
import mn2mc.mini.room
import mn2mc.mini.wsconn
from mn2mc.mc.packet import load_all_event as mc_load_all_event
from mn2mc.mc.packetevents.chunk.chunk_parser import stop_chunk_workers
from mn2mc.mini.packet import MiniServerPacket
from mn2mc.mini.packet import load_all_event as mini_load_all_event
from mn2mc.mini.player import MiniPlayer, _players_lock, players

default_extra_info = {
    "room_extra": {
        "audioconfigurl": '{"editorSceneSwitch":1,"worldtype":4 } ',
        "autoTag": "综合",
        "editorSceneSwitch": 0,
        "modUuids": [],
        "modurl": "",
        "translate": "",
        "translate_sourcelang": 0,
        "uilibsurl": "",
        "version": mn2mc.mini.version,
        "vipExp": 0,
        "vipLevel": 0,
        "vipType": 0,
    }
}


def build_room_extra_info_bytes() -> bytes:
    """Build room extra info using the current Mini World version from config."""
    extra_info = default_extra_info["room_extra"].copy()
    extra_info["version"] = mn2mc.mini.version
    room_extra_info = proto.hc.PB_RoomExtraInfoHC()
    room_extra_info.room_extra = json.dumps(extra_info).encode()
    return room_extra_info.SerializeToString()

miniserver: aiorak.Server


def broadcast_packet(msgcode: proto.common.ePBMsgCode, data: bytes):
    if config.mini.server.host_to_room_server:
        with _players_lock:
            for player in players:
                player.send_packet(msgcode, data)
    else:
        miniserver.broadcast(MiniServerPacket(msgcode, data).encode())


def send_log(msg: str):
    if config.mini.send_log_to_chat:
        broadcast_packet(
            proto.common.ePBMsgCode.PB_CHAT_HC,
            proto.hc.PB_ChatHC(ChatType=1, Uin=0, Content=msg[:-1]).SerializeToString(),
        )


async def handler(conn: aiorak.Connection):
    uin = conn.remote_guid
    logger.info(f"{uin} {conn.remote_address} connected")

    # UIN whitelist check
    whitelist = config.mini.whitelist_uins
    if whitelist and uin not in whitelist:
        logger.warning(f"{uin} not in whitelist, kicking")
        player = MiniPlayer(conn, uin)
        player.kick()
        return

    player = MiniPlayer(conn, uin)

    player.send_packet(
        proto.common.ePBMsgCode.PB_SYNC_ROOM_EXTRA_HC, build_room_extra_info_bytes()
    )

    if config.mini.server.host_to_room_server:
        with _players_lock:
            player_count = len(players)
        await mn2mc.mini.room.room_update(player_count)

    await player.handler()
    player.kick()
    logger.info(f"{uin} {conn.remote_address} disconnected")

    if config.mini.server.host_to_room_server:
        with _players_lock:
            player_count = len(players) - 1
        await mn2mc.mini.room.room_update(player_count)


async def start(host: str = "0.0.0.0", port: int = 19132):
    global miniserver
    if config.mini.server.host_to_room_server:
        await mn2mc.mini.wsconn.fetch_s2()
        await mn2mc.mini.room.create_room()
    logger.info("Loading events...")
    mini_load_all_event()
    mc_load_all_event()
    miniserver = await aiorak.create_server(
        (host, port),
        handler,
        guid=mn2mc.mini.auth.uin
        if config.mini.server.host_to_room_server
        else 666,
        max_connections=config.mini.server.max_players
    )
    logger.info(f"Server started at {host}:{port}")
    logger.add(send_log, level="INFO", format="#W[{level}] {message}")

    await miniserver.serve_forever()


async def stop():
    global miniserver
    with _players_lock:
        for player in players.copy():
            player.kick()
    if "miniserver" in globals():
        await miniserver.close()
    if config.mini.server.host_to_room_server and mn2mc.mini.room.room_token:
        await mn2mc.mini.room.close_room()
    mn2mc.running = False
    stop_chunk_workers()
