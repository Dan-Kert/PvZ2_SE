import struct
import argparse, json, os, re, shutil, sys

class Num:
    __slots__ = ("code", "val")
    def __init__(self, code, val): self.code, self.val = code, val
    def __repr__(self): return f"Num(0x{self.code:02x},{self.val!r})"

class Str:
    __slots__ = ("val", "mode")
    def __init__(self, val, mode="c"): self.val, self.mode = val, mode
    def __repr__(self): return f"Str({self.val!r},{self.mode})"

class Rtid:
    __slots__ = ("sub", "parts")
    def __init__(self, sub, parts): self.sub, self.parts = sub, parts

FIXED = {0x08:("<b",1),0x0a:("<B",1),0x10:("<h",2),0x12:("<H",2),0x20:("<i",4),0x22:("<f",4),
         0x26:("<I",4),0x40:("<q",8),0x42:("<d",8),0x46:("<Q",8)}
ZERO = {0x09:0,0x0b:0,0x11:0,0x13:0,0x21:0,0x23:0.0,0x27:0,0x41:0,0x43:0.0,0x47:0}
VARU = {0x24,0x28,0x44,0x48}
VARS = {0x25,0x29,0x45,0x49}

class R:
    def __init__(s, b): s.b, s.i, s.c1, s.c2 = b, 0, [], []
    def byte(s): v = s.b[s.i]; s.i += 1; return v
    def var(s):
        r = sh = 0
        while True:
            x = s.byte(); r |= (x & 0x7f) << sh; sh += 7
            if not x & 0x80: return r
    def take(s, n): v = s.b[s.i:s.i+n]; s.i += n; return v
    def string(s):
        t = s.byte()
        if t == 0x90: v = s.take(s.var()).decode("utf-8"); s.c1.append(v); return Str(v, "c")
        if t == 0x91: return Str(s.c1[s.var()], "c")
        if t == 0x81: return Str(s.take(s.var()).decode("utf-8"), "p")
        if t == 0x92: s.var(); v = s.take(s.var()).decode("utf-8"); s.c2.append(v); return Str(v, "u")
        if t == 0x93: return Str(s.c2[s.var()], "u")
        if t == 0x82: s.var(); return Str(s.take(s.var()).decode("utf-8"), "U")
        raise ValueError(f"ожидалась строка, байт 0x{t:02x} @ {s.i-1}")
    def value(s):
        t = s.byte()
        if t == 0x00: return False
        if t == 0x01: return True
        if t == 0x02: return None
        if t in FIXED:
            f, w = FIXED[t]; return Num(t, struct.unpack(f, s.take(w))[0])
        if t in ZERO: return Num(t, ZERO[t])
        if t in VARU: return Num(t, s.var())
        if t in VARS:
            v = s.var(); return Num(t, (v >> 1) ^ -(v & 1))
        if t in (0x90,0x91,0x81,0x92,0x93,0x82): s.i -= 1; return s.string()
        if t == 0x84: return Rtid(0x84, None)
        if t == 0x83:
            sub = s.byte()
            if sub == 0x00: return Rtid(0x83, (0,))
            if sub == 0x01: a = s.var(); b = s.var(); return Rtid(0x83, (1, a, b, s.take(4)))
            if sub == 0x02:
                n = s.var(); s.var(); st = s.take(n).decode(); a = s.var(); b = s.var()
                return Rtid(0x83, (2, st, a, b, s.take(4)))
            if sub == 0x03:
                n = s.var(); s.var(); st = s.take(n).decode()
                n2 = s.var(); s.var(); st2 = s.take(n2).decode(); return Rtid(0x83, (3, st, st2))
            raise ValueError(f"RTID sub {sub}")
        if t == 0x85: return s.obj()
        if t == 0x86:
            assert s.byte() == 0xfd; n = s.var(); a = [s.value() for _ in range(n)]
            assert s.byte() == 0xfe; return a
        raise ValueError(f"неизвестный тип 0x{t:02x} @ {s.i-1}")
    def obj(s):
        d = {}
        while s.b[s.i] != 0xff:
            k = s.string(); d[k.val] = (k, s.value())      # (Str ключа, значение)
        s.i += 1; return d

def loads(b):
    assert b[:4] == b"RTON", "не RTON"
    r = R(b); r.i = 8; hdr = b[4:8]
    root = r.obj(); tail = b[r.i:]
    assert tail == b"DONE", f"хвост: {tail!r}"
    return hdr, root

