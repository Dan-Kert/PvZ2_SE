# PvZ2_SE

PvZ2 save editor (`pp.dat`).

## How to use

1. Fully close the game and make a copy of `pp.dat` (and `snapshot1.dat`, `snapshot2.dat`).
2. Run:

        python3 pvz2_editor_en.py pp.dat                  # menu
        python3 pvz2_editor_en.py pp.dat --all            # max everything
        python3 pvz2_editor_en.py pp.dat --world modern:34 --all -o pp_new.dat

3. Put the result on your phone as `pp.dat` in
   `Android/data/com.ea.game.pvz2_row/files/No_Backup/`.
   If the game restores old progress, replace `snapshot1.dat` and `snapshot2.dat` the same way.

## Flags

| Flag | What it does |
|---|---|
| `--info` | show the save contents |
| `--all` | max everything |
| `-o FILE` | output file (default: `<name>_edited.dat`) |
| `--inplace` | overwrite the original file (a `.bak` is created) |
| `--coins N` `--gems N` ... | resources (list in the menu, option 1), maximum 9,999,999 |
| `--powerups N` | amount of each powerup (0..999) |
| `--unlock-plants` | unlock all plants |
| `--plant-level N\|max` | set level for all plants (`--master`: master level 200) |
| `--plant "Name=LEVEL"` | a single plant, can be repeated |
| `--unlock-zombies` `--unlock-costumes` `--unlock-awards` `--unlock-spots` | unlock zombies / costumes / awards / garden spots |
| `--world WORLD:DAY` | world progress, e.g. `lostcity:16` or `"Pirate Seas 12"` |
| `--worlds` | list worlds and number of days |
| `--plants-list` | plants with ids |
| `--name NAME` | account name |
| `--set KEY=VALUE` | raw write of a simple field (be careful) |

## Worlds for `--world`

`frontlawn` (5 days), `egypt` (25), `pirate` (25), `cowboy` (25), `iceage` (30), `lostcity` (32), `future` (25), `dark` (20), `eighties` (32), `dino` (32), `beach` (32), `modern` (34).

Use at your own risk. Close the game before replacing files.
