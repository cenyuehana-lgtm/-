from __future__ import annotations

import json
import os
import random
import shutil
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "initial_town_slice_v4"
V3 = ROOT / "outputs" / "architecture_reference_v3" / "B_standardized"
V4 = ROOT / "outputs" / "environment_asset_v4"
V5 = ROOT / "outputs" / "tree_asset_v5"
CHARACTER = ROOT / "outputs" / "asset_test_v1" / "B_assets" / "characters" / "preview_field_composite_6x4.png"
SRC = OUT / "source"
SEED = ROOT / "outputs" / "initial_town_slice_v4_seed"

W, H = 2304, 1536
TILE = 32
RNG = random.Random(20261204)


def load(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def asset(category: str, name: str) -> Image.Image:
    return load(V4 / f"B_{category}" / "standardized" / f"{name}.png")


def alpha_scaled(im: Image.Image, value: float) -> Image.Image:
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda a: round(a * value)))
    return im


def bottom_paste(layer: Image.Image, im: Image.Image, x: int, y: int, flip=False) -> tuple[int, int, int, int]:
    if flip:
        im = ImageOps.mirror(im)
    px, py = round(x - im.width / 2), round(y - im.height + 1)
    layer.alpha_composite(im, (px, py))
    return (px, py, px + im.width, py + im.height)


