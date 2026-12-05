from __future__ import annotations

import json
import shutil
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "environment_asset_v4"
SOURCES = OUT / "source_atlases"

GEN = Path("/Users/yeyeye/.codex/generated_images/01a23572-3d3b-7f53-8254-9d61d2b987fa")
ATLASES = {
    "terrain": GEN / "exec-c33a70fd-5421-406a-a540-a72e79471e2c.png",
    "vegetation": GEN / "exec-74ee3553-c67a-4565-b847-8c0e9a1718d0.png",
    "water_cliff": GEN / "exec-d53542c3-783e-48c1-8ff9-de9057d58318.png",
    "facilities": GEN / "exec-62e24a31-55e7-42bc-8a60-e1453f4bfcba.png",
}

TERRAIN = [
    ("grass_lush", "自然草地"), ("grass_sparse", "疏草变体"), ("grass_whiteflowers", "白花草地"),
    ("grass_clover", "苜蓿杂草地"), ("grass_irregular_patch", "不规则草地覆盖"),
    ("dirt_vertical", "泥土路纵向"), ("dirt_horizontal", "泥土路横向"), ("dirt_curve", "泥土路转角"),
    ("dirt_t", "泥土路T形"), ("dirt_cross", "泥土路十字"),
    ("stone_vertical", "石板路纵向"), ("stone_horizontal", "石板路横向"), ("stone_curve", "石板路转角"),
    ("stone_plaza", "不规则石板广场"), ("stone_to_grass", "石板草地过渡"),
    ("edge_grass_dirt", "草地泥土边缘"), ("edge_grass_dirt_inner", "草地泥土内角"),
    ("edge_grass_stone", "草地石板边缘"), ("stepping_stones", "踏步石组合"),
    ("mixed_soil_grass", "土壤草地混合过渡"),
]

VEGETATION = [
    ("tree_broad_mature", "阔冠乔木"), ("tree_slender_elm", "高挑榆杨"), ("tree_conifer", "针叶树"),
    ("tree_pink_blossom", "粉花乔木"), ("tree_fruit_red", "红果树"),
    ("shrub_round", "圆冠灌木"), ("shrub_airy", "疏枝灌木"), ("shrub_hydrangea", "绣球花灌木"),
    ("shrub_herb", "草药灌丛"), ("vine_trellis", "攀援藤架"),
    ("flowers_white", "白色野花"), ("flowers_yellow", "黄色野花"), ("flowers_lupine", "紫色羽扇豆"),
    ("flowers_pink_mixed", "粉色混合花丛"), ("grass_ornamental", "观赏草"),
    ("rock_broad_warm", "暖灰巨石"), ("rock_tall_cool", "冷灰立岩"), ("rock_cluster", "岩石组合"),
    ("rock_mossy", "苔藓岩石"), ("rock_pebbles", "碎石草簇"),
]

WATER_CLIFF = [
    ("water_calm", "平静水面"), ("water_flow", "流动水面"), ("bank_natural_straight", "自然河岸直段"),
    ("bank_natural_outer", "自然河岸外角"), ("bank_natural_inner", "自然河岸内角"),
    ("bank_rock_straight", "岩石河岸直段"), ("bank_rock_curve", "岩石河岸转角"),
    ("waterfall_lip", "瀑布上缘"), ("waterfall_body", "瀑布主体"), ("waterfall_base", "瀑布落水区"),
    ("cliff_straight", "悬崖直段"), ("cliff_outer", "悬崖外角"), ("cliff_inner", "悬崖内角"),
    ("cliff_two_level", "双层崖壁"), ("cliff_end", "崖壁端头"),
    ("stairs_cliff_wide", "宽石阶"), ("stairs_rustic", "自然石阶"), ("retaining_straight", "挡土墙直段"),
    ("retaining_corner", "挡土墙转角"), ("earth_ledge", "草土地台"),
]

FACILITIES = [
    ("bridge_wood", "木桥"), ("bridge_stone", "石桥"), ("platform_small", "小型滨水平台"),
    ("platform_l", "L形滨水平台"), ("crossing_plank", "简易木板桥"),
    ("fountain_round", "圆形喷泉"), ("flowerbed_formal", "规整花坛"), ("flowerbed_cottage", "自然花坛"),
    ("bench_wood", "木质长椅"), ("lamp_village", "村镇路灯"),
    ("fence_straight", "木围栏直段"), ("fence_gate", "木围栏转角门"), ("railing_stonewood", "石木栏杆"),
    ("gazebo_timber", "木结构凉亭"), ("pergola_vine", "藤蔓花架"),
]


