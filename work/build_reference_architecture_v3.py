from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "architecture_reference_v3"
RAW = OUT / "B_original_resolution"
STD = OUT / "B_standardized"
SOURCE = Path("/Users/yeyeye/.codex/generated_images/01a23572-3d3b-7f53-8254-9d61d2b987fa/exec-8df06921-5313-4699-9783-a1f118906e51.png")

SPECS = [
    ("greenhouse_flower_shop", "玻璃温室及花店", 0, 0, (384, 320), (320, 96)),
    ("restaurant_bakery", "餐厅及烘焙工坊", 1, 0, (416, 320), (352, 104)),
    ("tailor_shop", "裁缝店及制衣工坊", 2, 0, (384, 320), (320, 96)),
    ("carpentry_workshop", "木工及家具工坊", 0, 1, (416, 288), (352, 96)),
    ("pottery_workshop", "陶艺及餐具工坊", 1, 1, (416, 288), (352, 96)),
    ("town_hall", "市政厅", 2, 1, (416, 352), (352, 112)),
]

# The visual grid is not mathematically exact: foliage and the town-hall flag
# cross nominal cell borders. These verified boxes isolate each intended asset.
SOURCE_BOXES = {
    "greenhouse_flower_shop": (0, 0, 500, 468),
    "restaurant_bakery": (500, 0, 1030, 468),
    "tailor_shop": (1030, 0, 1536, 468),
    "carpentry_workshop": (0, 485, 492, 1024),
    "pottery_workshop": (500, 485, 1010, 1024),
    "town_hall": (1030, 462, 1536, 1024),
}


def font(size: int, bold: bool = False):
    for p in [Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/STHeiti Medium.ttc")]:
        if p.exists():
            return ImageFont.truetype(str(p), size=size, index=1 if bold else 0)
    return ImageFont.load_default()


def clean_alpha(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    out = []
    for r, g, b, a in im.getdata():
        if a < 18:
            out.append((0, 0, 0, 0))
        elif a < 72:
            out.append((r, g, b, round((a - 18) * 255 / 54)))
        else:
            out.append((r, g, b, 255))
    im.putdata(out)
    return im


def tight_crop(im: Image.Image, pad: int = 6) -> Image.Image:
    box = im.getchannel("A").getbbox()
    if not box:
        return im
    l, t, r, b = box
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))


def quantize(im: Image.Image, colors: int = 160) -> Image.Image:
    a = im.getchannel("A")
    rgb = Image.new("RGB", im.size)
    rgb.paste(im.convert("RGB"), mask=a)
    q = rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
    q.putalpha(a.point(lambda x: 0 if x < 24 else 255))
    return q


