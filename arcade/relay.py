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

Quick match (FIND MATCH, ``net.Matchmaker``): a host's first line may carry ``"qm"`` (game version, what it plays,
how many it takes, the match id). With ``"list": 1`` the relay first looks for an open lobby of the same game and
version with room, and answers ``{"join": code, "qm": 1}`` when there is one; otherwise it opens the lobby, lists it
and answers ``{"code": code, "qm": 1}``. A listed lobby leaves the list when it is full, when its host says so
(``{"list": 0}`` as a word on line 0, at the start of a match), or when its host has been silent for a while.
``{"find": match id, "game": ...}`` answers with the code of the lobby carrying on that match after a host
migration (``{"code", "rank", "rid"}``, the best place first) or an error. Every field is checked; too many
requests from one address, or too many words from one host, are refused.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import secrets
import socket
import struct
import time

PORT = 47610
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I, O, 0, 1: a code is read out loud and typed
MAX_ROOMS = 200  # games hosted at once
MAX_JOINED = 16  # players through one code
MAX_CHUNK = 8 << 20  # bytes in one piece from a host: more is a broken or hostile program
MAX_WAITING = 4 << 20  # bytes waiting to go to one player before that player is dropped as too slow
HOST_SILENCE = 45.0  # s without a word from a host (it says "still here" every ten) before its code is freed
MUX = struct.Struct(">II")  # to and from a host: which player, how many bytes
LIST_STALE = 25.0  # s without a word from a listed lobby's host before quick match stops offering it
RATE_WINDOW, RATE_MAX = 10.0, 40  # connections one address may open in that many seconds
WORDS_PER_S = 20  # words (line 0) a host may send a second before it is dropped
GAME_ID = re.compile(r"^[a-z0-9_]{1,32}$")
MATCH_ID = re.compile(r"^[0-9a-f]{16}$")
FIT = re.compile(r"^([a-z0-9_]{1,16}=[a-z0-9_]{1,16})(;[a-z0-9_]{1,16}=[a-z0-9_]{1,16}){0,3}$|^$")

log = logging.getLogger("relay")


class Room:
    def __init__(self, code: str, writer: asyncio.StreamWriter, qm: dict | None = None) -> None:
        self.code, self.writer = code, writer
        self.joined: dict[int, asyncio.StreamWriter] = {}
        self.next = 1
        self.closed = False
        self.lock = asyncio.Lock()  # one writer to the host at a time
        self.qm = qm  # quick match: game, v, fit, max, mid, rid, rank, list (None: an ordinary hosted game)
        self.seen = time.monotonic()  # the host's last word

    def open_for(self, game: str, v: int, fit: str, n: int) -> bool:
        """A listed lobby of that game and version, with room for ``n`` more, that plays what is asked."""
        q = self.qm
        return (q is not None and q["list"] and not self.closed and q["game"] == game and q["v"] == v
                and fits(q["fit"], fit) and 1 + len(self.joined) + n <= q["max"]
                and time.monotonic() - self.seen < LIST_STALE)


def fits(a: str, b: str) -> bool:
    """Two quick-match wishes (``mode=control;size=4``) go together: each key the same, or "any" on one side."""
    da = dict(part.split("=") for part in a.split(";") if part)
    db = dict(part.split("=") for part in b.split(";") if part)
    return all(da.get(k, "any") == db.get(k, "any") or "any" in (da.get(k, "any"), db.get(k, "any"))
               for k in set(da) | set(db))


def _int(v, lo: int, hi: int) -> int:  # noqa: ANN001
    if type(v) is not int or not lo <= v <= hi:
        raise ValueError("bad number")
    return v


def check_qm(game, qm) -> dict:  # noqa: ANN001
    """A quick-match request with every field checked (ValueError on anything out of place)."""
    if not isinstance(game, str) or not GAME_ID.match(game) or not isinstance(qm, dict) or len(qm) > 12:
        raise ValueError("bad request")
    fit, mid, rid = qm.get("fit", ""), qm.get("mid"), qm.get("rid", "0" * 16)
    if not isinstance(fit, str) or len(fit) > 80 or not FIT.match(fit):
        raise ValueError("bad fit")
    if not isinstance(mid, str) or not MATCH_ID.match(mid) or not isinstance(rid, str) or not MATCH_ID.match(rid):
        raise ValueError("bad id")
    return {"game": game, "v": _int(qm.get("v"), 0, 1_000_000), "fit": fit, "max": _int(qm.get("max"), 2, 16),
            "mid": mid, "rid": rid, "rank": _int(qm.get("rank", 0), 0, 31), "list": _int(qm.get("list", 0), 0, 1),
            "n": _int(qm.get("n", 1), 1, 16)}


def _line(obj: dict) -> bytes:
    return json.dumps(obj).encode() + b"\n"


