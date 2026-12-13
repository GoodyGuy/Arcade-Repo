"""The arcade's online play, shared by every game that has it (Python's own sockets: no other package, no Qt).

One player **hosts**: the game listens on a TCP port and stays the judge of everything that happens in it. The others
**join** by address (``192.168.1.20`` or ``example.net:47602``), or pick the game from the list ``Finder`` fills with
the hosts on the same local network. To be reached from another house the host's router must pass the port on: with
``internet=True`` the host asks the router to do that itself (UPnP, where the router allows it) and ``Host.public``
then holds the address to give to friends; otherwise forward the port by hand, or use a VPN between the players.

With a **relay** (relay.py, run on one computer the internet can reach, its address in ``relay.txt`` beside this
file) nobody sets up anything: ``internet=True`` then gives the host a join code in ``Host.public`` (``KXQ-7FM``),
and whoever types the code as the address is joined through the relay.

Nothing here blocks and nothing runs on its own: a game calls ``poll()`` once a frame and gets what arrived.

Messages are JSON values (never pickled objects: what a stranger sends is only ever read as data), framed by their
length and compressed when large. ``diff`` / ``patch`` send only what changed in a tree of JSON data since the last
time, which is how a match's state goes out many times a second without filling the line.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import secrets
import select
import socket
import struct
import threading
import time
import urllib.request
import zlib
from pathlib import Path

log = logging.getLogger(__name__)

PROTOCOL = 1
FIND_PORT = 47600  # UDP: "who is hosting?" on the local network
PORTS = {"blockcraft": 47601, "vanguard": 47602, "breach_point": 47603, "euchre": 47604}
MAX_FRAME = 8 << 20  # bytes: a larger frame is a broken or hostile peer
MAX_BACKLOG = 16 << 20  # bytes waiting to go out to one peer before it is dropped as too slow
TIMEOUT = 12.0  # s of silence before a peer is dropped
_PING_EVERY = 1.0
_HEAD = struct.Struct(">IB")
RELAY_PORT = 47610
_MUX = struct.Struct(">II")  # on a host's line to the relay: which joined player, how many bytes
_CODE = re.compile(r"^[A-HJ-NP-Z2-9]{3}-[A-HJ-NP-Z2-9]{3}$")  # a relay's join code


def default_port(game_id: str) -> int:
    return PORTS.get(game_id, FIND_PORT + 9)


def _split(text: str, port: int) -> tuple[str, int]:
    text = text.strip()
    host, sep, tail = text.rpartition(":")
    if sep and tail.isdigit() and "]" not in tail:
        return host.strip("[]") or "127.0.0.1", int(tail)
    return text.strip("[]") or "127.0.0.1", port


def parse_address(text: str, game_id: str) -> tuple[str, int]:
    """``host`` or ``host:port`` as typed by a player (the game's own port when none is given)."""
    return _split(text, default_port(game_id))


def relay() -> tuple[str, str] | None:
    """The relay this copy of the arcade uses, ``(address, key)``: the first line of ``relay.txt`` beside this file
    that is not a ``#`` comment (``address[:port] [key]``), or the same in ``TDS_ARCADE_RELAY``. None: no relay."""
    text = os.environ.get("TDS_ARCADE_RELAY", "")
    if not text:
        try:
            text = Path(__file__).with_name("relay.txt").read_text(encoding="utf-8")
        except OSError:
            return None
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            address, _, key = line.partition(" ")
            return address, key.strip()
    return None


def as_code(text: str) -> str:
    """The relay join code a player typed (``kxq 7fm`` -> ``KXQ-7FM``), or "" when the text is not one."""
    code = text.strip().upper().replace(" ", "-")
    return code if _CODE.match(code) else ""


def _dial(host: str, port: int) -> socket.socket:
    """A connection being made without waiting for it (see ``_dialled``). Raises OSError for a name not found."""
    family, kind, proto, _, addr = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0]
    s = socket.socket(family, kind, proto)
    s.setblocking(False)
    s.connect_ex(addr)
    return s


def _dialled(s: socket.socket) -> bool | None:
    """True: connected; False: it failed; None: not yet."""
    _, ready, failed = select.select([], [s], [s], 0)  # (getpeername answers too early on Windows)
    if failed or s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
        return False
    return True if ready else None