class W:
    def __init__(s): s.o = bytearray(); s.c1 = {}; s.c2 = {}
    def var(s, v):
        while True:
            x = v & 0x7f; v >>= 7
            if v: s.o.append(x | 0x80)
            else: s.o.append(x); return
    def string(s, st):
        v, m = st.val, st.mode; raw = v.encode()
        if m == "c":
            if v in s.c1: s.o.append(0x91); s.var(s.c1[v])
            else: s.c1[v] = len(s.c1); s.o.append(0x90); s.var(len(raw)); s.o += raw
        elif m == "p": s.o.append(0x81); s.var(len(raw)); s.o += raw
        elif m == "u":
            if v in s.c2: s.o.append(0x93); s.var(s.c2[v])
            else: s.c2[v] = len(s.c2); s.o.append(0x92); s.var(len(v)); s.var(len(raw)); s.o += raw
        else: s.o.append(0x82); s.var(len(v)); s.var(len(raw)); s.o += raw
    def value(s, v):
        if v is True: s.o.append(1)
        elif v is False: s.o.append(0)
        elif v is None: s.o.append(2)
        elif isinstance(v, Num):
            t = v.code; x = v.val; s.o.append(t)
            if t in FIXED: s.o += struct.pack(FIXED[t][0], x)
            elif t in ZERO: assert x == 0
            elif t in VARU: s.var(x)
            else: s.var((x << 1) ^ (x >> 63) if x < 0 else x << 1)
        elif isinstance(v, Str): s.string(v)
        elif isinstance(v, Rtid): raise NotImplementedError("RTID")
        elif isinstance(v, list):
            s.o += b"\x86\xfd"; s.var(len(v))
            for e in v: s.value(e)
            s.o.append(0xfe)
        elif isinstance(v, dict): s.o.append(0x85); s.obj(v)
        else: raise TypeError(type(v))
    def obj(s, d):
        for k, v in d.values(): s.string(k); s.value(v)
        s.o.append(0xff)

def dumps(hdr, root):
    w = W(); w.obj(root); return b"RTON" + hdr + bytes(w.o) + b"DONE"

def to_py(v):
    if isinstance(v, Num): return v.val
    if isinstance(v, Str): return v.val
    if isinstance(v, list): return [to_py(x) for x in v]
    if isinstance(v, dict): return {k: to_py(x[1]) for k, x in v.items()}
    if isinstance(v, Rtid): return "RTID"
    return v

#  ТАБЛИЦЫ ДАННЫХ

PLANT_NAMES_DESC = [
    "Belfright", "Baneberry", "Cactalog", "Scorchoak", "Thorn Whip", "Volt Snapdragon",
    "Sakura", "Blazing Knight", "Rose", "Lemonaid", "Brain Stem", "Sour Shot",
    "Devour Bloom", "Seashooter", "Corn-fetti Popper", "Hammeruit", "Sweetheart Snare", "Znake Lily",
    "Frost Bonnet", "Blaze Leaf", "Blast Spinner", "Doom-shroom", "Mangofier", "Aqua Vine",
    "Guard-shroom", "Sea-shroom", "Electric Peel", "Dragon Bruit", "Bud’uh Boom", "Ice-shroom",
    "Cran Jelly", "Bean Sprout", "Sundew Tangler", "Scaredy-shroom", "Bamboo Spartan", "MayBee",
    "SeaFlora", "Nightcap", "BoomBerry", "Buzz Button", "Bun Chi", "Chilly Pepper",
    "Meteor Flower", "Vamporcini", "Tomb Tangler", "Levitater", "Mega Gatling Pea", "Rhubarbarian",
    "Bramble Bush", "Blockoli", "Buttercup", "Teleportato Mine", "Tiger Grass", "Iceweed",
    "Heath Seeker", "Noctarine", "Power Vine", "Solar Sage", "Inferno", "Pea Vine",
    "Boom Balloon Flower", "Draftodil", "Gloom Vine", "Hocus Crocus", "Stickybomb Rice", "Boingsetta",
    "Headbutter Lettuce", "Turkey-pult", "Explode-o-Vine", "Murkadamia Nut", "Olive Pit", "Puffball",
    "Tumbleweed", "Shine Vine", "Gumnut", "Dartichoke", "Ultomato", "Pumpkin",
    "Pyre Vine", "Ice Bloom", "Pokra", "Imp Pear", "Electrici-tea", "Blastberry Vine",
    "Dazey Chain", "Zoybean Pod", "Snap Pea", "Appease-mint", "Sling Pea", "Goo Peashooter",
    "Shadow Peashooter", "Spear-mint", "Conceal-mint", "Arma-mint", "Enforce-mint", "Contain-mint",
    "Enchant-mint", "Ail-mint", "Bombard-mint", "Reinforce-mint", "Enlighten-mint", "Winter-mint",
    "Pepper-mint", "Fila-mint", "Holly Barrier", "Electric Peashooter", "Solar Tomato", "Caulipower",
    "Hot Date", "Witch Hazel", "Parsnip", "Missile Toe", "Bombegranate", "Apple Mortar",
    "Kiwibeast", "Explode-o-nut", "Wasabi Whip", "Aloe", "Electric Currant", "Gold Bloom",
    "Dusk Lobber", "Grimrose", "Escape Root", "Blooming Heart", "Shadow-shroom", "Nightshade",
    "Moonflower", "Shrinking Violet", "Primal Potato Mine", "Primal Sunflower", "Perfume-shroom", "Cold Snapdragon",
    "Primal Wall-nut", "Grapeshot", "Primal Peashooter", "Jack O' Lantern", "Intensive Carrot", "Garlic",
    "Spore-shroom", "Electric Blueberry", "Celery Stalker", "Thyme Warp", "Phat Beet", "Cactus",
    "Strawburst", "Stallia", "Endurian", "Toadstool", "Lava Guava", "A.K.E.E.",
    "Gold Leaf", "Red Stinger", "Dandelion", "Stunion", "Hot Potato", "Pepper-pult",
    "Chard Guard", "Rotobaga", "Hurrikale", "Sap-fling", "Sweet Potato", "Ghost Pepper",
    "Guacodile", "Chomper", "Homing Thistle", "Tangle Kelp", "Banana Launcher", "Bowling Bulb",
    "Lily Pad", "Fume-shroom", "Pea-nut", "Fire Peashooter", "Hypno-shroom", "Magnet-shroom",
    "Sun Bean", "Puff-shroom", "Sun-shroom", "Tile Turnip", "Citron", "Squash",
    "Power Lily", "Spikerock", "Twin Sunflower", "Winter Melon", "Jalapeno", "Imitater",
    "Starfruit", "Blover", "E.M.Peach", "Infi-nut", "Bloomerang", "Magnifying Grass",
    "Pea Pod", "Lightning Reed", "Split Pea", "Chili Bean", "Snow Pea", "Spring Bean",
    "Kernel-pult", "Torchwood", "Threepeater", "Spikeweed", "Snapdragon", "Repeater",
    "Potato Mine", "Laser Bean", "Iceberg Lettuce", "Grave Buster", "Coconut Cannon", "Cherry Bomb",
    "Melon-pult", "Cabbage-pult", "Bonk Choy", "Tall-nut", "Wall-nut", "Peashooter",
    "Sunflower",
]
PLANT_ID_GAPS = [36, 43, 45, 46, 47, 48, 49, 56, 57, 73, 75, 77, 80, 127, 128, 146, 148, 180,
    209, 213, 218]

