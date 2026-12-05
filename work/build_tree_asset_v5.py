from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "tree_asset_v5"
SRC = OUT / "source_atlases"

FRUIT_GROUPS = {
    "fruit_group_a.png": [
        ("orange", "橙子树", (208, 224)),
        ("lemon", "柠檬树", (192, 224)),
        ("mandarin", "橘子树", (184, 216)),
        ("pear", "梨树", (184, 232)),
        ("peach", "桃树", (216, 216)),
    ],
    "fruit_group_b.png": [
        ("cherry", "樱桃树", (216, 224)),
        ("pomegranate", "石榴树", (192, 216)),
        ("fig", "无花果树", (216, 208)),
        ("persimmon", "柿子树", (200, 224)),
        ("olive", "橄榄树", (184, 232)),
    ],
}

SINGLE_GROUPS = {
    "tree_group_c.png": [
        ("chestnut", "栗子树", "nut", (232, 248)),
        ("walnut", "核桃树", "nut", (232, 248)),
        ("weeping_willow", "垂柳", "landscape", (248, 280)),
        ("ginkgo", "银杏", "landscape", (208, 264)),
        ("red_maple", "红枫", "landscape", (232, 248)),
    ],
    "tree_group_d.png": [
        ("white_birch", "白桦", "landscape", (192, 264)),
        ("magnolia", "玉兰", "landscape", (232, 240)),
        ("osmanthus", "桂花", "landscape", (184, 216)),
        ("chinese_parasol", "梧桐", "landscape", (216, 280)),
        ("oak", "橡树", "landscape", (280, 264)),
    ],
}

ITEMS = [
    ("orange", "橙子"), ("lemon", "柠檬"), ("mandarin", "橘子"),
    ("pear", "梨"), ("peach", "桃子"), ("cherry", "樱桃"),
    ("pomegranate", "石榴"), ("fig", "无花果"), ("persimmon", "柿子"),
    ("olive", "橄榄"), ("chestnut", "栗子"), ("walnut", "核桃"),
]

STATE_NAMES = [("leafy", "无果实"), ("flowering", "开花"), ("ripe", "成熟")]


def font(size: int, bold: bool = False):
    for path in [Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/STHeiti Medium.ttc")]:
        if path.exists():
            return ImageFont.truetype(str(path), size=size, index=1 if bold else 0)
    return ImageFont.load_default()


def clean_crop(im: Image.Image, pad: int = 5) -> Image.Image:
    im = im.convert("RGBA")
    alpha = im.getchannel("A").point(lambda a: 0 if a < 36 else 255)
    im.putalpha(alpha)
    # Remove opaque fragments leaking across atlas-cell boundaries while retaining
    # flowers and fruit that sit inside the main crown footprint.
    px = alpha.load()
    w, h = im.size
    seen = bytearray(w * h)
    comps: list[list[tuple[int, int]]] = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if seen[idx] or px[sx, sy] == 0:
                continue
            q = [(sx, sy)]
            seen[idx] = 1
            pts = []
            while q:
                x, y = q.pop()
                pts.append((x, y))
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not seen[ni] and px[nx, ny] != 0:
                            seen[ni] = 1
                            q.append((nx, ny))
            comps.append(pts)
    if comps:
        main = max(comps, key=len)
        mx = [p[0] for p in main]
        my = [p[1] for p in main]
        ml, mt, mr, mb = min(mx) - 8, min(my) - 8, max(mx) + 8, max(my) + 8
        keep = set(main)
        for comp in comps:
            if comp is main or len(comp) < 3:
                continue
            cx = sum(x for x, _ in comp) / len(comp)
            cy = sum(y for _, y in comp) / len(comp)
            if ml <= cx <= mr and mt <= cy <= mb:
                keep.update(comp)
        rgba = im.load()
        for y in range(h):
            for x in range(w):
                if px[x, y] and (x, y) not in keep:
                    rgba[x, y] = (0, 0, 0, 0)
        alpha = im.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return Image.new("RGBA", (1, 1))
    l, t, r, b = bbox
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))


def quantize(im: Image.Image, colors: int) -> Image.Image:
    alpha = im.getchannel("A")
    rgb = Image.new("RGB", im.size)
    rgb.paste(im.convert("RGB"), mask=alpha)
    q = rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
    q.putalpha(alpha.point(lambda a: 0 if a < 48 else 255))
    return q


