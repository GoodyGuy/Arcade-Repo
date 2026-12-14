"""BlockCraft's sounds. The effects are short recordings from free sound packs (the ``sfx`` folder beside this file,
credited in ``sfx/CREDITS.txt``): several takes of each, played at random with a little spread in pitch and loudness.
Every sound also has a version synthesised with numpy, which plays when the folder or a file is missing (as for the
rabbit, horse, polar bear, camel, frog and wight, which have no recording yet). The calm music is synthesised."""

from __future__ import annotations

import logging
import os
import random
import threading
import time
import wave
from collections import OrderedDict
from pathlib import Path

import numpy as np

from app.arcade import audio
from app.arcade.audio import RATE, SoundBank, concat, envelope, mix, noise, silence, tone

log = logging.getLogger(__name__)

MATERIALS = ("stone", "wood", "grass", "gravel", "sand", "glass", "cloth", "snow", "metal")
MUSIC_NOTES = (261.6, 293.7, 329.6, 392.0, 440.0, 523.3, 587.3, 659.3, 784.0, 880.0)
SFX_ENV = "TDS_BLOCKCRAFT_SFX"  # another folder of recordings (a missing one: the synthesised sounds only)

# --- recorded sounds -------------------------------------------------------------------------------------------------

# how loud each group of recordings plays (the files are levelled per group; footsteps under digging, the world's
# ambience under everything)
VOLUME = {"step": 0.5, "place": 0.75, "dig": 0.9, "splash": 0.8, "splash_out": 0.6, "swim": 0.6, "bubbles": 0.5,
          "shore": 0.5, "cow": 0.7, "sheep": 0.7, "pig": 0.7, "pig_hurt": 0.7, "chicken": 0.65, "chicken_hurt": 0.65,
          "settler": 0.6, "zombie": 0.75, "zombie_hurt": 0.75, "spider": 0.7, "slime": 0.7, "cinder": 0.7,
          "guardian": 0.8, "wyrm": 0.9, "hurt": 0.9, "attack": 0.7, "eat": 0.7, "burp": 0.6, "pop": 0.7, "orb": 0.6,
          "levelup": 0.7, "click": 0.6, "door": 0.7, "break_tool": 0.8, "explode": 1.0, "fuse": 0.7, "fire": 0.6,
          "bird": 0.5, "crickets": 0.5, "wind": 0.55, "cave": 0.5, "drip": 0.6, "rabbit": 0.5, "horse": 0.7,
          "polar_bear": 0.75, "camel": 0.7, "frog": 0.55, "parrot": 0.6, "mummy": 0.75, "wight": 0.7}
# how far the pitch of a take may sit from the recording (a ratio; 0: always as recorded)
PITCH = {"step": 0.05, "place": 0.05, "dig": 0.05, "levelup": 0.0, "fuse": 0.0, "cave": 0.0, "wind": 0.03,
         "crickets": 0.0, "shore": 0.03, "bird": 0.03, "click": 0.03, "explode": 0.06}
PITCH_DEFAULT = 0.04
LOUDNESS_SPREAD = 0.12  # each play is this much louder or quieter, at random
HIT_GAIN = 0.65  # the taps of mining are the placing sounds, quieter
# names the game plays -> the group of recordings (the names keep their own synthesised sound as the fallback)
ALIASES = {"step_grass1": "step_grass", "step_grass2": "step_grass", "bird0": "bird", "bird1": "bird",
           "bird2": "bird", "bird3": "bird", "drip0": "drip", "drip1": "drip",
           # creatures with no recording of their own borrow the nearest one there is (else: their synthesised voice)
           "mummy": "zombie", "mummy_hurt": "zombie_hurt", "parrot": "bird"}
_EMPTY = np.zeros(1)


def sfx_folder() -> Path:
    """Where the recordings are: beside this file, or the folder named by TDS_BLOCKCRAFT_SFX."""
    other = os.environ.get(SFX_ENV)
    return Path(other) if other else Path(__file__).resolve().parent / "sfx"