LVL15_IDS = [7, 12, 19, 20, 24, 25, 55, 64, 71, 88, 92, 96, 98]

LVL20_IDS = [2, 3, 5, 6, 11, 13, 14, 17, 23, 27, 44]

NOMASTER_IDS = [38, 41, 79, 89, 94, 100, 111, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138,
    139, 140, 141, 145]

NOLEVEL_IDS = [32]

ALL_ZOMBIES = [1, 4, 2, 3, 5, 6, 8, 19, 7, 9, 21, 77, 82, 314, 10, 11, 12, 13, 20, 18, 68, 316,
    311, 22, 23, 24, 25, 323, 32, 29, 26, 28, 27, 30, 31, 78, 86, 324, 328, 34, 35, 36, 37, 38,
    44, 41, 45, 333, 46, 40, 39, 79, 87, 334, 332, 139, 140, 141, 142, 143, 144, 145, 146, 150,
    148, 149, 147, 157, 173, 174, 175, 176, 189, 188, 177, 186, 190, 191, 192, 187, 162, 193,
    194, 195, 50, 51, 52, 53, 318, 54, 59, 321, 56, 47, 322, 49, 91, 48, 55, 67, 319, 320, 60,
    61, 62, 70, 63, 71, 94, 337, 93, 75, 336, 95, 92, 96, 335, 205, 206, 207, 208, 210, 209,
    211, 213, 212, 215, 216, 217, 218, 219, 214, 220, 221, 222, 223, 224, 325, 225, 326, 226,
    227, 229, 327, 228, 99, 100, 101, 102, 105, 106, 107, 97, 103, 109, 104, 108, 110, 118, 448,
    449, 450, 313, 81, 80, 230, 231, 235, 247, 315, 312, 359, 343, 361, 393, 411, 159, 126, 119,
    163, 112, 151, 178, 285, 199, 441, 432, 58, 348, 362, 395, 412, 160, 127, 120, 164, 113,
    152, 179, 286, 200, 445, 433, 338, 111, 354, 363, 396, 413, 161, 128, 121, 165, 114, 153,
    182, 287, 201, 446, 444, 434, 373, 394, 414, 88, 129, 122, 166, 115, 154, 181, 288, 204,
    442, 435, 374, 397, 420, 158, 130, 124, 89, 117, 156, 278, 289, 203, 443, 437, 451, 364,
    398, 415, 131, 125, 90, 116, 155, 277, 290, 202, 438, 410, 366, 399, 416, 123, 167, 184,
    295, 196, 439, 83, 454, 367, 391, 424, 168, 183, 291, 197, 440, 84, 455, 392, 425, 132, 169,
    185, 292, 198, 436, 456, 404, 422, 133, 170, 293, 369, 457, 405, 423, 134, 172, 294, 368,
    370, 407, 421, 135, 171, 453, 371, 418, 136, 408, 376, 426, 138, 388, 419, 137, 383, 417,
    309, 310, 308, 447]