class Relay:
    def __init__(self, key: str = "") -> None:
        self.key = key
        self.rooms: dict[str, Room] = {}
        self.asks: dict[str, list] = {}  # address -> times it connected lately

    def _flood(self, writer: asyncio.StreamWriter) -> bool:
        """This address opened too many connections lately."""
        peer = writer.get_extra_info("peername")
        ip = str(peer[0]) if peer else "?"
        now = time.monotonic()
        times = [t for t in self.asks.get(ip, ()) if now - t < RATE_WINDOW]
        times.append(now)
        self.asks[ip] = times
        if len(self.asks) > 4096:  # forget the quiet ones
            self.asks = {k: v for k, v in self.asks.items() if v and now - v[-1] < RATE_WINDOW}
        return len(times) > RATE_MAX

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        sock = writer.get_extra_info("socket")
        try:
            if sock is not None:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        try:
            if self._flood(writer):
                await asyncio.sleep(1.0)
                writer.write(_line({"error": "Too many requests: wait a little"}))
                await writer.drain()
                return
            ask = json.loads(await asyncio.wait_for(reader.readline(), 10.0))
            if not isinstance(ask, dict):
                raise ValueError("not a request")
            if self.key and ask.get("key") != self.key:
                await asyncio.sleep(1.0)
                writer.write(_line({"error": "Wrong relay key (relay.txt)"}))
            elif "qm" in ask and "host" in ask:
                try:
                    qm = check_qm(ask["host"], ask["qm"])
                except ValueError:
                    await asyncio.sleep(1.0)
                    writer.write(_line({"error": "Bad request"}))
                else:
                    await self._quick(reader, writer, qm)
            elif "find" in ask:
                await self._find(writer, ask)
            elif "host" in ask:
                await self._host(reader, writer)
            elif "join" in ask:
                await self._join(reader, writer, str(ask["join"]).upper())
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError, OSError):
            pass  # a line that went quiet, broke off or sent nonsense: nothing to do but close it
        finally:
            writer.close()

    async def _quick(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, qm: dict) -> None:
        """Quick match: an open lobby to join when one has room (fullest first), else a lobby of our own."""
        if qm["list"]:
            rooms = [r for r in self.rooms.values() if r.open_for(qm["game"], qm["v"], qm["fit"], qm["n"])]
            if rooms:
                best = max(rooms, key=lambda r: (len(r.joined), -r.seen))
                writer.write(_line({"join": best.code, "qm": 1}))
                return
        await self._host(reader, writer, qm)

    async def _find(self, writer: asyncio.StreamWriter, ask: dict) -> None:
        """Where a match carries on after its host left: the lobby with that match id (the earliest successor)."""
        mid, game, skip = ask.get("find"), ask.get("game"), ask.get("skip", "")
        if not isinstance(mid, str) or not MATCH_ID.match(mid) or not isinstance(game, str) \
                or not GAME_ID.match(game) or not isinstance(skip, str) or len(skip) > 8:
            await asyncio.sleep(1.0)
            writer.write(_line({"error": "Bad request"}))
            return
        rooms = [r for r in self.rooms.values() if r.qm is not None and not r.closed and r.qm["mid"] == mid
                 and r.qm["game"] == game and r.code != skip]
        if not rooms:
            writer.write(_line({"error": "No match with that id"}))
            return
        best = min(rooms, key=lambda r: (r.qm["rank"], r.qm["rid"]))
        writer.write(_line({"code": best.code, "rank": best.qm["rank"], "rid": best.qm["rid"]}))

    def _word(self, room: Room, data: bytes) -> None:
        """A quick-match lobby's host about its lobby: listed or not, what it plays now."""
        try:
            word = json.loads(data)
        except ValueError:
            return
        if room.qm is None or not isinstance(word, dict):
            return
        if word.get("list") in (0, 1) and type(word["list"]) is int:
            room.qm["list"] = word["list"]
        fit = word.get("fit")
        if isinstance(fit, str) and len(fit) <= 80 and FIT.match(fit):
            room.qm["fit"] = fit

    async def _host(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, qm: dict | None = None) -> None:
        if len(self.rooms) >= MAX_ROOMS:
            writer.write(_line({"error": "The relay is full: try again later"}))
            return
        while True:
            text = "".join(secrets.choice(ALPHABET) for _ in range(6))
            code = f"{text[:3]}-{text[3:]}"
            if code not in self.rooms:
                break
        room = self.rooms[code] = Room(code, writer, qm)
        writer.write(_line({"code": code, "qm": 1} if qm is not None else {"code": code}))
        log.info("open %s (%d hosted)%s", code, len(self.rooms), " quick match" if qm else "")
        words, second = 0, time.monotonic()
        try:
            while True:
                n, size = MUX.unpack(await asyncio.wait_for(reader.readexactly(MUX.size), HOST_SILENCE))
                if size > MAX_CHUNK:
                    break
                data = await asyncio.wait_for(reader.readexactly(size), HOST_SILENCE) if size else b""
                now = time.monotonic()
                room.seen = now
                if n == 0:
                    if now - second >= 1.0:
                        words, second = 0, now
                    words += 1
                    if words > WORDS_PER_S:
                        break  # a host that floods the relay with words is dropped
                    if data != b"{}" and 0 < len(data) <= 512:
                        self._word(room, data)
                    continue  # the host's "still here" (or a word about its lobby)
                to = room.joined.get(n)
                if to is None:
                    continue  # a player already gone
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
        full = room is not None and room.qm is not None and 1 + len(room.joined) >= room.qm["max"]
        if room is None or len(room.joined) >= MAX_JOINED or full:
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
    args.add_argument("--stale", type=float, default=LIST_STALE,
                      help="seconds a quick-match lobby's host may be silent before it is not offered (tests)")
    args.add_argument("--rate", type=int, default=RATE_MAX, help="connections one address may open in ten seconds")
    opts = args.parse_args()
    LIST_STALE, RATE_MAX = opts.stale, opts.rate
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        asyncio.run(run(opts.port, opts.key))
    except KeyboardInterrupt:
        pass
