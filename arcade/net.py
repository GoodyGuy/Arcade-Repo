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

import json
import logging
import os
import re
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
PORTS = {"blockcraft": 47601, "vanguard": 47602, "breach_point": 47603}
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

    def __init__(self, address: str, key: str, game_id: str) -> None:
        self.code, self.note = "", "Reaching the relay..."
        self.chans: dict[int, _Chan] = {}
        self._in, self._out = bytearray(), bytearray()
        self._state = "dial"
        self._started = self._pinged = time.monotonic()
        self._hello = json.dumps({"host": game_id, "key": key}).encode() + b"\n"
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
        try:
            while self.sock is not None:
                chunk = self.sock.recv(1 << 16)
                if not chunk:
                    self._lost("The relay closed the connection")
                    break
                self._in += chunk
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self._lost("The connection to the relay was lost")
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
            if not self.code:
                self._lost(str(reply.get("error") or "The relay refused") if isinstance(reply, dict) else "Not a relay")
                return new
            self._state, self.note = "up", f"Join code {self.code}"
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
                 max_players: int = 10, password: str = "", version: int = 0, internet: bool = False) -> None:
        self.game_id, self.name, self.info = game_id, name[:24], dict(info or {})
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
            self._relay = _RelayLink(via[0], via[1], game_id)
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
        return {"arcade": PROTOCOL, "game": self.game_id, "name": self.name, "port": self.port,
                "players": self.players(), "max": self.max_players, "locked": bool(self.password),
                "v": self.version, "info": self.info}

    def poll(self) -> list[tuple]:
        events: list[tuple] = []
        if self._sock is None:
            return events
        if self._router is not None and self._router.done:
            self.public, self.upnp = self._router.public, self._router.note
        if self._relay is not None:
            for chan, address in self._relay.pump():
                self._waiting.append(Peer(0, chan, address))
            self.public, self.upnp = self._relay.code, self._relay.note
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
            if now - self._asked > 1.0:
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