ALL_COSTUMES = [312, 311, 310, 309, 308, 307, 306, 305, 304, 303, 302, 301, 300, 299, 298, 297,
    296, 295, 294, 293, 292, 291, 290, 289, 288, 287, 286, 285, 284, 283, 282, 281, 280, 279,
    278, 277, 276, 275, 274, 273, 272, 271, 270, 269, 268, 267, 266, 265, 264, 263, 262, 261,
    260, 259, 258, 257, 256, 255, 254, 253, 252, 251, 250, 249, 248, 247, 246, 245, 244, 243,
    242, 241, 240, 239, 238, 237, 236, 235, 234, 233, 232, 231, 230, 229, 228, 227, 226, 225,
    224, 223, 222, 221, 220, 219, 218, 217, 216, 215, 214, 213, 212, 211, 210, 209, 208, 207,
    206, 205, 204, 203, 202, 201, 200, 199, 198, 197, 196, 195, 194, 193, 192, 191, 190, 189,
    188, 187, 186, 185, 184, 183, 182, 181, 180, 179, 178, 177, 176, 175, 174, 173, 172, 171,
    170, 169, 168, 167, 166, 165, 164, 163, 162, 161, 160, 159, 158, 157, 156, 155, 154, 153,
    152, 151, 150, 149, 148, 147, 146, 145, 144, 143, 142, 141, 140, 139, 138, 137, 136, 135,
    134, 133, 132, 131, 130, 129, 128, 127, 126, 125, 124, 123, 122, 121, 120, 119, 118, 117,
    116, 115, 114, 113, 112, 111, 110, 109, 108, 107, 106, 105, 104, 103, 102, 101, 100, 99, 97,
    96, 95, 94, 93, 92, 91, 90, 89, 88, 87, 86, 85, 84, 83, 82, 81, 80, 79, 78, 77, 76, 75, 74,
    73, 72, 71, 70, 69, 68, 67, 66, 65, 64, 63, 62, 61, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51,
    50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 35, 34, 33, 32, 31, 30, 29, 28,
    27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3,
    2, 1]

AWARD_IDS = [11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 25, 80, 81]

SPOT_IDS = [2, 102, 201, 202, 301, 302]

PLANT_IDS_DESC = [i for i in range(max(PLANT_ID_GAPS + [238]), 0, -1) if i not in set(PLANT_ID_GAPS)]
PLANT_NAME = dict(zip(PLANT_IDS_DESC, PLANT_NAMES_DESC))
NAME2ID = {n.lower(): i for i, n in PLANT_NAME.items()}

# ключ в файле -> (название, максимум в игре)
SAVINGS = {
    "c":   ("Монеты", 9_999_999),
    "g":   ("Самоцветы", 9_999_999),
    "t":   ("Мятки (Mints)", 9_999_999),
    "m":   ("Перчатки для Арены", 9_999_999),
    "pf":  ("Топливо Penny's Pursuit", 9_999_999),
    "pt":  ("Очки перков Penny's Pursuit", 9_999_999),
    "spr": ("Саженцы для сада", 9_999_999),
}
POWERUPS = {
    "powerupwizardfinger": "Power Zap", "powerupflickzombie": "Power Toss",
    "poweruppinchzombie": "Power Pinch", "powerupsnowball": "Power Snow",
    "powerupflamethrower": "Power Flame",
}
ALIASES = {"coins": "c", "gems": "g", "mints": "t", "gloves": "m", "fuel": "pf", "perks": "pt", "seedlings": "spr"}

def num(v, code=None):
    if code: return Num(code, v)
    return Num(0x21, 0) if v == 0 else Num(0x25 if v < 0 else 0x24, v)

def num_i32(v):
    return Num(0x20 if v else 0x21, v)

def max_idx(pid):  # максимальный индекс уровня (уровень-1)
    return 19 if pid in LVL20_IDS else 14 if pid in LVL15_IDS else 9

