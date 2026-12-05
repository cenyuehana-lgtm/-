from __future__ import annotations

import json
import math
import random
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "work" / "source"
OUT = ROOT / "outputs" / "asset_test_v1"
ASSETS = OUT / "B_assets"

TILE = 32
FRAME_W, FRAME_H = 48, 64


def ensure_dirs() -> None:
    for folder in [
        ASSETS / "terrain" / "grass",
        ASSETS / "terrain" / "roads" / "dirt",
        ASSETS / "terrain" / "roads" / "stone",
        ASSETS / "terrain" / "water",
        ASSETS / "terrain" / "cliffs",
        ASSETS / "buildings",
        ASSETS / "buildings" / "components",
        ASSETS / "vegetation",
        ASSETS / "facilities",
        ASSETS / "characters" / "base_frames",
        ASSETS / "characters" / "outfit_cook_frames",
        ASSETS / "characters" / "outfit_field_frames",
    ]:
        folder.mkdir(parents=True, exist_ok=True)


def nearest_resize(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    return im.resize(size, Image.Resampling.NEAREST)


def clean_alpha(im: Image.Image, threshold: int = 128) -> Image.Image:
    im = im.convert("RGBA")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            px[x, y] = (r, g, b, 255 if a >= threshold else 0)
    return im


def keep_major_components(im: Image.Image, min_ratio: float = 0.06) -> Image.Image:
    """Remove detached glow/speck artifacts while preserving meaningful detached limbs/props."""
    im = im.convert("RGBA")
    alpha = im.getchannel("A")
    w, h = im.size
    seen = bytearray(w * h)
    components: list[list[tuple[int, int]]] = []
    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if seen[idx] or alpha.getpixel((x, y)) == 0:
                continue
            seen[idx] = 1
            q = deque([(x, y)])
            comp: list[tuple[int, int]] = []
            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not seen[ni] and alpha.getpixel((nx, ny)):
                            seen[ni] = 1
                            q.append((nx, ny))
            components.append(comp)
    if not components:
        return Image.new("RGBA", im.size)
    largest = max(len(c) for c in components)
    keep = [c for c in components if len(c) >= max(3, largest * min_ratio)]
    out = Image.new("RGBA", im.size)
    src, dst = im.load(), out.load()
    for comp in keep:
        for x, y in comp:
            dst[x, y] = src[x, y]
    return out


def trim(im: Image.Image, pad: int = 0) -> Image.Image:
    box = im.getchannel("A").getbbox()
    if not box:
        return Image.new("RGBA", (1, 1))
    l, t, r, b = box
    l = max(0, l - pad)
    t = max(0, t - pad)
    r = min(im.width, r + pad)
    b = min(im.height, b + pad)
    return im.crop((l, t, r, b))


def fit_sprite(im: Image.Image, max_size: tuple[int, int]) -> Image.Image:
    im = trim(keep_major_components(clean_alpha(im)), 1)
    scale = min(max_size[0] / im.width, max_size[1] / im.height)
    size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
    return nearest_resize(im, size)


def save_trimmed(im: Image.Image, path: Path, max_size: tuple[int, int] | None = None) -> Image.Image:
    im = trim(clean_alpha(im), 1)
    if max_size:
        scale = min(max_size[0] / im.width, max_size[1] / im.height)
        im = nearest_resize(im, (max(1, round(im.width * scale)), max(1, round(im.height * scale))))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return im


def grid_crop(im: Image.Image, cols: int, rows: int, col: int, row: int) -> Image.Image:
    x0 = round(col * im.width / cols)
    x1 = round((col + 1) * im.width / cols)
    y0 = round(row * im.height / rows)
    y1 = round((row + 1) * im.height / rows)
    return im.crop((x0, y0, x1, y1))


def rgba(hex_color: str, a: int = 255) -> tuple[int, int, int, int]:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4)) + (a,)


GRASS = {
    "base": rgba("85C44E"),
    "light": rgba("B5DE70"),
    "mid": rgba("69AD43"),
    "dark": rgba("43883A"),
    "yellow": rgba("D4E579"),
}
DIRT = {
    "base": rgba("D9A66C"),
    "light": rgba("F0CC91"),
    "mid": rgba("BE824F"),
    "dark": rgba("93643F"),
}
STONE = {
    "base": rgba("C9B9A9"),
    "light": rgba("E7D9C6"),
    "mid": rgba("A89594"),
    "dark": rgba("776F7E"),
}
WATER = {
    "base": rgba("3A9CD3"),
    "light": rgba("96DDF2"),
    "mid": rgba("217DB8"),
    "dark": rgba("17629D"),
    "foam": rgba("E6FAFF"),
}
CLIFF = {
    "base": rgba("8F7C79"),
    "light": rgba("C4AEA0"),
    "mid": rgba("705F69"),
    "dark": rgba("4D4A5C"),
    "moss": rgba("5C9B41"),
}


