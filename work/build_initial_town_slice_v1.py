from __future__ import annotations

import json
import os
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps


ROOT = Path(__file__).resolve().parents[1]
BUILD_VERSION = os.environ.get("TOWN_SLICE_VERSION", "v1")
OUT = ROOT / "outputs" / f"initial_town_slice_{BUILD_VERSION}"
V3 = ROOT / "outputs" / "architecture_reference_v3" / "B_standardized"
V4 = ROOT / "outputs" / "environment_asset_v4"
V5 = ROOT / "outputs" / "tree_asset_v5"
CHARACTER = ROOT / "outputs" / "asset_test_v1" / "B_assets" / "characters" / "preview_field_composite_6x4.png"
HOUSE_SOURCE = ROOT / "outputs" / "initial_town_slice_v1" / "source" / "player_residence_generated.png"

W, H = 1792, 1152
TILE = 32
RNG = random.Random(4112026)


def load(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def asset(category: str, name: str) -> Image.Image:
    return load(V4 / f"B_{category}" / "standardized" / f"{name}.png")


def bottom_paste(layer: Image.Image, im: Image.Image, x: int, y: int, flip: bool = False) -> tuple[int, int, int, int]:
    if flip:
        im = ImageOps.mirror(im)
    px, py = round(x - im.width / 2), round(y - im.height + 1)
    layer.alpha_composite(im, (px, py))
    return (px, py, px + im.width, py + im.height)


def alpha_scaled(im: Image.Image, value: float) -> Image.Image:
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda a: round(a * value)))
    return im