def fit(im: Image.Image, size: tuple[int, int], margin: int = 4, colors: int = 160) -> Image.Image:
    cw, ch = size
    scale = min((cw - margin * 2) / im.width, (ch - margin * 2) / im.height)
    nw, nh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = quantize(im.resize((nw, nh), Image.Resampling.LANCZOS), colors)
    out = Image.new("RGBA", size)
    out.alpha_composite(im, ((cw - nw) // 2, ch - margin - nh))
    return out


def split_cell(src: Image.Image, col: int, row: int, cols: int, rows: int) -> Image.Image:
    x0, x1 = round(src.width * col / cols), round(src.width * (col + 1) / cols)
    y0, y1 = round(src.height * row / rows), round(src.height * (row + 1) / rows)
    return clean_crop(src.crop((x0, y0, x1, y1)))


def masks_for_tree(size: tuple[int, int], category: str) -> tuple[list[int], list[int], list[int]]:
    w, h = size
    # All coordinates are local to the sprite canvas. Anchor is bottom center.
    anchor = [w // 2, h - 1]
    trunk_w = max(22, round(w * (.18 if category != "landscape" else .16)))
    collision_h = max(24, round(h * .16))
    collision = [w // 2 - trunk_w // 2, h - collision_h - 3, trunk_w, collision_h]
    canopy = [6, 4, w - 12, round(h * .72)]
    return anchor, collision, canopy


def save_tree(raw: Image.Image, key: str, zh: str, category: str, size: tuple[int, int], state: str | None, source: str) -> dict:
    if category == "fruit":
        dest = OUT / "B_trees" / "fruit" / key / f"{state}.png"
    else:
        dest = OUT / "B_trees" / category / f"{key}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    std = fit(raw, size)
    std.save(dest)
    anchor, collision, canopy = masks_for_tree(size, category)
    return {
        "id": f"{key}_{state}" if state else key,
        "species": key,
        "name_zh": zh,
        "category": category,
        "state": state,
        "file": str(dest.relative_to(OUT)),
        "canvas": list(size),
        "anchor": anchor,
        "trunk_collision": collision,
        "canopy_occlusion": canopy,
        "source_atlas": f"source_atlases/{source}",
    }


def build_assets() -> tuple[list[dict], list[dict]]:
    tree_records: list[dict] = []
    for source_name, species in FRUIT_GROUPS.items():
        src = Image.open(SRC / source_name).convert("RGBA")
        for col, (key, zh, size) in enumerate(species):
            for row, (state, _) in enumerate(STATE_NAMES):
                tree_records.append(save_tree(split_cell(src, col, row, 5, 3), key, zh, "fruit", size, state, source_name))

    for source_name, species in SINGLE_GROUPS.items():
        src = Image.open(SRC / source_name).convert("RGBA")
        for col, (key, zh, category, size) in enumerate(species):
            tree_records.append(save_tree(split_cell(src, col, 0, 5, 1), key, zh, category, size, None, source_name))

    item_src = Image.open(SRC / "harvest_items.png").convert("RGBA")
    item_records: list[dict] = []
    for idx, (key, zh) in enumerate(ITEMS):
        raw = split_cell(item_src, idx % 6, idx // 6, 6, 2)
        dest = OUT / "B_items" / f"{key}.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        fit(raw, (64, 64), margin=3, colors=96).save(dest)
        item_records.append({"id": key, "name_zh": zh, "file": str(dest.relative_to(OUT)), "canvas": [64, 64], "anchor": [32, 63]})
    return tree_records, item_records


def spritesheets(trees: list[dict], items: list[dict]):
    cell_w, cell_h, cols = 304, 304, 5
    rows = (len(trees) + cols - 1) // cols
    sheet = Image.new("RGBA", (cell_w * cols, cell_h * rows))
    for i, rec in enumerate(trees):
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        x = i % cols * cell_w + (cell_w - im.width) // 2
        y = i // cols * cell_h + cell_h - 8 - im.height
        sheet.alpha_composite(im, (x, y))
    sheet.save(OUT / "B_tree_spritesheet.png")

    item_sheet = Image.new("RGBA", (64 * 6, 64 * 2))
    for i, rec in enumerate(items):
        item_sheet.alpha_composite(Image.open(OUT / rec["file"]).convert("RGBA"), ((i % 6) * 64, (i // 6) * 64))
    item_sheet.save(OUT / "B_harvest_item_spritesheet.png")


def showcase(trees: list[dict], items: list[dict]):
    W, H = 2400, 4380
    out = Image.new("RGB", (W, H), "#f7f0e2")
    d = ImageDraw.Draw(out)
    d.rectangle((0, 0, W, 128), fill="#304e47")
    d.text((70, 26), "《山野食记》专项树木资产库 V5", font=font(48, True), fill="#fffaf0")
    d.text((72, 88), "V4像素品质基准 · 20树种 · 10种果树三状态 · 12种采集物", font=font(21), fill="#dbe8dc")

    y = 160
    d.rounded_rectangle((46, y, W - 46, y + 58), 16, fill="#dfe9d3")
    d.text((72, y + 12), "01  果树：无果实 / 开花 / 成熟", font=font(30, True), fill="#304e47")
    y += 82
    fruit_species = list(FRUIT_GROUPS["fruit_group_a.png"]) + list(FRUIT_GROUPS["fruit_group_b.png"])
    state_map = {(r["species"], r["state"]): r for r in trees if r["category"] == "fruit"}
    for row, (key, zh, _) in enumerate(fruit_species):
        top = y + row * 278
        d.text((74, top + 100), zh, font=font(30, True), fill="#405249")
        for col, (state, state_zh) in enumerate(STATE_NAMES):
            rec = state_map[(key, state)]
            im = Image.open(OUT / rec["file"]).convert("RGBA")
            cx = 430 + col * 610
            out.paste(im, (cx + (500 - im.width) // 2, top + 250 - im.height), im)
            d.text((cx + 202, top + 244), state_zh, font=font(21), fill="#6a746c")

    y += 10 * 278 + 35
    d.rounded_rectangle((46, y, W - 46, y + 58), 16, fill="#dfe9d3")
    d.text((72, y + 12), "02  坚果树与观赏景观树", font=font(30, True), fill="#304e47")
    y += 84
    singles = [r for r in trees if r["category"] != "fruit"]
    for i, rec in enumerate(singles):
        col, row = i % 5, i // 5
        x, top = 55 + col * 465, y + row * 350
        d.rounded_rectangle((x, top, x + 435, top + 325), 18, fill="#fffaf0", outline="#d8cfbd", width=2)
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        out.paste(im, (x + (435 - im.width) // 2, top + 265 - im.height), im)
        d.text((x + 22, top + 280), rec["name_zh"], font=font(24, True), fill="#405249")

    y += 2 * 350 + 34
    d.rounded_rectangle((46, y, W - 46, y + 58), 16, fill="#dfe9d3")
    d.text((72, y + 12), "03  独立采集物 PNG（64×64）", font=font(30, True), fill="#304e47")
    y += 90
    for i, rec in enumerate(items):
        col, row = i % 6, i // 6
        x, top = 75 + col * 385, y + row * 150
        d.rounded_rectangle((x, top, x + 350, top + 124), 14, fill="#fffaf0", outline="#d8cfbd", width=2)
        im = Image.open(OUT / rec["file"]).convert("RGBA").resize((96, 96), Image.Resampling.NEAREST)
        out.paste(im, (x + 18, top + 14), im)
        d.text((x + 135, top + 42), rec["name_zh"], font=font(24, True), fill="#405249")
    out.save(OUT / "A_tree_asset_showcase.png", quality=95)


def write_specs(trees: list[dict], items: list[dict]):
    manifest = {
        "pack": "山野食记 专项树木资产库 V5",
        "inherits": "V4 environment asset quality, palette, perspective and top-left lighting",
        "tree_species_count": 20,
        "tree_sprite_count": len(trees),
        "harvest_item_count": len(items),
        "fruit_tree_states": [s for s, _ in STATE_NAMES],
        "coordinate_rule": "sprite-local coordinates; bottom-center anchor; collision and canopy rectangles are x,y,w,h",
        "runtime_note": "canopy occlusion uses dynamic y-sort/occlusion; trunk collision is independent from canopy alpha",
        "trees": trees,
        "harvest_items": items,
    }
    (OUT / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "asset_specs.csv").open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["id", "name_zh", "category", "state", "file", "canvas", "anchor", "trunk_collision", "canopy_occlusion"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for rec in trees:
            w.writerow({k: json.dumps(rec[k], ensure_ascii=False) if isinstance(rec.get(k), list) else rec.get(k, "") for k in fields})


def main():
    trees, items = build_assets()
    spritesheets(trees, items)
    showcase(trees, items)
    write_specs(trees, items)
    zip_base = ROOT / "outputs" / "山野食记-专项树木资产库-v5"
    if zip_base.with_suffix(".zip").exists():
        zip_base.with_suffix(".zip").unlink()
    shutil.make_archive(str(zip_base), "zip", OUT)
    print(f"tree sprites: {len(trees)}")
    print(f"harvest items: {len(items)}")
    print(f"output: {OUT}")


if __name__ == "__main__":
    main()
