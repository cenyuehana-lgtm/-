from __future__ import annotations

import json
import math
import shutil
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "architecture_test_v2"
BUILDINGS = OUT / "B_buildings"
COMPONENTS = OUT / "B_components"
SOURCES = OUT / "source_sheets"

GEN = Path("/Users/yeyeye/.codex/generated_images/01a23572-3d3b-7f53-8254-9d61d2b987fa")
GROUPS = {
    "group_a_residences_grocery": GEN / "exec-6857b075-7540-4ea3-80d5-3137f3e92598.png",
    "group_b_food_textile_pottery": GEN / "exec-7d4f8060-a784-4009-9d84-f33387f634c4.png",
    "group_c_carpentry_herb_civic": GEN / "exec-6f3e1869-ab88-415f-9236-853c6677173d.png",
    "component_atlas_source": GEN / "exec-75073b7c-c46d-4611-b4dd-7fce46771754.png",
}

BUILDING_SPECS = [
    ("player_residence", "玩家住宅", "group_a_residences_grocery", 0, (288, 224), (224, 76)),
    ("resident_house_2f", "双层居民住宅", "group_a_residences_grocery", 1, (224, 272), (160, 70)),
    ("grocery_store", "食材杂货店", "group_a_residences_grocery", 2, (320, 216), (256, 68)),
    ("restaurant_workshop", "餐厅及料理工坊", "group_b_food_textile_pottery", 0, (352, 248), (288, 84)),
    ("tailor_workshop", "裁缝店及制衣工坊", "group_b_food_textile_pottery", 1, (232, 280), (176, 72)),
    ("pottery_workshop", "陶艺及餐具工坊", "group_b_food_textile_pottery", 2, (336, 232), (272, 78)),
    ("carpentry_workshop", "木工及家具工坊", "group_c_carpentry_herb_civic", 0, (352, 232), (288, 78)),
    ("herb_shop", "草药店", "group_c_carpentry_herb_civic", 1, (248, 232), (184, 68)),
    ("town_hall", "市政厅", "group_c_carpentry_herb_civic", 2, (384, 304), (320, 92)),
]

# Hand-verified source ranges avoid carrying a neighbour's porch/sign across
# the boundary of the three-up generation sheets.
SOURCE_RANGES = {
    "group_a_residences_grocery": [(0, 805), (835, 1308), (1380, 2172)],
    "group_b_food_textile_pottery": [(0, 835), (900, 1385), (1420, 2172)],
    "group_c_carpentry_herb_civic": [(0, 760), (800, 1325), (1400, 2172)],
}

COMPONENT_NAMES = [
    ("roof_gable_terracotta", "陶瓦山墙顶"), ("roof_hip_blue", "蓝灰屋顶转角"),
    ("roof_curve_green", "绿釉弧形屋顶"), ("wall_timber_bay", "木构墙体单元"),
    ("foundation_stone", "石基础单元"), ("porch_timber", "木门廊"),
    ("door_arch", "拱形住宅门"), ("door_commercial_double", "商业双开门"),
    ("window_display", "展示橱窗"), ("awning_striped", "条纹雨棚"),
    ("window_dormer", "老虎窗"), ("stairs_stone", "石质台阶"),
    ("chimney_kitchen", "料理烟囱"), ("kiln_pottery", "陶艺窑炉"),
    ("flower_windowbox", "窗台花箱"), ("display_produce", "食材陈列箱"),
    ("rack_fabric", "布料架"), ("rack_herbs", "草药晾晒架"),
]


def ensure_dirs() -> None:
    for p in (OUT, BUILDINGS, COMPONENTS, SOURCES):
        p.mkdir(parents=True, exist_ok=True)
    for name, src in GROUPS.items():
        shutil.copy2(src, SOURCES / f"{name}.png")