def standardize_house() -> Path:
    src = load(HOUSE_SOURCE)
    bbox = src.getchannel("A").getbbox()
    if bbox:
        src = src.crop(bbox)
    target = (416, 336)
    margin = 3
    scale = min((target[0] - margin * 2) / src.width, (target[1] - margin * 2) / src.height)
    src = src.resize((round(src.width * scale), round(src.height * scale)), Image.Resampling.LANCZOS)
    # Keep pixel-art edges crisp and remove weak alpha fringe.
    src.putalpha(src.getchannel("A").point(lambda a: 0 if a < 24 else 255))
    canvas = Image.new("RGBA", target)
    canvas.alpha_composite(src, ((target[0] - src.width) // 2, target[1] - margin - src.height))
    path = OUT / "assets" / "buildings" / "player_residence.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)
    return path


def make_ground() -> Image.Image:
    ground = Image.new("RGBA", (W, H))
    tiles = [load(V4 / "B_terrain" / "grass_tiles_32" / f"grass_tile_{i:02d}.png") for i in range(1, 5)]
    # Broad coherent clusters avoid a checkerboard appearance.
    for ty in range(0, H, TILE):
        for tx in range(0, W, TILE):
            cell = ((tx // 128) * 3 + (ty // 128) * 5 + RNG.randrange(3)) % 4
            ground.alpha_composite(tiles[cell], (tx, ty))
    # Low-contrast irregular vegetation overlays: sparse enough to preserve walking readability.
    variants = ["grass_sparse", "grass_clover", "grass_irregular_patch", "grass_whiteflowers"]
    reserved = [(500, 240, 1120, 680), (1040, 300, 1770, 720), (100, 300, 570, 720)]
    for _ in range(84):
        x, y = RNG.randrange(30, W - 30), RNG.randrange(90, H - 20)
        if any(l < x < r and t < y < b for l, t, r, b in reserved) and RNG.random() < .7:
            continue
        im = alpha_scaled(asset("terrain", RNG.choice(variants)), RNG.uniform(.16, .34))
        bottom_paste(ground, im, x, y, RNG.random() < .5)
    return ground


def shadow(layer: Image.Image, cx: int, y: int, width: int, depth: int = 30, opacity: int = 80):
    pad = 18
    mask = Image.new("L", (width + pad * 2, depth + pad * 2))
    d = ImageDraw.Draw(mask)
    d.ellipse((pad, pad // 2, width + pad, depth + pad // 2), fill=opacity)
    mask = mask.filter(ImageFilter.GaussianBlur(9))
    rgba = Image.new("RGBA", mask.size, (46, 63, 31, 0))
    rgba.putalpha(mask)
    layer.alpha_composite(rgba, (cx - rgba.width // 2, y - depth // 2))


def main() -> None:
    if OUT.exists() and BUILD_VERSION != "v1":
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "layers").mkdir(exist_ok=True)
    (OUT / "viewports").mkdir(exist_ok=True)
    house_path = standardize_house()

    ground = make_ground()
    terrain = Image.new("RGBA", (W, H))
    tree_back = Image.new("RGBA", (W, H))
    buildings = Image.new("RGBA", (W, H))
    props = Image.new("RGBA", (W, H))
    overhead = Image.new("RGBA", (W, H))
    placements: list[dict] = []

    def place(layer: Image.Image, category: str, name: str, x: int, y: int, *, flip=False, alpha=1.0, source=None):
        im = load(source) if source else asset(category, name)
        if alpha != 1.0:
            im = alpha_scaled(im, alpha)
        box = bottom_paste(layer, im, x, y, flip)
        placements.append({"asset": name, "category": category, "anchor": [x, y], "bbox": list(box), "flip_x": flip})

    def place_v5_tree(relative_file: str, tree_id: str, x: int, y: int, *, flip=False, zone: str, layer=None):
        target = props if layer is None else layer
        im = load(V5 / relative_file)
        box = bottom_paste(target, im, x, y, flip)
        placements.append({
            "asset": tree_id, "category": "tree_v5", "source": f"tree_asset_v5/{relative_file}",
            "anchor": [x, y], "bbox": list(box), "flip_x": flip, "distribution_zone": zone,
        })

    # --- River: an actual V4-water-derived underlay prevents transparent river sprites from
    # exposing grass at their irregular edges; the visible surface still comes from placed assets.
    water_y = 846
    river_texture = Image.new("RGBA", (W, H))
    calm_src = asset("water_cliff", "water_calm")
    flow_src = asset("water_cliff", "water_flow")
    calm_tile = calm_src.crop((48, 32, 144, 104))
    # Mirrored 2×2 blocks share exact edge pixels, retaining the asset's painted texture
    # without the hard seams produced by unrelated adjacent crops.
    water_meta = Image.new("RGBA", (192, 144))
    water_meta.alpha_composite(calm_tile, (0, 0))
    water_meta.alpha_composite(ImageOps.mirror(calm_tile), (96, 0))
    water_meta.alpha_composite(ImageOps.flip(calm_tile), (0, 72))
    water_meta.alpha_composite(ImageOps.flip(ImageOps.mirror(calm_tile)), (96, 72))
    for ty in range(792, H, 72):
        for tx in range(0, W, 96):
            mx, my = (tx // 96) % 2 * 96, (ty // 72) % 2 * 72
            tile = water_meta.crop((mx, my, mx + 96, my + 72))
            river_texture.alpha_composite(tile, (tx, ty))
    river_mask = Image.new("L", (W, H))
    ImageDraw.Draw(river_mask).polygon([
        (0, 846), (140, 830), (300, 850), (460, 824), (600, 842),
        (770, 832), (900, 800), (1020, 826), (1140, 800), (1280, 826),
        (1400, 800), (1530, 820), (1792, 792), (1792, 1152), (0, 1152),
    ], fill=255)
    river_texture.putalpha(Image.composite(river_texture.getchannel("A"), Image.new("L", (W, H)), river_mask))
    terrain.alpha_composite(river_texture)
    for row, y in enumerate(range(936, H + 80, 116)):
        for col, x in enumerate(range(700 - (row % 2) * 88, W + 160, 176)):
            if (row + col) % 3:
                continue
            name = "water_flow" if (row * 7 + col) % 2 else "water_calm"
            place(terrain, "water_cliff", name, x, y, flip=(row + col) % 2 == 1, alpha=.18)
    bank_names = ["bank_natural_straight", "bank_rock_straight", "bank_natural_outer", "bank_rock_curve"]
    for i, x in enumerate(range(690, W + 100, 156)):
        place(terrain, "water_cliff", bank_names[i % len(bank_names)], x, water_y + (10 if i % 2 else 0), flip=i % 3 == 0)
    place(terrain, "water_cliff", "waterfall_lip", 1665, 872)
    place(terrain, "water_cliff", "waterfall_body", 1665, 1035)
    place(terrain, "water_cliff", "waterfall_base", 1665, 1130)

    # --- Wild entrance plateau and height change in the southwest.
    for i, x in enumerate(range(40, 690, 152)):
        place(terrain, "water_cliff", "cliff_straight" if i not in (0, 4) else "cliff_end", x + 60, 856, flip=i == 4)
    place(terrain, "water_cliff", "stairs_rustic", 520, 872)
    place(terrain, "water_cliff", "earth_ledge", 280, 770)

    # --- Central plaza, broad stone approach and commercial street.
    for y in (452, 556, 660):
        for x in (650, 758, 866, 974, 1082):
            place(terrain, "terrain", "stone_plaza", x, y, flip=(x + y) % 216 == 0)
    for x in range(1110, 1740, 104):
        place(terrain, "terrain", "stone_horizontal", x, 642, flip=(x // 104) % 2 == 0)
    for y in range(690, 910, 96):
        place(terrain, "terrain", "stone_vertical", 860, y)
    place(terrain, "terrain", "stone_to_grass", 620, 642, flip=True)
    place(terrain, "terrain", "stone_to_grass", 1105, 642)

    # --- Home-to-plaza dirt walk: curves, uneven width, branch and edge intrusion.
    for x, y, n, f in [
        (390, 650, "dirt_vertical", False), (420, 600, "dirt_curve", False),
        (485, 610, "dirt_horizontal", False), (565, 620, "dirt_horizontal", True),
        (635, 625, "dirt_t", False), (660, 705, "dirt_vertical", True),
        (657, 790, "dirt_curve", True), (590, 805, "dirt_horizontal", False),
    ]:
        place(terrain, "terrain", n, x, y, flip=f)
    for x, y, f in [(335, 692, False), (515, 650, True), (620, 735, False), (735, 692, True)]:
        place(terrain, "terrain", "edge_grass_dirt_inner", x, y, flip=f, alpha=.9)
    place(terrain, "terrain", "stepping_stones", 455, 748, flip=True)

    # --- Foundation contact treatment before the buildings.
    contact = Image.new("RGBA", (W, H))
    for cx, y, width in [(862, 392, 330), (1260, 548, 340), (1580, 568, 320), (310, 600, 340)]:
        shadow(contact, cx, y - 5, width, 34, 92)
        place(contact, "terrain", "stone_to_grass", cx - width // 4, y + 8, flip=False, alpha=.82)
        place(contact, "terrain", "mixed_soil_grass", cx + width // 4, y + 8, flip=True, alpha=.72)
    terrain.alpha_composite(contact)

    # --- Buildings (V3 only, plus the new V3-standard residence).
    def bld(name: str, x: int, y: int, path: Path):
        im = load(path)
        box = bottom_paste(buildings, im, x, y)
        placements.append({"asset": name, "category": "building_v3", "anchor": [x, y], "bbox": list(box), "flip_x": False})

    bld("town_hall", 862, 408, V3 / "town_hall.png")
    bld("restaurant_bakery", 1250, 555, V3 / "restaurant_bakery.png")
    bld("tailor_shop", 1580, 575, V3 / "tailor_shop.png")
    bld("player_residence", 305, 610, house_path)

    # --- Public-space furniture, home garden and river facilities.
    for x in (682, 1040):
        place(props, "facilities", "lamp_village", x, 596)
    place(props, "facilities", "fountain_round", 862, 610)
    place(props, "facilities", "bench_wood", 690, 677, flip=True)
    place(props, "facilities", "bench_wood", 1035, 677)
    place(props, "facilities", "flowerbed_formal", 735, 655)
    place(props, "facilities", "flowerbed_formal", 990, 655, flip=True)
    place(props, "facilities", "pergola_vine", 505, 520)
    place(props, "facilities", "fence_gate", 305, 690)
    for x in (145, 465):
        place(props, "facilities", "fence_straight", x, 682, flip=x > 300)
    place(props, "facilities", "bridge_stone", 860, 1000)
    place(props, "facilities", "platform_small", 1260, 1005)
    place(props, "facilities", "railing_stonewood", 1450, 860)
    place(props, "facilities", "gazebo_timber", 1515, 820)

    # --- V5 tree distribution. Species follow zone ecology and town use rather than random mixing.
    # Residential / courtyard: flowering and fragrant trees, plus a few household fruit trees.
    for rel, tree_id, x, y, flip in [
        ("B_trees/landscape/magnolia.png", "magnolia", 82, 500, False),
        ("B_trees/landscape/osmanthus.png", "osmanthus", 515, 390, True),
        ("B_trees/fruit/cherry/flowering.png", "cherry_flowering", 495, 785, False),
        ("B_trees/fruit/peach/ripe.png", "peach_ripe", 150, 735, True),
        ("B_trees/fruit/persimmon/leafy.png", "persimmon_leafy", 360, 810, False),
    ]:
        back = y < 610
        place_v5_tree(rel, tree_id, x, y, flip=flip, zone="residential_courtyard", layer=tree_back if back else None)

    # Plaza / civic landscape: strong silhouettes used as landmarks; kept clear of main entrances.
    for rel, tree_id, x, y, flip in [
        ("B_trees/landscape/ginkgo.png", "ginkgo", 520, 300, False),
        ("B_trees/landscape/red_maple.png", "red_maple", 1135, 292, True),
        ("B_trees/landscape/white_birch.png", "white_birch", 655, 250, False),
        ("B_trees/landscape/chinese_parasol.png", "chinese_parasol", 1080, 250, True),
        ("B_trees/landscape/oak.png", "oak_civic", 1740, 365, False),
    ]:
        place_v5_tree(rel, tree_id, x, y, flip=flip, zone="civic_landscape", layer=tree_back)

    # Warm orchard edge: compact demonstration strip at the quieter west boundary.
    for rel, tree_id, x, y, flip in [
        ("B_trees/fruit/orange/ripe.png", "orange_ripe", 95, 250, False),
        ("B_trees/fruit/lemon/flowering.png", "lemon_flowering", 285, 235, True),
        ("B_trees/fruit/pear/leafy.png", "pear_leafy", 500, 225, True),
    ]:
        place_v5_tree(rel, tree_id, x, y, flip=flip, zone="warm_orchard_edge", layer=tree_back)

    # Wet riverbank: willows are limited to water contact and do not appear in dry civic areas.
    for rel, tree_id, x, y, flip in [
        ("B_trees/landscape/weeping_willow.png", "weeping_willow_west", 610, 875, False),
        ("B_trees/landscape/weeping_willow.png", "weeping_willow_east", 1370, 860, True),
    ]:
        place_v5_tree(rel, tree_id, x, y, flip=flip, zone="wet_riverbank")

    # Mountain / wild boundary: nut trees and oak mark the transition out of town.
    for rel, tree_id, x, y, flip in [
        ("B_trees/nut/chestnut.png", "chestnut", 72, 840, False),
        ("B_trees/nut/walnut.png", "walnut", 310, 855, True),
        ("B_trees/landscape/oak.png", "oak_wild", 1735, 850, True),
    ]:
        place_v5_tree(rel, tree_id, x, y, flip=flip, zone="mountain_wild_edge")
    for name, x, y, flip in [
        ("shrub_hydrangea", 1070, 625, False), ("shrub_round", 1120, 640, True),
        ("shrub_airy", 470, 690, False), ("shrub_herb", 385, 735, True),
        ("shrub_round", 1350, 830, False), ("shrub_hydrangea", 1560, 850, True),
    ]:
        place(props, "vegetation", name, x, y, flip=flip)
    for name, x, y, flip in [
        ("flowers_white", 570, 715, False), ("flowers_lupine", 610, 830, False),
        ("flowers_yellow", 1140, 745, True), ("flowers_pink_mixed", 1450, 735, False),
        ("grass_ornamental", 760, 860, False), ("rock_mossy", 710, 875, False),
        ("rock_cluster", 1160, 855, True), ("rock_broad_warm", 1590, 900, False),
        ("rock_pebbles", 990, 790, True),
    ]:
        place(props, "vegetation", name, x, y, flip=flip)

    # Player scale test at the plaza approach, exactly one 48×64 frame.
    sheet = load(CHARACTER)
    player = sheet.crop((0, 0, 48, 64))
    player_path = OUT / "assets" / "player_48x64.png"
    player.save(player_path)
    shadow(props, 860, 744, 34, 11, 66)
    bottom_paste(props, player, 860, 749)
    placements.append({"asset": "player_48x64", "category": "character", "anchor": [860, 749], "bbox": [836, 686, 884, 750], "flip_x": False})

    # Foreground crowns test dynamic y-based occlusion without globally hiding the player.
    # Edge trees are already represented by V5 specimens; no V4 legacy tree is mixed into the map.

    ground.save(OUT / "layers" / "01_ground.png")
    terrain.save(OUT / "layers" / "02_terrain_water_paths.png")
    tree_back.save(OUT / "layers" / "03_trees_behind_buildings.png")
    buildings.save(OUT / "layers" / "04_buildings.png")
    props.save(OUT / "layers" / "05_props_front_trees_character.png")
    overhead.save(OUT / "layers" / "06_overhead.png")

    full = Image.new("RGBA", (W, H))
    for layer in (ground, terrain, tree_back, buildings, props, overhead):
        full.alpha_composite(layer)
    full.convert("RGB").save(OUT / f"A_initial_town_slice_{BUILD_VERSION}_full_1792x1152.png", quality=96)

    # Four genuine 768×512 gameplay camera crops from the same assembled map.
    crops = {
        "B_viewport_central_plaza.png": (478, 170),
        "B_viewport_commercial_street.png": (1024, 250),
        "B_viewport_player_home.png": (0, 230),
        "B_viewport_wild_river.png": (450, 640),
    }
    for name, (x, y) in crops.items():
        full.crop((x, y, x + 768, y + 512)).convert("RGB").save(OUT / "viewports" / name)

    # Collision/navigation handoff is intentionally metadata only; no engine selection.
    manifest = {
        "pack": f"山野食记 初始小镇连续切片 {BUILD_VERSION.upper()}",
        "logical_viewport": [768, 512],
        "map_size": [W, H],
        "tile_base": [32, 32],
        "source_policy": "V3 buildings + V4 environment + V5 trees; independent assets only; no generated whole-scene background",
        "zones": {
            "central_plaza_town_hall": [500, 120, 1120, 720],
            "commercial_street": [1080, 260, 1792, 750],
            "player_home": [0, 220, 620, 760],
            "wild_entrance_riverbank": [0, 700, 1792, 1152],
        },
        "camera_crops": {k: [x, y, 768, 512] for k, (x, y) in crops.items()},
        "walkable_spine": [[305, 690], [500, 625], [650, 625], [862, 690], [1100, 642], [1580, 642], [862, 900], [860, 1000]],
        "building_footprints": {
            "town_hall": [680, 330, 1044, 412],
            "restaurant_bakery": [1075, 485, 1425, 558],
            "tailor_shop": [1410, 505, 1750, 578],
            "player_residence": [125, 530, 485, 613],
        },
        "placements": placements,
    }
    (OUT / "map_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    distribution_rules = {
        "version": BUILD_VERSION.upper(),
        "asset_library": "V5 tree_asset_v5",
        "general": {
            "minimum_path_clearance_px": 48,
            "minimum_main_entrance_clearance_px": 96,
            "placement_anchor": "bottom-center",
            "collision": "use V5 trunk_collision only; canopy remains non-colliding",
            "occlusion": "dynamic y-sort using bottom anchor; canopy_occlusion may cover characters behind trunk",
            "state_policy": "settlement trees may use leafy/flowering/ripe state by location; no runtime season logic in this build",
        },
        "zones": {
            "residential_courtyard": {"species": ["magnolia", "osmanthus", "cherry", "peach", "persimmon"], "density": "medium", "pattern": "small clusters and single courtyard accents"},
            "civic_landscape": {"species": ["ginkgo", "red_maple", "white_birch", "chinese_parasol", "oak"], "density": "low-medium", "pattern": "landmark singles, symmetric only near formal plaza edges"},
            "warm_orchard_edge": {"species": ["orange", "lemon", "mandarin", "pear", "peach", "cherry"], "density": "medium-high", "pattern": "loose rows with irregular spacing"},
            "wet_riverbank": {"species": ["weeping_willow"], "density": "low", "pattern": "isolated water-contact accents"},
            "mountain_wild_edge": {"species": ["chestnut", "walnut", "oak"], "density": "medium", "pattern": "asymmetric clusters at transition boundary"},
            "reserved_later_regions": {"species": ["fig", "olive", "pomegranate"], "density": "not placed in current slice", "pattern": "specialty courtyards or later climates"},
        },
    }
    (OUT / "tree_distribution_rules.json").write_text(json.dumps(distribution_rules, ensure_ascii=False, indent=2), encoding="utf-8")

    zip_base = ROOT / "outputs" / f"山野食记-初始小镇连续切片-{BUILD_VERSION}"
    if zip_base.with_suffix(".zip").exists():
        zip_base.with_suffix(".zip").unlink()
    shutil.make_archive(str(zip_base), "zip", OUT)
    print(f"created {OUT}")
    print(f"placements: {len(placements)}")


if __name__ == "__main__":
    main()