def grass_tile(seed: int, variant: int) -> Image.Image:
    rng = random.Random(seed)
    im = Image.new("RGBA", (TILE, TILE), GRASS["base"])
    d = ImageDraw.Draw(im)
    for _ in range(18 + variant * 2):
        x, y = rng.randrange(2, 30), rng.randrange(2, 30)
        color = rng.choice([GRASS["mid"], GRASS["light"], GRASS["yellow"], GRASS["dark"]])
        if rng.random() < 0.55:
            d.point((x, y), fill=color)
            d.point((x + 1, y - 1), fill=color)
        else:
            d.line((x, y + 1, x + 1, y - 1), fill=color, width=1)
            if rng.random() < 0.35:
                d.point((x - 1, y), fill=GRASS["dark"])
    if variant == 3:
        d.ellipse((8, 7, 10, 9), fill=rgba("FFF3C4"))
        d.point((9, 8), fill=rgba("E8B83E"))
    if variant == 4:
        for x, y in [(7, 22), (20, 9), (25, 25)]:
            d.line((x, y + 2, x + 1, y), fill=GRASS["dark"])
            d.point((x + 2, y + 1), fill=GRASS["light"])
    return im


def make_path_mask(connect: int, seed: int) -> Image.Image:
    # NESW bits: 1,2,4,8. Center plus arms yields straights, turns, T and cross pieces.
    rng = random.Random(seed)
    mask = Image.new("L", (TILE, TILE), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((4, 4, 27, 27), radius=7, fill=255)
    if connect & 1:
        d.rectangle((5, 0, 26, 13), fill=255)
    if connect & 2:
        d.rectangle((18, 5, 31, 26), fill=255)
    if connect & 4:
        d.rectangle((5, 18, 26, 31), fill=255)
    if connect & 8:
        d.rectangle((0, 5, 13, 26), fill=255)
    # irregular natural edge pixels
    for _ in range(18):
        x, y = rng.randrange(32), rng.randrange(32)
        if mask.getpixel((x, y)) and rng.random() < 0.55:
            mask.putpixel((x, y), 0)
        elif not mask.getpixel((x, y)):
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < 32 and 0 <= ny < 32 and mask.getpixel((nx, ny)):
                    mask.putpixel((x, y), 255)
                    break
    return mask


def dirt_path_tile(connect: int, seed: int) -> Image.Image:
    rng = random.Random(seed)
    mask = make_path_mask(connect, seed)
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    fill = Image.new("RGBA", (TILE, TILE), DIRT["base"])
    im.paste(fill, (0, 0), mask)
    d = ImageDraw.Draw(im)
    for _ in range(18):
        x, y = rng.randrange(32), rng.randrange(32)
        if mask.getpixel((x, y)):
            d.point((x, y), fill=rng.choice([DIRT["light"], DIRT["mid"], DIRT["dark"]]))
            if rng.random() < 0.3 and x < 31:
                d.point((x + 1, y), fill=DIRT["light"])
    return im


def stone_path_tile(connect: int, seed: int) -> Image.Image:
    rng = random.Random(seed)
    mask = make_path_mask(connect, seed)
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # base mortar
    base = Image.new("RGBA", (TILE, TILE), STONE["dark"])
    im.paste(base, (0, 0), mask)
    for y in range(-2, 34, 7):
        offset = 0 if (y // 7) % 2 == 0 else 4
        for x in range(-4 + offset, 36, 9):
            poly = [(x + 1, y + 1), (x + 8, y), (x + 9, y + 5), (x + 7, y + 7), (x, y + 6)]
            if any(0 <= px < 32 and 0 <= py < 32 and mask.getpixel((px, py)) for px, py in poly):
                col = rng.choice([STONE["base"], rgba("D5C8B8"), rgba("B7A8A1")])
                d.polygon(poly, fill=col)
                d.line(poly[:3], fill=STONE["light"], width=1)
    # restore transparent outside mask
    alpha = Image.new("L", (32, 32), 0)
    alpha.paste(mask)
    im.putalpha(alpha)
    return im


def water_tile(frame: int, variant: int = 0) -> Image.Image:
    im = Image.new("RGBA", (32, 32), WATER["base"])
    d = ImageDraw.Draw(im)
    shift = (frame * 3 + variant * 5) % 16
    for y in [5, 14, 23, 29]:
        x0 = (shift + y + variant * 3) % 18 - 5
        d.line((x0, y, x0 + 9, y), fill=WATER["light"], width=1)
        d.line((x0 + 12, y + 1, x0 + 19, y + 1), fill=WATER["mid"], width=1)
    d.line((2 + frame, 10, 8 + frame, 10), fill=WATER["dark"])
    d.point((26 - frame, 18), fill=WATER["light"])
    return im


def bank_tile(kind: str, side: str, rocky: bool = False) -> Image.Image:
    im = water_tile(0)
    d = ImageDraw.Draw(im)
    bank = STONE if rocky else DIRT
    grass = GRASS
    if side == "n":
        d.rectangle((0, 0, 31, 13), fill=grass["base"])
        edge_y = 13
        d.line((0, edge_y, 31, edge_y), fill=bank["dark"], width=2)
        for x in range(0, 32, 5):
            if rocky:
                d.ellipse((x, 10 + (x % 3), x + 6, 16 + (x % 3)), fill=bank["base"], outline=bank["dark"])
            else:
                d.line((x, 12, x + 2, 15), fill=bank["mid"], width=2)
    elif side == "s":
        d.rectangle((0, 18, 31, 31), fill=grass["base"])
        d.line((0, 18, 31, 18), fill=bank["dark"], width=2)
        for x in range(1, 32, 5):
            if rocky:
                d.ellipse((x, 15, x + 6, 21), fill=bank["base"], outline=bank["dark"])
            else:
                d.line((x, 16, x + 2, 20), fill=bank["mid"], width=2)
    elif side == "w":
        d.rectangle((0, 0, 13, 31), fill=grass["base"])
        d.line((13, 0, 13, 31), fill=bank["dark"], width=2)
    elif side == "e":
        d.rectangle((18, 0, 31, 31), fill=grass["base"])
        d.line((18, 0, 18, 31), fill=bank["dark"], width=2)
    return im


def waterfall_frame(frame: int) -> Image.Image:
    im = Image.new("RGBA", (32, 64), WATER["mid"])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 31, 7), fill=WATER["base"])
    for x in [3, 10, 18, 26]:
        offset = (frame * 4 + x) % 12
        d.line((x, -4 + offset, x, 50 + offset), fill=WATER["light"], width=2)
        if x + 2 < 32:
            d.line((x + 2, 3 + offset, x + 2, 42 + offset), fill=WATER["foam"], width=1)
    d.rectangle((0, 50, 31, 63), fill=WATER["base"])
    d.ellipse((-5, 48, 18, 63), fill=WATER["foam"])
    d.ellipse((10, 51, 37, 65), fill=WATER["light"])
    d.line((0, 61, 31, 61), fill=WATER["dark"])
    return im