def flood_remove_pale_background(im: Image.Image) -> Image.Image:
    """Remove border-connected pale paper background while preserving interior whites."""
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    seen = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    def candidate(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / max(mx, 1)
        return a < 245 or (mx > 174 and sat < 0.24)

    for x in range(w):
        if candidate(x, 0): q.append((x, 0))
        if candidate(x, h - 1): q.append((x, h - 1))
    for y in range(h):
        if candidate(0, y): q.append((0, y))
        if candidate(w - 1, y): q.append((w - 1, y))

    while q:
        x, y = q.popleft()
        idx = y * w + x
        if seen[idx] or not candidate(x, y):
            continue
        seen[idx] = 1
        px[x, y] = (0, 0, 0, 0)
        if x: q.append((x - 1, y))
        if x + 1 < w: q.append((x + 1, y))
        if y: q.append((x, y - 1))
        if y + 1 < h: q.append((x, y + 1))
    return im


def clean_alpha(im: Image.Image, force_paper: bool = False) -> Image.Image:
    im = im.convert("RGBA")
    if force_paper:
        im = flood_remove_pale_background(im)
    data = []
    for r, g, b, a in im.getdata():
        if a < 18:
            data.append((0, 0, 0, 0))
        elif a < 80:
            data.append((r, g, b, int((a - 18) * 255 / 62)))
        else:
            data.append((r, g, b, 255))
    im.putdata(data)
    return im


def content_bbox(im: Image.Image, pad: int = 4) -> tuple[int, int, int, int]:
    box = im.getchannel("A").getbbox()
    if not box:
        return (0, 0, im.width, im.height)
    l, t, r, b = box
    return (max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad))


def remove_tiny_islands(im: Image.Image, minimum: int = 36) -> Image.Image:
    """Drop isolated generation specks without removing functional signs."""
    alpha = im.getchannel("A")
    w, h = im.size
    px = alpha.load()
    seen = bytearray(w * h)
    remove = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if seen[idx] or px[sx, sy] == 0:
                continue
            q = deque([(sx, sy)])
            seen[idx] = 1
            comp = []
            while q:
                x, y = q.popleft()
                comp.append((x, y))
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not seen[ni] and px[nx, ny] != 0:
                            seen[ni] = 1
                            q.append((nx, ny))
            if len(comp) < minimum:
                remove.extend(comp)
    if remove:
        rgba = im.load()
        for x, y in remove:
            rgba[x, y] = (0, 0, 0, 0)
    return im


def keep_largest_component(im: Image.Image) -> Image.Image:
    alpha = im.getchannel("A")
    w, h = im.size
    px = alpha.load()
    seen = bytearray(w * h)
    comps = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if seen[idx] or px[sx, sy] == 0:
                continue
            q = deque([(sx, sy)])
            seen[idx] = 1
            comp = []
            while q:
                x, y = q.popleft()
                comp.append((x, y))
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not seen[ni] and px[nx, ny] != 0:
                            seen[ni] = 1
                            q.append((nx, ny))
            comps.append(comp)
    if not comps:
        return im
    keep = set(max(comps, key=len))
    rgba = im.load()
    for y in range(h):
        for x in range(w):
            if px[x, y] and (x, y) not in keep:
                rgba[x, y] = (0, 0, 0, 0)
    return im


def quantize_rgba(im: Image.Image, colors: int = 112) -> Image.Image:
    alpha = im.getchannel("A")
    rgb = Image.new("RGB", im.size, (0, 0, 0))
    rgb.paste(im.convert("RGB"), mask=alpha)
    q = rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
    q.putalpha(alpha.point(lambda a: 0 if a < 32 else 255))
    return q