class Save:
    def __init__(self, raw):
        self.hdr, self.root = loads(raw)
        self.d = None
        for o in self.root["objects"][1]:
            if o["objclass"][1].val == "PlayerInfo": self.d = o["objdata"][1]
        if self.d is None: raise ValueError("В файле нет PlayerInfo — это точно pp.dat?")

    def dump(self): return dumps(self.hdr, self.root)
    def get(self, k, default=None): return to_py(self.d[k][1]) if k in self.d else default
    def put(self, k, v):
        self.d[k] = (self.d[k][0] if k in self.d else Str(k, "c"), v)

    # ---- списки целых
    def add_ints(self, key, ids):
        cur = self.d[key][1] if key in self.d else []
        have = {e.val for e in cur}; n = 0
        for i in ids:
            if i not in have: cur.append(num(i)); have.add(i); n += 1
        self.put(key, cur); return n

    # ---- сбережения / бонусы
    def set_saving(self, key, v):
        self.put(key, num_i32(max(0, min(int(v), 9_999_999))))
    def set_powerup(self, name, v):
        v = max(0, min(int(v), 999))
        for e in self.d["pr"][1]:
            if e["n"][1].val == name: e["i"] = (e["i"][0], num(v)); return
        self.d["pr"][1].append({"n": (Str("n"), Str(name)), "i": (Str("i"), num(v))})

    # ---- растения
    def plis(self): return {e["p"][1].val: e for e in self.d["plis"][1]}
    def unlocked(self): return {e.val for e in self.d["p"][1]}
    def unlock_plants(self, ids):
        ids = list(ids); self.add_ints("p", ids); pl = self.plis()
        for i in ids:
            if i not in pl:
                e = {"p": (Str("p"), num(i)), "l": (Str("l"), num(-1)), "x": (Str("x"), num(10)), "m": (Str("m"), num(0))}
                self.d["plis"][1].append(e); pl[i] = e
            if pl[i]["l"][1].val == -1 and i not in NOLEVEL_IDS: pl[i]["l"] = (pl[i]["l"][0], num(0))
    def set_level(self, ids, level, master=False):
        """level: число 1..N или 'max'. Только для разблокированных растений."""
        pl, un, n = self.plis(), self.unlocked(), 0
        for i in ids:
            if i not in pl or i not in un or i in NOLEVEL_IDS: continue
            idx = max_idx(i) if level == "max" else max(0, min(int(level) - 1, max_idx(i)))
            pl[i]["l"] = (pl[i]["l"][0], num(idx))
            if master and i not in NOMASTER_IDS: pl[i]["m"] = (pl[i]["m"][0], num(200))
            n += 1
        return n

    def info(self):
        g = self.get; pl = self.plis(); lv = [e["l"][1].val for e in pl.values()]
        gf, up = set(g("gf", [])), set(g("upsi", []))
        pr = {e["n"]: e["i"] for e in g("pr", [])}
        L = [f"Аккаунт: {g('n')}   текущий уровень: {g('l')}   (версия сейва v={g('v')})"]
        L += [f"  {nm:<28} {g(k, 0):>10,}   [{k}]" for k, (nm, _) in SAVINGS.items()]
        L += [f"  {POWERUPS.get(k, k):<28} {pr.get(k, 0):>10,}   [{k}]" for k in POWERUPS]
        L += [f"Растения открыто: {len(g('p', []))}/{len(PLANT_NAME)}   (на максимуме: "
              f"{sum(1 for i, e in pl.items() if i in NOLEVEL_IDS or e['l'][1].val == max_idx(i))})",
              f"Зомби в альманахе: {len(g('kz', []))}/{len(ALL_ZOMBIES)}",
              f"Костюмы: {len(g('cos', []))}/{len(ALL_COSTUMES)}",
              f"Награды: {sum(a in gf for a in AWARD_IDS)}/{len(AWARD_IDS)}",
              f"Грядки сада: {sum(a in up for a in SPOT_IDS)}/{len(SPOT_IDS)}",
              f"Прогресс по картам (дней): {world_progress(self)}"]
        return "\n".join(L)

def find_plants(text):
    t = text.strip().lower()
    if t.isdigit(): return [int(t)] if int(t) in PLANT_NAME else []
    if t in NAME2ID: return [NAME2ID[t]]
    return [i for n, i in NAME2ID.items() if t in n]

WORLD_ORDER = ["frontlawn", "egypt", "pirate", "cowboy", "iceage", "lostcity", "future", "dark",
               "eighties", "dino", "beach", "modern"]
WORLD_DAYS = {"frontlawn": 5, "egypt": 25, "pirate": 25, "cowboy": 25, "iceage": 30, "lostcity": 32,
              "future": 25, "dark": 20, "eighties": 32, "dino": 32, "beach": 32, "modern": 34}
WORLD_TITLE = {"frontlawn": "Player's House", "egypt": "Ancient Egypt", "pirate": "Pirate Seas",
               "cowboy": "Wild West", "iceage": "Frostbite Caves", "lostcity": "Lost City",
               "future": "Far Future", "dark": "Dark Ages", "eighties": "Neon Mixtape Tour",
               "dino": "Jurassic Marsh", "beach": "Big Wave Beach", "modern": "Modern Day"}
WORLD_ALIAS = {"west": "cowboy", "house": "frontlawn", "home": "frontlawn", "ice": "iceage",
               "frostbite": "iceage", "lost": "lostcity", "neon": "eighties", "80s": "eighties",
               "jurassic": "dino", "bigwave": "beach"}