def cliff_wall(variant: str = "center") -> Image.Image:
    im = Image.new("RGBA", (32, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 31, 12), fill=GRASS["base"])
    d.line((0, 11, 31, 11), fill=CLIFF["light"], width=2)
    d.polygon([(1, 13), (30, 13), (28, 58), (24, 63), (5, 63), (1, 56)], fill=CLIFF["base"])
    d.line((1, 14, 1, 55), fill=CLIFF["dark"], width=2)
    d.line((30, 14, 28, 58), fill=CLIFF["dark"], width=2)
    for x, y in [(7, 20), (18, 17), (25, 31), (10, 43), (19, 52), (4, 57)]:
        d.line((x, y, x + 3, y + 7), fill=CLIFF["mid"], width=1)
        d.point((x + 1, y), fill=CLIFF["light"])
    for x in range(2, 31, 5):
        d.point((x, 10), fill=GRASS["light"])
    if variant == "left":
        d.polygon([(0, 13), (8, 16), (5, 60), (0, 63)], fill=CLIFF["dark"])
    elif variant == "right":
        d.polygon([(23, 16), (31, 13), (31, 63), (26, 60)], fill=CLIFF["dark"])
    return im


def stone_steps() -> Image.Image:
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(5):
        y = 8 + i * 10
        inset = max(0, 8 - i)
        d.polygon([(8 + inset, y), (55 - inset, y), (59 - inset, y + 8), (5 + inset, y + 8)], fill=STONE["base"], outline=STONE["dark"])
        d.line((9 + inset, y + 1, 54 - inset, y + 1), fill=STONE["light"])
    return im