def local_ip() -> str:
    """This computer's address on the local network (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def q(x: float, digits: int = 2) -> float:
    """A number rounded for the wire (a position to the centimetre), so a value that barely moved is not re-sent."""
    return round(x, digits)


# --- frames -----------------------------------------------------------------------------------------------------

def _pack(obj) -> bytes:  # noqa: ANN001
    data = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
    flag = 0
    if len(data) > 256:
        data, flag = zlib.compress(data, 1), 1
    return _HEAD.pack(len(data), flag) + data


class _Line:
    """One TCP connection carrying frames both ways without ever blocking."""

    def __init__(self, sock: socket.socket) -> None:
        sock.setblocking(False)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self._fresh(sock)

    def _fresh(self, sock) -> None:  # noqa: ANN001
        self.sock = sock  # None once closed
        self._in = bytearray()
        self._out = bytearray()
        self.heard = time.monotonic()
        self.ping = 0.0  # s, there and back
        self._pinged = 0.0
        self.sent = self.received = 0  # bytes, for a game's network read-out

    @property
    def open(self) -> bool:
        return self.sock is not None

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def goodbye(self, why: str) -> None:
        """Tell the other side why and stop sending; it closes (``pump`` until ``open`` is False, or ``close``)."""
        if self.sock is None:
            return
        self._out += _pack({"refused": why})
        try:
            self.sock.setblocking(True)
            self.sock.settimeout(0.5)
            self.sock.sendall(self._out)
            self.sock.shutdown(socket.SHUT_WR)
            self.sock.setblocking(False)
        except OSError:
            self.close()
        self._out.clear()
        self.heard = time.monotonic() - TIMEOUT + 2.0  # closed here two seconds from now at the latest

    def send(self, obj) -> None:  # noqa: ANN001
        if self.sock is not None:
            self._out += _pack(obj)

    def pump_out(self) -> None:
        if self.sock is None or not self._out:
            return
        try:
            n = self.sock.send(self._out)
            self.sent += n
            del self._out[:n]
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self.close()

    def _io(self) -> None:
        """Send what waits and read what came into ``_in`` (closing on any fault)."""
        self.pump_out()
        try:
            while self.sock is not None:
                chunk = self.sock.recv(1 << 16)
                if not chunk:
                    self.close()
                    break
                self._in += chunk
                self.received += len(chunk)
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self.close()

    def pump(self) -> list:
        """Send what waits, read what came: the messages received (the line closes itself on any fault)."""
        if self.sock is None:
            return []
        now = time.monotonic()
        if now - self._pinged > _PING_EVERY:
            self._pinged = now
            self._out += _pack({"_p": now})
        self._io()
        if len(self._out) > MAX_BACKLOG:
            self.close()
        out = []
        while len(self._in) >= _HEAD.size:
            size, flag = _HEAD.unpack_from(self._in)
            if size > MAX_FRAME:
                self.close()
                return out
            if len(self._in) < _HEAD.size + size:
                break
            data = bytes(self._in[_HEAD.size:_HEAD.size + size])
            del self._in[:_HEAD.size + size]
            try:
                if flag:
                    d = zlib.decompressobj()
                    data = d.decompress(data, MAX_FRAME)
                    if d.unconsumed_tail:
                        raise ValueError("frame too large")
                obj = json.loads(data)
            except (ValueError, zlib.error):
                self.close()
                return out
            self.heard = now
            if isinstance(obj, dict) and "_p" in obj:
                self._out += _pack({"_q": obj["_p"]})
            elif isinstance(obj, dict) and "_q" in obj:
                if isinstance(obj["_q"], (int, float)):
                    self.ping = max(now - obj["_q"], 0.0)
            else:
                out.append(obj)
        if self.sock is not None and now - self.heard > TIMEOUT:
            self.close()
        return out


# --- through the relay ------------------------------------------------------------------------------------------

class _Chan(_Line):
    """A joined player's line that runs through the relay: the same frames, carried on the host's one relay
    connection (``sock`` is that ``_RelayLink`` while the line is open)."""

    def __init__(self, link: _RelayLink, n: int) -> None:
        self.n = n
        self._fresh(link)

    def close(self) -> None:
        if self.sock is not None:
            link, self.sock = self.sock, None
            link.chans.pop(self.n, None)
            link.write(self.n, b"")  # the relay closes that player's connection

    def goodbye(self, why: str) -> None:
        if self.sock is not None:
            self._out += _pack({"refused": why})
            self.pump_out()
            self.close()

    def pump_out(self) -> None:
        if self.sock is not None and self._out:
            self.sock.write(self.n, bytes(self._out))
            self.sent += len(self._out)
            self._out.clear()

    def _io(self) -> None:  # what came in was put into ``_in`` by the link
        self.pump_out()


class _RelayLink:
    """A host's connection to the relay. ``pump()`` gives the players who came in through it since the last call
    (as ``(_Chan, address)``); ``code`` is the join code once the relay has given one; ``note`` says how it stands."""

    def __init__(self, address: str, key: str, game_id: str, qm: dict | None = None) -> None:
        self.code, self.note = "", "Reaching the relay..."
        self.chans: dict[int, _Chan] = {}
        self._in, self._out = bytearray(), bytearray()
        self._state = "dial"
        self._started = self._pinged = time.monotonic()
        # quick match (Matchmaker): the relay may answer with an open lobby to join instead of a code of our own
        self.qm, self.redirect, self.old = qm, "", False
        ask = {"host": game_id, "key": key}
        if qm is not None:
            ask["qm"] = qm
        self._hello = json.dumps(ask).encode() + b"\n"
        try:
            self.sock: socket.socket | None = _dial(*_split(address, RELAY_PORT))
        except OSError:
            self.sock = None
            self.note = "The relay cannot be found (relay.txt)"

    def _lost(self, why: str) -> None:
        self.note, self.code = why, ""
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        for chan in self.chans.values():
            chan.sock = None
        self.chans.clear()

    def write(self, n: int, data: bytes) -> None:
        if self.sock is not None:
            self._out += _MUX.pack(n, len(data)) + data

    def flush(self) -> None:
        if self.sock is None or not self._out or self._state == "dial":
            return
        try:
            del self._out[:self.sock.send(self._out)]
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self._lost("The connection to the relay was lost")

    def pump(self) -> list[tuple[_Chan, str]]:
        new: list[tuple[_Chan, str]] = []
        if self.sock is None:
            return new
        now = time.monotonic()
        if self._state == "dial":
            ok = _dialled(self.sock)
            if ok is None and now - self._started < 8.0:
                return new
            if not ok:
                self._lost("The relay does not answer")
                return new
            self._state = "hello"
            self._out += self._hello
        self.flush()
        eof = False
        try:
            while self.sock is not None:
                chunk = self.sock.recv(1 << 16)
                if not chunk:
                    eof = True
                    break
                self._in += chunk
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self._lost("The connection to the relay was lost")
        if eof and not (self._state == "hello" and b"\n" in self._in):  # (an answer and then goodbye: read it first)
            self._lost("The relay closed the connection")
        if self.sock is None:
            return new
        if self._state == "hello":
            end = self._in.find(b"\n")
            if end < 0:
                if len(self._in) > 512 or now - self._started > 12.0:
                    self._lost("The relay does not answer")
                return new
            try:
                reply = json.loads(self._in[:end])
                self.code = as_code(str(reply["code"])) if "code" in reply else ""
            except (ValueError, TypeError):
                reply, self.code = {}, ""
            del self._in[:end + 1]
            if self.qm is not None and isinstance(reply, dict):
                if "join" in reply:  # an open lobby of the same game has room: join that instead
                    self.redirect = as_code(str(reply["join"]))
                    self._lost("Joining a lobby")
                    return new
                if self.code and not reply.get("qm"):  # a relay from before quick match: it only gave a code
                    self.old = True
                    self._lost("This relay is too old for Find Match")
                    return new
            if not self.code:
                self._lost(str(reply.get("error") or "The relay refused") if isinstance(reply, dict) else "Not a relay")
                return new
            self._state, self.note = "up", f"Join code {self.code}"
            if eof:
                self._lost("The relay closed the connection")
                return new
        if now - self._pinged > 10.0:
            self._pinged = now
            self.write(0, b"{}")  # still here
        while len(self._in) >= _MUX.size:
            n, size = _MUX.unpack_from(self._in)
            if size > MAX_FRAME:
                self._lost("The relay sent nonsense")
                return new
            if len(self._in) < _MUX.size + size:
                break
            data = bytes(self._in[_MUX.size:_MUX.size + size])
            del self._in[:_MUX.size + size]
            if n:
                chan = self.chans.get(n)
                if chan is not None:
                    chan._in += data
                    chan.received += len(data)
                continue
            try:
                word = json.loads(data)
                if "open" in word and int(word["open"]) > 0 and int(word["open"]) not in self.chans:
                    chan = self.chans[int(word["open"])] = _Chan(self, int(word["open"]))
                    new.append((chan, str(word.get("addr") or "relay")[:64]))
                elif "close" in word:
                    chan = self.chans.pop(int(word["close"]), None)
                    if chan is not None:
                        chan.sock = None
            except (ValueError, TypeError):
                continue
        if len(self._out) > 2 * MAX_BACKLOG:
            self._lost("The relay is too slow")
        return new

    def word(self, obj: dict) -> None:
        """A word to the relay itself (quick match: listed or not, what the lobby plays); old relays ignore it."""
        if self._state == "up":
            self.write(0, json.dumps(obj, separators=(",", ":")).encode())

    def close(self) -> None:
        if self.sock is not None and self._out and self._state != "dial":
            try:  # the goodbyes just written must arrive: send, say "done", and let the relay hang up first
                self.sock.settimeout(0.5)
                self.sock.sendall(self._out)
                self.sock.shutdown(socket.SHUT_WR)
                while self.sock.recv(1 << 16):
                    pass
            except OSError:
                pass
        self._lost("Closed")


# --- hosting ----------------------------------------------------------------------------------------------------

class Peer:
    """Somebody who joined a host."""

    def __init__(self, pid: int, line: _Line, address: str) -> None:
        self.pid, self.line, self.address = pid, line, address
        self.name = ""
        self.joined = False
        self.hello: dict = {}  # what its game sent on joining

    @property
    def ping(self) -> float:
        return self.line.ping


class Host:
    """A game being hosted. ``poll()`` once a frame gives the events since the last call:

    ``("join", pid, hello)`` a player came in (``hello``: the dict the joining game sent, with its ``name``);
    ``("msg", pid, message)`` a player's message; ``("leave", pid, None)`` a player is gone.

    ``info`` is what the game shows about itself in the list of local games and hands to who joins (map, mode: plain
    JSON data; change it any time). ``error`` is set, and ``open`` False, when the port could not be taken.

    ``internet=True`` makes the game reachable from other houses: through the relay when this copy has one
    (``public`` becomes the join code), else by asking the router to open the port (``public`` becomes
    "address:port"). ``upnp`` says in words how that stands, for the lobby screen.
    """

    def __init__(self, game_id: str, name: str, port: int | None = None, info: dict | None = None,
                 max_players: int = 10, password: str = "", version: int = 0, internet: bool = False,
                 relay_qm: dict | None = None) -> None:
        self.game_id, self.name, self.info = game_id, name[:24], dict(info or {})
        self.mm: list | None = None  # Matchmaker: its messages ({"_mm": ...}) land here, not in poll()
        self.mm_card: dict | None = None  # Matchmaker: what the local network is told about the lobby
        self.port = port or default_port(game_id)
        self.max_players, self.password, self.version = max_players, password, version
        self.peers: dict[int, Peer] = {}
        self.error = ""
        self.public = ""  # what friends on the internet type to join: a relay join code, or "address:port"
        self.upnp = ""  # how the relay / the router stands, in words, for the lobby screen
        self._next = 1
        self._waiting: list[Peer] = []
        self._leaving: list[_Line] = []  # told why they must go: closed once they have heard it
        self._sock: socket.socket | None = None
        self._udp: socket.socket | None = None
        self._router: _Router | None = None
        self._relay: _RelayLink | None = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("", self.port))
            s.listen(8)
            s.setblocking(False)
            self._sock = s
        except OSError as exc:
            self.error = f"Port {self.port} is in use" if getattr(exc, "errno", 0) else str(exc)
            return
        try:
            u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            u.bind(("", FIND_PORT))
            u.setblocking(False)
            self._udp = u
        except OSError:
            self._udp = None  # still joinable by address
        via = relay() if internet else None
        if via is not None:
            self._relay = _RelayLink(via[0], via[1], game_id, relay_qm)
            self.upnp = self._relay.note
        elif internet:
            self.upnp = "Asking the router..."
            self._router = _Router(self.port)

    @property
    def open(self) -> bool:
        return self._sock is not None

    def players(self) -> int:
        return 1 + sum(1 for p in self.peers.values() if p.joined)

    def _card(self) -> dict:
        card = {"arcade": PROTOCOL, "game": self.game_id, "name": self.name, "port": self.port,
                "players": self.players(), "max": self.max_players, "locked": bool(self.password),
                "v": self.version, "info": self.info}
        if self.mm_card is not None:
            card["mm"] = self.mm_card
        return card

    def _pump_relay(self) -> None:
        if self._relay is not None:
            for chan, address in self._relay.pump():
                self._waiting.append(Peer(0, chan, address))
            self.public, self.upnp = self._relay.code, self._relay.note

    def poll(self) -> list[tuple]:
        events: list[tuple] = []
        if self._sock is None:
            return events
        if self._router is not None and self._router.done:
            self.public, self.upnp = self._router.public, self._router.note
        self._pump_relay()
        try:
            while True:
                conn, addr = self._sock.accept()
                self._waiting.append(Peer(0, _Line(conn), f"{addr[0]}:{addr[1]}"))
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            pass
        for peer in list(self._waiting):
            for msg in peer.line.pump():
                refuse = self._refusal(msg)
                if refuse:
                    peer.line.goodbye(refuse)
                    self._waiting.remove(peer)
                    self._leaving.append(peer.line)
                    break
                peer.pid, self._next = self._next, self._next + 1
                peer.name = str(msg.get("name") or f"Player {peer.pid}")[:24]
                peer.joined = True
                peer.hello = msg
                self.peers[peer.pid] = peer
                self._waiting.remove(peer)
                peer.line.send({"welcome": peer.pid, "host": self.name, "info": self.info})
                events.append(("join", peer.pid, msg))
                break
            if not peer.line.open and peer in self._waiting:
                self._waiting.remove(peer)
        for line in self._leaving:
            line.pump()
        self._leaving = [line for line in self._leaving if line.open]
        for pid, peer in list(self.peers.items()):
            for msg in peer.line.pump():
                if self.mm is not None and isinstance(msg, dict) and "_mm" in msg:
                    if len(self.mm) < 256:
                        self.mm.append((pid, msg))
                    continue
                events.append(("msg", pid, msg))
            if not peer.line.open:
                del self.peers[pid]
                events.append(("leave", pid, None))
        self._answer_finders()
        if self._relay is not None:
            self._relay.flush()
        return events

    def _refusal(self, msg) -> str:  # noqa: ANN001
        if not isinstance(msg, dict) or msg.get("hello") != PROTOCOL or msg.get("game") != self.game_id:
            return "Not the same game"
        if msg.get("v") != self.version:
            return "A different version of the game: update both to the same one"
        if self.password and msg.get("password") != self.password:
            return "Wrong password"
        if self.players() >= self.max_players:
            return "The game is full"
        return ""

    def _answer_finders(self) -> None:
        if self._udp is None:
            return
        try:
            while True:
                data, addr = self._udp.recvfrom(512)
                try:
                    ask = json.loads(data)
                except ValueError:
                    continue
                if isinstance(ask, dict) and ask.get("arcade?") == self.game_id:
                    self._udp.sendto(json.dumps(self._card()).encode(), addr)
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            pass

    def send(self, pid: int, obj) -> None:  # noqa: ANN001
        peer = self.peers.get(pid)
        if peer is not None:
            peer.line.send(obj)

    def broadcast(self, obj, skip: int | None = None) -> None:  # noqa: ANN001
        if not self.peers:
            return
        frame = _pack(obj)  # packed once for everybody
        for pid, peer in self.peers.items():
            if pid != skip and peer.line.open:
                peer.line._out += frame

    def kick(self, pid: int, reason: str = "Removed by the host") -> None:
        peer = self.peers.get(pid)
        if peer is not None:
            del self.peers[pid]
            peer.line.goodbye(reason)
            self._leaving.append(peer.line)

    def flush(self) -> None:
        """Push out what waits now (after the frame's messages, so they do not sit until the next poll)."""
        for peer in self.peers.values():
            peer.line.pump_out()
        if self._relay is not None:
            self._relay.flush()

    def close(self) -> None:
        for peer in list(self.peers.values()) + self._waiting:
            peer.line.goodbye("The host closed the game")
            peer.line.close()
        for line in self._leaving:
            line.close()
        self._leaving.clear()
        self.peers.clear()
        self._waiting.clear()
        for s in (self._sock, self._udp):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        self._sock = self._udp = None
        if self._router is not None:
            self._router.close()
            self._router = None
        if self._relay is not None:
            self._relay.close()
            self._relay = None


# --- joining ----------------------------------------------------------------------------------------------------

class Client:
    """A game joined to a host. ``state`` goes ``"connecting"`` -> ``"joined"`` (``pid`` and ``info`` are then set)
    or ``"closed"`` (``error`` says why). ``poll()`` once a frame gives the host's messages. ``address`` is what the
    player typed: "host", "host:port", or a relay join code ("KXQ-7FM")."""

    def __init__(self, address: str, game_id: str, name: str, password: str = "", version: int = 0,
                 hello: dict | None = None) -> None:
        self.game_id = game_id
        self.state, self.error = "connecting", ""
        self._code = as_code(address)  # joining through the relay
        via = relay() if self._code else None
        self._ask = b""
        if via is not None:
            self.host, self.port = _split(via[0], RELAY_PORT)
            self._ask = json.dumps({"join": self._code, "key": via[1]}).encode() + b"\n"
        else:
            self.host, self.port = parse_address(address, game_id)
        self._answer: bytearray | None = None  # the relay's reply so far, while waiting for it
        self.pid, self.info, self.host_name = 0, {}, ""
        self._started = time.monotonic()
        self._hello = {"hello": PROTOCOL, "game": game_id, "name": name[:24], "v": version, **(hello or {})}
        if password:
            self._hello["password"] = password
        self._line: _Line | None = None
        self._connecting: socket.socket | None = None
        self.mm: list | None = None  # Matchmaker: its messages from the host land here, not in poll()
        self.held: list = []  # messages a Matchmaker read for the game: poll() gives them first
        if self._code and via is None:
            self._fail("That is a join code, and this copy has no relay set up (relay.txt): ask for an address")
            return
        try:
            self._connecting = _dial(self.host, self.port)
        except OSError as exc:
            self._fail(f"Cannot reach {self.host}: {exc.strerror or exc}")

    def _fail(self, why: str) -> None:
        self.state, self.error = "closed", self.error or why
        if self._connecting is not None:
            try:
                self._connecting.close()
            except OSError:
                pass
            self._connecting = None
        if self._line is not None:
            self._line.close()

    @property
    def ping(self) -> float:
        return self._line.ping if self._line is not None else 0.0

    def poll(self) -> list:
        out = self._poll()
        if self.held:
            out, self.held = self.held + out, []
        return out

    def _poll(self) -> list:
        if self.state == "closed":
            return []
        if self._connecting is not None:
            s = self._connecting
            late = time.monotonic() - self._started > 8.0
            if self._answer is None:
                ok = _dialled(s)
                if ok is None and not late:
                    return []
                if not ok:
                    self._fail("The relay does not answer" if self._ask else
                               f"No game answers at {self.host}:{self.port}")
                    return []
                if self._ask:  # first the relay: which game
                    self._answer = bytearray()
                    try:
                        s.send(self._ask)
                    except OSError:
                        self._fail("The relay does not answer")
                        return []
            if self._answer is not None:
                try:
                    while b"\n" not in self._answer:
                        chunk = s.recv(4096)
                        if not chunk or len(self._answer) > 512:
                            self._fail("The relay closed the connection")
                            return []
                        self._answer += chunk
                except (BlockingIOError, InterruptedError):
                    if late and time.monotonic() - self._started > 14.0:
                        self._fail("The relay does not answer")
                    return []
                except OSError:
                    self._fail("The connection to the relay was lost")
                    return []
                reply, _, rest = bytes(self._answer).partition(b"\n")
                try:
                    reply = json.loads(reply)
                except ValueError:
                    reply = None
                if not isinstance(reply, dict) or not reply.get("ok"):
                    self._fail(str(reply.get("error") or "The relay refused") if isinstance(reply, dict)
                               else "Not a relay")
                    return []
            self._connecting = None
            self._line = _Line(s)
            if self._answer:
                self._line._in += rest
            self._line.send(self._hello)
        out = []
        for msg in self._line.pump():
            if isinstance(msg, dict) and "refused" in msg:
                self._fail(str(msg["refused"]))
                return out
            if self.state == "connecting":
                if not isinstance(msg, dict) or "welcome" not in msg:
                    self._fail("Not an arcade game")
                    return out
                self.pid, self.info, self.host_name = int(msg["welcome"]), msg.get("info") or {}, msg.get("host", "")
                self.state = "joined"
                continue
            if self.mm is not None and isinstance(msg, dict) and "_mm" in msg:
                if len(self.mm) < 256:
                    self.mm.append(msg)
                continue
            out.append(msg)
        if not self._line.open:
            self._fail("The connection to the host was lost")
        return out

    def send(self, obj) -> None:  # noqa: ANN001
        if self._line is not None and self.state == "joined":
            self._line.send(obj)

    def flush(self) -> None:
        if self._line is not None:
            self._line.pump_out()

    def close(self) -> None:
        self._fail("Left the game")


# --- finding games on the local network -----------------------------------------------------------------------------

class Finder:
    """Asks the local network who hosts ``game_id``. ``poll()`` gives the list so far: dicts with ``address``
    (ready for ``Client``), ``name``, ``players``, ``max``, ``locked``, ``info``. Hosts that stop answering drop out."""

    def __init__(self, game_id: str) -> None:
        self.game_id = game_id
        self.every = 1.0  # s between two questions
        self._found: dict[str, tuple[float, dict]] = {}
        self._asked = 0.0
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.setblocking(False)
            self._sock: socket.socket | None = s
        except OSError:
            self._sock = None

    def poll(self) -> list[dict]:
        now = time.monotonic()
        if self._sock is not None:
            if now - self._asked > self.every:
                self._asked = now
                ask = json.dumps({"arcade?": self.game_id}).encode()
                for target in ("255.255.255.255", "127.0.0.1"):
                    try:
                        self._sock.sendto(ask, (target, FIND_PORT))
                    except OSError:
                        pass
            try:
                while True:
                    data, addr = self._sock.recvfrom(4096)
                    try:
                        card = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(card, dict) and card.get("game") == self.game_id and card.get("arcade") == PROTOCOL:
                        card["address"] = f"{addr[0]}:{int(card.get('port', 0))}"
                        self._found[card["address"]] = (now, card)
            except (BlockingIOError, InterruptedError):
                pass
            except OSError:
                pass
        self._found = {k: v for k, v in self._found.items() if now - v[0] < 4.0}
        return [card for _, card in sorted(self._found.values(), key=lambda v: v[1].get("name", ""))]

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None


# --- sending only what changed --------------------------------------------------------------------------------------

SAME = object()  # diff(): nothing changed


def diff(old, new):  # noqa: ANN001, ANN201
    """What turns the JSON tree ``old`` into ``new`` (``SAME`` when they are equal): feed it to ``patch``.

    Dicts are compared key by key and lists of equal length item by item; anything else is sent whole. In the result
    a dict is always an instruction (``{"~": changed keys, "-": removed keys}``, ``{"#": changed items}`` or
    ``{"=": a whole new dict}``); every other value simply replaces the old one.
    """
    if isinstance(new, dict):
        if not isinstance(old, dict):
            return {"=": new}
        changed = {}
        for key, value in new.items():
            if key in old:
                d = diff(old[key], value)
                if d is not SAME:
                    changed[key] = d
            else:
                changed[key] = {"=": value} if isinstance(value, dict) else value
        gone = [key for key in old if key not in new]
        if not changed and not gone:
            return SAME
        out = {"~": changed}
        if gone:
            out["-"] = gone
        return out
    if isinstance(new, list):
        if not isinstance(old, list) or len(old) != len(new):
            return new
        changed = {}
        for i, value in enumerate(new):
            d = diff(old[i], value)
            if d is not SAME:
                changed[str(i)] = d
        if not changed:
            return SAME
        return {"#": changed} if len(changed) * 2 < len(new) or any(isinstance(v, dict) for v in new) else new
    return SAME if old == new and type(old) is type(new) else new


def patch(old, delta):  # noqa: ANN001, ANN201
    """``old`` changed by a ``diff`` (in place where it can be): the new tree."""
    if not isinstance(delta, dict):
        return delta
    if "=" in delta:
        return delta["="]
    if "#" in delta:
        for i, d in delta["#"].items():
            old[int(i)] = patch(old[int(i)], d)
        return old
    if not isinstance(old, dict):
        old = {}
    for key in delta.get("-", ()):
        old.pop(key, None)
    for key, d in delta.get("~", {}).items():
        old[key] = patch(old.get(key), d)
    return old


class Mirror:
    """The host's side of one joined player's copy of a state tree: ``delta(tree)`` is the message part to send (the
    whole tree the first time, then only the changes; None when nothing changed). The other side keeps the tree with
    ``patch``. The tree given must not be changed afterwards (build a new one every time)."""

    def __init__(self) -> None:
        self._last = None

    def delta(self, tree):  # noqa: ANN001, ANN201
        if self._last is None:
            self._last = tree
            return {"=": tree} if isinstance(tree, dict) else tree
        d = diff(self._last, tree)
        self._last = tree
        return None if d is SAME else d


# --- asking the router to open the port (UPnP) --------------------------------------------------------------------

class _Router(threading.Thread):
    """Asks the home router to pass the host's port on from the internet, on a thread of its own (routers answer
    slowly). ``done`` then; ``public`` is "address:port" when it worked, ``note`` says what happened."""

    def __init__(self, port: int) -> None:
        super().__init__(daemon=True, name="arcade-upnp")
        self.port, self.done, self.public, self.note = port, False, "", ""
        self._control: tuple[str, str] | None = None
        self.start()

    def run(self) -> None:
        try:
            self._control = self._find()
            if self._control is None:
                self.note = "The router did not answer (UPnP off?): forward the port by hand"
                return
            self._soap("AddPortMapping", f"<NewRemoteHost></NewRemoteHost><NewExternalPort>{self.port}</NewExternalPort>"
                       f"<NewProtocol>TCP</NewProtocol><NewInternalPort>{self.port}</NewInternalPort>"
                       f"<NewInternalClient>{local_ip()}</NewInternalClient><NewEnabled>1</NewEnabled>"
                       "<NewPortMappingDescription>Break Room Arcade</NewPortMappingDescription>"
                       "<NewLeaseDuration>0</NewLeaseDuration>")
            reply = self._soap("GetExternalIPAddress", "")
            found = re.search(r"<NewExternalIPAddress>([^<]+)<", reply)
            if found:
                self.public = f"{found.group(1)}:{self.port}"
                self.note = f"Open to the internet at {self.public}"
            else:
                self.note = "Port opened on the router (its internet address is not known)"
        except Exception as exc:  # noqa: BLE001 - any router oddity: the game is still joinable on the local network
            log.info("UPnP failed: %s", exc)
            self.note = "The router refused to open the port: forward it by hand"
        finally:
            self.done = True

    def _find(self) -> tuple[str, str] | None:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2.0)
        try:
            s.sendto(b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
                     b"ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n\r\n", ("239.255.255.250", 1900))
            data, addr = s.recvfrom(4096)
        except OSError:
            return None
        finally:
            s.close()
        where = re.search(rb"(?im)^location:\s*(\S+)", data)
        if not where:
            return None
        url = where.group(1).decode()
        if not url.startswith("http://") or addr[0] not in url:  # only the device that answered, on the local network
            return None
        with urllib.request.urlopen(url, timeout=4) as r:  # noqa: S310 - http to the local router
            xml = r.read(1 << 20).decode("utf-8", "replace")
        for kind in ("WANIPConnection:2", "WANIPConnection:1", "WANPPPConnection:1"):
            m = re.search(rf"<serviceType>(urn:schemas-upnp-org:service:{kind})</serviceType>.*?"
                          r"<controlURL>([^<]+)</controlURL>", xml, re.S)
            if m:
                base = re.match(r"http://[^/]+", url).group(0)
                path = m.group(2)
                return (path if path.startswith("http://") else base + ("" if path.startswith("/") else "/") + path,
                        m.group(1))
        return None

    def _soap(self, action: str, body: str) -> str:
        url, service = self._control
        envelope = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                    's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                    f'<u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body></s:Envelope>').encode()
        req = urllib.request.Request(url, envelope, {"Content-Type": 'text/xml; charset="utf-8"',  # noqa: S310
                                                     "SOAPAction": f'"{service}#{action}"'})
        with urllib.request.urlopen(req, timeout=4) as r:  # noqa: S310
            return r.read(1 << 16).decode("utf-8", "replace")

    def close(self) -> None:
        """Take the port mapping off the router again (when one was made)."""
        if self._control is None or not self.done:
            return

        def remove() -> None:
            try:
                self._soap("DeletePortMapping", f"<NewRemoteHost></NewRemoteHost><NewExternalPort>{self.port}"
                           "</NewExternalPort><NewProtocol>TCP</NewProtocol>")
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=remove, daemon=True).start()