WORLD_DATA = {
    "frontlawn": {"id": 1, "events": [6, 1, 2, 3, 4, 5]},
    "egypt": {"id": 2, "events": [1, 2, 3, 40, 7, 6, 5, 35, 8, 9, 10, 4, 20, 22, 19, 24, 25, 26, 36, 37, 42, 29, 30, 31, 84]},
    "pirate": {"id": 3, "events": [40, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 48, 49, 50, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63]},
    "cowboy": {"id": 4, "events": [26, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 110]},
    "iceage": {"id": 8, "events": [11, 1, 41, 42, 43, 44, 72, 46, 47, 48, 71, 49, 73, 74, 75, 76, 50, 77, 78, 79, 80, 51, 52, 53, 55, 70, 85, 56, 60, 61, 68]},
    "lostcity": {"id": 9, "events": [11, 1, 13, 14, 15, 17, 18, 19, 21, 22, 24, 25, 27, 29, 30, 32, 33, 34, 36, 37, 39, 40, 42, 43, 45, 46, 47, 49, 50, 52, 53, 55, 56]},
    "future": {"id": 5, "events": [11, 1, 41, 42, 43, 44, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 60, 61, 62, 63, 64, 65, 66, 67, 68]},
    "dark": {"id": 6, "events": [11, 1, 41, 42, 43, 44, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 60, 61, 62, 68]},
    "eighties": {"id": 10, "events": [11, 1, 13, 14, 15, 17, 18, 19, 21, 22, 24, 25, 27, 29, 30, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49]},
    "dino": {"id": 11, "events": [11, 1, 13, 14, 15, 17, 18, 19, 21, 22, 24, 25, 27, 29, 30, 32, 33, 34, 36, 37, 38, 39, 40, 41, 43, 44, 45, 46, 47, 48, 49, 50, 51]},
    "beach": {"id": 7, "events": [11, 1, 41, 42, 43, 44, 72, 46, 47, 48, 71, 49, 73, 74, 75, 76, 50, 77, 78, 79, 80, 51, 52, 53, 54, 55, 69, 70, 56, 60, 61, 62, 68]},
    "modern": {"id": 12, "events": [11, 1, 13, 14, 15, 17, 18, 19, 21, 22, 24, 25, 27, 29, 30, 32, 33, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52]},
}
def load_worlds(): return WORLD_DATA

def svc_count(key):
    return 0 if key == "egypt" else 1

def world_key(text):
    t = text.strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    t = WORLD_ALIAS.get(t, t)
    if t in WORLD_DAYS: return t
    for k, n in WORLD_TITLE.items():
        if t == n.lower().replace(" ", "").replace("'", "").replace("’", ""): return k
    raise ValueError(f"Неизвестная карта «{text}». Доступно: {', '.join(WORLD_ORDER)}")

def parse_world_day(spec):
    spec = spec.strip()
    m = re.match(r"^(.*?)[\s:=]+(\d+)$", spec)
    if not m: raise ValueError(f"Ожидалось «карта:день», получено «{spec}»")
    return world_key(m.group(1)), int(m.group(2))

def need(db, key, days):
    """Сколько записей нужно взять для дня days; бросает ошибку, если данных не хватает."""
    n = days + svc_count(key)
    have = len(db.get(key, {}).get("events", []))
    if have < n: raise ValueError(f"Нет данных по «{WORLD_TITLE[key]}»")
    return n

def wmed_entry(wid, evs):
    return {"w": (Str("w"), num(wid)),
            "e": (Str("e"), [{"i": (Str("i"), num(i))} for i in evs]),
            "r": (Str("r"), False)}

def set_world_day(s, key, day):
    if not 1 <= day <= WORLD_DAYS[key]: raise ValueError(f"День для {WORLD_TITLE[key]}: 1..{WORLD_DAYS[key]}")
    db = load_worlds(); out = []
    for k in WORLD_ORDER[:WORLD_ORDER.index(key) + 1]:
        full = k != key
        n = need(db, k, WORLD_DAYS[k] if full else day)
        out.append(wmed_entry(db[k]["id"], db[k]["events"][:n]))
    s.put("wmed", out)

def worlds_status():
    return "\n".join(f"  {WORLD_TITLE[k]:<18} {k:<10} дней: {WORLD_DAYS[k]}" for k in WORLD_ORDER)

def world_progress(s):
    """Текст для info(): сколько событий записано по каждой карте."""
    db = load_worlds(); ids = {v["id"]: k for k, v in db.items()}; L = []
    for e in (s.d["wmed"][1] if "wmed" in s.d else []):
        wid = e["w"][1].val; k = ids.get(wid); n = len(e["e"][1])
        L.append(f"{WORLD_TITLE.get(k, 'карта #%d' % wid)}: {max(0, n - svc_count(k)) if k else n}"
                 + (f"/{WORLD_DAYS[k]}" if k else ""))
    return "; ".join(L)

def do_everything(s):
    for k in SAVINGS: s.set_saving(k, 9_999_999)
    for k in POWERUPS: s.set_powerup(k, 999)
    s.unlock_plants(PLANT_IDS_DESC); s.set_level(PLANT_IDS_DESC, "max", master=True)
    s.add_ints("kz", ALL_ZOMBIES); s.add_ints("cos", ALL_COSTUMES)
    s.add_ints("gf", AWARD_IDS); s.add_ints("upsi", SPOT_IDS)

def read_save(path):
    return Save(open(path, "rb").read())

def write_save(s, path, make_backup=True):
    raw = s.dump(); Save(raw)
    if make_backup and os.path.exists(path) and not os.path.exists(path + ".bak"):
        shutil.copy2(path, path + ".bak"); print(f"Резервная копия: {path}.bak")
    open(path, "wb").write(raw); print(f"Сохранено: {path} ({len(raw)} байт)")