def generate_terrain() -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for i in range(5):
        p = ASSETS / "terrain" / "grass" / f"grass_{i:02d}.png"
        grass_tile(1200 + i, i).save(p)
        paths[f"grass_{i}"] = p
    # grass/dirt border transitions for inspection
    for side in ["n", "s", "e", "w"]:
        im = grass_tile(1400 + len(side), 0)
        d = ImageDraw.Draw(im)
        if side == "n":
            d.rectangle((0, 0, 31, 10), fill=DIRT["base"])
            d.line((0, 10, 31, 10), fill=DIRT["dark"])
        elif side == "s":
            d.rectangle((0, 21, 31, 31), fill=DIRT["base"])
            d.line((0, 21, 31, 21), fill=DIRT["dark"])
        elif side == "e":
            d.rectangle((21, 0, 31, 31), fill=DIRT["base"])
            d.line((21, 0, 21, 31), fill=DIRT["dark"])
        else:
            d.rectangle((0, 0, 10, 31), fill=DIRT["base"])
            d.line((10, 0, 10, 31), fill=DIRT["dark"])
        p = ASSETS / "terrain" / "grass" / f"grass_edge_{side}.png"
        im.save(p)
    for connect in range(16):
        p = ASSETS / "terrain" / "roads" / "dirt" / f"dirt_{connect:02x}.png"
        dirt_path_tile(connect, 2000 + connect).save(p)
        p = ASSETS / "terrain" / "roads" / "stone" / f"stone_{connect:02x}.png"
        stone_path_tile(connect, 3000 + connect).save(p)
    for frame in range(4):
        p = ASSETS / "terrain" / "water" / f"water_{frame}.png"
        water_tile(frame).save(p)
        p = ASSETS / "terrain" / "water" / f"waterfall_{frame}.png"
        waterfall_frame(frame).save(p)
    for rocky, prefix in [(False, "natural"), (True, "rock")]:
        for side in ["n", "s", "e", "w"]:
            p = ASSETS / "terrain" / "water" / f"bank_{prefix}_{side}.png"
            bank_tile(prefix, side, rocky).save(p)
    for name in ["center", "left", "right"]:
        p = ASSETS / "terrain" / "cliffs" / f"cliff_{name}.png"
        cliff_wall(name).save(p)
    stone_steps().save(ASSETS / "terrain" / "cliffs" / "stone_steps.png")
    return paths