# --- matchmaking: FIND MATCH, the automatic host, host migration -------------------------------------------------------

MM_SEARCH = 1.2  # s a searcher looks for an open lobby before it opens one of its own
MM_LOST = 3.0  # s of silence from the host before the others count it as gone
MM_STEP = 2.0  # s each later successor gives the earlier ones before it takes over itself
MM_SNAP = 1.0  # s between two snapshots of the match from the host
MM_GIVE_UP = 25.0  # s a migration may take before the match is given up
MM_CARD = 2.5  # s a lobby's answer on the local network is believed (a closed lobby stops answering)
MM_SNAP_MAX = 256 << 10  # bytes of JSON in one snapshot (a bigger one is not taken)
_HEX16 = re.compile(r"^[0-9a-f]{16}$")
_FIT_WORD = re.compile(r"^[a-z0-9_]{1,16}$")


def clean_rid(v) -> str:  # noqa: ANN001
    """A matchmaking id (16 hex digits) as a peer sent it, or "" when it is not one."""
    return v if isinstance(v, str) and _HEX16.match(v) else ""


def fit_text(fit) -> str:  # noqa: ANN001
    """A game's filter (``{"mode": "control"}``) as lobby cards and the relay carry it: ``mode=control`` (sorted,
    four keys at most, lower-case words only)."""
    if not isinstance(fit, dict):
        return ""
    return ";".join(f"{k}={fit[k]}" for k in sorted(k for k in fit if isinstance(k, str))[:4]
                    if isinstance(fit[k], str) and _FIT_WORD.match(k) and _FIT_WORD.match(fit[k]))


