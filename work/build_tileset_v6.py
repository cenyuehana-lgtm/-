from __future__ import annotations

import json
import shutil
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "outputs" / "terrain_tileset_v6_seed.png"
OUT = ROOT / "outputs" / "terrain_tileset_v6"
CELL = 32

ROW_NAMES = {
    0: ["grass_center_a", "grass_center_b", "dirt_center_a", "dirt_center_b", "stone_center_a", "stone_center_b", "water_center_a", "water_center_b"],
    1: ["dirt_edge_w", "dirt_edge_e", "dirt_edge_n", "dirt_edge_s", "dirt_corner_nw", "dirt_corner_ne", "dirt_corner_sw", "dirt_corner_se"],
    2: ["stone_edge_w", "stone_edge_e", "stone_edge_n", "stone_edge_s", "stone_corner_nw", "stone_corner_ne", "stone_corner_sw", "stone_corner_se"],
    3: ["transition_dirt_stone_w", "transition_dirt_stone_e", "transition_dirt_stone_n", "transition_dirt_stone_s", "transition_inner_nw", "transition_inner_ne", "transition_outer_sw", "transition_outer_se"],
    4: ["bank_w", "bank_e", "bank_n", "bank_s", "bank_curve_nw", "bank_curve_ne", "bank_curve_sw", "bank_curve_se"],
    5: ["cliff_top_w", "cliff_top_e", "cliff_face_center", "cliff_face_variant", "cliff_outer_nw", "cliff_outer_ne", "cliff_end_w", "cliff_end_e"],
    6: ["stairs_01", "stairs_02", "stairs_03", "stairs_04", "stairs_05", "stairs_06", "stairs_07", "stairs_08"],
    7: ["plaza_round_a", "plaza_round_b", "plaza_stone_a", "plaza_stone_b", "plaza_brick_a", "plaza_brick_b", "plaza_ring_a", "plaza_ring_b"],
}