def font(size: int, bold: bool = False):
    for p in [Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/STHeiti Medium.ttc")]:
        if p.exists():
            return ImageFont.truetype(str(p), size=size, index=1 if bold else 0)
    return ImageFont.load_default()


def clean_alpha(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    pixels = []
    for r, g, b, a in im.getdata():
        if a < 20:
            pixels.append((0, 0, 0, 0))
        elif a < 88:
            pixels.append((r, g, b, round((a - 20) * 255 / 68)))
        else:
            pixels.append((r, g, b, 255))
    im.putdata(pixels)
    return im


def crop_alpha(im: Image.Image, pad: int = 4) -> Image.Image:
    b = im.getchannel("A").getbbox()
    if not b:
        return im
    l, t, r, bot = b
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, bot + pad)))


def keep_main_region(im: Image.Image) -> Image.Image:
    """Keep the intended asset and small details located inside its footprint."""
    alpha = im.getchannel("A")
    w, h = im.size
    ap = alpha.load()
    seen = bytearray(w * h)
    comps = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if seen[idx] or ap[sx, sy] == 0:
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
                        if not seen[ni] and ap[nx, ny] != 0:
                            seen[ni] = 1
                            q.append((nx, ny))
            comps.append(pts)
    if not comps:
        return im
    main = max(comps, key=len)
    xs, ys = [p[0] for p in main], [p[1] for p in main]
    l, t, r, b = max(0, min(xs) - 12), max(0, min(ys) - 12), min(w - 1, max(xs) + 12), min(h - 1, max(ys) + 12)
    keep = set(main)
    for comp in comps:
        if comp is main:
            continue
        cx = sum(x for x, _ in comp) / len(comp)
        cy = sum(y for _, y in comp) / len(comp)
        if l <= cx <= r and t <= cy <= b:
            keep.update(comp)
    px = im.load()
    for y in range(h):
        for x in range(w):
            if ap[x, y] and (x, y) not in keep:
                px[x, y] = (0, 0, 0, 0)
    return im


def quantize(im: Image.Image, colors: int = 160) -> Image.Image:
    a = im.getchannel("A")
    rgb = Image.new("RGB", im.size)
    rgb.paste(im.convert("RGB"), mask=a)
    q = rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
    q.putalpha(a.point(lambda x: 0 if x < 28 else 255))
    return q