def ask(prompt, default=None):
    r = input(prompt + (f" [{default}]" if default is not None else "") + ": ").strip()
    return r if r else (str(default) if default is not None else "")

def ask_int(prompt, lo, hi):
    while True:
        r = ask(f"{prompt} ({lo}..{hi})")
        if r.lstrip("-").isdigit() and lo <= int(r) <= hi: return int(r)
        print("  нужно число в диапазоне")

# ---------------------------------------------------------------- меню
MENU = """
 1  Ресурсы (монеты, самоцветы, ...)
 2  Бонусы Power Zap/Toss/Pinch/Snow/Flame
 3  Растения: открыть все / уровни / одно растение
 4  Открыть всех зомби в альманахе
 5  Открыть все костюмы
 6  Открыть все награды
 7  Открыть все грядки сада
 8  Сменить имя аккаунта
 9  ВСЁ СРАЗУ
10  Сырое значение: прочитать/записать ключ (число, true/false, текст)
11  Прогресс по картам (карта и день)
 s  Сохранить      q  Выйти без сохранения
"""

def menu(s, path, out):
    changed = False
    while True:
        print("\n" + s.info()); print(MENU)
        c = ask("Выбор").lower()
        if c == "1":
            ks = list(SAVINGS)
            for n, k in enumerate(ks, 1): print(f"  {n}) {SAVINGS[k][0]}")
            print("  0) все сразу на максимум")
            n = ask_int("Что менять", 0, len(ks))
            for k in (ks if n == 0 else [ks[n - 1]]):
                s.set_saving(k, 9_999_999 if n == 0 else ask_int(SAVINGS[k][0], 0, 9_999_999))
            changed = True
        elif c == "2":
            ks = list(POWERUPS)
            for n, k in enumerate(ks, 1): print(f"  {n}) {POWERUPS[k]}")
            print("  0) все")
            n = ask_int("Что менять", 0, len(ks)); v = ask_int("Количество", 0, 999)
            for k in (ks if n == 0 else [ks[n - 1]]): s.set_powerup(k, v)
            changed = True
        elif c == "3":
            print("  1) открыть все растения   2) уровень всем открытым   3) одно растение (имя или id)")
            a = ask_int("Что", 1, 3)
            if a == 1:
                s.unlock_plants(PLANT_IDS_DESC); print("  Открыты все растения."); changed = True
            elif a == 2:
                lv = ask("Уровень (число или max)", "max").lower()
                lv = "max" if lv == "max" else int(lv)
                mast = ask("Мастер-уровень (200) где возможно? y/n", "n").lower() == "y"
                print(f"  Изменено растений: {s.set_level(PLANT_IDS_DESC, lv, mast)}"); changed = True
            else:
                found = find_plants(ask("Имя или id"))
                if not found: print("  не найдено"); continue
                for i in found[:10]: print(f"   {i}: {PLANT_NAME.get(i)}")
                if len(found) > 1: print("  Найдено несколько — уточни название."); continue
                i = found[0]; s.unlock_plants([i])
                lv = ask(f"Уровень 1..{max_idx(i)+1} или max", "max").lower()
                s.set_level([i], "max" if lv == "max" else int(lv), ask("Мастер? y/n", "n").lower() == "y")
                changed = True
        elif c == "4": print(f"  Добавлено зомби: {s.add_ints('kz', ALL_ZOMBIES)}"); changed = True
        elif c == "5": print(f"  Добавлено костюмов: {s.add_ints('cos', ALL_COSTUMES)}"); changed = True
        elif c == "6": print(f"  Добавлено наград: {s.add_ints('gf', AWARD_IDS)}"); changed = True
        elif c == "7": print(f"  Добавлено: {s.add_ints('upsi', SPOT_IDS)}"); changed = True
        elif c == "8":
            nm = ask("Новое имя"); 
            if nm:
                old = s.d["n"][1]; s.put("n", Str(nm, "U" if not nm.isascii() or old.mode in "pU" else old.mode)); changed = True
        elif c == "9": do_everything(s); print("  Готово."); changed = True
        elif c == "10":
            k = ask("Ключ (например c, l, mcs)")
            if k not in s.d: print("  такого ключа нет"); continue
            print("  Сейчас:", json.dumps(s.get(k), ensure_ascii=False)[:300])
            if isinstance(s.d[k][1], (Num, Str, bool)) :
                v = ask("Новое значение (Enter — не менять)")
                if v: set_raw(s, k, v); changed = True
            else: print("  (составное значение — правь через JSON/код)")
        elif c == "11":
            print(worlds_status())
            try:
                k, d = parse_world_day(ask("Карта и день, например lostcity:16 или Pirate Seas 12"))
                set_world_day(s, k, d); print(f"  Готово: {WORLD_TITLE[k]}, день {d}"); changed = True
            except ValueError as e: print("  ", e)
        elif c == "s":
            write_save(s, out); changed = False
        elif c == "q":
            if changed and ask("Есть несохранённые изменения. Выйти? y/n", "n").lower() != "y": continue
            return