def fit_dict(text) -> dict:  # noqa: ANN001
    if not isinstance(text, str) or len(text) > 80:
        return {}
    out = {}
    for part in text.split(";")[:4]:
        k, _, v = part.partition("=")
        if _FIT_WORD.match(k) and _FIT_WORD.match(v):
            out[k] = v
    return out


def fits(a: dict, b: dict) -> bool:
    """Two wishes go together: each key the same on both sides, or "any" (or missing) on one of them."""
    return all(a.get(k, "any") == b.get(k, "any") or "any" in (a.get(k, "any"), b.get(k, "any"))
               for k in set(a) | set(b))


def fit_join(a: dict, b: dict) -> dict:
    """What a lobby plays once both wishes are in it: the narrower one of each key."""
    return {k: (b.get(k, "any") if a.get(k, "any") == "any" else a[k]) for k in set(a) | set(b)}


def elect(entries) -> list:  # noqa: ANN001
    """The host ranking every player works out alike from the same list ``[[id, score, name], ...]``: the best host
    first (the highest score; on a tie the lower id). Malformed entries are left out; an id counts once."""
    good: dict = {}
    for e in entries if isinstance(entries, list) else ():
        if isinstance(e, list) and len(e) == 3 and clean_rid(e[0]) and type(e[1]) is int:
            good.setdefault(e[0], [e[0], max(0, min(e[1], 1000)), str(e[2])[:24]])
    return sorted(good.values(), key=lambda e: (-e[1], e[0]))[:32]


def next_mid(mid: str, gone: str) -> str:
    """The id a match carries on under once its host ``gone`` left: every player left works out the same one, and a
    host that only stalled keeps the old one (so nobody finds their way back to it)."""
    return hashlib.sha256(f"{mid}/{gone}".encode()).hexdigest()[:16]


_POWER = [-99.0, False]