def fit(im: Image.Image, canvas: tuple[int, int], margin: int = 6) -> Image.Image:
    cw, ch = canvas
    s = min((cw - 2 * margin) / im.width, (ch - 2 * margin) / im.height)
    size = (round(im.width * s), round(im.height * s))
    im = quantize(im.resize(size, Image.Resampling.LANCZOS))
    dst = Image.new("RGBA", canvas)
    dst.alpha_composite(im, ((cw - im.width) // 2, ch - margin - im.height))
    return dst


def split() -> list[dict]:
    RAW.mkdir(parents=True, exist_ok=True)
    STD.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE, OUT / "source_transparent_3x2.png")
    src = clean_alpha(Image.open(SOURCE))
    records = []
    for key, zh, col, row, canvas, footprint in SPECS:
        raw = tight_crop(src.crop(SOURCE_BOXES[key]))
        raw_path = RAW / f"{key}.png"
        raw.save(raw_path)
        std = fit(raw, canvas)
        std_path = STD / f"{key}.png"
        std.save(std_path)
        records.append({
            "id": key,
            "name_zh": zh,
            "original_file": str(raw_path.relative_to(OUT)),
            "original_size": list(raw.size),
            "standard_file": str(std_path.relative_to(OUT)),
            "standard_canvas": list(canvas),
            "anchor": [canvas[0] // 2, canvas[1] - 1],
            "suggested_footprint": list(footprint),
        })
    return records


def make_sheet(records: list[dict]) -> None:
    cw, ch = 448, 368
    sheet = Image.new("RGBA", (cw * 3, ch * 2))
    for i, rec in enumerate(records):
        im = Image.open(OUT / rec["standard_file"]).convert("RGBA")
        x = i % 3 * cw + (cw - im.width) // 2
        y = i // 3 * ch + ch - 8 - im.height
        sheet.alpha_composite(im, (x, y))
    sheet.save(OUT / "B_buildings_3x2_spritesheet.png")


def showcase(records: list[dict]) -> None:
    W, H = 2048, 1400
    out = Image.new("RGB", (W, H), "#f7efe1")
    d = ImageDraw.Draw(out)
    d.rectangle((0, 0, W, 116), fill="#304e47")
    d.text((68, 29), "《山野食记》建筑重制拆分表", font=font(42, True), fill="#fff9ec")
    d.text((68, 82), "严格依据用户建筑展示表 · 六种独立结构原型 · 透明底标准化资产", font=font(20), fill="#dce9df")
    cell_w, cell_h = 640, 570
    ox, oy = 48, 148
    for i, rec in enumerate(records):
        c, r = i % 3, i // 3
        x, y = ox + c * 664, oy + r * 602
        d.rounded_rectangle((x, y, x + cell_w, y + cell_h), radius=20, fill="#fffaf2", outline="#d4c2a1", width=3)
        d.rectangle((x + 1, y + cell_h - 66, x + cell_w - 1, y + cell_h - 1), fill="#eadcc1")
        im = Image.open(OUT / rec["standard_file"]).convert("RGBA")
        scale = min(1.42, (cell_w - 28) / im.width, (cell_h - 90) / im.height)
        shown = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.NEAREST)
        out.paste(shown, (x + (cell_w - shown.width) // 2, y + cell_h - 70 - shown.height), shown)
        d.text((x + 22, y + cell_h - 51), f"{i+1:02d}  {rec['name_zh']}", font=font(25, True), fill="#3c352d")
    out.save(OUT / "A_rebuilt_building_showcase.png")


def tile(sheet: Path, tx: int, ty: int = 0, size: int = 32) -> Image.Image:
    im = Image.open(sheet).convert("RGBA")
    return im.crop((tx * size, ty * size, (tx + 1) * size, (ty + 1) * size))


def placement_test(records: list[dict]) -> None:
    W, H = 1792, 1088
    first = ROOT / "outputs" / "asset_test_v1" / "B_assets"
    grass = [tile(first / "terrain/grass_tilesheet.png", i) for i in range(5)]
    stones = [tile(first / "terrain/stone_road_tilesheet.png", i) for i in range(5)]
    base = Image.new("RGBA", (W, H))
    for y in range(0, H, 32):
        for x in range(0, W, 32):
            base.alpha_composite(grass[(x // 32 * 5 + y // 32 * 3) % len(grass)], (x, y))

    mask = Image.new("L", (W, H))
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((470, 190, 1322, 548), 56, fill=255)
    md.rounded_rectangle((75, 520, 1717, 842), 54, fill=255)
    md.rounded_rectangle((150, 820, 1642, 1065), 54, fill=255)
    md.rounded_rectangle((800, 150, 992, 1060), 40, fill=255)
    road = Image.new("RGBA", (W, H), (211, 194, 160, 255))
    for y in range(0, H, 32):
        for x in range(0, W, 32):
            road.alpha_composite(stones[(x // 32 + y // 32 * 2) % len(stones)], (x, y))
    base.paste(road, (0, 0), mask)

    pos = {
        "town_hall": (896, 340),
        "greenhouse_flower_shop": (245, 705),
        "restaurant_bakery": (680, 720),
        "tailor_shop": (1160, 705),
        "carpentry_workshop": (410, 1035),
        "pottery_workshop": (1370, 1035),
    }
    shadow = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shadow)
    for rec in records:
        cx, by = pos[rec["id"]]
        fw, fh = rec["suggested_footprint"]
        sd.ellipse((cx - fw // 2, by - fh // 3, cx + fw // 2, by + fh // 3), fill=(44, 59, 38, 78))
    base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)))
    for rec in sorted(records, key=lambda r: pos[r["id"]][1]):
        im = Image.open(OUT / rec["standard_file"]).convert("RGBA")
        cx, by = pos[rec["id"]]
        ax, ay = rec["anchor"]
        base.alpha_composite(im, (cx - ax, by - ay))

    decor = [
        ("vegetation/tree_broad.png", 40, 350), ("vegetation/tree_blossom.png", 1640, 350),
        ("facilities/lamp_post.png", 520, 490), ("facilities/lamp_post.png", 1220, 490),
        ("facilities/flower_box.png", 820, 510), ("facilities/flower_box.png", 900, 510),
        ("vegetation/shrub_flower.png", 370, 500), ("vegetation/shrub_round.png", 1360, 500),
    ]
    for rel, x, y in decor:
        im = Image.open(first / rel).convert("RGBA")
        base.alpha_composite(im, (x, y - im.height))
    base.save(OUT / "C_six_building_placement_test.png")
    base.resize((W * 2, H * 2), Image.Resampling.NEAREST).save(OUT / "C_six_building_placement_test_2x.png")


def manifest(records: list[dict]) -> None:
    data = {
        "pack": "山野食记 建筑展示表重制拆分 v3",
        "source": "用户提供的六建筑展示表，经透明背景提取后确定性拆分",
        "tile_reference": [32, 32],
        "anchor_rule": "bottom-center",
        "buildings": records,
        "sheet": {"file": "B_buildings_3x2_spritesheet.png", "grid": [3, 2], "cell": [448, 368]},
        "scope": "仅包含展示表实际出现的六栋建筑，未擅自补充其他建筑类型",
    }
    (OUT / "asset_manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    records = split()
    make_sheet(records)
    showcase(records)
    placement_test(records)
    manifest(records)
    shutil.make_archive(str(ROOT / "outputs" / "山野食记-建筑展示表重制拆分-v3"), "zip", OUT)
    print(f"built {len(records)} reference buildings at {OUT}")


if __name__ == "__main__":
    main()