def remove_checker_background(src: Path, target: tuple[int, int]) -> Image.Image:
    im = Image.open(src).convert("RGBA")
    px = im.load()
    w, h = im.size
    seen = bytearray(w * h)

    def is_bg(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        return a > 0 and r > 238 and g > 238 and b > 238 and max(r, g, b) - min(r, g, b) < 12

    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if is_bg(x, 0): q.append((x, 0))
        if is_bg(x, h - 1): q.append((x, h - 1))
    for y in range(h):
        if is_bg(0, y): q.append((0, y))
        if is_bg(w - 1, y): q.append((w - 1, y))
    while q:
        x, y = q.popleft()
        i = y * w + x
        if seen[i]:
            continue
        seen[i] = 1
        if not is_bg(x, y):
            continue
        px[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx]:
                q.append((nx, ny))
    alpha = im.getchannel("A").point(lambda a: 0 if a < 24 else 255)
    im.putalpha(alpha)
    bbox = alpha.getbbox()
    if bbox:
        im = im.crop(bbox)
    cw, ch = target
    scale = min((cw - 6) / im.width, (ch - 6) / im.height)
    nw, nh = round(im.width * scale), round(im.height * scale)
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    im.putalpha(im.getchannel("A").point(lambda a: 0 if a < 24 else 255))
    out = Image.new("RGBA", target)
    out.alpha_composite(im, ((cw - nw) // 2, ch - 3 - nh))
    return out


def prepare_new_assets() -> dict[str, Path]:
    dest = OUT / "assets" / "buildings"
    dest.mkdir(parents=True, exist_ok=True)
    targets = {
        "grocery_store": ("grocery_store_generated.png", (448, 320)),
        "resident_house": ("resident_house_generated.png", (384, 288)),
        "chicken_coop": ("chicken_coop_generated.png", (224, 176)),
    }
    result = {}
    for key, (name, size) in targets.items():
        out = dest / f"{key}.png"
        remove_checker_background(SEED / name, size).save(out)
        result[key] = out
    return result


def make_ground() -> Image.Image:
    ground = Image.new("RGBA", (W, H))
    tiles = [load(V4 / "B_terrain" / "grass_tiles_32" / f"grass_tile_{i:02d}.png") for i in range(1, 5)]
    for ty in range(0, H, TILE):
        for tx in range(0, W, TILE):
            idx = ((tx // 128) * 5 + (ty // 128) * 3 + RNG.randrange(3)) % 4
            ground.alpha_composite(tiles[idx], (tx, ty))
    # Elevation bands are broad ground planes; edge assets later make the height change readable.
    upper = Image.new("RGBA", (W, H), (182, 217, 138, 175))
    upper.putalpha(Image.new("L", (W, H), 175))
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).polygon([(0, 0), (W, 0), (W, 360), (1770, 360), (1600, 410), (760, 390), (0, 360)], fill=150)
    upper.putalpha(mask)
    ground.alpha_composite(upper)
    lower = Image.new("RGBA", (W, H), (119, 168, 121, 80))
    lm = Image.new("L", (W, H))
    ImageDraw.Draw(lm).polygon([(0, 1020), (760, 980), (1250, 1000), (1700, 960), (W, 940), (W, H), (0, H)], fill=80)
    lower.putalpha(lm)
    ground.alpha_composite(lower)
    # Micro-variation is concentrated away from main walk lines and building entrances.
    for _ in range(150):
        x, y = RNG.randrange(20, W - 20), RNG.randrange(40, H - 20)
        im = alpha_scaled(asset("terrain", RNG.choice(["grass_sparse", "grass_clover", "grass_irregular_patch", "grass_whiteflowers"])), RNG.uniform(.10, .24))
        bottom_paste(ground, im, x, y, RNG.random() < .5)
    return ground


def make_elevation() -> Image.Image:
    layer = Image.new("RGBA", (W, H))

    def paste(cat, name, x, y, flip=False, alpha=1.0):
        im = asset(cat, name)
        if alpha != 1.0: im = alpha_scaled(im, alpha)
        bottom_paste(layer, im, x, y, flip)

    # Terrace edge modules.
    for x in range(128, 760, 176):
        paste("water_cliff", "cliff_straight", x, 420, flip=x % 352 == 0)
    for x in range(1100, 1760, 176):
        paste("water_cliff", "retaining_straight", x, 420, flip=x % 352 == 0, alpha=.94)
    for x in range(110, 700, 176):
        paste("water_cliff", "cliff_straight", x, 1040, flip=x % 352 == 0)
    # Clear, playable connectors between terraces.
    paste("water_cliff", "stairs_cliff_wide", 790, 435)
    paste("water_cliff", "stairs_rustic", 1020, 1020, flip=True)
    paste("water_cliff", "stairs_rustic", 620, 1120)
    paste("water_cliff", "earth_ledge", 350, 1010)
    paste("water_cliff", "cliff_outer", 1770, 420)
    return layer


def make_water() -> tuple[Image.Image, Image.Image]:
    water = Image.new("RGBA", (W, H))
    banks = Image.new("RGBA", (W, H))
    centerline = [(1990, 430), (2010, 600), (1980, 760), (1930, 900), (1810, 1040), (1600, 1130), (1370, 1180), (1120, 1200), (880, 1270), (650, 1400), (460, 1536)]
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).line(centerline, fill=255, width=236, joint="curve")
    base = Image.new("RGBA", (W, H), (49, 151, 195, 255))
    base.putalpha(mask)
    water.alpha_composite(base)
    # A continuous hand-drawn current texture is the base; V4 water sprites are
    # sparse variation accents, so no square sprite edges read as a tiled river.
    texture = Image.new("RGBA", (W, H))
    td = ImageDraw.Draw(texture)
    for _ in range(170):
        x = RNG.randrange(380, W - 20)
        y = RNG.randrange(360, H - 10)
        length = RNG.randrange(18, 64)
        col = RNG.choice([(210, 244, 241, 150), (30, 111, 162, 90), (240, 250, 238, 110)])
        td.arc((x, y, x + length, y + RNG.randrange(5, 16)), 185, 350, fill=col, width=RNG.choice([2, 3, 4]))
    for _ in range(85):
        x = RNG.randrange(380, W - 20)
        y = RNG.randrange(360, H - 10)
        td.line((x, y, x + RNG.randrange(8, 30), y), fill=(236, 251, 245, 130), width=2)
    texture.putalpha(ImageChops.multiply(texture.getchannel("A"), mask))
    water.alpha_composite(texture)
    calm = asset("water_cliff", "water_calm").crop((48, 34, 144, 106))
    flow = asset("water_cliff", "water_flow").crop((48, 34, 144, 106))
    variation = Image.new("RGBA", (W, H))
    for _ in range(30):
        x, y = RNG.randrange(470, W - 120), RNG.randrange(430, H - 110)
        tile = ImageOps.mirror(flow if RNG.random() < .45 else calm)
        variation.alpha_composite(alpha_scaled(tile, .16), (x, y))
    variation.putalpha(ImageChops.multiply(variation.getchannel("A"), mask))
    water.alpha_composite(variation)

    def bank(name, x, y, flip=False, alpha=1.0):
        im = asset("water_cliff", name)
        if alpha != 1.0: im = alpha_scaled(im, alpha)
        bottom_paste(banks, im, x, y, flip)

    for args in [
        ("bank_rock_curve", 1930, 760, False), ("bank_natural_straight", 1850, 980, True),
        ("bank_rock_straight", 1550, 1120, False), ("bank_natural_outer", 1120, 1250, True),
        ("bank_rock_curve", 680, 1395, True), ("bank_natural_inner", 1770, 1060, False),
    ]:
        bank(*args)
    # Upstream pool, lip, body, base are vertically ordered and sit on the upper terrace.
    bottom_paste(water, asset("water_cliff", "water_calm"), 1980, 210)
    bottom_paste(water, asset("water_cliff", "waterfall_lip"), 1980, 310)
    bottom_paste(water, asset("water_cliff", "waterfall_body"), 1980, 470)
    bottom_paste(water, asset("water_cliff", "waterfall_base"), 1980, 610)
    return water, banks


def make_paths() -> Image.Image:
    layer = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(layer)

    def route(points, width=88, color=(198, 174, 133, 255), inner=(227, 208, 167, 255)):
        d.line(points, fill=(106, 87, 68, 255), width=width + 12, joint="curve")
        d.line(points, fill=color, width=width, joint="curve")
        d.line(points, fill=inner, width=max(24, width - 20), joint="curve")

    # One continuous plaza field.
    plaza = [(650, 430), (760, 360), (1080, 360), (1190, 440), (1170, 610), (1070, 690), (760, 670), (620, 560)]
    d.polygon(plaza, fill=(198, 184, 151, 255), outline=(111, 96, 76, 255))
    d.line(plaza + [plaza[0]], fill=(238, 220, 181, 255), width=10, joint="curve")
    # Main path curves out from the plaza, then uses the stone bridge.
    route([(900, 720), (1020, 790), (1180, 900), (1320, 1000), (1420, 1110), (1510, 1200), (1600, 1290), (1700, 1360)], 92)
    # Residential lane makes a loop around the home yard, no dead-end patch.
    route([(700, 570), (590, 610), (510, 690), (430, 760), (430, 850), (560, 900), (690, 850)], 72)
    # Staggered commercial street and small courtyard turn.
    route([(1070, 545), (1190, 560), (1310, 620), (1460, 600), (1600, 660), (1760, 620), (1880, 700)], 76)
    route([(1150, 760), (1270, 790), (1400, 840), (1570, 850), (1730, 800)], 70)
    # River promenade stays on the west bank until the designated footbridge.
    route([(1680, 700), (1770, 760), (1860, 830), (1930, 900), (2020, 930)], 58)
    # Secondary bridge approach and east-bank lookout path.
    route([(2020, 930), (2100, 880), (2180, 790), (2210, 680)], 56)
    # Wild road begins only after the main bridge on the south bank.
    route([(1600, 1290), (1450, 1360), (1280, 1420), (1060, 1480), (820, 1520)], 76)

    # Actual terrain-derived texture accents at junctions and curves.
    stone = asset("terrain", "stepping_stones")
    for x, y, flip in [(900, 700, False), (1180, 900, True), (1450, 1110, False), (590, 610, False), (1310, 620, True), (1730, 800, False), (1930, 900, True)]:
        bottom_paste(layer, alpha_scaled(stone, .68), x, y, flip)
    # Path-edge invasion modules make transitions irregular without breaking continuity.
    edge = asset("terrain", "edge_grass_stone")
    for x, y, flip in [(760, 680, False), (1110, 700, True), (1530, 660, False), (1720, 740, True), (680, 900, False), (1010, 1440, True)]:
        bottom_paste(layer, alpha_scaled(edge, .78), x, y, flip)
    return layer


def add_building_contact(layer: Image.Image, x: int, y: int, width: int):
    mask = Image.new("L", (width + 42, 40))
    ImageDraw.Draw(mask).ellipse((12, 8, width + 30, 33), fill=88)
    mask = mask.filter(ImageFilter.GaussianBlur(8))
    shadow = Image.new("RGBA", mask.size, (48, 57, 42, 0))
    shadow.putalpha(mask)
    layer.alpha_composite(shadow, (x - shadow.width // 2, y - 22))


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "outputs" / "initial_town_slice_v1" / "source", SRC)
    for seed_name in ("grocery_store_generated.png", "resident_house_generated.png", "chicken_coop_generated.png"):
        shutil.copy2(SEED / seed_name, SRC / seed_name)
    new_assets = prepare_new_assets()
    (OUT / "source").mkdir(exist_ok=True)

    ground = make_ground()
    elevation = make_elevation()
    water, banks = make_water()
    paths = make_paths()
    tree_back = Image.new("RGBA", (W, H))
    buildings = Image.new("RGBA", (W, H))
    props = Image.new("RGBA", (W, H))
    tree_front = Image.new("RGBA", (W, H))
    overhead = Image.new("RGBA", (W, H))
    placements: list[dict] = []

    def place(layer, category, name, x, y, *, flip=False, alpha=1.0, source=None, zone=None):
        im = load(source) if source else asset(category, name)
        if alpha != 1.0: im = alpha_scaled(im, alpha)
        box = bottom_paste(layer, im, x, y, flip)
        placements.append({"asset": name, "category": category, "source": str(source) if source else f"environment_asset_v4/B_{category}/standardized/{name}.png", "anchor": [x, y], "bbox": list(box), "flip_x": flip, "zone": zone})

    def place_tree(rel, name, x, y, *, flip=False, zone="", front=False):
        target = tree_front if front else tree_back
        place(target, "tree_v5", name, x, y, flip=flip, source=V5 / "B_trees" / rel, zone=zone)

    # Building contact shadows before buildings.
    for x, y, w in [(900, 430, 352), (1180, 670, 352), (1500, 710, 382), (1790, 730, 320), (1160, 910, 320), (1450, 950, 352), (1730, 980, 352), (390, 760, 360), (610, 440, 300)]:
        add_building_contact(buildings, x, y, w)

    # Back trees create depth behind building silhouettes.
    for rel, name, x, y, flip, zone in [
        ("landscape/ginkgo.png", "ginkgo", 610, 315, False, "civic_landscape"),
        ("landscape/red_maple.png", "red_maple", 1150, 300, True, "civic_landscape"),
        ("landscape/white_birch.png", "white_birch", 1320, 315, False, "civic_landscape"),
        ("landscape/chinese_parasol.png", "chinese_parasol", 1770, 330, True, "civic_landscape"),
        ("landscape/oak.png", "oak", 2150, 390, False, "mountain_wild_edge"),
        ("fruit/orange/ripe.png", "orange", 90, 305, False, "warm_orchard_edge"),
        ("fruit/lemon/flowering.png", "lemon", 290, 290, True, "warm_orchard_edge"),
        ("fruit/mandarin/leafy.png", "mandarin", 480, 290, False, "warm_orchard_edge"),
        ("fruit/pear/leafy.png", "pear", 680, 280, True, "warm_orchard_edge"),
        ("landscape/magnolia.png", "magnolia", 120, 550, False, "residential_courtyard"),
        ("landscape/osmanthus.png", "osmanthus", 660, 555, True, "residential_courtyard"),
    ]:
        place_tree(rel, name, x, y, flip=flip, zone=zone)

    # Actual V3 buildings and the three small formal additions.
    building_files = {
        "town_hall": V3 / "town_hall.png",
        "restaurant_bakery": V3 / "restaurant_bakery.png",
        "tailor_shop": V3 / "tailor_shop.png",
        "greenhouse_flower_shop": V3 / "greenhouse_flower_shop.png",
        "pottery_workshop": V3 / "pottery_workshop.png",
        "carpentry_workshop": V3 / "carpentry_workshop.png",
        "player_residence": ROOT / "outputs" / "initial_town_slice_v1" / "assets" / "buildings" / "player_residence.png",
        "grocery_store": new_assets["grocery_store"],
        "resident_house": new_assets["resident_house"],
    }
    building_positions = [
        ("town_hall", 900, 430, "central_plaza", [900, 475]),
        ("resident_house", 610, 440, "ordinary_residential", [610, 490]),
        ("restaurant_bakery", 1180, 670, "commercial_street", [1180, 700]),
        ("grocery_store", 1500, 710, "commercial_street", [1500, 745]),
        ("tailor_shop", 1790, 730, "commercial_street", [1790, 770]),
        ("greenhouse_flower_shop", 1160, 910, "workshop_courtyard", [1160, 850]),
        ("pottery_workshop", 1450, 950, "workshop_courtyard", [1450, 890]),
        ("carpentry_workshop", 1730, 980, "workshop_courtyard", [1730, 910]),
        ("player_residence", 390, 760, "player_home", [430, 830]),
    ]
    for name, x, y, zone, entrance in building_positions:
        im = load(building_files[name])
        box = bottom_paste(buildings, im, x, y)
        placements.append({"asset": name, "category": "building", "source": str(building_files[name]), "anchor": [x, y], "bbox": list(box), "entrance": entrance, "zone": zone})

    # Residential yard: garden beds, chicken coop, private flower garden, leisure nook, and a real gate route.
    d = ImageDraw.Draw(props)
    place(props, "facilities", "fence_gate", 430, 920)
    for x in (190, 340, 520, 640):
        place(props, "facilities", "fence_straight", x, 935, flip=x > 400)
    for x in (180, 340, 560, 650):
        place(props, "facilities", "fence_straight", x, 625, flip=x < 350)
    place(props, "facilities", "fence_straight", 120, 760, flip=True)
    place(props, "facilities", "fence_straight", 700, 760, flip=False)
    # Garden beds are actual V4 cottage flowerbed assets used as cultivated plots.
    for x, y, flip in [(210, 760, False), (355, 770, True), (505, 755, False)]:
        place(props, "facilities", "flowerbed_cottage", x, y, flip=flip)
    place(props, "vegetation", "grass_ornamental", 570, 700, alpha=.85)
    place(props, "facilities", "bench_wood", 270, 875, flip=True)
    place(props, "facilities", "pergola_vine", 545, 850)
    place(props, "building_extra", "chicken_coop", 585, 910, source=new_assets["chicken_coop"])

    # Civic plaza and small rest nodes break the commercial street into courtyards.
    place(props, "facilities", "fountain_round", 900, 600)
    place(props, "facilities", "flowerbed_formal", 760, 610)
    place(props, "facilities", "flowerbed_formal", 1040, 610, flip=True)
    place(props, "facilities", "bench_wood", 680, 550, flip=True)
    place(props, "facilities", "bench_wood", 1120, 550)
    for x in (700, 1080, 1260, 1640, 1860): place(props, "facilities", "lamp_village", x, 640 if x < 1200 else 700)
    place(props, "facilities", "gazebo_timber", 1000, 830)
    place(props, "facilities", "flowerbed_cottage", 1050, 825)
    place(props, "facilities", "flowerbed_cottage", 1280, 850, flip=True)

    # Bridges physically sit over the water after banks, but before foreground vegetation.
    place(props, "facilities", "bridge_stone", 1450, 1190)
    place(props, "facilities", "bridge_wood", 2020, 930, flip=True)
    place(props, "facilities", "platform_small", 2140, 770)
    place(props, "facilities", "railing_stonewood", 2070, 930)

    # Riverwalk edge and mountain transition props.
    for name, x, y, flip in [
        ("bench_wood", 1690, 790, False), ("lamp_village", 1760, 820, True),
        ("railing_stonewood", 1880, 880, False),
    ]:
        place(props, "facilities", name, x, y, flip=flip)
    for name, x, y, flip in [
        ("rock_mossy", 1550, 1120, False), ("rock_cluster", 1830, 1040, True),
        ("rock_broad_warm", 520, 1300, False), ("flowers_lupine", 710, 1310, False),
        ("grass_ornamental", 980, 1320, True),
    ]:
        place(props, "vegetation", name, x, y, flip=flip)

    # V5 trees placed with explicit separation from entrances and each other.
    for rel, name, x, y, flip, zone, front in [
        ("fruit/cherry/flowering.png", "cherry_flowering", 230, 600, False, "residential_courtyard", False),
        ("fruit/peach/ripe.png", "peach_ripe", 560, 610, True, "residential_courtyard", False),
        ("fruit/persimmon/leafy.png", "persimmon_leafy", 720, 760, False, "residential_courtyard", True),
        ("landscape/weeping_willow.png", "weeping_willow_west", 1320, 1110, False, "wet_riverbank", True),
        ("landscape/weeping_willow.png", "weeping_willow_east", 1810, 1080, True, "wet_riverbank", True),
        ("nut/chestnut.png", "chestnut", 290, 1210, False, "mountain_wild_edge", False),
        ("nut/walnut.png", "walnut", 570, 1240, True, "mountain_wild_edge", False),
        ("landscape/oak.png", "oak_wild", 2050, 1160, True, "mountain_wild_edge", False),
        ("fruit/fig/ripe.png", "fig_specialty", 2130, 530, False, "reserved_specialty_courtyard", False),
        ("fruit/pomegranate/ripe.png", "pomegranate_specialty", 2180, 650, True, "reserved_specialty_courtyard", False),
        ("fruit/olive/ripe.png", "olive_specialty", 2240, 760, False, "reserved_specialty_courtyard", False),
    ]:
        place_tree(rel, name, x, y, flip=flip, zone=zone, front=front)

    # Player scale reference on the plaza loop.
    sheet = load(CHARACTER)
    player = sheet.crop((0, 0, 48, 64))
    player_path = OUT / "assets" / "player_48x64.png"
    player.save(player_path)
    bottom_paste(props, player, 950, 695)
    placements.append({"asset": "player_48x64", "category": "character", "anchor": [950, 695], "bbox": [926, 632, 974, 696], "zone": "central_plaza"})

    # A few canopy pieces sit in a separate layer to document dynamic occlusion.
    for rel, name, x, y, flip in [("landscape/oak.png", "oak_foreground", 40, 980, False), ("landscape/conifer.png", "", 2240, 1200, True)]:
        if name:
            place(tree_front, "tree_v5", name, x, y, flip=flip, source=V5 / "B_trees" / rel, zone="map_edge")

    # Save layer handoff files.
    layer_files = [
        ("01_ground.png", ground), ("02_elevation_and_cliffs.png", elevation), ("03_water.png", water),
        ("04_riverbanks.png", banks), ("05_continuous_paths.png", paths), ("06_buildings.png", buildings),
        ("07_props_and_bridges.png", props), ("08_trees_behind.png", tree_back),
        ("09_trees_front.png", tree_front), ("10_overhead.png", overhead),
    ]
    for name, layer in layer_files:
        layer.save(OUT / "layers" / name) if (OUT / "layers").exists() else None
    (OUT / "layers").mkdir(exist_ok=True)
    for name, layer in layer_files:
        layer.save(OUT / "layers" / name)

    full = Image.new("RGBA", (W, H))
    for _, layer in layer_files:
        full.alpha_composite(layer)
    full.convert("RGB").save(OUT / "A_initial_town_slice_v4_full_2304x1536.png", quality=96)

    crops = {
        "B_viewport_central_plaza.png": (560, 300),
        "B_viewport_commercial_street.png": (1050, 480),
        "B_viewport_player_home.png": (60, 520),
        "B_viewport_workshop_courtyard.png": (1000, 700),
        "B_viewport_bridge_riverwalk.png": (1120, 900),
        "B_viewport_waterfall_upper_terrace.png": (1536, 80),
    }
    (OUT / "viewports").mkdir(exist_ok=True)
    for name, (x, y) in crops.items():
        full.crop((x, y, x + 768, y + 512)).convert("RGB").save(OUT / "viewports" / name)

    manifest = {
        "pack": "山野食记 初始小镇正式拼接 V4",
        "status": "assembled_from_independent_assets",
        "map_size": [W, H], "tile_base": [32, 32], "logical_viewport": [768, 512],
        "source_policy": "V3 buildings + V4 environment + V5 trees + three required residential/town additions; no whole-scene background",
        "elevation_levels": {
            "upper_terrace": {"bounds": [0, 0, 2304, 420], "level": 2, "connectors": ["stairs_cliff_wide_at_790_435"]},
            "town_terrace": {"bounds": [0, 360, 2304, 1040], "level": 1, "connectors": ["stairs_rustic_at_1020_1020", "stairs_rustic_at_620_1120"]},
            "lower_valley": {"bounds": [0, 1000, 2304, 1536], "level": 0, "connectors": ["stone_bridge", "wild_path"]},
        },
        "river": {
            "centerline": [(1990, 430), (2010, 600), (1980, 760), (1930, 900), (1810, 1040), (1600, 1130), (1370, 1180), (1120, 1200), (880, 1270), (650, 1400), (460, 1536)],
            "width_px": 236,
            "source_pool": [1980, 210],
            "waterfall_sequence": ["waterfall_lip", "waterfall_body", "waterfall_base"],
            "bridge_crossings": [
                {"id": "main_stone_bridge", "asset": "bridge_stone", "anchor": [1450, 1190], "connects": ["town_terrace", "south_wild_bank"]},
                {"id": "east_wood_bridge", "asset": "bridge_wood", "anchor": [2020, 930], "connects": ["west_riverwalk", "east_overlook_bank"]},
            ],
            "no_unbridged_crossings": True,
        },
        "roads": {
            "central_plaza_loop": [[650, 430], [760, 360], [1080, 360], [1190, 440], [1170, 610], [1070, 690], [760, 670], [620, 560]],
            "main_to_stone_bridge": [[900, 720], [1020, 790], [1180, 900], [1320, 1000], [1420, 1110], [1510, 1200], [1600, 1290], [1700, 1360]],
            "residential_loop": [[700, 570], [590, 610], [510, 690], [430, 760], [430, 850], [560, 900], [690, 850]],
            "commercial_zigzag": [[1070, 545], [1190, 560], [1310, 620], [1460, 600], [1600, 660], [1760, 620], [1880, 700]],
            "workshop_courtyard": [[1150, 760], [1270, 790], [1400, 840], [1570, 850], [1730, 800]],
            "river_promenade": [[1680, 700], [1770, 760], [1860, 830], [1930, 900], [2020, 930]],
            "wild_after_bridge": [[1600, 1290], [1450, 1360], [1280, 1420], [1060, 1480], [820, 1520]],
            "road_rule": "all water crossings use one of two bridges; no path is drawn directly across the river mask",
        },
        "buildings": {
            "town_hall": {"anchor": [900, 430], "entrance": [900, 475], "zone": "central_plaza"},
            "resident_house": {"anchor": [610, 440], "entrance": [610, 490], "zone": "ordinary_residential"},
            "player_residence": {"anchor": [390, 760], "entrance": [430, 830], "yard": [120, 620, 700, 940], "zone": "player_home"},
            "restaurant_bakery": {"anchor": [1180, 670], "entrance": [1180, 700], "zone": "commercial_street"},
            "grocery_store": {"anchor": [1500, 710], "entrance": [1500, 745], "zone": "commercial_street"},
            "tailor_shop": {"anchor": [1790, 730], "entrance": [1790, 770], "zone": "commercial_street"},
            "greenhouse_flower_shop": {"anchor": [1160, 910], "entrance": [1160, 850], "zone": "workshop_courtyard"},
            "pottery_workshop": {"anchor": [1450, 950], "entrance": [1450, 890], "zone": "workshop_courtyard"},
            "carpentry_workshop": {"anchor": [1730, 980], "entrance": [1730, 910], "zone": "workshop_courtyard"},
        },
        "residential_yard": {
            "vegetable_beds": [[210, 760], [355, 770], [505, 755]],
            "chicken_coop": {"asset": "chicken_coop", "anchor": [585, 910], "connected_to": "residential_loop"},
            "private_garden": ["cherry_flowering", "peach_ripe", "flowerbed_cottage", "pergola_vine"],
            "leisure": ["bench_wood", "pergola_vine"],
        },
        "tree_distribution": {
            "residential_courtyard": ["magnolia", "osmanthus", "cherry", "peach", "persimmon"],
            "civic_landscape": ["ginkgo", "red_maple", "white_birch", "chinese_parasol", "oak"],
            "warm_orchard_edge": ["orange", "lemon", "mandarin", "pear", "peach", "cherry"],
            "wet_riverbank": ["weeping_willow"],
            "mountain_wild_edge": ["chestnut", "walnut", "oak"],
            "reserved_specialty_courtyard": ["fig", "olive", "pomegranate"],
        },
        "placements": placements,
    }
    (OUT / "map_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "README.md").write_text("# 初始小镇正式拼接 V4\n\n本版本按 V3 空间规划修正道路、河流、桥梁、高差、建筑入口、住宅庭院与功能分区，并由独立 V3/V4/V5 资产确定性拼接。\n", encoding="utf-8")
    zip_base = ROOT / "outputs" / "山野食记-初始小镇正式拼接-v4"
    if zip_base.with_suffix(".zip").exists(): zip_base.with_suffix(".zip").unlink()
    shutil.make_archive(str(zip_base), "zip", OUT)
    print(OUT)
    print("placements", len(placements))


if __name__ == "__main__":
    main()