def on_battery() -> bool:
    """A laptop running on its battery (asked of Windows every ten seconds; False elsewhere or when unknown)."""
    now = time.monotonic()
    if now - _POWER[0] > 10.0:
        _POWER[0], _POWER[1] = now, False
        if os.name == "nt":
            try:
                import ctypes

                class _Power(ctypes.Structure):
                    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte),
                                ("saver", ctypes.c_ubyte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]

                st = _Power()
                if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
                    _POWER[1] = st.ac == 0  # (1: on mains, 255: not known)
            except (OSError, AttributeError, ValueError):
                pass
    return _POWER[1]


def host_score(rtt: float, load: float = 0.0, battery: bool = False) -> int:
    """How good a host this computer would make, 0-1000, higher is better: each millisecond of round trip to the
    others costs a point (400 at most), the share of its frame time the game already uses (``load``, 0-1) up to 300,
    and running on a battery 150."""
    s = 1000 - min(int(rtt * 1000), 400) - int(min(max(load, 0.0), 1.0) * 300) - (150 if battery else 0)
    return max(0, min(s, 1000))


class _RelayAsk:
    """One question to the relay on a line of its own (``{"find": ...}``): ``poll()`` is None until the answer (a
    dict) is in; a relay that hangs up, is silent or answers nonsense gives ``{"error": ...}``."""

    def __init__(self, address: str, ask: dict) -> None:
        self._ask = json.dumps(ask).encode() + b"\n"
        self._in = bytearray()
        self._sent = False
        self._t = time.monotonic()
        self.answer: dict | None = None
        try:
            self._sock: socket.socket | None = _dial(*_split(address, RELAY_PORT))
        except OSError:
            self._sock = None
            self.answer = {"error": "The relay cannot be found (relay.txt)"}

    def poll(self) -> dict | None:
        s = self._sock
        if self.answer is not None or s is None:
            return self.answer
        late = time.monotonic() - self._t > 5.0
        try:
            if not self._sent:
                ok = _dialled(s)
                if ok is None and not late:
                    return None
                if not ok:
                    return self._done({"error": "The relay does not answer"})
                s.send(self._ask)
                self._sent = True
            while b"\n" not in self._in:
                chunk = s.recv(4096)
                if not chunk:
                    return self._done({"error": "The relay closed the connection"})
                self._in += chunk
                if len(self._in) > 512:
                    return self._done({"error": "Not a relay"})
        except (BlockingIOError, InterruptedError):
            return self._done({"error": "The relay does not answer"}) if late else None
        except OSError:
            return self._done({"error": "The connection to the relay was lost"})
        try:
            reply = json.loads(bytes(self._in).partition(b"\n")[0])
        except ValueError:
            reply = None
        return self._done(reply if isinstance(reply, dict) else {"error": "Not a relay"})

    def _done(self, answer: dict) -> dict:
        self.answer = answer
        self.close()
        return answer

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