def set_raw(s, k, v):
    cur = s.d[k][1]
    if isinstance(cur, bool) or v.lower() in ("true", "false") and isinstance(cur, bool):
        s.put(k, v.lower() in ("1", "true", "yes", "да"))
    elif isinstance(cur, Num):
        if isinstance(cur.val, float): s.put(k, Num(0x22, float(v)))
        else:
            x = int(v); keep = cur.code if cur.code in FIXED and (x != 0) else None
            s.put(k, num(x, keep) if keep else num(x))
    elif isinstance(cur, Str): s.put(k, Str(v, cur.mode if v.isascii() or cur.mode in "uU" else "U"))
    else: raise ValueError("только числа/булевы/строки")

def main():
    ap = argparse.ArgumentParser(description="Редактор сохранений PvZ2 (pp.dat, формат RTON)")
    ap.add_argument("file", nargs="?", help="путь к pp.dat")
    ap.add_argument("-o", "--out", help="куда сохранить (по умолчанию: <имя>_edited.dat)")
    ap.add_argument("--inplace", action="store_true", help="перезаписать исходный файл (будет pp.dat.bak)")
    ap.add_argument("--info", action="store_true", help="показать содержимое и выйти")
    ap.add_argument("--all", action="store_true", help="всё на максимум")
    for a in ALIASES: ap.add_argument(f"--{a}", type=int, metavar="N")
    ap.add_argument("--powerups", type=int, metavar="N", help="количество каждого бонуса (0..999)")
    ap.add_argument("--unlock-plants", action="store_true")
    ap.add_argument("--plant-level", metavar="N|max", help="уровень всем открытым растениям")
    ap.add_argument("--master", action="store_true", help="вместе с --plant-level: мастер-уровень 200")
    ap.add_argument("--plant", action="append", metavar="ИМЯ|ID=УРОВЕНЬ", help="одно растение, напр. --plant \"Peashooter=20\" (можно повторять)")
    ap.add_argument("--unlock-zombies", action="store_true"); ap.add_argument("--unlock-costumes", action="store_true")
    ap.add_argument("--unlock-awards", action="store_true"); ap.add_argument("--unlock-spots", action="store_true")
    ap.add_argument("--name", help="имя аккаунта")
    ap.add_argument("--set", action="append", metavar="КЛЮЧ=ЗНАЧЕНИЕ", help="сырая запись простого поля")
    ap.add_argument("--plants-list", action="store_true", help="список растений с id")
    ap.add_argument("--world", metavar="КАРТА:ДЕНЬ", help="прогресс по картам, напр. lostcity:16, pirate:12 (см. --worlds)")
    ap.add_argument("--worlds", action="store_true", help="какие карты известны скрипту")
    A = ap.parse_args()

    if A.plants_list:
        for i in PLANT_IDS_DESC[::-1]: print(i, PLANT_NAME[i])
        return
    if A.worlds: print(worlds_status()); return
    if not A.file: ap.error("укажи путь к pp.dat")
    s = read_save(A.file)
    out = A.file if A.inplace else (A.out or os.path.splitext(A.file)[0] + "_edited.dat")
    acted = False
    if A.info: print(s.info()); return
    if A.all: do_everything(s); acted = True
    for a, k in ALIASES.items():
        if getattr(A, a) is not None: s.set_saving(k, getattr(A, a)); acted = True
    if A.powerups is not None:
        for k in POWERUPS: s.set_powerup(k, A.powerups)
        acted = True
    if A.unlock_plants: s.unlock_plants(PLANT_IDS_DESC); acted = True
    if A.plant_level:
        lv = "max" if A.plant_level.lower() == "max" else int(A.plant_level)
        s.set_level(PLANT_IDS_DESC, lv, A.master); acted = True
    for spec in A.plant or []:
        name, _, lv = spec.partition("=")
        f = find_plants(name)
        if len(f) != 1: sys.exit(f"Растение «{name}»: найдено {len(f)} — уточни имя (см. --plants-list)")
        s.unlock_plants(f); s.set_level(f, "max" if lv.lower() in ("", "max") else int(lv), A.master); acted = True
    if A.world:
        try: k, d = parse_world_day(A.world); set_world_day(s, k, d)
        except ValueError as e: sys.exit(f"Ошибка: {e}")
        acted = True
    if A.unlock_zombies: s.add_ints("kz", ALL_ZOMBIES); acted = True
    if A.unlock_costumes: s.add_ints("cos", ALL_COSTUMES); acted = True
    if A.unlock_awards: s.add_ints("gf", AWARD_IDS); acted = True
    if A.unlock_spots: s.add_ints("upsi", SPOT_IDS); acted = True
    if A.name: s.put("n", Str(A.name, "U" if not A.name.isascii() else "c")); acted = True
    for kv in A.set or []:
        k, _, v = kv.partition("=")
        if k not in s.d: sys.exit(f"Нет ключа {k}")
        set_raw(s, k, v); acted = True
    if acted:
        print(s.info()); write_save(s, out)
    else:
        print(s.info()); menu(s, A.file, out)

if __name__ == "__main__":
    main()