"""The arcade's relay: lets friends in different houses play together with no router set-up at all.

A host's game connects OUT to the relay and gets a join code (``KXQ-7FM``); whoever types that code connects out to
the relay too, and the relay passes the bytes between them. Nobody opens or forwards a port except the one computer
that runs this file, which must be reachable from the internet (a small cloud server, or a home computer with this
one port forwarded).

Run it (Python 3.8 or newer, nothing to install; this file needs no other file of the arcade)::

    python relay.py                    # listens on port 47610
    python relay.py --port 5000 --key some-shared-word

Then write its address (and the key, when one is set) on the first line of ``relay.txt`` beside ``net.py`` in every
copy of the arcade that should use it::

    relay.example.net:47610 some-shared-word

The relay never looks inside what it carries, keeps nothing, and knows no names: a game's own password and version
check still happen between the host and whoever joins. Limits below keep a stranger from filling it up.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import secrets
import socket
import struct

PORT = 47610
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I, O, 0, 1: a code is read out loud and typed
MAX_ROOMS = 200  # games hosted at once
MAX_JOINED = 16  # players through one code
MAX_CHUNK = 8 << 20  # bytes in one piece from a host: more is a broken or hostile program
MAX_WAITING = 4 << 20  # bytes waiting to go to one player before that player is dropped as too slow
HOST_SILENCE = 45.0  # s without a word from a host (it says "still here" every ten) before its code is freed
MUX = struct.Struct(">II")  # to and from a host: which player, how many bytes

log = logging.getLogger("relay")


class Room:
    def __init__(self, code: str, writer: asyncio.StreamWriter) -> None:
        self.code, self.writer = code, writer
        self.joined: dict[int, asyncio.StreamWriter] = {}
        self.next = 1
        self.closed = False
        self.lock = asyncio.Lock()  # one writer to the host at a time


def _line(obj: dict) -> bytes:
    return json.dumps(obj).encode() + b"\n"


class Relay:
    def __init__(self, key: str = "") -> None:
        self.key = key
        self.rooms: dict[str, Room] = {}

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        sock = writer.get_extra_info("socket")
        try:
            if sock is not None:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        try:
            ask = json.loads(await asyncio.wait_for(reader.readline(), 10.0))
            if not isinstance(ask, dict):
                raise ValueError("not a request")
            if self.key and ask.get("key") != self.key:
                await asyncio.sleep(1.0)
                writer.write(_line({"error": "Wrong relay key (relay.txt)"}))
            elif "host" in ask:
                await self._host(reader, writer)
            elif "join" in ask:
                await self._join(reader, writer, str(ask["join"]).upper())
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError, OSError):
            pass  # a line that went quiet, broke off or sent nonsense: nothing to do but close it
        finally:
            writer.close()

    async def _host(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if len(self.rooms) >= MAX_ROOMS:
            writer.write(_line({"error": "The relay is full: try again later"}))
            return
        while True:
            text = "".join(secrets.choice(ALPHABET) for _ in range(6))
            code = f"{text[:3]}-{text[3:]}"
            if code not in self.rooms:
                break
        room = self.rooms[code] = Room(code, writer)
        writer.write(_line({"code": code}))
        log.info("open %s (%d hosted)", code, len(self.rooms))
        try:
            while True:
                n, size = MUX.unpack(await asyncio.wait_for(reader.readexactly(MUX.size), HOST_SILENCE))
                if size > MAX_CHUNK:
                    break
                data = await asyncio.wait_for(reader.readexactly(size), HOST_SILENCE) if size else b""
                to = room.joined.get(n)
                if n == 0 or to is None:
                    continue  # the host's "still here", or a player already gone
                if not data:  # the host is done with this player
                    del room.joined[n]
                    self._finish(to)
                    continue
                to.write(data)
                if to.transport.get_write_buffer_size() > MAX_WAITING:
                    del room.joined[n]
                    to.close()
                    await self._tell(room, {"close": n})
        finally:
            del self.rooms[code]
            room.closed = True
            for to in room.joined.values():
                self._finish(to)
            room.joined.clear()
            log.info("closed %s (%d hosted)", code, len(self.rooms))

    async def _join(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, code: str) -> None:
        room = self.rooms.get(code.replace(" ", "-"))
        if room is None or len(room.joined) >= MAX_JOINED:
            await asyncio.sleep(1.0)  # guessing codes is slow
            writer.write(_line({"error": "No game has that code" if room is None else "That game is full"}))
            return
        n, room.next = room.next, room.next + 1
        room.joined[n] = writer
        writer.write(_line({"ok": 1}))
        peer = writer.get_extra_info("peername")
        await self._tell(room, {"open": n, "addr": str(peer[0]) if peer else ""})
        try:
            while True:
                data = await reader.read(1 << 16)
                if not data:
                    break
                if room.closed or room.joined.get(n) is not writer:
                    continue  # on its way out: what it still sends goes nowhere
                async with room.lock:
                    room.writer.write(MUX.pack(n, len(data)) + data)
                    await room.writer.drain()
        finally:
            if room.joined.get(n) is writer:
                del room.joined[n]
                try:
                    await self._tell(room, {"close": n})
                except OSError:
                    pass

    @staticmethod
    def _finish(to: asyncio.StreamWriter) -> None:
        """Close a player's connection so that what was already sent still arrives: say "no more", and hang up
        when the player has (or two seconds later). A plain close can throw away the host's parting words."""
        try:
            to.write_eof()
        except (OSError, RuntimeError):
            pass
        asyncio.get_running_loop().call_later(2.0, to.close)

    @staticmethod
    async def _tell(room: Room, what: dict) -> None:
        data = json.dumps(what).encode()
        async with room.lock:
            room.writer.write(MUX.pack(0, len(data)) + data)
            await room.writer.drain()


async def run(port: int = PORT, key: str = "") -> None:
    server = await asyncio.start_server(Relay(key).serve, None, port)
    log.info("relay listening on port %d%s", port, " (key set)" if key else "")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description="Break Room Arcade relay")
    args.add_argument("--port", type=int, default=int(os.environ.get("PORT", PORT)))
    args.add_argument("--key", default=os.environ.get("ARCADE_RELAY_KEY", ""),
                      help="a shared word every copy of the arcade must have in relay.txt")
    opts = args.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        asyncio.run(run(opts.port, opts.key))
    except KeyboardInterrupt:
        pass