class Matchmaker:
    """FIND MATCH for any game: one button, no host to pick and no address to type. Call ``tick()`` once a frame; it
    gives a list of events ``(kind, data)``:

    ``("host", data)``  this player hosts now: run the game's host side over ``mm.host`` (a ``Host``). In ``data``:
        ``migrated`` (the host left mid-game and this computer took over: when ``playing``, rebuild the match from
        ``snap``, the host's last snapshot, which may be None), ``handover`` (picked as the best host just before the
        start: ``("start", None)`` follows once the others are in), ``lobby`` (the lobby settings as the last host
        had them, or None), ``playing`` (a match was running).
    ``("client", data)``  this player is joined: run the game's joined side over ``mm.client`` (a ``Client``).
        ``data["migrated"]``: back in after a host migration (the new host sends the match again).
    ``("wait", why)``  the line is moving: ``"moving"`` (to a bigger lobby), ``"handover"`` or ``"migrating"``. Stop
        using ``mm.host`` / ``mm.client`` (never close them: the matchmaker does), keep the match on screen, show
        ``mm.note``. A "host" or "client" event follows.
    ``("start", None)``  (the host) the countdown ran out and this computer is the best host: start the match.
        ``mm.playing`` is True from here; call ``ended()`` when the match is over and the lobby is back.
    ``("failed", why)``  give up: show ``why``, then ``close()``.

    The host's game keeps ``mm.lobby`` (its lobby settings, JSON) up to date and sets ``mm.snapshot_fn``: a function
    giving a JSON dict of the running match (scores, timers, who plays what by matchmaking id), sent to every player
    each second so whoever takes over has it. It is untrusted data where it arrives: check it before use.
    ``mm.rid`` is this player's matchmaking id; a joined player's is ``clean_rid(hello.get("mm"))`` (the matchmaker
    puts it in the hello). ``mm.host_name`` is the host's name, ``mm.countdown`` the seconds to the start (or None),
    ``mm.lobby_fit`` what the lobby plays (``"any"``: the host picks at the start).

    With a relay set up (relay.txt) the relay pairs players up (quick match); with none, or an old relay, the local
    network is searched (``mm.note`` says so).
    """

    def __init__(self, game_id: str, name: str, version: int = 0, max_players: int = 10, fit: dict | None = None,
                 hello: dict | None = None, min_players: int = 2, countdown: float = 20.0,
                 ports: list | None = None, use_relay: bool = True) -> None:
        self.game_id, self.name, self.version = game_id, name[:24], version
        self.max_players = max(2, min(int(max_players), 16))
        self.min_players = max(1, min(int(min_players), self.max_players))
        self.fit = fit_dict(fit_text(fit or {}))
        self.lobby_fit = dict(self.fit)  # what the lobby plays (the host narrows it as players with a wish come in)
        self.hello = dict(hello or {})
        base = default_port(game_id)
        self.ports = [int(p) for p in (ports or [base] + [base + 100 + i for i in range(9)])]
        self.wait = float(countdown)  # s from enough players to the start
        self.rid = secrets.token_hex(8)
        self.mid = secrets.token_hex(8)  # the lobby's (and its match's) id
        self.host: Host | None = None
        self.client: Client | None = None
        self.state = "searching"  # searching / joining / opening / host / client / migrating / failed / closed
        self.note = ""  # how it stands, in words, for the screen
        self.host_name = ""
        self.host_rid = ""
        self.playing = False
        self.countdown: float | None = None  # s to the start (the host's count; joined: as last told)
        self.lobby: dict | None = None
        self.snap: dict | None = None
        self.snapshot_fn = None
        self.load = 0.0  # the game may set the share of its frame time it uses (0-1): a busy computer hosts worse
        self.fixed_score: int | None = None  # tests: this score instead of the measured one
        self.rank: list = []  # [[id, score, name], ...] the best host first, as the host last said
        self.k = 0  # this player's place among the successors when it last took over
        self.migrations = 0
        self.via = relay() if use_relay else None
        self.relay_mode = self.via is not None
        self.scope = "" if self.relay_mode else "No relay set: searching this network only"  # (for the screen)
        self._events: list = []
        self._finder: Finder | None = None
        self._ask: _RelayAsk | None = None
        self._ask_t = 0.0
        self._t0 = time.monotonic()
        self._until = 0.0
        self._purpose = "search"  # what the next "host" event is for: search / handover / migrate
        self._joining_for = "search"
        self._join_addr, self._join_t, self._join_rid = "", 0.0, ""
        self._known: frozenset = frozenset()
        self._listed = False
        self._open_score = 0
        self._scores: dict = {}
        self._frozen: dict | None = None
        self._rank_t = self._snap_t = self._score_t = 0.0
        self._bad: dict = {}  # address or code -> until when it is not tried again
        self._grace = 0.0
        self._expect: list = []
        self._expect_t = 0.0
        self._handing = ""
        self._hand_t = 0.0
        self._gone = ""
        self._yield_t = 0.0
        self._word: dict = {}
        self._draining: list = []  # [Host or Client, until]: told where to go, closed a moment later
        self._last = self._cd_t = time.monotonic()
        self._search()

    # --- what the game asks --------------------------------------------------------------------------------------
    def score(self) -> int:
        """This computer as a host (``host_score``): the round trip it has (hosting: the mean of its players')."""
        if self.fixed_score is not None:
            return max(0, min(int(self.fixed_score), 1000))
        rtt = 0.0
        if self.host is not None and self.state == "host":
            pings = [p.ping for p in self.host.peers.values()]
            rtt = sum(pings) / len(pings) if pings else 0.0
        elif self.client is not None:
            rtt = self.client.ping
        return host_score(rtt, self.load, on_battery())

    @property
    def migrating(self) -> bool:
        """The host left and the line is moving to the next one (the screen shows "Host migration...")."""
        return self.state == "migrating" or (self.state == "joining" and self._joining_for == "migrate") \
            or (self.state == "opening" and self._purpose == "migrate")

    def players(self) -> int:
        if self.host is not None and self.state == "host":
            return self.host.players()
        return len(self.rank)

    def start_now(self) -> None:
        """The lobby leader (the host) wants to go: the countdown drops to three seconds."""
        if self.state == "host" and not self.playing and not self._handing:
            self.countdown = min(self.countdown if self.countdown is not None else 3.0, 3.0)

    def busy(self, seconds: float) -> None:
        """(The host) about to stand still for a while (a map being built): nobody takes over meanwhile."""
        if self.state == "host" and self.host is not None:
            self.host.broadcast({"_mm": "busy", "s": round(min(max(seconds, 0.0), 20.0), 1)})
            self.host.flush()

    def ended(self) -> None:
        """The match is over and the lobby is back: open to new players again, the countdown starts over."""
        self.playing, self.snap, self._frozen, self.countdown = False, None, None, None
        if self.state == "host":
            self._listed = True
            self._rank_t = 0.0

    def close(self) -> None:
        """Leave. A host in a running match leaves like a host that crashed: the others carry on without it."""
        for obj in (self.host, self.client, self._finder, self._ask, *(d[0] for d in self._draining)):
            if obj is not None:
                obj.close()
        self.host = self.client = self._finder = self._ask = None
        self._draining = []
        self.state = "closed"

    # --- once a frame -------------------------------------------------------------------------------------------------
    def tick(self) -> list:
        now = time.monotonic()
        gap, self._last = now - self._last, now
        if gap > 0.5:  # this game stood still (a map being built): nobody's silence counts for that time
            self._grace = max(self._grace, now + gap + 1.0)
        for d in list(self._draining):
            obj = d[0]
            obj.poll()  # (what still comes is thrown away)
            if isinstance(obj, Client):
                obj.held = []
            if now > d[1] or (isinstance(obj, Client) and obj.state == "closed"):
                obj.close()
                self._draining.remove(d)
        step = getattr(self, "_tick_" + self.state, None)
        if step is not None:
            step(now)
        out, self._events = self._events, []
        return out

    def _emit(self, kind: str, data=None) -> None:  # noqa: ANN001
        self._events.append((kind, data))

    def _fail(self, why: str) -> None:
        self.close()
        self.state, self.note = "failed", why
        self._emit("failed", why)

    def _drain(self, obj, seconds: float = 1.5) -> None:  # noqa: ANN001
        """Let ``obj`` (the old Host or Client) finish saying where to go before it is closed."""
        if isinstance(obj, Host):
            obj.mm_card = None
        self._draining.append([obj, time.monotonic() + seconds])

    # --- searching --------------------------------------------------------------------------------------------------
    def _search(self) -> None:
        """Look for a lobby with room (or let the relay pair us up); open one when there is none."""
        self.state, self._purpose, self._t0 = "searching", "search", time.monotonic()
        self.playing, self.snap, self.countdown, self.rank, self.k = False, None, None, [], 0
        self.mid = secrets.token_hex(8)
        self.lobby_fit = dict(self.fit)
        if self.relay_mode:
            self.note = "Searching through the relay..."
            if not self._make_host(listed=True):
                self._lan("No free port")
            return
        self.note = self.scope
        if self._finder is None:
            self._finder = Finder(self.game_id)
        self._finder.every = 0.25
        self._until = self._t0 + MM_SEARCH + random.uniform(0.0, 0.5)

    def _lan(self, why: str) -> None:
        """No relay to use (``why``): the local network only, from now on."""
        self.relay_mode = False
        if self.host is not None:
            self.host.close()
            self.host = None
        self.scope = f"{why}: searching this network only"
        self._search()

    def _cards(self) -> list:
        """The lobbies of this game answering on the local network just now, checked (anything odd is left out)."""
        if self._finder is None:
            return []
        self._finder.poll()
        now = time.monotonic()
        out = []
        for seen, card in list(self._finder._found.values()):
            mm = card.get("mm")
            if now - seen > MM_CARD or not isinstance(mm, dict) or card.get("v") != self.version \
                    or card.get("locked") or now < self._bad.get(card.get("address"), 0.0):
                continue
            rid, mid = clean_rid(mm.get("rid")), clean_rid(mm.get("mid"))
            score, k, players, most = mm.get("score"), mm.get("k"), card.get("players"), card.get("max")
            if not (rid and mid and rid != self.rid and all(type(v) is int for v in (score, k, players, most))):
                continue
            if 0 < players <= most <= 16:
                out.append({"address": str(card["address"])[:64], "rid": rid, "mid": mid, "players": players,
                            "max": most, "score": max(0, min(score, 1000)), "k": max(0, min(k, 31)),
                            "open": mm.get("open") == 1, "fit": fit_dict(mm.get("fit"))})
        return out

    def _tick_searching(self, now: float) -> None:
        if self.relay_mode:
            link = self.host._relay if self.host is not None else None
            if link is None:
                self._lan("The relay cannot be used")
                return
            self.host._pump_relay()
            if link.redirect:
                code = link.redirect
                self.host.close()
                self.host = None
                self._join(code, "search")
            elif link.old:
                self._lan("This relay is too old for Find Match")
            elif link.code:
                self._became_host(now)
            elif link.sock is None:
                self._lan(link.note or "The relay cannot be reached")
            return
        cards = [c for c in self._cards() if c["open"] and fits(c["fit"], self.fit) and c["players"] < c["max"]]
        if cards:
            best = min(cards, key=lambda c: (-c["score"], c["rid"]))
            self._join(best["address"], "search", best["rid"])
        elif now > self._until:
            if self._make_host(listed=True):
                self._became_host(now)
            else:
                self._fail("No free port to host on")

    # --- joining ----------------------------------------------------------------------------------------------------
    def _join(self, address: str, why: str, rid: str = "") -> None:
        """Join ``address`` (or a relay code); ``why``: search / moving / handover / migrate; ``rid``: its host's id
        when known."""
        if self.client is not None:
            self.client.close()
        self.client = Client(address, self.game_id, self.name, version=self.version,
                             hello={**self.hello, "mm": self.rid, "ms": self.score(), "mf": fit_text(self.fit)})
        self.client.mm = []
        self._join_addr, self._join_t, self._joining_for, self._join_rid = address, time.monotonic(), why, rid
        self.state = "joining"
        self.note = {"search": "Joining a lobby...", "moving": "Moving to a bigger lobby...",
                     "handover": "Moving to the new host...", "migrate": "Host migration..."}[why]

    def _tick_joining(self, now: float) -> None:
        c = self.client
        c.held = c.poll()  # (kept for the game: its own poll() gives them back first)
        if c.state == "joined":
            self.state, self.host_name, self.host_rid = "client", c.host_name, self._join_rid
            self._grace, self._score_t, self._cd_t = now + 2.0, 0.0, now
            if self._finder is not None:
                self._finder.close()
                self._finder = None
            if self._joining_for == "migrate":
                self.migrations += 1
                self.note = f"Host migration: {c.host_name} is the host now"
            else:
                self.note = ""
            self._emit("client", {"migrated": self._joining_for == "migrate"})
            return
        if c.state == "closed" or now - self._join_t > 8.0:
            c.close()
            self.client = None
            self._bad[self._join_addr] = now + 6.0
            if self._joining_for == "migrate":
                self.state = "migrating"
            else:
                self._search()

    # --- hosting ----------------------------------------------------------------------------------------------------
    def _make_host(self, listed: bool) -> bool:
        """A Host on the first free port (relay mode: through the relay, which gives a code; see ``_tick_opening``)."""
        if self.host is not None:
            self.host.close()
            self.host = None
        qm = None
        if self.relay_mode:
            qm = {"v": self.version, "fit": fit_text(self.fit if listed else self.lobby_fit), "max": self.max_players,
                  "mid": self.mid, "rid": self.rid, "rank": min(self.k, 31), "list": 1 if listed else 0, "n": 1}
        for port in self.ports:
            h = Host(self.game_id, self.name, port=port, info={}, max_players=self.max_players, version=self.version,
                     internet=self.relay_mode, relay_qm=qm)
            if h.open:
                self.host = h
                self._listed = listed
                return True
            h.close()
        return False

    def _became_host(self, now: float) -> None:
        h = self.host
        h.mm = []
        self.state, self.host_rid, self.host_name = "host", self.rid, self.name
        self._scores, self._rank_t, self._snap_t, self._cd_t, self._word = {}, 0.0, now, now, {}
        purpose = self._purpose
        if purpose == "migrate":
            self._listed = not self.playing  # a lobby whose host left takes new players again
        elif purpose == "handover":
            self._listed = False  # (the match starts as soon as the others are in)
        self._open_score = self.score()
        if self._listed and not self.relay_mode and self._finder is None:
            self._finder = Finder(self.game_id)  # a better lobby may have opened at the same moment: keep looking
        if self._finder is not None:
            self._finder.every = 0.5
        self._card()
        data = {"migrated": purpose == "migrate", "handover": purpose == "handover", "snap": None,
                "lobby": self.lobby, "playing": self.playing}
        self.note = ""
        if purpose == "migrate":
            data["snap"] = self.snap if self.playing else None
            self.migrations += 1
            self._yield_t = now + MM_STEP * (len(self.rank) + 1)
            self.note = f"Host migration: {self.name} is the host now"
        elif purpose == "handover" and self.client is not None:
            self.client.send({"_mm": "ready", "port": h.port, "code": h.public})  # the old host sends everybody here
            self.client.flush()
            self._drain(self.client, 4.0)
            self.client = None
        if purpose in ("migrate", "handover"):
            self._expect_t = now + 6.0
        self._emit("host", data)

    def _card(self) -> None:
        h = self.host
        if h is None:
            return
        full = h.players() >= self.max_players
        h.mm_card = {"rid": self.rid, "score": self._open_score, "fit": fit_text(self.lobby_fit),
                     "open": 1 if self._listed and not self.playing and not full and not self._handing else 0,
                     "mid": self.mid, "k": min(self.k, 31)}
        link = h._relay
        if link is not None:
            want = {"list": h.mm_card["open"], "fit": h.mm_card["fit"]}
            if want != self._word and link.code:
                self._word = want
                link.word(want)

    def _tick_opening(self, now: float) -> None:
        """Relay mode, handing over or taking over: our own code from the relay first."""
        link = self.host._relay if self.host is not None else None
        if link is None:
            self._fail("The relay cannot be used")
            return
        self.host._pump_relay()
        if link.code:
            self._became_host(now)
        elif link.sock is None:
            self.host.close()
            self.host = None
            if self._purpose == "migrate":
                self.state = "migrating"
            else:
                self._fail(link.note or "The relay cannot be reached")

    def _peers(self) -> dict:
        """Matchmaking id -> Peer, for the joined players that have one."""
        out = {}
        for p in self.host.peers.values():
            rid = clean_rid(p.hello.get("mm")) if isinstance(p.hello, dict) else ""
            if rid and rid != self.rid:
                out[rid] = p
        return out

    def ranking(self) -> list:
        """The host ranking as this host works it out (the scores are frozen once a match starts)."""
        peers = self._peers() if self.host is not None else {}
        if self._frozen is not None:
            here = {self.rid, *peers}
            known = [[r, s, n] for r, (s, n) in self._frozen.items() if r in here]
            new = [[r, 0, p.name] for r, p in peers.items() if r not in self._frozen]  # (came in mid-match)
            return elect(known + new)
        entries = [[self.rid, self.score(), self.name]]
        for rid, p in peers.items():
            first = p.hello.get("ms")
            entries.append([rid, self._scores.get(rid, first if type(first) is int else 0), p.name])
        return elect(entries)

    def _tick_host(self, now: float) -> None:
        h = self.host
        if h is None or not h.open:
            self._fail("The game could not be hosted")
            return
        dt, self._cd_t = now - self._cd_t, now
        peers = self._peers()
        inbox, h.mm[:] = h.mm[:64], h.mm[64:]
        for pid, msg in inbox:
            try:
                self._host_msg(pid, msg)
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
            if self.state != "host":
                return
        if self._listed and not self.playing:  # what the lobby plays narrows as players with a wish come in
            for p in peers.values():
                want = fit_dict(p.hello.get("mf"))
                if fits(self.lobby_fit, want):
                    self.lobby_fit = fit_join(self.lobby_fit, want)
        if self._expect and (all(r in peers for r in self._expect) or now > self._expect_t):
            self._expect = []
            if self._purpose == "handover" and not self.playing:
                self._start(now)
        if self._handing:
            if self._handing not in peers or now - self._hand_t > 6.0:  # the new host never came: start here
                self._handing = ""
                self._start(now)
        elif not self.playing and not self._expect:
            n = h.players()
            if n >= self.min_players:
                self.countdown = self.wait if self.countdown is None else self.countdown - dt
                if n >= self.max_players:
                    self.countdown = min(self.countdown, 5.0)
                if self.countdown <= 0.0:
                    self._elect(now)
                    if self.state != "host":
                        return
            elif self.countdown is not None and self.countdown > 3.0:
                self.countdown = None  # (a leader's START NOW still goes with fewer players)
            elif self.countdown is not None:
                self.countdown -= dt
                if self.countdown <= 0.0:
                    self._elect(now)
        if frozenset(peers) != self._known:  # somebody came or went: everybody gets the new ranking at once
            self._known, self._rank_t = frozenset(peers), 0.0
        if now - self._rank_t > 1.0:
            self._rank_t = now
            self.rank = self.ranking()
            h.broadcast({"_mm": "rank", "r": self.rank, "h": self.rid, "mid": self.mid, "p": int(self.playing),
                         "cd": -1 if self.countdown is None else round(self.countdown, 1), "lb": self.lobby,
                         "f": fit_text(self.lobby_fit)})
        if self.playing and self.snapshot_fn is not None and now - self._snap_t > MM_SNAP:
            self._snap_t = now
            data = self.snapshot_fn()
            if isinstance(data, dict):
                self.snap = data
                h.broadcast({"_mm": "snap", "d": data, "mid": self.mid})
        self._card()
        if now < self._yield_t:  # just took over: an earlier successor that took over too wins
            if self.relay_mode:
                self._yield_relay(now)
            else:
                self._yield()
        elif self._finder is not None and not self.playing and self._listed and not self._handing \
                and not self.relay_mode:
            self._merge()

    def _host_msg(self, pid: int, msg: dict) -> None:
        peer = self.host.peers.get(pid)
        rid = clean_rid(peer.hello.get("mm")) if peer is not None and isinstance(peer.hello, dict) else ""
        if not rid:
            return
        kind = msg.get("_mm")
        if kind == "score" and type(msg.get("s")) is int and self._frozen is None:
            self._scores[rid] = max(0, min(msg["s"], 1000))
        elif kind == "ready" and rid == self._handing:
            if self.relay_mode:
                where = as_code(str(msg.get("code") or ""))
            else:
                port = msg.get("port")
                ip = peer.address.rpartition(":")[0] or "127.0.0.1"
                where = f"{ip}:{port}" if type(port) is int and 0 < port < 65536 else ""
            if not where:
                return
            new_mid = next_mid(self.mid, self.rid)
            self.host.broadcast({"_mm": "go", "to": where, "mid": new_mid, "w": "handover", "h": rid})
            self.host.flush()
            self._drain(self.host)
            self.host, self._handing, self.mid = None, "", new_mid
            self._emit("wait", "handover")
            self._join(where, "handover", rid)

    def _elect(self, now: float) -> None:
        """The countdown ran out: the best host starts the match (when that is somebody else, it is handed over)."""
        r = self.ranking()
        self.rank = r
        best = r[0][0] if r else self.rid
        if best == self.rid or best not in self._peers():
            self._start(now)
            return
        self._handing, self._hand_t = best, now
        self.countdown = None
        self.host.broadcast({"_mm": "handover", "to": best, "mid": self.mid, "lb": self.lobby,
                             "x": [e[0] for e in r], "f": fit_text(self.lobby_fit)})
        self.host.flush()

    def _start(self, now: float) -> None:
        self.playing, self.countdown = True, None
        self._frozen = {e[0]: (e[1], e[2]) for e in self.ranking()}
        self._snap_t = now - MM_SNAP + 0.3  # the first snapshot soon after the start
        self._rank_t = 0.0
        self._card()
        self._emit("start", None)

    def _merge(self) -> None:
        """Lobby host before the start: move everybody into a better lobby of the same game when one has room."""
        mine = (-self._open_score, self.rid)
        n = self.host.players()
        best = None
        for c in self._cards():
            key = (-c["score"], c["rid"])
            if c["open"] and c["mid"] != self.mid and fits(c["fit"], self.lobby_fit) and c["players"] + n <= c["max"] \
                    and key < mine and (best is None or key < best[0]):
                best = (key, c)
        if best is not None:
            self._give_way(best[1]["address"], best[1]["mid"], "moving", best[1]["rid"])

    def _yield(self) -> None:
        mine = (self.k, self.rid)
        for c in self._cards():
            if c["mid"] == self.mid and (c["k"], c["rid"]) < mine:
                self._give_way(c["address"], self.mid, "migrate", c["rid"])
                return

    def _yield_relay(self, now: float) -> None:
        if self._ask is None:
            if now - self._ask_t > 0.6 and self.host is not None and self.host.public:
                self._ask_t = now
                self._ask = _RelayAsk(self.via[0], {"find": self.mid, "game": self.game_id, "key": self.via[1],
                                                    "skip": self.host.public})
            return
        reply = self._ask.poll()
        if reply is None:
            return
        self._ask = None
        code, rank, rid = as_code(str(reply.get("code") or "")), reply.get("rank"), clean_rid(reply.get("rid"))
        if code and self.host is not None and code != self.host.public and type(rank) is int and rid \
                and (rank, rid) < (self.k, self.rid):
            self._give_way(code, self.mid, "migrate", rid)

    def _give_way(self, where: str, mid: str, why: str, rid: str = "") -> None:
        """Send this host's players to ``where`` and go there too."""
        self.host.broadcast({"_mm": "go", "to": where, "mid": mid, "w": why, "h": rid})
        self.host.flush()
        self._drain(self.host)
        self.host, self.mid = None, mid
        self._emit("wait", "migrating" if why == "migrate" else why)
        self._join(where, why, rid)

    # --- joined -----------------------------------------------------------------------------------------------------
    def _tick_client(self, now: float) -> None:
        c = self.client
        inbox, c.mm[:] = c.mm[:64], c.mm[64:]
        for msg in inbox:
            try:
                self._client_msg(now, msg)
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
            if self.state != "client":
                return
        if not self.playing and now - self._score_t > 2.0 and c.state == "joined":
            self._score_t = now
            c.send({"_mm": "score", "s": self.score()})
        if self.countdown is not None:
            self.countdown = max(self.countdown - (now - self._cd_t), 0.0)
        self._cd_t = now
        line = c._line
        silent = c.state != "closed" and line is not None and now - line.heard > MM_LOST and now > self._grace
        if silent:
            c.held = c.poll()  # what may have come meanwhile (kept for the game)
            if any(isinstance(m, dict) and m.get("_mm") == "go" for m in c.mm):
                return  # (taken on the next tick)
            silent = c._line is not None and now - c._line.heard > MM_LOST
        if c.state == "closed" and any(isinstance(m, dict) and m.get("_mm") == "go" for m in c.mm):
            return
        if c.state == "closed" or silent:
            self._migrate(now)

    def _client_msg(self, now: float, msg: dict) -> None:
        kind = msg.get("_mm")
        if kind == "rank":
            self.rank = elect(msg.get("r"))
            self.host_rid = clean_rid(msg.get("h")) or self.host_rid
            self.mid = clean_rid(msg.get("mid")) or self.mid
            self.playing = bool(msg.get("p"))
            if not self.playing:
                self.snap = None
            cd = msg.get("cd")
            self.countdown = float(cd) if type(cd) in (int, float) and 0 <= cd < 600 else None
            lb = msg.get("lb")
            if isinstance(lb, dict) and len(json.dumps(lb)) < 8192:
                self.lobby = lb
            if isinstance(msg.get("f"), str):
                self.lobby_fit = fit_dict(msg["f"])
        elif kind == "snap":
            d = msg.get("d")
            if isinstance(d, dict) and len(json.dumps(d)) <= MM_SNAP_MAX:
                self.snap = d
        elif kind == "busy":
            s = msg.get("s")
            if type(s) in (int, float):
                self._grace = max(self._grace, now + min(max(float(s), 0.0), 20.0))
        elif kind == "go":
            where = str(msg.get("to") or "")[:64]
            if not where:
                return
            why = msg.get("w") if msg.get("w") in ("moving", "handover", "migrate") else "moving"
            self.mid = clean_rid(msg.get("mid")) or self.mid
            self.client.close()
            self.client = None
            self._emit("wait", "migrating" if why == "migrate" else why)
            self._join(where, why, clean_rid(msg.get("h")))
        elif kind == "handover" and msg.get("to") == self.rid and self.host_rid:
            self.mid = next_mid(clean_rid(msg.get("mid")) or self.mid, self.host_rid)
            lb = msg.get("lb")
            self.lobby = lb if isinstance(lb, dict) and len(json.dumps(lb)) < 8192 else self.lobby
            if isinstance(msg.get("f"), str):
                self.lobby_fit = fit_dict(msg["f"])
            x = msg.get("x")
            self._expect = [r for r in (x if isinstance(x, list) else [])[:16] if clean_rid(r) and r != self.rid
                            and r != self.host_rid] + [self.host_rid]
            self._purpose, self.k = "handover", 0
            keep, self.client = self.client, None
            if self._make_host(listed=False):
                self.client = keep  # until the old host has our address (see _became_host)
                self._emit("wait", "handover")
                if self.relay_mode:
                    self.state = "opening"
                else:
                    self._became_host(now)
            else:
                self.client = keep  # no port free: stay joined (the old host starts it itself after a while)
                self._purpose, self._expect = "search", []

    # --- the host is gone -----------------------------------------------------------------------------------------
    def _migrate(self, now: float) -> None:
        gone = self.host_rid
        succ = [e for e in self.rank if e[0] != gone]
        ids = [e[0] for e in succ]
        self.k = ids.index(self.rid) if self.rid in ids else len(ids)
        self.rank = succ
        if gone:
            self.mid = next_mid(self.mid, gone)
        self._gone, self._t0 = gone, now
        if self.client is not None:
            self.client.close()
            self.client = None
        self.state, self._purpose = "migrating", "migrate"
        self._expect = [r for r in ids if r != self.rid]
        self.note = "Host migration..."
        if not self.relay_mode:
            if self._finder is None:
                self._finder = Finder(self.game_id)
            self._finder.every = 0.25
        self._emit("wait", "migrating")

    def _tick_migrating(self, now: float) -> None:
        waited = now - self._t0
        if waited > MM_GIVE_UP:
            self._fail("The host left and nobody could take over")
            return
        if self.relay_mode:
            if self._ask is None and now - self._ask_t > 0.5:
                self._ask_t = now
                self._ask = _RelayAsk(self.via[0], {"find": self.mid, "game": self.game_id, "key": self.via[1]})
            reply = self._ask.poll() if self._ask is not None else None
            if reply is not None:
                self._ask = None
                code = as_code(str(reply.get("code") or ""))
                if code and now >= self._bad.get(code, 0.0):
                    self._join(code, "migrate", clean_rid(reply.get("rid")))
                    return
        else:
            cards = [c for c in self._cards() if c["mid"] == self.mid and c["rid"] != self._gone]
            if cards:
                best = min(cards, key=lambda c: (c["k"], c["rid"]))
                self._join(best["address"], "migrate", best["rid"])
                return
        if waited >= self.k * MM_STEP:
            if self._make_host(listed=False):
                if self.relay_mode:
                    self.state = "opening"
                else:
                    self._became_host(now)