def fit(im: Image.Image, size: tuple[int, int], margin: int = 4) -> Image.Image:
    cw, ch = size
    scale = min((cw - margin * 2) / im.width, (ch - margin * 2) / im.height)
    nw, nh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = quantize(im.resize((nw, nh), Image.Resampling.LANCZOS))
    out = Image.new("RGBA", size)
    out.alpha_composite(im, ((cw - nw) // 2, ch - margin - nh))
    return out


def target_size(category: str, idx: int) -> tuple[int, int]:
    row = idx // 5
    if category == "terrain":
        return (96, 96) if row == 0 else ((128, 112) if row == 3 else (128, 128))
    if category == "vegetation":
        return [(192, 224), (144, 224), (176, 224), (192, 224), (192, 224)][idx] if row == 0 else ((144, 144) if row == 1 else (128, 104))
    if category == "water_cliff":
        if idx == 8: return (160, 192)
        if row == 2: return (192, 176)
        if row == 3: return (176, 160)
        return (192, 144)
    if category == "facilities":
        if row == 0: return (224, 160)
        if row == 1: return (160, 160)
        return (192, 160) if idx < 13 else (192, 192)
    raise ValueError(category)


def split_atlas(category: str, items: list[tuple[str, str]], cols: int, rows: int) -> list[dict]:
    src = clean_alpha(Image.open(ATLASES[category]))
    raw_dir = OUT / f"B_{category}" / "original"
    std_dir = OUT / f"B_{category}" / "standardized"
    raw_dir.mkdir(parents=True, exist_ok=True)
    std_dir.mkdir(parents=True, exist_ok=True)
    records = []
    row_bounds = {
        "terrain": [0, 270, 560, 840, src.height],
        "vegetation": [0, 390, 650, 900, src.height],
        "water_cliff": [0, 280, 560, 840, src.height],
        "facilities": [0, 325, 650, src.height],
    }[category]
    for i, (key, zh) in enumerate(items):
        c, r = i % cols, i // cols
        x0, x1 = round(src.width * c / cols), round(src.width * (c + 1) / cols)
        y0, y1 = row_bounds[r], row_bounds[r + 1]
        raw = keep_main_region(src.crop((x0, y0, x1, y1)))
        raw = crop_alpha(raw, 3)
        raw_path = raw_dir / f"{key}.png"
        raw.save(raw_path)
        size = target_size(category, i)
        std = fit(raw, size)
        std_path = std_dir / f"{key}.png"
        std.save(std_path)
        records.append({
            "id": key, "name_zh": zh, "category": category,
            "original_file": str(raw_path.relative_to(OUT)), "original_size": list(raw.size),
            "file": str(std_path.relative_to(OUT)), "canvas": list(size),
            "anchor": [size[0] // 2, size[1] - 1],
        })
    return records


def make_grass_tiles(terrain_records: list[dict]) -> list[dict]:
    tile_dir = OUT / "B_terrain" / "grass_tiles_32"
    tile_dir.mkdir(parents=True, exist_ok=True)
    created = []
    for i, rec in enumerate(terrain_records[:4]):
        raw = Image.open(OUT / rec["original_file"]).convert("RGBA")
        # Take the opaque central painted area, not the generated perimeter.
        side = min(raw.width, raw.height)
        crop = raw.crop(((raw.width - side) // 2, (raw.height - side) // 2, (raw.width + side) // 2, (raw.height + side) // 2))
        avg = ImageStat.Stat(crop.convert("RGB"), mask=crop.getchannel("A")).mean
        bg = Image.new("RGBA", crop.size, tuple(round(v) for v in avg) + (255,))
        bg.alpha_composite(crop)
        tile = quantize(bg.resize((32, 32), Image.Resampling.LANCZOS), 48)
        p = tile_dir / f"grass_tile_{i+1:02d}.png"
        tile.save(p)
        created.append({"id": f"grass_tile_{i+1:02d}", "file": str(p.relative_to(OUT)), "canvas": [32, 32]})
    sheet = Image.new("RGBA", (128, 32))
    for i, rec in enumerate(created):
        sheet.alpha_composite(Image.open(OUT / rec["file"]).convert("RGBA"), (i * 32, 0))
    sheet.save(OUT / "B_terrain" / "grass_tiles_4x1.png")
    return created


def make_category_sheet(category: str, records: list[dict], cols: int = 5) -> None:
    cell_w, cell_h = 256, 256
    rows = (len(records) + cols - 1) // cols
    sheet = Image.new("RGBA", (cell_w * cols, cell_h * rows))
    for i, rec in enumerate(records):
        im = Image.open(OUT / rec["file"]).convert("RGBA")
        x = i % cols * cell_w + (cell_w - im.width) // 2
        y = i // cols * cell_h + cell_h - 12 - im.height
        sheet.alpha_composite(im, (x, y))
    sheet.save(OUT / f"B_{category}_spritesheet.png")


def showcase(groups: list[tuple[str, list[dict]]]) -> None:
    W, H = 2400, 3550
    out = Image.new("RGB", (W, H), "#f7efe1")
    d = ImageDraw.Draw(out)
    d.rectangle((0, 0, W, 126), fill="#304e47")
    d.text((78, 30), "《山野食记》环境资产库 V4", font=font(46, True), fill="#fff9ed")
    d.text((78, 88), "32×32基础格 · 不规则覆盖层 · 多格地形与设施 · V3建筑品质基准", font=font(21), fill="#dce9df")
    section_names = {"terrain": "01  地表、道路与边缘过渡", "vegetation": "02  树木、灌木、花卉与岩石", "water_cliff": "03  水域、河岸、瀑布与高差", "facilities": "04  桥梁、平台与庭院设施"}
    y = 150
    cell_w, cell_h = 452, 190
    for category, records in groups:
        d.rounded_rectangle((48, y, W - 48, y + 58), radius=16, fill="#dce7d2")
        d.text((72, y + 13), section_names[category], font=font(28, True), fill="#304e47")
        y += 72
        rows = (len(records) + 4) // 5
        for i, rec in enumerate(records):
            c, r = i % 5, i // 5
            x = 48 + c * 468
            cy = y + r * (cell_h + 14)
            d.rounded_rectangle((x, cy, x + cell_w, cy + cell_h), radius=14, fill="#fffaf2", outline="#d5c6aa", width=2)
            im = Image.open(OUT / rec["file"]).convert("RGBA")
            scale = min(1.0, 230 / im.width, 142 / im.height)
            shown = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.NEAREST)
            out.paste(shown, (x + (cell_w - shown.width) // 2, cy + 4 + (142 - shown.height)), shown)
            d.text((x + 16, cy + 151), rec["name_zh"], font=font(19, True), fill="#3d362d")
        y += rows * (cell_h + 14) + 34
    out.crop((0, 0, W, min(H, y + 30))).save(OUT / "A_environment_asset_showcase.png")


def load_asset(index: dict[str, dict], key: str) -> Image.Image:
    return Image.open(OUT / index[key]["file"]).convert("RGBA")


def fusion_scene(records: list[dict], grass_tiles: list[dict]) -> None:
    W, H = 1536, 1024
    idx = {r["id"]: r for r in records}
    tiles = [Image.open(OUT / r["file"]).convert("RGBA") for r in grass_tiles]
    base = Image.new("RGBA", (W, H), (119, 180, 69, 255))
    for y in range(0, H, 32):
        for x in range(0, W, 32):
            t = tiles[(x // 32 * 7 + y // 32 * 11) % len(tiles)].copy()
            t.putalpha(t.getchannel("A").point(lambda a: round(a * 0.28)))
            base.alpha_composite(t, (x, y))

    # Large hand-painted grass patches carry the visible texture; the 32px tiles
    # remain a low-contrast continuity layer only.
    grass_scatter = [
        ("grass_lush", 10, 20), ("grass_sparse", 170, 35), ("grass_clover", 340, 5),
        ("grass_whiteflowers", 500, 55), ("grass_lush", 690, 15), ("grass_clover", 850, 45),
        ("grass_sparse", 1030, 10), ("grass_whiteflowers", 1210, 48), ("grass_lush", 1390, 5),
        ("grass_clover", 55, 225), ("grass_sparse", 235, 260), ("grass_lush", 440, 210),
        ("grass_whiteflowers", 620, 250), ("grass_clover", 830, 220), ("grass_sparse", 1020, 265),
        ("grass_lush", 1220, 210), ("grass_whiteflowers", 1410, 255),
        ("grass_sparse", 20, 470), ("grass_clover", 205, 430), ("grass_lush", 440, 475),
        ("grass_whiteflowers", 650, 430), ("grass_lush", 870, 475), ("grass_clover", 1090, 425),
        ("grass_sparse", 1300, 470), ("grass_whiteflowers", 1435, 420),
        ("grass_lush", 80, 640), ("grass_sparse", 310, 670), ("grass_clover", 520, 640),
        ("grass_whiteflowers", 950, 655), ("grass_lush", 1240, 650), ("grass_sparse", 1420, 680),
    ]
    for key, x, y in grass_scatter:
        patch = load_asset(idx, key)
        soft = patch.getchannel("A").filter(ImageFilter.GaussianBlur(7)).point(lambda a: round(a * 0.16))
        patch.putalpha(soft)
        base.alpha_composite(patch, (x, y))

    # Broad terrain overlays break the square-grid read before objects are placed.
    for key, x, y, flip in [
        ("grass_irregular_patch", 70, 75, False), ("grass_clover", 520, 55, True),
        ("grass_whiteflowers", 1080, 70, False), ("mixed_soil_grass", 260, 550, False),
        ("grass_irregular_patch", 930, 510, True),
    ]:
        im = load_asset(idx, key)
        if flip: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        base.alpha_composite(im, (x, y))

    # Dirt walking route made from irregular art overlays rather than rectangles.
    for key, x, y, flip in [
        ("dirt_vertical", 725, 170, False), ("dirt_t", 690, 290, False),
        ("dirt_horizontal", 555, 370, False), ("dirt_horizontal", 840, 370, True),
        ("dirt_vertical", 725, 455, False), ("dirt_curve", 690, 555, False),
        ("dirt_horizontal", 590, 610, True), ("dirt_horizontal", 845, 610, False),
        ("stepping_stones", 710, 710, False),
    ]:
        im = load_asset(idx, key)
        if flip: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        base.alpha_composite(im, (x, y))

    # River base and flowing-water texture band.
    river = Image.new("RGBA", (W, H))
    rd = ImageDraw.Draw(river)
    rd.polygon([(0, 790), (245, 755), (460, 805), (700, 770), (930, 825), (1160, 780), (1536, 810), (1536, 1024), (0, 1024)], fill=(45, 132, 184, 255))
    base.alpha_composite(river)
    water_flow = load_asset(idx, "water_flow")
    water_calm = load_asset(idx, "water_calm")
    for x in range(-20, W, 170):
        base.alpha_composite(water_flow if (x // 170) % 2 else water_calm, (x, 800 + ((x // 170) % 2) * 28))
        lower = water_calm if (x // 170) % 2 else water_flow
        base.alpha_composite(lower, (x + 45, 910 + ((x // 170) % 3) * 16))

    # Cliff terrace behind the buildings.
    for key, x, y in [
        ("cliff_straight", 1080, 215), ("cliff_outer", 1245, 210),
        ("cliff_straight", 920, 235), ("stairs_cliff_wide", 1160, 270),
    ]:
        base.alpha_composite(load_asset(idx, key), (x, y))

    # River banks are intentionally overlapped at irregular intervals.
    bank_keys = ["bank_natural_straight", "bank_rock_straight", "bank_natural_outer", "bank_rock_curve"]
    for i, x in enumerate(range(-30, W, 170)):
        im = load_asset(idx, bank_keys[i % len(bank_keys)])
        base.alpha_composite(im, (x, 700 + (i % 3) * 12))

    # Large vegetation behind buildings.
    back = [
        ("tree_broad_mature", 15, 315), ("tree_slender_elm", 300, 270),
        ("tree_conifer", 1260, 250), ("tree_pink_blossom", 1340, 350),
        ("tree_fruit_red", 560, 230), ("shrub_hydrangea", 1100, 490),
    ]
    for key, x, y in back:
        im = load_asset(idx, key)
        base.alpha_composite(im, (x, y - im.height))

    # Confirmed V3 buildings, unchanged.
    v3 = ROOT / "outputs" / "architecture_reference_v3" / "B_standardized"
    buildings = [
        (v3 / "restaurant_bakery.png", 310, 560),
        (v3 / "greenhouse_flower_shop.png", 955, 555),
    ]
    shadow = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shadow)
    for p, cx, by in buildings:
        im = Image.open(p).convert("RGBA")
        sd.ellipse((cx - im.width // 2 + 28, by - 30, cx + im.width // 2 - 28, by + 20), fill=(45, 55, 34, 80))
    base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(9)))
    for p, cx, by in buildings:
        im = Image.open(p).convert("RGBA")
        base.alpha_composite(im, (cx - im.width // 2, by - im.height + 1))

    # Facilities and river crossing.
    facility_positions = [
        ("fountain_round", 690, 175), ("bench_wood", 550, 485), ("lamp_village", 670, 510),
        ("lamp_village", 890, 510), ("flowerbed_cottage", 780, 180),
        ("gazebo_timber", 1220, 545), ("fence_straight", 80, 625),
        ("fence_gate", 220, 625), ("pergola_vine", 1030, 655),
    ]
    for key, x, by in facility_positions:
        im = load_asset(idx, key)
        base.alpha_composite(im, (x, by - im.height))

    bridge = load_asset(idx, "bridge_wood")
    bridge = bridge.resize((256, 183), Image.Resampling.NEAREST)
    base.alpha_composite(bridge, (640, 760))

    # Foreground rocks, flowers and shrubs create depth and bank integration.
    front = [
        ("rock_broad_warm", 50, 900), ("rock_cluster", 270, 930), ("rock_mossy", 1120, 920),
        ("flowers_lupine", 170, 755), ("flowers_white", 410, 765), ("flowers_pink_mixed", 1320, 765),
        ("shrub_round", 880, 720), ("shrub_airy", 1450, 700), ("grass_ornamental", 1020, 780),
    ]
    for key, x, by in front:
        im = load_asset(idx, key)
        base.alpha_composite(im, (x, by - im.height))

    # 48x64 player frame for scale and walkability validation.
    char_sheet = Image.open(ROOT / "outputs" / "asset_test_v1" / "B_assets" / "characters" / "preview_field_composite_6x4.png").convert("RGBA")
    char = char_sheet.crop((0, 0, 48, 64))
    base.alpha_composite(char, (752, 690))

    base.save(OUT / "C_environment_fusion_scene_1536x1024.png")
    base.resize((W * 2, H * 2), Image.Resampling.NEAREST).save(OUT / "C_environment_fusion_scene_2x.png")
    base.crop((384, 400, 1152, 912)).save(OUT / "C_gameplay_viewport_768x512.png")


def scale_board() -> None:
    W, H = 1920, 720
    out = Image.new("RGB", (W, H), "#f4ecd9")
    d = ImageDraw.Draw(out)
    for x in range(0, W, 32): d.line((x, 110, x, H), fill="#d7c9aa", width=1)
    for y in range(110, H, 32): d.line((0, y, W, y), fill="#d7c9aa", width=1)
    d.rectangle((0, 0, W, 110), fill="#304e47")
    d.text((58, 26), "V1 / V2 / V3 像素密度与角色尺度验证", font=font(38, True), fill="#fff9ed")
    d.text((58, 74), "背景网格：32×32  ·  玩家角色画布：48×64  ·  所有建筑按各自当前原生画布显示", font=font(19), fill="#dce9df")
    assets = [
        ("V1 基础测试住宅", ROOT / "outputs/asset_test_v1/B_assets/buildings/residence.png"),
        ("V2 建筑测试住宅", ROOT / "outputs/architecture_test_v2/B_buildings/player_residence.png"),
        ("V3 已确认餐厅", ROOT / "outputs/architecture_reference_v3/B_standardized/restaurant_bakery.png"),
    ]
    centers = [300, 890, 1510]
    char_sheet = Image.open(ROOT / "outputs/asset_test_v1/B_assets/characters/preview_field_composite_6x4.png").convert("RGBA")
    char = char_sheet.crop((0, 0, 48, 64))
    for (label, path), cx in zip(assets, centers):
        im = Image.open(path).convert("RGBA")
        by = 620
        out.paste(im, (cx - im.width // 2, by - im.height), im)
        out.paste(char, (cx + im.width // 2 + 18, by - 64), char)
        d.rounded_rectangle((cx - 210, 130, cx + 210, 180), radius=14, fill="#fffaf2", outline="#bcae90", width=2)
        d.text((cx - 190, 143), f"{label}  {im.width}×{im.height}", font=font(21, True), fill="#3d362d")
    d.text((58, 670), "结论：V3 建筑与新环境资产作为后续正式密度基准；V1/V2 保留为测试遗产，不再用其低密度环境素材拼接正式场景。", font=font(22, True), fill="#674d32")
    out.save(OUT / "D_scale_validation_V1_V2_V3.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    for key, src in ATLASES.items():
        shutil.copy2(src, SOURCES / f"{key}_source.png")
    groups = [
        ("terrain", split_atlas("terrain", TERRAIN, 5, 4)),
        ("vegetation", split_atlas("vegetation", VEGETATION, 5, 4)),
        ("water_cliff", split_atlas("water_cliff", WATER_CLIFF, 5, 4)),
        ("facilities", split_atlas("facilities", FACILITIES, 5, 3)),
    ]
    for category, records in groups:
        make_category_sheet(category, records)
    grass_tiles = make_grass_tiles(groups[0][1])
    all_records = [r for _, rs in groups for r in rs]
    showcase(groups)
    fusion_scene(all_records, grass_tiles)
    scale_board()
    manifest = {
        "pack": "山野食记 环境资产库 V4",
        "tile_base": [32, 32],
        "view": "fixed elevated top-down 3/4",
        "lighting": "top-left daylight",
        "pixel_density_reference": "V3 confirmed buildings",
        "asset_count": len(all_records) + len(grass_tiles),
        "grass_tiles": grass_tiles,
        "assets": all_records,
        "scene_note": "C scene is deterministically assembled from exported environment sprites, confirmed V3 buildings and a 48x64 player frame.",
        "scale_note": "V1/V2 assets remain test legacy; V3 building density and V4 environment density form the forward baseline.",
    }
    (OUT / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.make_archive(str(ROOT / "outputs" / "山野食记-环境资产库-v4"), "zip", OUT)
    print(f"built {len(all_records)} environment assets + {len(grass_tiles)} grass tiles at {OUT}")


if __name__ == "__main__":
    main()