def process_buildings() -> dict[str, Image.Image]:
    src = clean_alpha(Image.open(SRC / "buildings_source.png"), 128)
    residence_src = src.crop((0, 0, src.width // 2, src.height))
    shop_src = src.crop((src.width // 2, 0, src.width, src.height))
    residence = fit_sprite(residence_src, (288, 224))
    shop = fit_sprite(shop_src, (256, 208))
    residence.save(ASSETS / "buildings" / "residence.png")
    shop.save(ASSETS / "buildings" / "shop.png")

    comp_src = clean_alpha(Image.open(SRC / "building_components_raw.png"), 128)
    names = [
        ("wall_plaster", (64, 64)), ("wall_timber", (64, 64)), ("foundation", (96, 40)),
        ("roof_red_mid", (96, 64)), ("roof_red_edge", (96, 64)),
        ("roof_red_ridge", (96, 32)), ("roof_blue_mid", (96, 64)), ("roof_blue_edge", (96, 64)),
        ("roof_blue_ridge", (96, 32)), ("door_arch", (56, 80)),
        ("door_rect", (48, 80)), ("window_wide", (72, 56)), ("window_narrow", (48, 56)),
        ("awning", (96, 64)), ("shop_sign", (48, 80)),
        ("chimney", (48, 72)), ("flower_box", (72, 48)), ("front_steps", (72, 48)),
        ("timber_post", (32, 72)), ("dormer", (72, 64)),
    ]
    for idx, (name, size) in enumerate(names):
        cell = grid_crop(comp_src, 5, 4, idx % 5, idx // 5)
        asset = fit_sprite(cell, size)
        asset.save(ASSETS / "buildings" / "components" / f"{name}.png")
    return {"residence": residence, "shop": shop}


def split_tree_layers(tree: Image.Image, stem_fraction: float = 0.48) -> tuple[Image.Image, Image.Image]:
    trunk = Image.new("RGBA", tree.size, (0, 0, 0, 0))
    canopy = Image.new("RGBA", tree.size, (0, 0, 0, 0))
    cut = round(tree.height * stem_fraction)
    trunk.paste(tree.crop((0, cut, tree.width, tree.height)), (0, cut))
    # overlap keeps the canopy visually intact when rendered above actors.
    canopy.paste(tree.crop((0, 0, tree.width, min(tree.height, cut + 18))), (0, 0))
    return trunk, canopy


def process_vegetation() -> dict[str, Image.Image]:
    src = clean_alpha(Image.open(SRC / "vegetation_facilities_source.png"), 128)
    specs = [
        ("tree_broad", (96, 128), "vegetation"),
        ("tree_tall", (88, 128), "vegetation"),
        ("tree_blossom", (104, 128), "vegetation"),
        ("shrub_round", (64, 56), "vegetation"),
        ("shrub_flower", (64, 56), "vegetation"),
        ("wildflowers", (48, 40), "vegetation"),
        ("rock_gray", (64, 48), "vegetation"),
        ("rock_warm", (64, 48), "vegetation"),
        ("bridge_wood", (96, 128), "facilities"),
        ("fence_wood", (96, 48), "facilities"),
        ("lamp_post", (40, 96), "facilities"),
        ("flower_box", (72, 48), "facilities"),
    ]
    assets = {}
    for idx, (name, size, folder) in enumerate(specs):
        cell = grid_crop(src, 4, 3, idx % 4, idx // 4)
        asset = fit_sprite(cell, size)
        path = ASSETS / folder / f"{name}.png"
        asset.save(path)
        assets[name] = asset
        if name.startswith("tree_"):
            trunk, canopy = split_tree_layers(asset)
            trunk.save(ASSETS / "vegetation" / f"{name}_trunk.png")
            canopy.save(ASSETS / "vegetation" / f"{name}_canopy.png")
    return assets


def union_bbox(images: list[Image.Image]) -> tuple[int, int, int, int] | None:
    boxes = [im.getchannel("A").getbbox() for im in images]
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes), min(b[1] for b in boxes),
        max(b[2] for b in boxes), max(b[3] for b in boxes),
    )


def place_character_union(crops: list[Image.Image]) -> list[Image.Image]:
    box = union_bbox(crops)
    if not box:
        return [Image.new("RGBA", (FRAME_W, FRAME_H)) for _ in crops]
    w, h = box[2] - box[0], box[3] - box[1]
    scale = min(44 / w, 60 / h)
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    x = (FRAME_W - new_w) // 2
    y = 61 - new_h
    result = []
    for im in crops:
        part = im.crop(box)
        part = nearest_resize(part, (new_w, new_h))
        canvas = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
        canvas.alpha_composite(part, (x, y))
        result.append(canvas)
    return result


def make_outfit_overlay(full: Image.Image, kind: str) -> Image.Image:
    out = Image.new("RGBA", full.size, (0, 0, 0, 0))
    src = full.load()
    dst = out.load()
    for y in range(full.height):
        for x in range(full.width):
            r, g, b, a = src[x, y]
            if a == 0:
                continue
            keep = y >= 25
            if kind == "field" and y < 28:
                # retain straw hat pixels but not face/hair pixels
                mx, mn = max(r, g, b), min(r, g, b)
                sat = 0 if mx == 0 else (mx - mn) / mx
                keep = keep or (r > 125 and g > 85 and b < 95 and sat > 0.2)
            if keep:
                dst[x, y] = (r, g, b, a)
    return out


def process_characters() -> dict[str, Image.Image]:
    raws = {
        "base": clean_alpha(Image.open(SRC / "character_base_raw.png"), 128),
        "cook": clean_alpha(Image.open(SRC / "character_outfit_cook_raw.png"), 128),
        "field": clean_alpha(Image.open(SRC / "character_outfit_field_raw.png"), 128),
    }
    sheets = {k: Image.new("RGBA", (6 * FRAME_W, 4 * FRAME_H), (0, 0, 0, 0)) for k in raws}
    frames = {k: [] for k in raws}
    direction_names = ["down", "left", "right", "up"]
    action_names = ["idle_a", "idle_b", "walk_1", "walk_2", "walk_3", "walk_4"]
    for row in range(4):
        for col in range(6):
            cells = [grid_crop(raws[k], 6, 4, col, row) for k in ["base", "cook", "field"]]
            cells = [keep_major_components(clean_alpha(c, 128), 0.05) for c in cells]
            aligned = place_character_union(cells)
            for k, frame in zip(["base", "cook", "field"], aligned):
                frames[k].append(frame)
                sheets[k].alpha_composite(frame, (col * FRAME_W, row * FRAME_H))
            name = f"{direction_names[row]}_{action_names[col]}.png"
            aligned[0].save(ASSETS / "characters" / "base_frames" / name)
            make_outfit_overlay(aligned[1], "cook").save(ASSETS / "characters" / "outfit_cook_frames" / name)
            make_outfit_overlay(aligned[2], "field").save(ASSETS / "characters" / "outfit_field_frames" / name)

    base_sheet = sheets["base"]
    cook_overlay = Image.new("RGBA", base_sheet.size, (0, 0, 0, 0))
    field_overlay = Image.new("RGBA", base_sheet.size, (0, 0, 0, 0))
    for idx, frame in enumerate(frames["cook"]):
        col, row = idx % 6, idx // 6
        cook_overlay.alpha_composite(make_outfit_overlay(frame, "cook"), (col * FRAME_W, row * FRAME_H))
    for idx, frame in enumerate(frames["field"]):
        col, row = idx % 6, idx // 6
        field_overlay.alpha_composite(make_outfit_overlay(frame, "field"), (col * FRAME_W, row * FRAME_H))
    base_sheet.save(ASSETS / "characters" / "character_base_6x4.png")
    cook_overlay.save(ASSETS / "characters" / "outfit_cook_overlay_6x4.png")
    field_overlay.save(ASSETS / "characters" / "outfit_field_overlay_6x4.png")

    cook_composite = Image.alpha_composite(base_sheet, cook_overlay)
    field_composite = Image.alpha_composite(base_sheet, field_overlay)
    cook_composite.save(ASSETS / "characters" / "preview_cook_composite_6x4.png")
    field_composite.save(ASSETS / "characters" / "preview_field_composite_6x4.png")
    return {"base": base_sheet, "cook": cook_overlay, "field": field_overlay}


def make_terrain_sheets() -> None:
    # Compact standardized sprite sheets for direct inspection.
    grass_files = sorted((ASSETS / "terrain" / "grass").glob("*.png"))
    sheet = Image.new("RGBA", (8 * 32, 2 * 32), (0, 0, 0, 0))
    for i, p in enumerate(grass_files[:16]):
        sheet.alpha_composite(Image.open(p).convert("RGBA"), ((i % 8) * 32, (i // 8) * 32))
    sheet.save(ASSETS / "terrain" / "grass_tilesheet.png")

    for material in ["dirt", "stone"]:
        files = sorted((ASSETS / "terrain" / "roads" / material).glob("*.png"))
        sheet = Image.new("RGBA", (8 * 32, 2 * 32), (0, 0, 0, 0))
        for i, p in enumerate(files):
            sheet.alpha_composite(Image.open(p).convert("RGBA"), ((i % 8) * 32, (i // 8) * 32))
        sheet.save(ASSETS / "terrain" / f"{material}_road_tilesheet.png")

    water_files = sorted((ASSETS / "terrain" / "water").glob("*.png"))
    sheet = Image.new("RGBA", (8 * 32, 4 * 64), (0, 0, 0, 0))
    for i, p in enumerate(water_files):
        im = Image.open(p).convert("RGBA")
        cell_x, cell_y = (i % 8) * 32, (i // 8) * 64
        sheet.alpha_composite(im, (cell_x, cell_y))
    sheet.save(ASSETS / "terrain" / "water_tilesheet.png")


def load_asset(rel: str) -> Image.Image:
    return Image.open(ASSETS / rel).convert("RGBA")


def tile_fill(canvas: Image.Image, tile: Image.Image, rect: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = rect
    for y in range(y0, y1, tile.height):
        for x in range(x0, x1, tile.width):
            canvas.alpha_composite(tile, (x, y))


def draw_path_sequence(canvas: Image.Image, points: list[tuple[int, int]], material: str) -> None:
    point_set = set(points)
    for tx, ty in points:
        bits = 0
        if (tx, ty - 1) in point_set:
            bits |= 1
        if (tx + 1, ty) in point_set:
            bits |= 2
        if (tx, ty + 1) in point_set:
            bits |= 4
        if (tx - 1, ty) in point_set:
            bits |= 8
        tile = load_asset(f"terrain/roads/{material}/{material}_{bits:02x}.png")
        canvas.alpha_composite(tile, (tx * 32, ty * 32))


def anchored(canvas: Image.Image, im: Image.Image, x: int, y: int) -> None:
    canvas.alpha_composite(im, (round(x - im.width / 2), y - im.height))


def character_frame(sheet: Image.Image, col: int, row: int) -> Image.Image:
    return sheet.crop((col * FRAME_W, row * FRAME_H, (col + 1) * FRAME_W, (row + 1) * FRAME_H))


def build_scene(buildings: dict[str, Image.Image], veg: dict[str, Image.Image], chars: dict[str, Image.Image]) -> Image.Image:
    scene = Image.new("RGBA", (768, 512), (0, 0, 0, 255))
    grasses = [load_asset(f"terrain/grass/grass_{i:02d}.png") for i in range(5)]
    for ty in range(16):
        for tx in range(24):
            variant = ((tx * 73856093) ^ (ty * 19349663) ^ (tx * ty * 83492791)) % 5
            scene.alpha_composite(grasses[variant], (tx * 32, ty * 32))

    # River made from the delivered water tiles and explicit bank tiles.
    waters = [load_asset(f"terrain/water/water_{i}.png") for i in range(4)]
    for ty in range(13, 16):
        for tx in range(24):
            scene.alpha_composite(waters[(tx + ty) % 4], (tx * 32, ty * 32))
    for tx in range(24):
        bank = load_asset("terrain/water/bank_rock_n.png" if tx in [1, 2, 18, 19] else "terrain/water/bank_natural_n.png")
        scene.alpha_composite(bank, (tx * 32, 12 * 32))

    # Raised terrain and waterfall assembled from cliff tiles.
    for tx in range(19, 24):
        scene.alpha_composite(load_asset("terrain/cliffs/cliff_center.png"), (tx * 32, 28))
    scene.alpha_composite(load_asset("terrain/cliffs/stone_steps.png"), (704, 58))
    scene.alpha_composite(load_asset("terrain/cliffs/cliff_left.png"), (32, 326))
    scene.alpha_composite(load_asset("terrain/water/waterfall_0.png"), (32, 338))

    # Road network uses the delivered 4-bit connection tiles.
    dirt_points = [(11, y) for y in range(4, 14)]
    dirt_points += [(x, 7) for x in range(4, 19)]
    dirt_points += [(x, 10) for x in range(8, 15)]
    draw_path_sequence(scene, list(dict.fromkeys(dirt_points)), "dirt")
    stone_points = [(x, 8) for x in range(15, 21)] + [(18, y) for y in range(6, 10)]
    draw_path_sequence(scene, stone_points, "stone")

    # Back-layer objects sorted by ground anchor.
    objects: list[tuple[int, Image.Image, int, int]] = []
    objects.append((270, buildings["residence"], 210, 270))
    objects.append((292, buildings["shop"], 570, 292))
    objects += [
        (188, veg["tree_broad"], 46, 188),
        (204, veg["tree_tall"], 726, 204),
        (350, load_asset("vegetation/tree_blossom_trunk.png"), 682, 350),
        (334, veg["shrub_round"], 490, 334),
        (365, veg["shrub_flower"], 92, 365),
        (373, veg["rock_gray"], 148, 373),
        (382, veg["rock_warm"], 636, 382),
    ]
    for anchor_y, im, x, y in sorted(objects, key=lambda v: v[0]):
        anchored(scene, im, x, y)

    # Facilities and character. The character is composed from base + delivered outfit layer.
    anchored(scene, veg["fence_wood"], 280, 370)
    anchored(scene, veg["fence_wood"], 540, 374)
    anchored(scene, veg["lamp_post"], 450, 356)
    anchored(scene, veg["flower_box"], 510, 324)
    anchored(scene, veg["bridge_wood"], 370, 505)

    # Small reusable accents break repetition without introducing new scene-only art.
    for x, y in [(116, 302), (318, 292), (458, 245), (620, 330), (710, 286)]:
        anchored(scene, veg["wildflowers"], x, y)
    for x, y in [(82, 390), (186, 382), (586, 380), (738, 390)]:
        anchored(scene, veg["shrub_round"], x, y)

    base_frame = character_frame(chars["base"], 0, 0)
    outfit_frame = character_frame(chars["field"], 0, 0)
    actor = Image.alpha_composite(base_frame, outfit_frame)
    anchored(scene, actor, 382, 363)

    # A foreground canopy layer demonstrates dynamic occlusion support.
    canopy = load_asset("vegetation/tree_blossom_canopy.png")
    anchored(scene, canopy, 682, 350)
    return scene


def font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def checkerboard(size: tuple[int, int], block: int = 16) -> Image.Image:
    im = Image.new("RGB", size, "#EFE7D7")
    d = ImageDraw.Draw(im)
    for y in range(0, size[1], block):
        for x in range(0, size[0], block):
            if (x // block + y // block) % 2:
                d.rectangle((x, y, x + block - 1, y + block - 1), fill="#E3D8C5")
    return im.convert("RGBA")


def add_panel(board: Image.Image, box: tuple[int, int, int, int], title: str) -> Image.Image:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(board)
    d.rounded_rectangle(box, radius=14, fill="#FFF9ED", outline="#CBB89C", width=2)
    d.text((x0 + 16, y0 + 10), title, font=font(24), fill="#4A3A2B")
    panel = checkerboard((x1 - x0 - 24, y1 - y0 - 52), 12)
    board.alpha_composite(panel, (x0 + 12, y0 + 42))
    return panel


def build_showcase(buildings: dict[str, Image.Image], veg: dict[str, Image.Image], chars: dict[str, Image.Image]) -> Image.Image:
    board = Image.new("RGBA", (2048, 1536), "#EFDDBF")
    d = ImageDraw.Draw(board)
    d.text((50, 34), "《山野食记》第一批正式美术测试资产", font=font(44), fill="#382A20")
    d.text((52, 92), "32×32地形格｜48×64人物帧｜透明PNG｜固定俯视视角", font=font(24), fill="#745A43")

    panels = {
        "terrain": (40, 140, 1000, 610),
        "objects": (1020, 140, 2008, 610),
        "buildings": (40, 630, 1320, 1110),
        "characters": (1340, 630, 2008, 1110),
        "components": (40, 1130, 2008, 1500),
    }
    for key, title in [
        ("terrain", "地形、道路、水域与高差"),
        ("objects", "植被与公共设施"),
        ("buildings", "完整建筑 Sprite"),
        ("characters", "人物母版与分层换装"),
        ("components", "可复用建筑组件"),
    ]:
        add_panel(board, panels[key], title)

    # Terrain at 3x scale.
    x, y = 70, 210
    terrain_examples = []
    terrain_examples += [load_asset(f"terrain/grass/grass_{i:02d}.png") for i in range(5)]
    terrain_examples += [load_asset("terrain/roads/dirt/dirt_0a.png"), load_asset("terrain/roads/dirt/dirt_06.png")]
    terrain_examples += [load_asset("terrain/roads/stone/stone_0a.png"), load_asset("terrain/roads/stone/stone_06.png")]
    terrain_examples += [load_asset("terrain/water/water_0.png"), load_asset("terrain/water/bank_natural_n.png"), load_asset("terrain/water/bank_rock_n.png")]
    for i, im in enumerate(terrain_examples):
        board.alpha_composite(nearest_resize(im, (96, 96)), (x + (i % 8) * 108, y + (i // 8) * 108))
    cliff = load_asset("terrain/cliffs/cliff_center.png")
    steps = load_asset("terrain/cliffs/stone_steps.png")
    fall = load_asset("terrain/water/waterfall_0.png")
    board.alpha_composite(nearest_resize(cliff, (96, 192)), (70, 400))
    board.alpha_composite(nearest_resize(steps, (160, 160)), (190, 410))
    board.alpha_composite(nearest_resize(fall, (96, 192)), (380, 400))

    # Objects.
    obj_positions = [(1060, 210), (1280, 210), (1500, 210), (1730, 240), (1060, 430), (1240, 430), (1430, 410), (1660, 430), (1840, 430)]
    obj_names = ["tree_broad", "tree_tall", "tree_blossom", "shrub_round", "bridge_wood", "fence_wood", "lamp_post", "flower_box", "rock_gray"]
    for pos, name in zip(obj_positions, obj_names):
        im = veg[name]
        scale = min(1.45, 180 / max(im.width, 1), 190 / max(im.height, 1))
        size = (round(im.width * scale), round(im.height * scale))
        board.alpha_composite(nearest_resize(im, size), pos)

    # Buildings.
    residence = nearest_resize(buildings["residence"], (round(buildings["residence"].width * 1.45), round(buildings["residence"].height * 1.45)))
    shop = nearest_resize(buildings["shop"], (round(buildings["shop"].width * 1.45), round(buildings["shop"].height * 1.45)))
    board.alpha_composite(residence, (80, 700))
    board.alpha_composite(shop, (650, 720))

    # Character composites enlarged 3x. Use selected front and side frames plus miniature sheets.
    for i, (col, row) in enumerate([(0, 0), (2, 0), (0, 1), (0, 2), (0, 3)]):
        base = character_frame(chars["base"], col, row)
        cook = Image.alpha_composite(base, character_frame(chars["cook"], col, row))
        field = Image.alpha_composite(base, character_frame(chars["field"], col, row))
        board.alpha_composite(nearest_resize(base, (96, 128)), (1380 + i * 116, 700))
        board.alpha_composite(nearest_resize(cook, (96, 128)), (1380 + i * 116, 840))
        board.alpha_composite(nearest_resize(field, (96, 128)), (1380 + i * 116, 980))

    # Components.
    component_files = sorted((ASSETS / "buildings" / "components").glob("*.png"))
    for i, p in enumerate(component_files):
        im = Image.open(p).convert("RGBA")
        scale = min(1.35, 120 / max(im.width, 1), 95 / max(im.height, 1))
        im = nearest_resize(im, (round(im.width * scale), round(im.height * scale)))
        cx = 75 + (i % 10) * 190
        cy = 1195 + (i // 10) * 145
        board.alpha_composite(im, (cx + (120 - im.width) // 2, cy))
        d.text((cx, cy + 100), p.stem, font=font(16), fill="#5A4634")
    return board


def write_manifest(buildings: dict[str, Image.Image], veg: dict[str, Image.Image]) -> None:
    manifest = {
        "version": "asset-test-v1",
        "logical_viewport": [768, 512],
        "base_tile": [32, 32],
        "character_frame": [48, 64],
        "character_sheet": {"columns": 6, "rows": 4, "direction_rows": ["down", "left", "right", "up"], "frame_columns": ["idle_a", "idle_b", "walk_1", "walk_2", "walk_3", "walk_4"], "foot_anchor": [24, 61]},
        "rendering": {"scale_filter": "nearest-neighbor", "light_direction": "top-left", "object_sort": "ground-anchor-y", "foreground_overlays": True},
        "building_anchors": {k: [im.width // 2, im.height - 1] for k, im in buildings.items()},
        "object_anchors": {k: [im.width // 2, im.height - 1] for k, im in veg.items()},
        "note": "C_reassembled_scene uses only PNG files from B_assets; no generated full-scene image was used.",
    }
    (OUT / "B_assets" / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ensure_dirs()
    generate_terrain()
    buildings = process_buildings()
    veg = process_vegetation()
    chars = process_characters()
    make_terrain_sheets()
    write_manifest(buildings, veg)

    scene = build_scene(buildings, veg, chars)
    scene.save(OUT / "C_reassembled_scene_768x512.png")
    nearest_resize(scene, (1536, 1024)).save(OUT / "C_reassembled_scene_2x.png")

    showcase = build_showcase(buildings, veg, chars)
    showcase.save(OUT / "A_asset_showcase.png")

    summary = {
        "A": "A_asset_showcase.png",
        "B": "B_assets/",
        "C": ["C_reassembled_scene_768x512.png", "C_reassembled_scene_2x.png"],
        "source_generation": "Built-in image generation used only for isolated source sprites; all delivered files were cleaned, standardized, split and assembled deterministically.",
    }
    (OUT / "README.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