def font(size: int, bold=False):
    for p in [Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/STHeiti Medium.ttc")]:
        if p.exists():
            return ImageFont.truetype(str(p), size=size, index=1 if bold else 0)
    return ImageFont.load_default()


def components(im: Image.Image) -> list[tuple[int, int, int, int]]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    bg = lambda p: min(p) > 245 and max(p) - min(p) < 12
    seen = bytearray(w * h)
    boxes = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if seen[idx] or bg(rgb.getpixel((sx, sy))):
                continue
            q = deque([(sx, sy)])
            seen[idx] = 1
            pts = []
            while q:
                x, y = q.popleft()
                pts.append((x, y))
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not seen[ni] and not bg(rgb.getpixel((nx, ny))):
                            seen[ni] = 1
                            q.append((nx, ny))
            if len(pts) > 10000:
                boxes.append((min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1))
    # The generated atlas has eight rows of eight separated cells.
    boxes.sort(key=lambda b: b[1])
    grouped: list[list[tuple[int, int, int, int]]] = []
    for b in boxes:
        cy = (b[1] + b[3]) / 2
        target = next((g for g in grouped if abs((g[0][1] + g[0][3]) / 2 - cy) < 35), None)
        if target is None:
            grouped.append([b])
        else:
            target.append(b)
    grouped.sort(key=lambda g: min(b[1] for b in g))
    for g in grouped:
        g.sort(key=lambda b: b[0])
    if len(grouped) != 8 or any(len(g) != 8 for g in grouped):
        raise RuntimeError(f"expected 8x8 atlas components, got {[len(g) for g in grouped]}")
    return [b for g in grouped for b in g]


def seam_blend(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    # Blend a narrow strip on opposing borders, not only one pixel. The source
    # atlas is painterly and has a gentle tile-scale vignette; a multi-pixel
    # wrap blend removes that presentation edge while retaining the texture.
    band = max(4, min(w, h) // 5)
    for d in range(band):
        t = (d + 1) / (band + 1)
        for y in range(h):
            l, r = px[d, y], px[w - 1 - d, y]
            avg = tuple(round((1 - t) * l[i] + t * r[i]) for i in range(4))
            avg2 = tuple(round(t * l[i] + (1 - t) * r[i]) for i in range(4))
            px[d, y] = avg
            px[w - 1 - d, y] = avg2
    for d in range(band):
        t = (d + 1) / (band + 1)
        for x in range(w):
            top, bot = px[x, d], px[x, h - 1 - d]
            avg = tuple(round((1 - t) * top[i] + t * bot[i]) for i in range(4))
            avg2 = tuple(round(t * top[i] + (1 - t) * bot[i]) for i in range(4))
            px[x, d] = avg
            px[x, h - 1 - d] = avg2
    # Remove the source atlas' neutral outer vignette. Pull the outermost
    # pixels toward the corresponding interior colors so repeated grass,
    # dirt, stone and water centers read as one continuous surface.
    inner = max(4, band)
    for d in range(inner):
        t = (d + 1) / (inner + 1)
        for y in range(h):
            li, ri = px[inner, y], px[w - 1 - inner, y]
            target = tuple((li[i] + ri[i]) // 2 for i in range(4))
            for x in (d, w - 1 - d):
                cur = px[x, y]
                px[x, y] = tuple(round((1 - t) * target[i] + t * cur[i]) for i in range(4))
        for x in range(w):
            ti, bi = px[x, inner], px[x, h - 1 - inner]
            target = tuple((ti[i] + bi[i]) // 2 for i in range(4))
            for y in (d, h - 1 - d):
                cur = px[x, y]
                px[x, y] = tuple(round((1 - t) * target[i] + t * cur[i]) for i in range(4))
    return im


def normalize(crop: Image.Image) -> Image.Image:
    crop = crop.convert("RGBA")
    # The tile cells are opaque; remove only the neutral presentation background if any remains.
    bg = Image.new("RGBA", crop.size, (0, 0, 0, 255))
    crop.putalpha(255)
    out = crop.resize((CELL, CELL), Image.Resampling.LANCZOS)
    return seam_blend(out)


def build() -> list[dict]:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "tiles").mkdir(parents=True, exist_ok=True)
    src = Image.open(SEED).convert("RGB")
    boxes = components(src)
    records = []
    for idx, box in enumerate(boxes):
        row, col = divmod(idx, 8)
        name = ROW_NAMES[row][col]
        tile = normalize(src.crop(box))
        path = OUT / "tiles" / f"{name}.png"
        tile.save(path)
        records.append({"id": name, "file": str(path.relative_to(OUT)), "canvas": [CELL, CELL], "atlas_row": row, "atlas_col": col, "tileable": row == 0 or row == 7})
    # Some generated cliff-end cells contain neutral presentation pixels where the
    # tile should continue into grass. Replace only those neutral pixels with the
    # authored grass center; this keeps cliff tiles opaque and tilemap-safe.
    grass = Image.open(OUT / "tiles" / "grass_center_a.png").convert("RGBA")
    for rec in records:
        if rec["atlas_row"] != 5:
            continue
        tile = Image.open(OUT / rec["file"]).convert("RGBA")
        tp, gp = tile.load(), grass.load()
        for y in range(CELL):
            for x in range(CELL):
                r, g, b, a = tp[x, y]
                if a and r > 238 and g > 238 and b > 238 and max(r, g, b) - min(r, g, b) < 14:
                    tp[x, y] = gp[x, y]
        tile.save(OUT / rec["file"])
    # Composite sheet at 4× nearest-neighbor for inspection.
    sheet = Image.new("RGBA", (8 * CELL, 8 * CELL))
    for rec in records:
        row, col = rec["atlas_row"], rec["atlas_col"]
        sheet.alpha_composite(Image.open(OUT / rec["file"]), (col * CELL, row * CELL))
    sheet.resize((8 * CELL * 4, 8 * CELL * 4), Image.Resampling.NEAREST).save(OUT / "A_tileset_sheet_4x.png")
    showcase = Image.new("RGB", (8 * 160, 8 * 160), "#f6efe3")
    d = ImageDraw.Draw(showcase)
    for rec in records:
        x = rec["atlas_col"] * 160
        y = rec["atlas_row"] * 160
        tile = Image.open(OUT / rec["file"]).resize((128, 128), Image.Resampling.NEAREST)
        showcase.paste(tile.convert("RGB"), (x + 16, y + 8))
        d.text((x + 8, y + 138), rec["id"], font=font(11), fill="#304e47")
    showcase.save(OUT / "B_tileset_showcase.png")
    manifest = {
        "pack": "山野食记 连续地形Tileset V6",
        "tile_size": [CELL, CELL],
        "atlas_grid": [8, 8],
        "source": "imagegen terrain atlas used as material source, then deterministic cell extraction, border normalization and tilemap assembly",
        "seam_policy": "center tiles border-blended on opposing edges; edge/corner/bank/cliff/stair tiles are authored as explicit transition cells",
        "tiles": records,
        "terrain_groups": {
            "grass": ["grass_center_a", "grass_center_b"],
            "dirt": [n for n in ROW_NAMES[0] + ROW_NAMES[1] if n.startswith("dirt_")],
            "stone": [n for n in ROW_NAMES[0] + ROW_NAMES[2] if n.startswith("stone_")],
            "water": ["water_center_a", "water_center_b"],
            "bank": ROW_NAMES[4],
            "cliff": ROW_NAMES[5],
            "stairs": ROW_NAMES[6],
            "plaza": ROW_NAMES[7],
        },
    }
    (OUT / "tileset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # Simple numeric seam report for center tiles. Lower is better; this is a handoff diagnostic.
    report = {}
    for rec in records:
        if rec["atlas_row"] != 0:
            continue
        im = Image.open(OUT / rec["file"]).convert("RGB")
        left = [im.getpixel((0, y)) for y in range(CELL)]
        right = [im.getpixel((CELL - 1, y)) for y in range(CELL)]
        top = [im.getpixel((x, 0)) for x in range(CELL)]
        bottom = [im.getpixel((x, CELL - 1)) for x in range(CELL)]
        report[rec["id"]] = {"horizontal_edge_mean_abs": sum(sum(abs(a[i] - b[i]) for i in range(3)) for a, b in zip(left, right)) / CELL, "vertical_edge_mean_abs": sum(sum(abs(a[i] - b[i]) for i in range(3)) for a, b in zip(top, bottom)) / CELL}
    (OUT / "seam_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return records


if __name__ == "__main__":
    print("tiles", len(build()))