def read_wav(path: Path) -> np.ndarray:
    """A PCM WAV file (8 or 16 bit, any channels, any rate) as mono 16-bit samples at the bank's rate."""
    with wave.open(str(path), "rb") as w:
        channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(frames)
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) * 256.0
    else:
        raise ValueError(f"{path.name}: {width * 8}-bit WAV")
    if channels > 1:
        x = x[:len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    if rate != RATE and len(x) > 1:
        x = np.interp(np.arange(0.0, len(x) - 1, rate / RATE), np.arange(len(x)), x)
    if not len(x) or not np.isfinite(x).all():
        raise ValueError(f"{path.name}: no sound")
    return np.clip(x, -32767, 32767).astype(np.int16)


def _group(pool: str) -> str:
    """The key of a group of recordings in VOLUME / PITCH: "step_grass" -> "step"."""
    return pool if pool in VOLUME else pool.split("_")[0]


class Bank(SoundBank):
    """The game's sounds: ``play(name)`` picks one of the recorded takes of that name (never the same twice in a row),
    a little higher or lower and louder or quieter each time; a name with no recording plays its synthesised sound.
    The files are read once, in the background or the first time they are needed; a take's player is made when it
    first plays, and the least recently heard ones are let go."""

    MAX_LIVE = 120  # takes that keep a player (each is one voice)
    muffle = 1.0  # everything is this much quieter (the ears under water: water2.py)

    def __init__(self, folder: Path | str | None = None) -> None:
        super().__init__()
        self.folder = Path(folder) if folder is not None else sfx_folder()
        self._files: dict[str, list[Path]] = {}  # group -> its files, found by scan()
        self._clips: dict[str, list[np.ndarray]] = {}  # group -> the recordings (16-bit)
        self._takes: dict[str, list[str]] = {}  # group -> the names of its takes in the bank
        self._source: dict[str, tuple[str, int, float]] = {}  # take -> (group, clip, pitch)
        self._last: dict[str, str] = {}
        self._live: OrderedDict[str, None] = OrderedDict()
        self._lock = threading.RLock()
        self._worker: threading.Thread | None = None
        self._random = random.Random()
        self.load_ms = 0.0  # time spent reading the recordings
        self.skipped: list[str] = []  # files that could not be read

    # --- finding and reading the files ---

    def scan(self) -> int:
        """Look for ``<name>_<n>.wav`` in the folder (nothing is read yet); the number of groups found."""
        files: dict[str, list[Path]] = {}
        try:
            names = sorted(os.listdir(self.folder))
        except OSError:
            names = []
        for name in names:
            pool, _, number = name[:-4].rpartition("_")
            if name.lower().endswith(".wav") and pool and number.isdigit():
                files.setdefault(pool, []).append(self.folder / name)
        with self._lock:
            self._files = files
            self._clips.clear()
            self._takes.clear()
        return len(files)

    def _load(self, pool: str) -> list[str]:
        with self._lock:
            takes = self._takes.get(pool)
            if takes is not None:
                return takes
            start = time.perf_counter()
            clips = []
            for path in self._files.get(pool, ()):
                try:
                    clips.append(read_wav(path))
                except Exception:  # noqa: BLE001 - a bad file is one take fewer, never an error
                    log.debug("blockcraft sound %s", path, exc_info=True)
                    self.skipped.append(path.name)
            group = _group(pool)
            spread = PITCH.get(group, PITCH_DEFAULT)
            steps = max(1, min(3, 6 // max(len(clips), 1))) if spread else 1
            if steps == 1 and spread and 0 < len(clips) < 6:
                steps = 2
            volume = VOLUME.get(group, 0.6)
            takes = []
            for i in range(len(clips)):
                for k in range(steps):
                    pitch = 1.0 + spread * (2.0 * k / (steps - 1) - 1.0) if steps > 1 else 1.0
                    key = f"{pool}#{i + 1}@{pitch:.3f}"
                    self._source[key] = (pool, i, pitch)
                    self._samples[key] = (_EMPTY, volume, False)  # the samples are made when the take first plays
                    takes.append(key)
            self._clips[pool] = clips
            self._takes[pool] = takes
            self.load_ms += (time.perf_counter() - start) * 1000.0
            return takes

    def load_all(self) -> None:
        for pool in list(self._files):
            self._load(pool)

    def start(self, job=None) -> None:  # noqa: ANN001 - a callable run after the files are read
        """Read every file in the background, then run ``job`` there (the music)."""
        def work() -> None:
            try:
                self.load_all()
                if job is not None:
                    job()
            except Exception:  # noqa: BLE001 - sounds are never worth an error
                log.debug("blockcraft sounds", exc_info=True)

        self._worker = threading.Thread(target=work, name="blockcraft-sounds", daemon=True)
        self._worker.start()

    def wait(self, timeout: float | None = None) -> bool:
        """Until the background reading is done (tests); False when it is still going after ``timeout`` s."""
        if self._worker is not None:
            self._worker.join(timeout)
            return not self._worker.is_alive()
        return True

    # --- choosing what plays ---

    def render(self, take: str) -> np.ndarray:
        """The samples of a take: its recording, played a little faster or slower."""
        pool, i, pitch = self._source[take]
        x = self._clips[pool][i].astype(np.float64) / 32768.0
        if abs(pitch - 1.0) > 1e-6 and len(x) > 2:
            x = np.interp(np.arange(0.0, len(x) - 1, pitch), np.arange(len(x)), x)
        return x

    def resolve(self, name: str) -> tuple[str, float, str]:
        """(the group of recordings, its gain, the synthesised sound to fall back on) for a name the game plays."""
        if name in ALIASES:
            return ALIASES[name], 1.0, name
        if name.startswith("hit_"):
            return "place_" + name[4:], HIT_GAIN, name
        if name.endswith("_hurt"):  # a struck creature: its cry of pain, or its usual voice when it has none
            voice = name[:-5]
            return (name if name in self._files else voice), 1.0, voice
        return name, 1.0, name

    def pick(self, name: str, volume: float = 1.0) -> tuple[str | None, float]:
        """What ``play(name, volume)`` plays: (a take or a synthesised sound, or None for an unknown name; volume)."""
        pool, gain, fallback = self.resolve(name)
        takes = self._takes.get(pool)
        if takes is None:
            takes = self._load(pool) if pool in self._files else []
        if not takes:
            return (fallback if fallback in self._samples else None), volume
        take = takes[self._random.randrange(len(takes))]
        if take == self._last.get(pool) and len(takes) > 1:
            take = takes[(takes.index(take) + 1 + self._random.randrange(len(takes) - 1)) % len(takes)]
        self._last[pool] = take
        return take, volume * gain * self._random.uniform(1.0 - LOUDNESS_SPREAD, 1.0 + LOUDNESS_SPREAD)

    def play(self, name: str, volume: float = 1.0) -> None:
        if not self._enabled or audio.is_muted():
            return
        try:
            take, volume = self.pick(name, volume * self.muffle)
        except Exception:  # noqa: BLE001
            log.debug("blockcraft sound %s", name, exc_info=True)
            take = name if name in self._samples else None
        if take is None:
            return
        super().play(take, volume)
        if take in self._source and take in self._players:
            self._live[take] = None
            self._live.move_to_end(take)
            while len(self._live) > self.MAX_LIVE:
                old, _ = self._live.popitem(last=False)
                self._next.pop(old, None)
                for fx in self._players.pop(old, ()):
                    fx.stop()
                    fx.deleteLater()

    def _make(self, name: str) -> list:
        if name not in self._source:
            return super()._make(name)
        _samples, volume, loop = self._samples[name]
        self._samples[name] = (self.render(name), volume, loop)
        self.VOICES = 1  # the takes of a sound overlap each other; one voice each is enough
        try:
            return super()._make(name)
        finally:
            del self.VOICES
            self._samples[name] = (_EMPTY, volume, loop)

    def stop(self, name: str | None = None) -> None:
        pool = self.resolve(name)[0] if name is not None else None
        for key, players in self._players.items():
            if name is None or key == name or self._source.get(key, ("",))[0] == pool:
                for fx in players:
                    fx.stop()

    def names(self) -> list[str]:
        """Every group of recordings found in the folder."""
        return sorted(self._files)


# --- synthesised sounds (the fallback for every name, and the music) --------------------------------------------------

def _band(x: np.ndarray, lo: int, hi: int) -> np.ndarray:
    """A crude band-pass: low-pass by ``lo`` taps minus low-pass by ``hi`` taps."""
    a = np.convolve(x, np.ones(lo) / lo, mode="same")
    b = np.convolve(x, np.ones(hi) / hi, mode="same")
    return (a - b) * 2.0


def _material(name: str, dur: float, vol: float, seed: int) -> np.ndarray:
    if name == "stone":
        x = mix(_band(noise(dur, 1.0, 26, seed=seed), 2, 9), tone(140, dur * 0.6, "sine", 0.25, decay=40))
    elif name == "wood":
        x = mix(tone(210, dur, "triangle", 0.45, slide_to=170, decay=30),
                _band(noise(dur, 0.6, 30, seed=seed), 3, 14) * 0.7)
    elif name == "grass":
        x = _band(noise(dur, 1.0, 16, seed=seed), 3, 10)
        x = x * (0.6 + 0.4 * np.sign(np.sin(np.arange(len(x)) / RATE * 2 * np.pi * 37)))
    elif name == "gravel":
        x = _band(noise(dur, 1.0, 14, seed=seed), 2, 6)
        x = x * (0.5 + 0.5 * (np.random.default_rng(seed).random(len(x) // 300 + 1).repeat(300)[:len(x)] > 0.4))
    elif name == "sand":
        x = _band(noise(dur, 0.9, 12, seed=seed), 4, 20)
    elif name == "glass":
        x = mix(_band(noise(dur, 0.8, 18, seed=seed), 1, 3), tone(2400, dur, "sine", 0.25, decay=25),
                tone(3100, dur, "sine", 0.2, decay=30), tone(1800, dur, "sine", 0.18, decay=20))
    elif name == "cloth":
        x = _band(noise(dur, 1.0, 20, seed=seed), 8, 30)
    elif name == "snow":
        x = _band(noise(dur, 0.8, 14, seed=seed), 5, 18)
    else:  # metal
        x = mix(tone(620, dur, "triangle", 0.35, decay=18), tone(930, dur, "sine", 0.2, decay=22),
                _band(noise(dur, 0.4, 40, seed=seed), 1, 4))
    return envelope(np.clip(x, -1, 1) * vol, 0.002, 0.03)


def build(sfx) -> None:  # noqa: ANN001 - the game's SoundBank
    """Add every sound to the bank: the synthesised ones now, and (in a ``Bank``) the recordings and the music in the
    background, so that starting the game does not wait for them."""
    for i, m in enumerate(MATERIALS):
        sfx.add(f"dig_{m}", _material(m, 0.2, 0.85, 11 + i), 0.8)
        sfx.add(f"place_{m}", _material(m, 0.14, 0.75, 31 + i), 0.7)
        sfx.add(f"step_{m}", _material(m, 0.09, 0.45, 51 + i), 0.35)
        sfx.add(f"hit_{m}", _material(m, 0.08, 0.4, 71 + i), 0.3)
    hurt = mix(tone(240, 0.22, "saw", 0.45, slide_to=150, decay=6),
               np.convolve(noise(0.22, 0.4, 8, seed=3), np.ones(6) / 6, mode="same"))
    sfx.add("hurt", envelope(np.convolve(hurt, np.ones(4) / 4, mode="same"), 0.005, 0.06), 0.8)
    sfx.add("pop", tone(520, 0.07, "sine", 0.5, slide_to=1250, release=0.03), 0.5)
    sfx.add("click", concat(tone(1500, 0.012, "square", 0.3), tone(900, 0.02, "square", 0.25)), 0.5)
    eat = concat(*[_band(noise(0.06, 0.9, 30, seed=60 + k), 2, 8) for k in range(3)])
    sfx.add("eat", eat, 0.6)
    sfx.add("burp", tone(110, 0.3, "saw", 0.4, slide_to=80, decay=4), 0.6)
    sfx.add("orb", mix(tone(1320, 0.12, "sine", 0.35, decay=18), tone(1760, 0.12, "sine", 0.2, decay=20)), 0.4)
    sfx.add("levelup", concat(tone(784, 0.1, "sine", 0.35), tone(988, 0.1, "sine", 0.35),
                              tone(1175, 0.3, "sine", 0.35, decay=4)), 0.5)
    sfx.add("break_tool", mix(_material("metal", 0.25, 0.6, 99), _band(noise(0.25, 0.7, 12, seed=98), 1, 4)), 0.7)
    sfx.add("attack", _band(noise(0.08, 0.8, 30, seed=90), 4, 16), 0.5)
    boom = mix(np.convolve(noise(1.4, 1.0, 3, seed=7), np.ones(14) / 14, mode="same") * 2.4,
               tone(55, 1.0, "sine", 0.6, slide_to=30, decay=3))
    sfx.add("explode", np.clip(boom, -1, 1), 1.0)
    sfx.add("fuse", _band(noise(1.0, 0.5, 1, seed=8), 1, 3) * 0.6, 0.5)
    sfx.add("fire", _band(noise(0.25, 0.5, 6, seed=12), 1, 5), 0.3)
    sfx.add("cinder", envelope(_band(noise(0.6, 0.6, 3, seed=13), 1, 6), 0.05, 0.3), 0.35)
    sfx.add("door", _material("wood", 0.2, 0.7, 77), 0.6)
    for i, f in enumerate(MUSIC_NOTES):
        note = mix(tone(f, 3.0, "sine", 0.32, decay=1.3, attack=0.01, release=0.6),
                   tone(f * 2, 3.0, "sine", 0.08, decay=2.2, release=0.6),
                   tone(f * 3, 3.0, "sine", 0.03, decay=3.0, release=0.6))
        sfx.add(f"note{i}", note, 0.32)
    _voices(sfx)
    _newer(sfx)
    _page2(sfx)
    _stage2(sfx)
    _ambience(sfx)
    from app.arcade.games.blockcraft import sounds3

    sounds3.stage3(sfx)  # the Verge, its Sovereign, the new places and creatures
    for name, (samples, volume, loop) in list(sfx._samples.items()):  # noqa: SLF001 - none may clip when written
        peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
        if peak > 0.97:
            sfx.add(name, samples * (0.97 / peak), volume, loop)
    if isinstance(sfx, Bank):
        sfx.scan()
        sfx.start(lambda: (_music(sfx), sounds3.music(sfx)))
    else:
        _music(sfx)
        sounds3.music(sfx)


def _sweep(f0: float, f1: float, dur: float, wave_: str = "sine", vibrato: float = 0.0, rate_hz: float = 0.0,
           ) -> np.ndarray:
    """A voice gliding from ``f0`` to ``f1`` Hz, with an optional wobble."""
    t = np.arange(int(dur * RATE)) / RATE
    f = np.linspace(f0, f1, len(t)) * (1 + vibrato * np.sin(2 * np.pi * rate_hz * t))
    ph = 2 * np.pi * np.cumsum(f) / RATE
    if wave_ == "saw":
        return 2.0 * ((ph / (2 * np.pi)) % 1.0) - 1.0
    if wave_ == "square":
        return np.sign(np.sin(ph))
    return np.sin(ph)


def _soft(x: np.ndarray, taps: int) -> np.ndarray:
    return np.convolve(x, np.ones(taps) / taps, mode="same")


def _voices(sfx) -> None:  # noqa: ANN001
    """Animals, monsters and the people of the hamlets, and the water."""
    moo = _soft(_sweep(118, 96, 1.1, "saw", 0.012, 5.5), 14) + 0.5 * _soft(_sweep(236, 190, 1.1, "saw", 0.012, 5.5), 22)
    sfx.add("cow", envelope(moo * 0.34, 0.12, 0.4), 0.55)
    grunt = concat(envelope(_soft(_sweep(210, 150, 0.11, "saw", 0.05, 38), 7), 0.01, 0.04), silence(0.05),
                   envelope(_soft(_sweep(240, 140, 0.16, "saw", 0.06, 42), 7), 0.01, 0.06))
    sfx.add("pig", grunt * 0.42, 0.5)
    baa = _soft(_sweep(330, 290, 0.62, "saw", 0.055, 24), 9)
    sfx.add("sheep", envelope(baa * 0.36, 0.04, 0.2), 0.5)
    cluck = concat(*[envelope(_sweep(680 + 60 * k, 420, 0.07, "sine") * 0.5 +
                              _band(noise(0.07, 0.25, 30, seed=120 + k), 2, 6), 0.004, 0.03)
                     for k in range(3)][:3], silence(0.04),
                   envelope(_sweep(820, 520, 0.16, "sine", 0.03, 30) * 0.5, 0.004, 0.08))
    sfx.add("chicken", cluck * 0.6, 0.45)
    groan = _soft(_sweep(92, 70, 0.9, "saw", 0.03, 4.2), 16) + 0.4 * _soft(noise(0.9, 0.5, 2, seed=121), 30)
    sfx.add("zombie", envelope(groan * 0.4, 0.1, 0.3), 0.6)
    hiss = _band(noise(0.55, 1.0, 3, seed=122), 1, 3) * (0.6 + 0.4 * np.sin(np.arange(int(0.55 * RATE)) / RATE * 190))
    sfx.add("spider", envelope(hiss * 0.5, 0.03, 0.2), 0.5)
    squelch = _soft(_sweep(160, 60, 0.22, "sine"), 3) * 0.6 + _band(noise(0.22, 0.5, 14, seed=123), 6, 22)
    sfx.add("slime", envelope(squelch, 0.005, 0.08), 0.5)
    hum = concat(envelope(_soft(_sweep(170, 190, 0.16, "saw", 0.01, 6), 18), 0.03, 0.06), silence(0.04),
                 envelope(_soft(_sweep(200, 150, 0.24, "saw", 0.01, 6), 18), 0.03, 0.1))
    sfx.add("settler", hum * 0.5, 0.45)
    rumble = _soft(_sweep(58, 44, 0.9, "saw", 0.02, 3), 26) + _soft(noise(0.9, 0.6, 2, seed=124), 60) * 1.5
    sfx.add("guardian", envelope(rumble * 0.5, 0.1, 0.35), 0.6)
    roar = _soft(_sweep(74, 40, 1.3, "saw", 0.04, 7), 22) + _soft(noise(1.3, 0.7, 1.5, seed=128), 40) * 1.6
    sfx.add("wyrm", envelope(np.clip(roar * 0.5, -1, 1), 0.08, 0.5), 0.7)
    # the animals and the dead of the newer biomes
    sfx.add("rabbit", envelope(_sweep(1500, 2100, 0.07, "sine") * 0.3, 0.004, 0.04), 0.35)
    neigh = _soft(_sweep(980, 380, 0.85, "saw", 0.09, 13), 5) + 0.4 * _soft(_sweep(490, 190, 0.85, "saw", 0.09, 13), 9)
    sfx.add("horse", envelope(neigh * 0.3, 0.03, 0.3), 0.5)
    growl = _soft(_sweep(112, 70, 0.95, "saw", 0.05, 9), 10) + _soft(noise(0.95, 0.5, 2, seed=160), 24) * 1.2
    sfx.add("polar_bear", envelope(np.clip(growl * 0.45, -1, 1), 0.08, 0.35), 0.6)
    sfx.add("camel", envelope(_soft(_sweep(156, 104, 1.0, "saw", 0.035, 7), 12) * 0.4, 0.1, 0.35), 0.55)
    t = np.arange(int(0.14 * RATE)) / RATE
    croak = _soft(_sweep(230, 170, 0.14, "square"), 4) * (0.55 + 0.45 * np.sin(2 * np.pi * 55 * t))
    sfx.add("frog", concat(envelope(croak * 0.4, 0.01, 0.04), silence(0.09), envelope(croak * 0.32, 0.01, 0.05)), 0.4)
    squawk = concat(*[envelope(_soft(_sweep(1900 - 150 * k, 1250, 0.16, "saw", 0.08, 45), 3) * 0.3, 0.008, 0.06)
                      for k in range(2)])
    sfx.add("parrot", squawk, 0.4)
    rasp = _band(noise(1.0, 0.8, 2, seed=161), 2, 12) * 0.7 + _soft(_sweep(84, 62, 1.0, "saw", 0.02, 3.5), 18) * 0.35
    sfx.add("mummy", envelope(rasp, 0.15, 0.4), 0.55)
    wail = _sweep(1350, 880, 0.9, "sine", 0.03, 6) * 0.22 + _band(noise(0.9, 0.5, 1, seed=162), 1, 3) * 0.5
    sfx.add("wight", envelope(wail, 0.12, 0.45), 0.5)
    # water: a deep plunge with bubbles, a lighter splash coming out, soft strokes, bubbles under the surface
    t = np.arange(int(0.9 * RATE)) / RATE
    plunge = _soft(noise(0.9, 1.0, 4, seed=125), 7) * 1.6 + _soft(noise(0.9, 1.0, 9, seed=126), 28) * 1.4
    bubbles = sum(np.sin(2 * np.pi * (500 + 260 * k) * t * (1 + 0.6 * t)) * np.exp(-((t - 0.12 - 0.09 * k) / 0.03) ** 2)
                  for k in range(6)) * 0.12
    sfx.add("splash", np.clip(plunge + bubbles, -1, 1), 0.6)
    sfx.add("splash_out", envelope(_soft(noise(0.4, 0.9, 7, seed=129), 6) * 1.5, 0.01, 0.15), 0.35)
    sfx.add("swim", envelope(_soft(noise(0.42, 0.8, 5, seed=127), 12) * 1.7, 0.06, 0.2), 0.3)
    sfx.add("bubbles", envelope(bubbles[:int(0.75 * RATE)] * 2.0, 0.01, 0.1), 0.3)
    for i in range(3):  # footsteps through grass, in two parts
        rustle = concat(_band(noise(0.05, 1.0, 22, seed=130 + i), 3, 9), _band(noise(0.07, 0.7, 16, seed=140 + i), 4, 14))
        sfx.add(f"step_grass{i}" if i else "step_grass", envelope(rustle * 0.5, 0.004, 0.03), 0.35)


def _newer(sfx) -> None:  # noqa: ANN001
    """Machines, portals, the newer creatures and the great ones."""
    thunk = _soft(_sweep(150, 60, 0.16, "saw"), 9) * 0.5 + _band(noise(0.16, 0.9, 18, seed=200), 3, 12)
    sfx.add("piston", envelope(thunk, 0.004, 0.06), 0.45)
    t = np.arange(int(3.0 * RATE)) / RATE
    hum = (np.sin(2 * np.pi * 82 * t * (1 + 0.1 * t)) + 0.5 * np.sin(2 * np.pi * 123.5 * t * (1 + 0.1 * t))) * \
        (0.6 + 0.4 * np.sin(2 * np.pi * (3 + 3 * t) * t)) * 0.3
    sfx.add("portal", envelope(hum + _band(noise(3.0, 0.2, 0.2, seed=201), 1, 4) * (t / 3.0), 0.5, 0.3), 0.5)
    whoosh = _band(noise(0.7, 0.9, 3, seed=202), 2, 9) + _sweep(180, 720, 0.7, "sine") * 0.3
    sfx.add("portal_light", envelope(whoosh, 0.02, 0.4), 0.5)
    rush = _band(noise(1.4, 0.8, 1.5, seed=203), 2, 14) + _sweep(900, 110, 1.4, "sine", 0.05, 9) * 0.35
    sfx.add("portal_travel", envelope(rush, 0.05, 0.7), 0.6)
    big = _soft(_sweep(110, 42, 0.34, "sine"), 5) * 0.7 + _band(noise(0.34, 0.6, 9, seed=204), 9, 30)
    sfx.add("slime_big", envelope(big, 0.008, 0.14), 0.6)
    small = _soft(_sweep(300, 130, 0.12, "sine"), 2) * 0.5 + _band(noise(0.12, 0.4, 22, seed=205), 4, 14)
    sfx.add("slime_small", envelope(small, 0.004, 0.05), 0.4)
    rattle = concat(*[envelope(_band(noise(0.035, 0.9, 40, seed=206 + k), 1, 4), 0.002, 0.015) for k in range(7)])
    sfx.add("quillback", rattle * 0.7 + _soft(_sweep(260, 200, len(rattle) / RATE, "saw", 0.04, 30), 8) * 0.15, 0.45)
    sfx.add("quill", envelope(_band(noise(0.14, 0.9, 16, seed=214), 1, 3) * 0.8 +
                              _sweep(1500, 600, 0.14, "sine") * 0.15, 0.003, 0.08), 0.4)
    puff = concat(envelope(_band(noise(0.16, 0.8, 8, seed=215), 3, 10), 0.03, 0.08), silence(0.06),
                  envelope(_soft(_sweep(190, 240, 0.14, "sine"), 4) * 0.4, 0.02, 0.07))
    sfx.add("blastcap", puff, 0.45)
    snarl = _soft(_sweep(170, 105, 0.6, "saw", 0.08, 26), 7) + _band(noise(0.6, 0.5, 3, seed=216), 3, 12) * 0.8
    sfx.add("prowler", envelope(np.clip(snarl * 0.45, -1, 1), 0.04, 0.25), 0.55)
    squeak = concat(*[envelope(_sweep(3400 - 300 * k, 2500, 0.045, "sine") * 0.3, 0.003, 0.02) for k in range(3)])
    sfx.add("gloomwing", squeak, 0.35)
    bark = concat(envelope(_soft(_sweep(420, 250, 0.11, "saw", 0.04, 30), 5), 0.006, 0.05), silence(0.07),
                  envelope(_soft(_sweep(460, 240, 0.13, "saw", 0.04, 30), 5), 0.006, 0.06))
    sfx.add("hound", bark * 0.42, 0.5)
    low = _soft(_sweep(88, 64, 1.2, "saw", 0.02, 4.5), 18) + 0.5 * _soft(_sweep(176, 128, 1.2, "saw", 0.02, 4.5), 26)
    sfx.add("bison", envelope(low * 0.4, 0.15, 0.45), 0.55)
    snap = concat(envelope(_band(noise(0.05, 1.0, 30, seed=217), 2, 6), 0.002, 0.02), silence(0.05),
                  envelope(_soft(noise(0.3, 0.6, 7, seed=218), 14) * 1.4, 0.01, 0.15))
    sfx.add("snapjaw", snap, 0.45)
    crackle = _band(noise(0.7, 0.7, 2.5, seed=219), 1, 3) * (0.5 + 0.5 * np.sign(np.sin(np.arange(int(0.7 * RATE)) * 0.02)))
    sfx.add("emberwisp", envelope(crackle * 0.6 + _sweep(520, 610, 0.7, "sine", 0.02, 11) * 0.1, 0.05, 0.3), 0.45)
    sfx.add("fireball", envelope(_band(noise(0.45, 0.9, 5, seed=220), 3, 16) * 1.3 +
                                 _sweep(320, 90, 0.45, "sine") * 0.25, 0.01, 0.25), 0.5)
    zap = _sweep(2400, 500, 0.22, "square", 0.2, 60) * 0.16 + _band(noise(0.22, 0.6, 12, seed=221), 1, 3) * 0.5
    sfx.add("stormling", envelope(zap, 0.004, 0.1), 0.45)
    king = _soft(_sweep(66, 38, 1.5, "saw", 0.03, 5), 24) + _band(noise(1.5, 0.7, 1.2, seed=222), 2, 20) * 1.2
    sfx.add("cinder_king", envelope(np.clip(king * 0.55, -1, 1), 0.1, 0.6), 0.7)
    creak = _soft(_sweep(140, 52, 1.4, "square", 0.06, 17), 12) * 0.5 + _band(noise(1.4, 0.5, 1.5, seed=223), 4, 30) * 1.3
    sfx.add("thornwarden", envelope(np.clip(creak * 0.6, -1, 1), 0.08, 0.6), 0.7)
    boom = _soft(noise(0.8, 1.0, 5, seed=224), 40) * 3.0 + _sweep(70, 30, 0.8, "sine") * 0.7
    sfx.add("slam", envelope(np.clip(boom, -1, 1), 0.004, 0.5), 0.8)
    # each great one's own cue as its fight begins: three long notes over a drum
    for kind, notes in (("wyrm", (392.0, 466.2, 587.3)), ("cinder_king", (110.0, 103.8, 146.8)),
                        ("thornwarden", (146.8, 174.6, 130.8))):
        cue = concat(*[mix(tone(f, 0.6, "saw", 0.16, attack=0.03, release=0.25, decay=1.5),
                           tone(f * 1.5, 0.6, "sine", 0.12, attack=0.03, release=0.25, decay=1.5),
                           tone(f / 2, 0.6, "sine", 0.2, attack=0.01, release=0.25, decay=2.5),
                           _soft(noise(0.6, 0.5, 9, seed=225 + k), 50) * 2.0) for k, f in enumerate(notes)])
        sfx.add(f"boss_{kind}", _soft(cue, 3), 0.6)


def _page2(sfx) -> None:  # noqa: ANN001
    """The things of the second page: bows and shields, the new machines, the tools of the farm, the creatures."""
    t = lambda d: np.arange(int(d * RATE)) / RATE  # noqa: E731
    twang = mix(tone(196, 0.32, "triangle", 0.4, decay=9), tone(392, 0.32, "sine", 0.15, decay=12),
                _band(noise(0.05, 0.7, 40, seed=300), 1, 4))
    sfx.add("bow", envelope(twang, 0.002, 0.12), 0.5)
    sfx.add("bow_draw", envelope(_band(noise(0.45, 0.6, 1.5, seed=301), 6, 30) * 1.4 +
                                 _sweep(140, 210, 0.45, "saw") * 0.05, 0.08, 0.1), 0.35)
    sfx.add("hit_mark", envelope(_band(noise(0.09, 0.9, 30, seed=302), 2, 8) + tone(300, 0.09, "sine", 0.3, decay=30),
                                 0.002, 0.04), 0.5)
    sfx.add("shield", mix(_material("wood", 0.16, 0.9, 303), tone(160, 0.16, "sine", 0.35, decay=20)), 0.6)
    sfx.add("break_wood", mix(_material("wood", 0.35, 0.9, 304), _band(noise(0.35, 0.8, 9, seed=305), 2, 7)), 0.7)
    sfx.add("break_stone", mix(_material("stone", 0.35, 0.9, 306), _band(noise(0.35, 0.8, 9, seed=307), 1, 5)), 0.7)
    sfx.add("chest_open", envelope(concat(_soft(_sweep(320, 150, 0.22, "saw", 0.08, 30), 6) * 0.25,
                                          _material("wood", 0.12, 0.7, 308)), 0.01, 0.06), 0.5)
    sfx.add("clack", concat(tone(1100, 0.015, "square", 0.25), _material("wood", 0.06, 0.6, 309)), 0.45)
    sfx.add("fizz", envelope(_band(noise(0.7, 0.7, 4, seed=310), 1, 2) * 0.8, 0.01, 0.3), 0.4)
    sfx.add("target", mix(tone(880, 0.25, "sine", 0.3, decay=10), tone(1320, 0.25, "sine", 0.15, decay=14),
                          _material("cloth", 0.1, 0.7, 311)), 0.5)
    bell = sum(tone(f, 2.2, "sine", a, decay=d) for f, a, d in ((523.3, 0.3, 1.2), (1046.5, 0.15, 1.8),
                                                                (1567.9, 0.1, 2.4), (2637.0, 0.05, 3.5)))
    sfx.add("bell", envelope(mix(bell, _band(noise(0.03, 0.6, 80, seed=312), 1, 3)), 0.002, 0.6), 0.6)
    sfx.add("shear", concat(*[envelope(_band(noise(0.05, 0.9, 40, seed=313 + k), 1, 3), 0.002, 0.02)
                              for k in range(2)]), 0.45)
    slosh = _soft(noise(0.5, 0.8, 4, seed=315), 10) * 1.6 * (0.5 + 0.5 * np.sin(2 * np.pi * 7 * t(0.5)))
    sfx.add("milk", envelope(slosh, 0.03, 0.15), 0.45)
    # the creatures of the second page
    bleat = _soft(_sweep(520, 440, 0.55, "saw", 0.09, 22), 6)
    sfx.add("goat", envelope(bleat * 0.32, 0.03, 0.2), 0.5)
    rattle = concat(*[envelope(_band(noise(0.03, 0.9, 50, seed=320 + k), 1, 3), 0.002, 0.012) for k in range(4)])
    for kind in ("archer", "dust_archer", "frost_archer"):
        sfx.add(kind, rattle * 0.6, 0.45)
    growl = _soft(_sweep(96, 64, 0.9, "saw", 0.05, 8), 12) + _soft(noise(0.9, 0.5, 2, seed=325), 24) * 1.2
    sfx.add("bear", envelope(np.clip(growl * 0.45, -1, 1), 0.08, 0.35), 0.6)
    sfx.add("bee", envelope(_soft(_sweep(220, 236, 0.8, "saw", 0.02, 30), 3) * 0.12, 0.1, 0.25), 0.3)
    sfx.add("crab", concat(*[envelope(_band(noise(0.025, 0.8, 60, seed=326 + k), 1, 2), 0.001, 0.01)
                             for k in range(3)]) * 0.6, 0.35)
    sfx.add("deer", envelope(_sweep(700, 520, 0.3, "sine", 0.04, 20) * 0.28, 0.02, 0.12), 0.4)
    clicks = concat(*[envelope(_sweep(2600 + 200 * k, 3400, 0.04, "sine") * 0.25, 0.002, 0.015) for k in range(5)])
    sfx.add("dolphin", concat(clicks, envelope(_sweep(1800, 3200, 0.3, "sine", 0.05, 25) * 0.25, 0.02, 0.1)), 0.4)
    sfx.add("eagle", envelope(_soft(_sweep(2400, 1500, 0.7, "saw", 0.05, 40), 4) * 0.22, 0.03, 0.3), 0.4)
    sfx.add("monkey", concat(*[envelope(_soft(_sweep(900 + 120 * k, 1300, 0.09, "saw"), 4) * 0.28, 0.005, 0.03)
                               for k in range(4)]), 0.4)
    sfx.add("scorpion", envelope(_band(noise(0.4, 0.9, 6, seed=330), 1, 2) * 0.9, 0.01, 0.15), 0.4)
    sfx.add("shadecat", envelope(_soft(_sweep(600, 900, 0.5, "saw", 0.06, 8), 5) * 0.25 +
                                 _band(noise(0.5, 0.4, 3, seed=331), 1, 4) * 0.5, 0.05, 0.2), 0.45)
    sfx.add("snow_fox", envelope(_soft(_sweep(1300, 800, 0.22, "saw", 0.05, 30), 4) * 0.25, 0.01, 0.08), 0.4)
    gulp = envelope(_soft(noise(0.35, 0.8, 6, seed=332), 18) * 1.6 + _sweep(240, 90, 0.35, "sine") * 0.3, 0.02, 0.12)
    for kind in ("squid", "glow_squid", "angler", "turtle"):
        sfx.add(kind, gulp, 0.35)
    sfx.add("shark", envelope(_soft(noise(0.6, 0.8, 2, seed=333), 30) * 2.2, 0.08, 0.3), 0.4)
    song = _sweep(180, 420, 2.2, "sine", 0.08, 1.5) * 0.3 + _sweep(90, 210, 2.2, "sine", 0.08, 1.5) * 0.2
    sfx.add("whale", envelope(_soft(song, 6), 0.5, 0.8), 0.45)
    # the chime block: twelve notes in each of four voices (the block under it picks the voice)
    for n in range(12):
        f = 369.99 * 2 ** (n / 12.0)  # F sharp up an octave, a semitone a step
        sfx.add(f"note_harp{n}", mix(tone(f, 0.9, "triangle", 0.32, decay=4.5), tone(f * 2, 0.9, "sine", 0.08, decay=7)),
                0.4)
        sfx.add(f"note_bass{n}", mix(tone(f / 4, 0.7, "triangle", 0.45, decay=5), tone(f / 2, 0.7, "sine", 0.12, decay=8)),
                0.45)
        sfx.add(f"note_chime{n}", mix(tone(f * 2, 1.4, "sine", 0.25, decay=2.5), tone(f * 5.4, 1.4, "sine", 0.06, decay=5)),
                0.4)
        sfx.add(f"note_drum{n}", envelope(_band(noise(0.18, 0.8, 22, seed=340 + n), 1, 4) * 0.7 +
                                          _sweep(f / 3, f / 6, 0.18, "sine") * 0.5, 0.002, 0.08), 0.45)


def _stage2(sfx) -> None:  # noqa: ANN001
    """Brewing, enchanting, the smith's block and the whetwheel, the settlers and their trades."""
    t = lambda d: np.arange(int(d * RATE)) / RATE  # noqa: E731
    sfx.add("gulp", envelope(_soft(noise(0.16, 0.8, 8, seed=360), 14) * 1.5 + _sweep(300, 140, 0.16, "sine") * 0.35,
                             0.01, 0.06), 0.45)
    bubbles = concat(*[envelope(_sweep(600 + 90 * k, 1100 + 120 * k, 0.05, "sine") * 0.22, 0.003, 0.03)
                       for k in (0, 3, 1, 4, 2)])
    sfx.add("brew", mix(bubbles, tone(880, 0.3, "sine", 0.12, decay=8)), 0.45)
    sfx.add("glass", mix(_band(noise(0.25, 0.9, 60, seed=361), 1, 2) * 0.9, tone(2350, 0.25, "sine", 0.18, decay=14),
                         tone(3120, 0.25, "sine", 0.12, decay=18)), 0.6)
    shimmer = sum(tone(f, 1.2, "sine", 0.1, decay=2.5) for f in (659.3, 830.6, 987.8, 1318.5))
    sfx.add("enchant", envelope(mix(shimmer * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * t(1.2))),
                                    _band(noise(1.2, 0.3, 2, seed=362), 1, 2) * 0.4), 0.05, 0.6), 0.5)
    sfx.add("smith", concat(mix(_material("metal", 0.12, 0.9, 363), tone(1250, 0.12, "sine", 0.25, decay=22)),
                            mix(_material("metal", 0.16, 0.8, 364), tone(940, 0.4, "sine", 0.2, decay=9))), 0.6)
    sfx.add("whet", envelope(_band(noise(0.6, 0.8, 3, seed=365), 3, 14) * (0.6 + 0.4 * np.sin(2 * np.pi * 6 * t(0.6))),
                             0.05, 0.2), 0.45)
    sfx.add("trade_yes", concat(_soft(_sweep(380, 470, 0.12, "saw"), 6) * 0.22, _soft(_sweep(470, 560, 0.14, "saw"), 6)
                                * 0.22), 0.45)
    sfx.add("trade_no", _soft(_sweep(330, 240, 0.3, "saw", 0.04, 12), 6) * 0.24, 0.45)
    for k in range(4):  # what settlers say to each other and to whoever comes near: a murmur, a few rising sounds
        rng = np.random.default_rng(370 + k)
        bits = [envelope(_soft(_sweep(float(rng.uniform(170, 260)), float(rng.uniform(200, 330)),
                                      float(rng.uniform(0.07, 0.14)), "saw", 0.03, 18), 7) * 0.24, 0.01, 0.04)
                for _ in range(int(rng.integers(2, 5)))]
        sfx.add(f"settler{k}", concat(*bits), 0.4)
    sfx.add("settler_hurt", envelope(_soft(_sweep(320, 200, 0.25, "saw", 0.05, 20), 6) * 0.3, 0.005, 0.08), 0.5)
    _horses(sfx)
    _decor(sfx)


def _horses(sfx) -> None:  # noqa: ANN001
    """Donkeys and mules, a wild horse's snort, barding put on."""
    hee = lambda f0, f1, d: envelope(_soft(_sweep(f0, f1, d, "saw", 0.06, 16), 6) * 0.3, 0.02, 0.06)  # noqa: E731
    haw = lambda f0, f1, d: envelope(_soft(_sweep(f0, f1, d, "saw", 0.03, 8), 10) * 0.34, 0.03, 0.1)  # noqa: E731
    sfx.add("donkey", concat(hee(820, 900, 0.22), haw(240, 200, 0.32), hee(800, 880, 0.2), haw(230, 190, 0.4)), 0.5)
    sfx.add("mule", concat(hee(700, 760, 0.2), haw(300, 220, 0.36), silence(0.05), hee(640, 560, 0.3)), 0.5)
    snort = _band(noise(0.32, 0.9, 6, seed=380), 1, 4) * np.linspace(1.0, 0.2, int(0.32 * RATE)) * 0.9
    sfx.add("horse_angry", concat(envelope(snort, 0.01, 0.08), envelope(_soft(_sweep(520, 300, 0.45, "saw", 0.12, 18), 5)
                                                                         * 0.26, 0.02, 0.15)), 0.55)
    sfx.add("barding", concat(_material("metal", 0.1, 0.7, 381), _material("cloth", 0.12, 0.6, 382),
                              _material("metal", 0.14, 0.5, 383)), 0.55)


def _decor(sfx) -> None:  # noqa: ANN001
    """Something set in an item frame, and taken out again."""
    sfx.add("frame_put", concat(_material("wood", 0.05, 0.6, 384), _material("cloth", 0.08, 0.55, 385)), 0.5)
    sfx.add("frame_take", concat(_material("cloth", 0.07, 0.5, 386), _material("wood", 0.06, 0.45, 387)), 0.5)


def _ambience(sfx) -> None:  # noqa: ANN001
    """What the world sounds like around the player."""
    rng = np.random.default_rng(77)
    for k in range(4):  # birds: a few rising and falling chirps
        notes = []
        for _ in range(int(rng.integers(2, 6))):
            f0 = float(rng.uniform(2300, 4200))
            notes += [envelope(_sweep(f0, f0 * float(rng.uniform(0.75, 1.3)), float(rng.uniform(0.05, 0.12)), "sine",
                                      0.02, 40) * 0.3, 0.006, 0.03), silence(float(rng.uniform(0.03, 0.12)))]
        sfx.add(f"bird{k}", concat(*notes), 0.22)
    t = np.arange(int(1.6 * RATE)) / RATE
    chirp = np.sin(2 * np.pi * 4300 * t) * (np.sin(2 * np.pi * 34 * t) > 0.2) * (np.sin(2 * np.pi * 2.6 * t) > 0)
    sfx.add("crickets", envelope(chirp * 0.16, 0.1, 0.3), 0.2)
    lap = _soft(noise(2.4, 1.0, 0.0, seed=150), 40) * 2.2 * (0.35 + 0.65 * np.sin(np.pi * np.arange(int(2.4 * RATE)) /
                                                                               int(2.4 * RATE)) ** 2)
    sfx.add("shore", envelope(np.clip(lap, -1, 1) * 0.5, 0.5, 0.8), 0.3)
    for k in range(2):  # a drip and its echo, deep underground
        f0 = 900.0 + 400 * k
        drip = envelope(_sweep(f0, f0 * 1.9, 0.07, "sine") * 0.5, 0.002, 0.05)
        sfx.add(f"drip{k}", concat(drip, silence(0.22), drip * 0.35, silence(0.25), drip * 0.12), 0.35)
    wind = _soft(noise(3.0, 1.0, 0.0, seed=151), 90) * 3.0 * (0.4 + 0.6 * np.sin(np.pi * np.arange(int(3.0 * RATE)) /
                                                                                 int(3.0 * RATE)) ** 2)
    sfx.add("wind", envelope(np.clip(wind, -1, 1) * 0.5, 0.8, 1.0), 0.22)
    n = int(3.0 * RATE)  # rain: a steady hiss with a patter of drops in it (played again and again, overlapping)
    hiss = _band(noise(3.0, 1.0, 0.0, seed=170), 2, 12) * 0.5 + _soft(noise(3.0, 1.0, 0.0, seed=171), 5) * 0.5
    patter = (np.random.default_rng(172).random(n) > 0.9985).astype(float)
    patter = np.convolve(patter, np.exp(-np.arange(300) / 40.0), mode="same") * 0.5
    sfx.add("rain", envelope(np.clip(hiss * (0.8 + patter), -1, 1) * 0.5, 0.6, 0.8), 0.3)
    n = int(3.6 * RATE)  # thunder: a crack, then a long roll dying away
    roll = _soft(_soft(noise(3.6, 1.0, 0.0, seed=173), 60), 30) * 14.0 * np.exp(-np.arange(n) / (RATE * 1.1))
    roll *= 0.6 + 0.4 * np.sin(2 * np.pi * 2.3 * np.arange(n) / RATE + 1.0)
    crack = np.zeros(n)
    crack[:int(0.25 * RATE)] = _band(noise(0.25, 1.0, 0.0, seed=174), 1, 8) * np.exp(-np.arange(int(0.25 * RATE)) / (RATE * 0.06))
    sfx.add("thunder", envelope(np.clip(roll + crack * 0.8 + np.sin(2 * np.pi * 46 * np.arange(n) / RATE) *
                                        np.exp(-np.arange(n) / (RATE * 0.8)) * 0.3, -1, 1) * 0.8, 0.005, 1.2), 0.7)
    n = int(4.0 * RATE)  # the hollow air of a cave: slow, dark noise with a low hum under it
    drone = _soft(_soft(noise(4.0, 1.0, 0.0, seed=152), 160), 160) * 9.0 * (0.5 + 0.5 * np.sin(np.pi * np.arange(n) / n))
    hum = np.sin(2 * np.pi * 58 * np.arange(n) / RATE) * 0.12
    sfx.add("cave", envelope(np.clip(drone + hum, -1, 1) * 0.5, 1.2, 1.4), 0.25)


def _music(sfx) -> None:  # noqa: ANN001
    for k in range(MUSIC_PIECES):
        sfx.add(f"music{k}", _piece(k), 0.42)


MUSIC_PIECES = 4
_SCALE = (261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25, 783.99)  # C major pentatonic, two octaves
_CHORDS = (((130.81, 196.0, 329.63), (110.0, 164.81, 261.63), (87.31, 174.61, 261.63), (98.0, 146.83, 246.94)),
           ((87.31, 130.81, 220.0), (130.81, 196.0, 329.63), (98.0, 146.83, 246.94), (110.0, 164.81, 261.63)),
           ((110.0, 164.81, 261.63), (87.31, 174.61, 261.63), (130.81, 196.0, 329.63), (98.0, 196.0, 293.66)),
           ((130.81, 164.81, 246.94), (87.31, 130.81, 220.0), (110.0, 164.81, 261.63), (98.0, 146.83, 246.94)))


def _swell(n: int, attack: float, release: float) -> np.ndarray:
    """A level that rises and falls along a smooth (raised cosine) curve; ``attack`` and ``release`` in s."""
    env = np.ones(n)
    a, r = min(int(attack * RATE), n // 2), min(int(release * RATE), n // 2)
    if a:
        env[:a] = 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    if r:
        env[n - r:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(r) / r)
    return env


def _hall(x: np.ndarray, seconds: float = 2.8, wet: float = 0.45, seed: int = 1) -> np.ndarray:
    """The sound in a large soft room: it is convolved with dark noise that dies away over ``seconds``."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    tail = _soft(rng.standard_normal(n) * np.exp(-t * 6.9 / seconds), 11)
    tail[:int(0.02 * RATE)] *= np.linspace(0.0, 1.0, int(0.02 * RATE))  # the walls are a little way off
    tail /= np.sqrt(np.sum(tail ** 2))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    echo = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size)[:len(x)]
    return x + wet * echo


def _piece(k: int) -> np.ndarray:
    """A calm piece of about half a minute: four slow, warm chords that melt into each other, a few soft notes over
    them like a felted piano heard from the next room, and the long tail of a hall."""
    rng = np.random.default_rng(900 + k)
    bar = 7.5
    n = int((bar * 4 + 7.0) * RATE)
    out = np.zeros(n)
    for i, chord in enumerate(_CHORDS[k % len(_CHORDS)]):
        m = int((bar + 4.0) * RATE)
        t = np.arange(m) / RATE
        pad = sum(np.sin(2 * np.pi * f * t * (1 + d) + p) for f, p in zip(chord, (0.0, 1.3, 2.1), strict=False)
                  for d in (-0.0016, 0.0, 0.0019)) / 9
        pad = pad + 0.10 * sum(np.sin(2 * np.pi * 2 * f * t) for f in chord) / 3
        pad = pad * (1.0 + 0.07 * np.sin(2 * np.pi * 0.11 * t + i))  # it breathes
        a = int(i * bar * RATE)
        out[a:a + m] += (pad * _swell(m, 3.6, 4.2) * 0.13)[:n - a]
        beats = sorted(rng.choice(8, size=int(rng.integers(1, 4)), replace=False))
        for beat in beats:  # sparse soft notes on a slow pulse
            f = _SCALE[int(rng.integers(0, 7))]
            tn = np.arange(int(4.5 * RATE)) / RATE
            note = (np.sin(2 * np.pi * f * tn) + 0.5 * np.sin(2 * np.pi * f * 1.003 * tn) +
                    0.16 * np.sin(2 * np.pi * 2 * f * tn) * np.exp(-tn * 4)) * np.exp(-tn * 1.15)
            note *= np.minimum(tn / 0.035, 1.0) ** 2 * _swell(len(tn), 0.0, 1.0)
            b = a + int((1.0 + beat * (bar - 1.5) / 8 + float(rng.uniform(-0.04, 0.04))) * RATE)
            part = note[:max(0, n - b)] * float(rng.uniform(0.035, 0.065))
            out[b:b + len(part)] += part
    out = _hall(out, seed=40 + k)
    out *= _swell(n, 1.5, 5.0)
    out *= 0.07 / (float(np.sqrt(np.mean(out * out))) or 1.0)  # every piece equally (and gently) loud
    return out * min(1.0, 0.7 / (float(np.max(np.abs(out))) or 1.0))


def material_of(block: int) -> str:
    from app.arcade.games.blockcraft import blocks as B

    return B.MATERIAL.get(B.base_block(block), "stone")