if __name__ == "__main__":  # self-check: python -m app.arcade.net
    a = {"t": 1.0, "actors": {"1": {"x": 1.0, "hp": 100, "tags": [1, 2, 3]}, "2": {"x": 5.0}}, "feed": []}
    b = {"t": 1.1, "actors": {"1": {"x": 1.5, "hp": 100, "tags": [1, 2, 4]}, "3": {"x": 0.0, "d": {}}}, "feed": ["k"]}
    assert diff(a, json.loads(json.dumps(a))) is SAME
    d = json.loads(json.dumps(diff(a, b)))
    assert "hp" not in json.dumps(d), d
    assert patch(json.loads(json.dumps(a)), d) == b
    m = Mirror()
    assert patch(None, m.delta(a)) == a and m.delta(a) is None and patch(json.loads(json.dumps(a)), m.delta(b)) == b

    host = Host("selftest", "Host", port=47699, info={"map": "x"}, password="pw", version=3)
    assert host.open, host.error
    finder = Finder("selftest")
    bad = Client("127.0.0.1:47699", "selftest", "Eve", version=3)
    good = Client("127.0.0.1:47699", "selftest", "Bob", password="pw", version=3)
    got, events, found = [], [], []
    end = time.monotonic() + 5.0
    big = {"blob": "x" * 100000}
    sent = False
    while time.monotonic() < end and not (got and len(events) >= 2 and found and bad.state == "closed"):
        events += host.poll()
        found = finder.poll()
        got += good.poll()
        bad.poll()
        if good.state == "joined" and not sent:
            sent = True
            good.send({"hi": 1})
            host.broadcast(big)
        time.sleep(0.01)
    assert bad.error == "Wrong password", bad.error
    assert events[0][0] == "join" and events[0][2]["name"] == "Bob" and events[1] == ("msg", 1, {"hi": 1}), events
    assert got == [big] and good.info == {"map": "x"} and good.pid == 1
    assert found and found[0]["name"] == "Host" and found[0]["locked"] and found[0]["players"] == 2, found
    good.close()
    end = time.monotonic() + 3.0
    while time.monotonic() < end and host.peers:
        events += host.poll()
        time.sleep(0.01)
    assert events[-1] == ("leave", 1, None), events
    host.close()
    finder.close()

    # through the relay: a join code, a wrong code, a kick with its reason
    import subprocess
    import sys

    os.environ["TDS_ARCADE_RELAY"] = "127.0.0.1:47698 word"
    assert relay() == ("127.0.0.1:47698", "word") and as_code(" kxq 7fm ") == "KXQ-7FM" and not as_code("server")
    server = subprocess.Popen([sys.executable, str(Path(__file__).with_name("relay.py")), "--port", "47698",
                               "--key", "word"], stderr=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 8.0
        while time.monotonic() < end:  # until the relay listens
            try:
                socket.create_connection(("127.0.0.1", 47698), 0.5).close()
                break
            except OSError:
                time.sleep(0.1)
        dead = Client("127.0.0.1:47696", "selftest", "Nobody")  # nothing listens there: must fail, not hang
        host = Host("selftest", "Host", port=47697, version=3, internet=True)
        end = time.monotonic() + 8.0
        while time.monotonic() < end and not host.public:
            host.poll()
            time.sleep(0.01)
        assert as_code(host.public), host.upnp
        wrong = Client("AAA-222" if host.public != "AAA-222" else "AAA-223", "selftest", "Eve", version=3)
        far = Client(host.public.lower().replace("-", " "), "selftest", "Far", version=3)
        got, events, sent = [], [], False
        end = time.monotonic() + 8.0
        while time.monotonic() < end and not (len(got) >= 2 and len(events) >= 2 and wrong.state == "closed"):
            events += host.poll()
            got += far.poll()
            wrong.poll()
            if far.state == "joined" and not sent:
                sent = True
                far.send({"hi": 2})
                host.broadcast(big)
                host.send(far.pid, {"n": 1})
                host.flush()
            time.sleep(0.01)
        assert wrong.error == "No game has that code", wrong.error
        end = time.monotonic() + 9.0
        while time.monotonic() < end and dead.state != "closed":
            dead.poll()
            time.sleep(0.01)
        assert dead.error.startswith("No game answers"), (dead.state, dead.error)
        assert events[0][0] == "join" and events[0][2]["name"] == "Far" and events[1][2] == {"hi": 2}, events
        assert got == [big, {"n": 1}], got[-1:]
        host.kick(far.pid, "Out")
        end = time.monotonic() + 4.0
        while time.monotonic() < end and far.state != "closed":
            host.poll()
            far.poll()
            time.sleep(0.01)
        assert far.error == "Out", far.error
        again = Client(host.public, "selftest", "Again", version=3)
        end = time.monotonic() + 4.0
        while time.monotonic() < end and again.state != "joined":
            host.poll()
            again.poll()
            time.sleep(0.01)
        assert again.state == "joined", again.error
        host.close()
        end = time.monotonic() + 4.0
        while time.monotonic() < end and again.state != "closed":
            again.poll()
            time.sleep(0.01)
        assert again.error == "The host closed the game", again.error
    finally:
        server.terminate()
    print("net ok")