def fit_sprite(crop: Image.Image, canvas_size: tuple[int, int], margin: int = 6) -> Image.Image:
    cw, ch = canvas_size
    max_w, max_h = cw - margin * 2, ch - margin * 2
    scale = min(max_w / crop.width, max_h / crop.height)
    nw, nh = max(1, round(crop.width * scale)), max(1, round(crop.height * scale))
    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    resized = quantize_rgba(resized)
    dst = Image.new("RGBA", canvas_size)
    dst.alpha_composite(resized, ((cw - nw) // 2, ch - margin - nh))
    return dst


def split_buildings() -> list[dict]:
    records = []
    for key, zh, group, idx, canvas_size, footprint in BUILDING_SPECS:
        src = Image.open(GROUPS[group]).convert("RGBA")
        x0, x1 = SOURCE_RANGES[group][idx]
        part = src.crop((x0, 0, x1, src.height))
        part = clean_alpha(part, force_paper=(group == "group_b_food_textile_pottery"))
        part = remove_tiny_islands(part, 80)
        if key == "resident_house_2f":
            part = keep_largest_component(part)
        crop = part.crop(content_bbox(part, 6))
        sprite = fit_sprite(crop, canvas_size)
        path = BUILDINGS / f"{key}.png"
        sprite.save(path)
        records.append({
            "id": key, "name_zh": zh, "file": str(path.relative_to(OUT)),
            "canvas": list(canvas_size), "anchor": [canvas_size[0] // 2, canvas_size[1] - 1],
            "suggested_footprint": list(footprint), "view": "fixed elevated top-down 3/4",
        })
    return records


def split_components() -> list[dict]:
    src = clean_alpha(Image.open(GROUPS["component_atlas_source"]))
    records = []
    tight = []
    for i, (key, zh) in enumerate(COMPONENT_NAMES):
        col, row = i % 6, i // 6
        x0, x1 = round(src.width * col / 6), round(src.width * (col + 1) / 6)
        y0, y1 = round(src.height * row / 3), round(src.height * (row + 1) / 3)
        part = src.crop((x0, y0, x1, y1))
        part = remove_tiny_islands(part, 28)
        crop = part.crop(content_bbox(part, 3))
        scale = min(128 / crop.width, 104 / crop.height, 1.0)
        if scale < 1:
            crop = quantize_rgba(crop.resize((round(crop.width * scale), round(crop.height * scale)), Image.Resampling.LANCZOS), 80)
        else:
            crop = quantize_rgba(crop, 80)
        path = COMPONENTS / f"{key}.png"
        crop.save(path)
        tight.append(crop)
        records.append({"id": key, "name_zh": zh, "file": str(path.relative_to(OUT)), "size": list(crop.size), "anchor": [crop.width // 2, crop.height - 1]})

    sheet = Image.new("RGBA", (6 * 144, 3 * 120))
    for i, im in enumerate(tight):
        x = (i % 6) * 144 + (144 - im.width) // 2
        y = (i // 6) * 120 + 112 - im.height
        sheet.alpha_composite(im, (x, y))
    sheet.save(OUT / "B_components_6x3_spritesheet.png")
    return records


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    choices = [
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    ]
    for p in choices:
        if p.exists():
            return ImageFont.truetype(str(p), size=size, index=1 if bold and p.suffix == ".ttc" else 0)
    return ImageFont.load_default()


def building_sheet(records: list[dict]) -> None:
    cw, ch = 416, 328
    sheet = Image.new("RGBA", (cw * 3, ch * 3))
    for i, rec in enumerate(records):
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        x = (i % 3) * cw + (cw - im.width) // 2
        y = (i // 3) * ch + ch - 8 - im.height
        sheet.alpha_composite(im, (x, y))
    sheet.save(OUT / "B_buildings_3x3_spritesheet.png")


def draw_showcase(records: list[dict]) -> None:
    W, H = 2048, 1536
    bg = Image.new("RGB", (W, H), "#f6edda")
    draw = ImageDraw.Draw(bg)
    draw.rectangle((0, 0, W, 118), fill="#2e4b45")
    draw.text((72, 35), "《山野食记》第二批建筑测试资产", font=font(42, True), fill="#fff8e9")
    draw.text((72, 88), "固定俯视三分之四视角 · 32×32 地形基准 · 底部中心锚点", font=font(20), fill="#dceadf")
    cell_w, cell_h = 640, 425
    ox, oy = 48, 146
    for i, rec in enumerate(records):
        c, r = i % 3, i // 3
        x, y = ox + c * 664, oy + r * 452
        draw.rounded_rectangle((x, y, x + cell_w, y + cell_h), radius=18, fill="#fffaf0", outline="#d6c6a8", width=3)
        draw.rectangle((x + 1, y + cell_h - 62, x + cell_w - 1, y + cell_h - 1), fill="#e9dcc1")
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        scale = min(1.36, (cell_w - 30) / im.width, (cell_h - 90) / im.height)
        shown = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.NEAREST)
        bg.paste(shown, (x + (cell_w - shown.width) // 2, y + cell_h - 66 - shown.height), shown)
        draw.text((x + 22, y + cell_h - 48), f"{i+1:02d}  {rec['name_zh']}", font=font(25, True), fill="#3b352d")
    bg.save(OUT / "A_building_showcase.png")


def tile_from(sheet_path: Path, tx: int, ty: int, size: int = 32) -> Image.Image:
    sheet = Image.open(sheet_path).convert("RGBA")
    return sheet.crop((tx * size, ty * size, (tx + 1) * size, (ty + 1) * size))


def compose_street(records: list[dict]) -> None:
    W, H = 1792, 1152
    base = Image.new("RGBA", (W, H))
    first = ROOT / "outputs" / "asset_test_v1" / "B_assets"
    grass_sheet = first / "terrain" / "grass_tilesheet.png"
    stone_sheet = first / "terrain" / "stone_road_tilesheet.png"
    grass_tiles = [tile_from(grass_sheet, i, 0) for i in range(5)]
    stone_tiles = [tile_from(stone_sheet, i, 0) for i in range(5)]
    for y in range(0, H, 32):
        for x in range(0, W, 32):
            idx = (x // 32 * 7 + y // 32 * 3) % len(grass_tiles)
            base.alpha_composite(grass_tiles[idx], (x, y))

    # Stone civic plaza, cross street and shop forecourts.
    road_mask = Image.new("L", (W, H))
    md = ImageDraw.Draw(road_mask)
    md.rounded_rectangle((540, 230, 1252, 560), 48, fill=255)
    md.rounded_rectangle((72, 535, 1720, 820), 44, fill=255)
    md.rounded_rectangle((790, 170, 1002, 1115), 40, fill=255)
    md.rounded_rectangle((110, 835, 1682, 1120), 56, fill=255)
    # The stone tiles are alpha overlays; an opaque warm aggregate layer sits below.
    roads = Image.new("RGBA", (W, H), (207, 190, 157, 255))
    for y in range(0, H, 32):
        for x in range(0, W, 32):
            t = stone_tiles[(x // 32 + 2 * y // 32) % len(stone_tiles)]
            roads.alpha_composite(t, (x, y))
    base.paste(roads, (0, 0), road_mask)

    # Soft contact shadows are separate and position-dependent.
    shadow = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shadow)

    positions = {
        "town_hall": (896, 315),
        "player_residence": (210, 505),
        "resident_house_2f": (1585, 505),
        "grocery_store": (210, 750),
        "restaurant_workshop": (650, 750),
        "tailor_workshop": (1080, 740),
        "herb_shop": (1500, 735),
        "pottery_workshop": (430, 1080),
        "carpentry_workshop": (1330, 1080),
    }
    for rec in records:
        cx, by = positions[rec["id"]]
        fw, fh = rec["suggested_footprint"]
        sd.ellipse((cx - fw // 2, by - fh // 3, cx + fw // 2, by + fh // 3), fill=(54, 70, 45, 82))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    base.alpha_composite(shadow)

    # Back-to-front sort by ground anchor.
    for rec in sorted(records, key=lambda r: positions[r["id"]][1]):
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        cx, by = positions[rec["id"]]
        base.alpha_composite(im, (cx - rec["anchor"][0], by - rec["anchor"][1]))

    # Reuse first-batch vegetation and facilities as real independent sprites.
    decor = [
        ("vegetation/tree_broad.png", 54, 330), ("vegetation/tree_blossom.png", 1640, 325),
        ("vegetation/tree_tall.png", 28, 650), ("vegetation/tree_tall.png", 1690, 650),
        ("vegetation/shrub_flower.png", 390, 488), ("vegetation/shrub_round.png", 1340, 480),
        ("facilities/lamp_post.png", 535, 485), ("facilities/lamp_post.png", 1205, 485),
        ("facilities/lamp_post.png", 785, 650), ("facilities/lamp_post.png", 985, 650),
        ("facilities/flower_box.png", 830, 535), ("facilities/flower_box.png", 905, 535),
        ("vegetation/wildflowers.png", 90, 1070), ("vegetation/wildflowers.png", 1650, 1080),
    ]
    for rel, x, y in decor:
        im = Image.open(first / rel).convert("RGBA")
        base.alpha_composite(im, (x, y - im.height))

    base.save(OUT / "C_street_scene_1792x1152.png")
    base.resize((W * 2, H * 2), Image.Resampling.NEAREST).save(OUT / "C_street_scene_2x.png")


def write_manifest(buildings: list[dict], components: list[dict]) -> None:
    manifest = {
        "pack": "山野食记 第二批建筑测试资产 v2",
        "tile_reference": [32, 32],
        "logical_view_reference": [768, 512],
        "lighting": "top-left daylight",
        "anchor_rule": "bottom-center; ground anchor participates in dynamic depth sorting",
        "buildings": buildings,
        "components": components,
        "sheets": {
            "buildings": {"file": "B_buildings_3x3_spritesheet.png", "grid": [3, 3], "cell": [416, 328]},
            "components": {"file": "B_components_6x3_spritesheet.png", "grid": [6, 3], "cell": [144, 120]},
        },
        "scene_note": "C scene is deterministically assembled from the exported building PNGs and first-batch terrain/decor sprites; it is not a generated whole-scene image.",
    }
    (OUT / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ensure_dirs()
    buildings = split_buildings()
    components = split_components()
    building_sheet(buildings)
    draw_showcase(buildings)
    compose_street(buildings)
    write_manifest(buildings, components)
    shutil.make_archive(str(ROOT / "outputs" / "山野食记-第二批建筑测试资产-v2"), "zip", OUT)
    print(f"built {len(buildings)} buildings and {len(components)} components at {OUT}")


if __name__ == "__main__":
    main()
