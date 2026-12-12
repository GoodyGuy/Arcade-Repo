# Break Room Arcade

A hidden arcade for a PySide6 desktop program. Hold **Ctrl + 6 + 7 + 9** together and the arcade opens.

## Install

Copy the `arcade` folder into the program's `app` folder, so that it is `app/arcade`. Replacing an older
`app/arcade` with this one is enough.

The program installs the hotkey once at start-up, after the `QApplication` exists:

```python
try:
    from app.arcade import install_hotkey

    install_hotkey(app)
except Exception:
    pass  # the program is the same without the arcade
```

The arcade needs only what the program already has: Python 3, PySide6 and NumPy. It adds no other packages.
A game that fails to import is left off the home screen; the rest still open.

## Games

| Folder | Title | What it is |
| --- | --- | --- |
| `games/rail_rush` | Rail Rush | endless runner |
| `games/blockcraft` | BlockCraft | voxel sandbox: infinite or super flat world, farming, running water, signal machines with pistons and slime blocks, built portals to two further realms, creatures to tame and breed, settlers, three bosses, recipe book and goals; alone or online co-op for up to 8 |
| `games/hellfire` | Hellfire | 1990s-style corridor shooter, seven maps |
| `games/case_clash` | Case Clash | case opening, with a surf mode on three maps |
| `games/shadow_ops` | Shadow Ops II | wave survival and team matches against bots |
| `games/bo1_web.py` | (web) | opens a website in the browser |
| `games/storm_drop` | Storm Drop | battle royale with building, against bots |
| `games/vanguard` | Vanguard | hero team objective shooter: control (best of 3), escort and hybrid modes, seven heroes; against bots or online, up to 10 players |
| `games/breach_point` | Breach Point | round-based plant-and-defuse tactical shooter on five maps; against bots or online, up to 10 players |
| `games/ashworth_hall` | Ashworth Hall | lawn restoration on a ride-on mower: one self-contained web page, played in Qt's built-in web view (or the browser where PySide6 has none) |

BlockCraft, Vanguard and Breach Point can be played online (below); the other games are single player. Sound and
music are synthesised in code, except BlockCraft's sound effects, which are short recorded clips (see the credits);
without that folder BlockCraft uses its synthesised sounds.

## Online play

One player hosts from the game's own menu (Vanguard and Breach Point: *Online* on the main menu; BlockCraft:
*Multiplayer* on the title screen, or *Open to Friends* for a world). The host's computer runs the game; the others
join it. Everybody needs the same version of this folder. Each of the three games has text chat.

- **Same network:** hosted games are listed on the join page by themselves.
- **By address:** the host's lobby shows the address to type. Across the internet this needs the game's port
  reachable on the host: the game asks the router to open it (UPnP) when the host chooses *internet*, or forward it
  by hand. Ports (TCP): BlockCraft 47601, Vanguard 47602, Breach Point 47603. Games on the local network are found
  over UDP 47600.
- **By join code:** with a relay set up, the host's lobby shows a code such as `KXQ-7FM` and friends type that
  instead of an address. Nobody but the relay needs an open port.

### The relay

`arcade/relay.py` is a small stand-alone program (Python 3 only, nothing from this folder) that passes game data
between a host and the players who typed its code. Run it on any computer both sides can reach, with TCP port
47610 open to it:

```
python relay.py --port 47610 --key some-shared-word
```

Then tell each computer where it is, either in the environment variable `TDS_ARCADE_RELAY` or on the first line of
`arcade/relay.txt`, as `address:47610 some-shared-word`. On the computer that runs the relay itself use
`127.0.0.1:47610 some-shared-word`. Keep a real address and word out of any public copy of this folder. The relay
refuses anyone without the word and holds no game data; stop it when nobody is playing.

Messages between games are length-prefixed JSON only; nothing received is ever executed.

## Credits and licences

- **BlockCraft textures:** Pixel Perfection by XSSheep, continued by Nova_Wostra, with the contributors named in
  `arcade/games/blockcraft/Pixel Perfection 26.3-97.2/pack.txt`. Published by its authors under
  CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). Only the block, item and colormap textures
  that the game reads are included here, unchanged. Without the folder BlockCraft draws its own textures.
- **BlockCraft sound effects:** clips cut from free sound packs by Kenney, rubberduck, Joseph Sardin
  (BigSoundBank), Fantozzi, Corsica_S, TinyWorlds, Darsycho, AntumDeluge, isaiah658, syncopika, Wolfgang_,
  JaggedStone, IgnasD, jasinski, transitking, Independent.nu, themightyglider, MouseBYTE, StarNinjas and
  wubitog, all CC0 1.0, and pig sounds from "Pig SFX Pack" by Vinrax, CC BY 3.0
  (https://creativecommons.org/licenses/by/3.0/), changed (trimmed, faded, levelled). The per-file list with
  source pages is in `arcade/games/blockcraft/sfx/CREDITS.txt`.
- **Hellfire art:** unmodified pictures from the Freedoom project (https://freedoom.github.io/), under the BSD
  licence in `arcade/games/hellfire/freedoom/COPYING.adoc`; contributors in `CREDITS` beside it. Without the
  folder Hellfire draws its own art.
- **Vanguard and Breach Point models and textures** (`assets/` in each game): made for these games with Blender
  and NumPy by the scripts in each game's `assets/src`; listed file by file in each `assets/CREDITS.txt`. Nothing
  in them was downloaded. Without the files the games fall back to simple box models.
- Everything else is drawn and synthesised by the code in this repository.

The games are original works in familiar genres. They are not affiliated with, or endorsed by, the makers of
any commercial game.
