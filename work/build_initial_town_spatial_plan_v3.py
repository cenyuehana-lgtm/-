from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "initial_town_slice_v3_spatial_plan"
W, H = 1792, 1152
CANVAS = (2220, 1420)
OX, OY = 190, 120
TILE = 32


def font(size: int, bold: bool = False):
    for p in [Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/STHeiti Medium.ttc")]:
        if p.exists():
            return ImageFont.truetype(str(p), size=size, index=1 if bold else 0)
    return ImageFont.load_default()


def P(pt: tuple[int, int]) -> tuple[int, int]:
    return (pt[0] + OX, pt[1] + OY)


def rect(box):
    return (box[0] + OX, box[1] + OY, box[2] + OX, box[3] + OY)


def poly(points):
    return [P(p) for p in points]


def label(d: ImageDraw.ImageDraw, xy, text: str, size=22, fill="#31423c", bg=None, anchor="mm"):
    xy = P(xy)
    f = font(size, True)
    bb = d.textbbox(xy, text, font=f, anchor=anchor)
    if bg:
        pad = 8
        d.rounded_rectangle((bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad), radius=8, fill=bg)
    d.text(xy, text, font=f, fill=fill, anchor=anchor)


def line(d, points, fill, width, joint="curve"):
    d.line([P(p) for p in points], fill=fill, width=width, joint=joint)


def draw_plan() -> Image.Image:
    im = Image.new("RGB", CANVAS, "#f4eddf")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, CANVAS[0], 86), fill="#304e47")
    d.text((56, 25), "《山野食记》初始小镇空间规划 V3", font=font(36, True), fill="#fffaf0")
    d.text((58, 60), "仅用于确认地形、河流、道路、分区与建筑关系；尚未进行正式素材拼接", font=font(18), fill="#dbe8dc")

    # Map frame and a 32 px planning grid.
    d.rounded_rectangle(rect((0, 0, W, H)), radius=18, fill="#a8c995", outline="#728e72", width=4)
    for x in range(0, W + 1, TILE * 4):
        d.line((OX + x, OY, OX + x, OY + H), fill="#91b27f", width=1)
    for y in range(0, H + 1, TILE * 4):
        d.line((OX, OY + y, OX + W, OY + y), fill="#91b27f", width=1)

    # Three elevation bands: high source terrace, town terrace, lower river valley.
    d.polygon(poly([(0, 0), (1792, 0), (1792, 250), (1650, 250), (1580, 285), (1240, 270), (1130, 315), (650, 300), (520, 250), (0, 250)]), fill="#b6d98a")
    d.polygon(poly([(0, 250), (520, 250), (650, 300), (1130, 315), (1240, 270), (1580, 285), (1650, 250), (1792, 250), (1792, 700), (1540, 730), (1210, 690), (930, 720), (600, 690), (0, 740)]), fill="#d7dfa6")
    d.polygon(poly([(0, 740), (600, 690), (930, 720), (1210, 690), (1540, 730), (1792, 700), (1792, 1152), (0, 1152)]), fill="#a8c995")

    # Terrace edges / retaining lines. These are landform boundaries, not decorative borders.
    line(d, [(0, 250), (520, 250), (650, 300), (1130, 315)], "#6b8068", 9)
    line(d, [(1130, 315), (1240, 270), (1580, 285), (1792, 250)], "#6b8068", 9)
    line(d, [(0, 740), (600, 690), (930, 720), (1210, 690), (1540, 730), (1792, 700)], "#769474", 7)
    line(d, [(0, 262), (520, 262), (650, 312), (1130, 327)], "#d4bc86", 4)
    line(d, [(1130, 327), (1240, 282), (1580, 297), (1792, 262)], "#d4bc86", 4)

    # Upper source pool and waterfall. The waterfall is downstream of a visible pool and cliff lip.
    d.ellipse(rect((1395, 36, 1640, 150)), fill="#6fb8ce", outline="#3e8198", width=5)
    d.ellipse(rect((1430, 58, 1600, 126)), outline="#b3e6e9", width=3)
    d.rectangle(rect((1480, 143, 1560, 282)), fill="#6fa6b4", outline="#476d70", width=4)
    line(d, [(1490, 165), (1510, 205), (1498, 250)], "#d9f5ef", 9)
    line(d, [(1520, 160), (1536, 210), (1522, 270)], "#d9f5ef", 7)
    line(d, [(1550, 165), (1535, 224), (1552, 270)], "#d9f5ef", 6)
    line(d, [(1445, 280), (1588, 280)], "#4d6870", 10)
    label(d, (1518, 75), "上游水源池", 20, fill="#214f61", bg="#c8eef1")
    label(d, (1645, 205), "瀑布高差\n约4格", 18, fill="#214f61", bg="#c8eef1")

    # Main river: bank envelope first, then water. One continuous centerline from waterfall base to map exit.
    river = [(1515, 285), (1560, 420), (1670, 520), (1730, 650), (1690, 730), (1500, 800), (1500, 900), (900, 900), (750, 980), (600, 1080), (500, 1152)]
    line(d, river, "#587b67", 278)
    line(d, river, "#73a899", 254)
    line(d, river, "#4fafd0", 224)
    line(d, [(1498, 300), (1544, 420), (1655, 520), (1715, 650), (1675, 730), (1485, 800), (1485, 900), (885, 900), (735, 980), (585, 1080), (485, 1152)], "#b9e8e6", 4)
    # Alternating bank blocks communicate natural bank modules without drawing final sprites.
    for x, y in [(1610, 515), (1690, 625), (1600, 745), (1390, 815), (1120, 900), (900, 900), (730, 1000), (570, 1085)]:
        d.ellipse(rect((x - 35, y - 18, x + 35, y + 18)), fill="#809b77", outline="#54725e", width=3)
    label(d, (1390, 460), "连续河道\n上游→下游", 20, fill="#174f62", bg="#c9edf0")

    # Main road spine: continuous north/south route, including the only primary bridge.
    main_road = [(1200, 1152), (1200, 1030), (1200, 790), (1100, 730), (1000, 650), (875, 625), (850, 560), (850, 430)]
    line(d, main_road, "#98856d", 112)
    line(d, main_road, "#d7c39a", 88)
    # Bridge is drawn on top of the river at the exact crossing. Both bridge ends touch both bank edges.
    d.rounded_rectangle(rect((1146, 790, 1254, 1010)), radius=18, fill="#8e725d", outline="#544d43", width=4)
    d.rounded_rectangle(rect((1161, 790, 1239, 1010)), radius=14, fill="#d3aa75", outline="#815f47", width=4)
    for y in range(807, 1005, 24):
        d.line((OX + 1164, OY + y, OX + 1236, OY + y), fill="#98734f", width=3)
    label(d, (1200, 900), "主桥\n两岸连接", 18, fill="#4d392f", bg="#f8e7c4")

    # Continuous central plaza, one connected paving field rather than independent tiles.
    plaza = [(585, 385), (660, 335), (970, 335), (1050, 390), (1045, 560), (1000, 615), (650, 615), (570, 550)]
    d.polygon(poly(plaza), fill="#d3c8a9", outline="#786f60")
    d.line(poly(plaza + [plaza[0]]), fill="#eee0bc", width=8, joint="curve")
    # Plaza internal circulation loop, with no dead-end fragments.
    line(d, [(610, 490), (700, 425), (850, 405), (980, 450), (1010, 535), (920, 580), (730, 575), (610, 510), (610, 490)], "#b59b74", 26)
    line(d, [(610, 490), (700, 425), (850, 405), (980, 450), (1010, 535), (920, 580), (730, 575), (610, 510), (610, 490)], "#e5d0a2", 18)
    label(d, (810, 485), "中央广场\n连续铺装区", 28, fill="#594d42", bg="#f7edcf")

    # Secondary roads: one commercial east-west street, one residential lane, one wild path.
    for pts in [
        [(1000, 500), (1140, 500), (1320, 505), (1500, 520), (1580, 530)],
        [(650, 540), (560, 570), (490, 620), (420, 670), (350, 690)],
        [(1200, 1010), (980, 980), (780, 930), (650, 975), (500, 1010), (350, 1000), (260, 930)],
        [(1080, 610), (1180, 630), (1320, 660), (1450, 690), (1560, 700)],
    ]:
        line(d, pts, "#98856d", 88)
        line(d, pts, "#d7c39a", 64)
    label(d, (1385, 470), "商业街\n连续主街", 22, fill="#614e39", bg="#f8e7c4")
    label(d, (470, 620), "住宅巷道\n入户方向", 19, fill="#614e39", bg="#f8e7c4")
    label(d, (515, 980), "野外探索入口", 20, fill="#355c43", bg="#d8edc2")

    # Building footprints and entrance arrows. These are planning rectangles, not final sprites.
    buildings = [
        ("市政厅", (730, 285, 970, 385), (850, 410), "civic"),
        ("餐厅 / 料理工坊", (1060, 430, 1305, 540), (1185, 570), "commercial"),
        ("裁缝店 / 制衣工坊", (1280, 445, 1505, 550), (1400, 580), "commercial"),
        ("温室 / 花店", (1040, 605, 1220, 700), (1130, 600), "commercial"),
        ("陶艺 / 餐具工坊", (1240, 610, 1410, 700), (1320, 600), "workshop"),
        ("木工 / 家具工坊", (1440, 620, 1590, 735), (1515, 610), "workshop"),
        ("玩家住宅", (235, 505, 500, 625), (370, 675), "home"),
    ]
    fills = {"civic": "#b7a3d2", "commercial": "#e9b77f", "workshop": "#ca9972", "home": "#d8b76f"}
    for name, b, door, cat in buildings:
        d.rounded_rectangle(rect(b), radius=12, fill=fills[cat], outline="#554b45", width=4)
        d.line((OX + (b[0] + b[2]) // 2, OY + b[3], OX + door[0], OY + door[1]), fill="#4c6d5b", width=4)
        label(d, ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2), name, 18, fill="#403936", bg="#fff2d8")
        d.ellipse((OX + door[0] - 7, OY + door[1] - 7, OX + door[0] + 7, OY + door[1] + 7), fill="#4c6d5b")

    # Complete residential yard envelope, with clear gate and loop path.
    yard = [(120, 450), (550, 450), (585, 560), (540, 760), (180, 770), (100, 650)]
    d.polygon(poly(yard), fill="#b8d58d", outline="#69855d", width=4)
    line(d, [(370, 675), (370, 715), (270, 735), (185, 685), (180, 575), (240, 520)], "#d7c39a", 42)
    label(d, (330, 475), "住宅完整庭院\n围合绿地 + 环形步道", 20, fill="#31573b", bg="#e3f2c9")
    d.ellipse(rect((335, 662, 405, 690)), fill="#d8b76f", outline="#6d573b", width=3)
    label(d, (370, 700), "入户门", 16, fill="#5a4938")

    # Workshop yard and attached river platform: platform touches bank, not floating in water.
    d.rounded_rectangle(rect((1630, 740, 1770, 820)), radius=10, fill="#bd9873", outline="#644d3c", width=4)
    line(d, [(1660, 775), (1690, 775)], "#e3c08d", 10)
    label(d, (1700, 780), "滨水平台\n东岸接触", 17, fill="#563f30", bg="#f8e7c4")

    # Cliff and wild-side contour symbols.
    for x, y in [(120, 820), (240, 850), (360, 875), (1560, 260), (1680, 310)]:
        d.arc(rect((x - 52, y - 30, x + 52, y + 30)), 190, 350, fill="#607a64", width=5)
        d.arc(rect((x - 44, y - 20, x + 44, y + 20)), 190, 350, fill="#d1bd84", width=4)
    label(d, (190, 875), "野外高差 / 崖地", 19, fill="#425d49", bg="#d7ebc9")
    label(d, (1640, 330), "上游高台", 18, fill="#425d49", bg="#d7ebc9")

    # Tree distribution envelopes as light planning symbols, not final asset sprites.
    tree_groups = [
        ("住宅 / 庭院树组", (105, 405, 560, 780), "#6a9d5a"),
        ("广场景观树组", (420, 175, 1120, 330), "#708e59"),
        ("温和果园边缘", (25, 145, 690, 285), "#7da75e"),
        ("河岸垂柳带", (520, 700, 1450, 940), "#5f9b80"),
        ("山地坚果树组", (0, 760, 450, 1120), "#648159"),
    ]
    for name, b, col in tree_groups:
        d.rounded_rectangle(rect(b), radius=18, outline=col, width=3)
        label(d, ((b[0] + b[2]) // 2, b[1] + 20), name, 16, fill=col, bg="#eef5dd")

    # North arrow, scale, and legend.
    d.polygon([P((1710, 70)), P((1696, 112)), P((1724, 112))], fill="#304e47")
    d.line((OX + 1710, OY + 112, OX + 1710, OY + 150), fill="#304e47", width=4)
    label(d, (1710, 45), "N", 22, fill="#304e47")
    d.line((OX + 30, OY + H + 42, OX + 190, OY + H + 42), fill="#304e47", width=5)
    d.text((OX + 35, OY + H + 52), "160 px = 5个基础格", font=font(17), fill="#304e47")

    legend_x, legend_y = 80, 1320
    d.rounded_rectangle((legend_x, legend_y, 2140, 1395), radius=14, fill="#fffaf0", outline="#d4c8b6", width=2)
    entries = [("#d7dfa6", "城镇台地"), ("#a8c995", "河谷低地"), ("#4fafd0", "连续河道"), ("#d7c39a", "连续道路"), ("#b7a3d2", "市政功能"), ("#e9b77f", "商业功能"), ("#ca9972", "生产工坊"), ("#d8b76f", "玩家住宅")]
    x = legend_x + 22
    for color, txt in entries:
        d.rounded_rectangle((x, legend_y + 23, x + 28, legend_y + 51), radius=5, fill=color, outline="#777064")
        d.text((x + 38, legend_y + 24), txt, font=font(17), fill="#3f4b43")
        x += 245
    return im


def manifest() -> dict:
    return {
        "pack": "山野食记 初始小镇空间规划 V3",
        "status": "spatial_design_only_no_sprite_assembly",
        "map_size": [W, H],
        "tile_base": [32, 32],
        "logical_viewport": [768, 512],
        "elevation": {
            "upper_source_terrace": {"level": 2, "bounds": [0, 0, 1792, 315], "purpose": "upstream_pool_waterfall_source_and_overlook"},
            "town_terrace": {"level": 1, "bounds": [0, 250, 1792, 740], "purpose": "town_hall_plaza_commerce_residence_workshops"},
            "lower_valley": {"level": 0, "bounds": [0, 690, 1792, 1152], "purpose": "riverbanks_wild_entrance_bridge_approach"},
            "river_channel": {"level": -1, "width_px": [190, 230], "purpose": "continuous_downstream_channel"},
            "waterfall": {"drop_levels": 4, "source_pool": [1395, 36, 1640, 150], "lip_y": 280, "base_pool_y": 420},
        },
        "river": {
        "centerline": [[1515, 285], [1560, 420], [1670, 520], [1730, 650], [1690, 730], [1500, 800], [1500, 900], [900, 900], [750, 980], [600, 1080], [500, 1152]],
            "bank_rule": "bank envelope must be continuous before water surface; no isolated water sprite islands",
            "bridge_crossings": [{"id": "main_bridge", "footprint": [1146, 790, 1254, 1010], "connects": ["town_terrace_northwest", "wild_entrance_southwest"], "approach_axis": "north_south"}],
            "waterfront_platforms": [{"id": "workshop_platform", "footprint": [1630, 740, 1770, 820], "bank_contact": "east_bank_at_x_1630", "rule": "must share edge with bank"}],
        },
        "roads": {
            "main_spine": [[1200, 1152], [1200, 1030], [1200, 790], [1100, 730], [1000, 650], [875, 625], [850, 560], [850, 430]],
            "commercial_street": [[1000, 500], [1140, 500], [1320, 505], [1500, 520], [1580, 530]],
            "residential_lane": [[650, 540], [560, 570], [490, 620], [420, 670], [350, 690]],
            "wild_path": [[1200, 1010], [980, 980], [780, 930], [650, 975], [500, 1010], [350, 1000], [260, 930]],
            "workshop_lane": [[1080, 610], [1180, 630], [1320, 660], [1450, 690], [1560, 700]],
            "width_rules": {"main_spine": 88, "secondary_roads": 64, "plaza_loop": 64, "minimum_building_entrance_clearance": 96},
            "continuity_rule": "every paved segment must connect to plaza, bridge, building entrance, or wild exit; no decorative dead-end patches",
        },
        "zones": {
            "central_plaza": [570, 335, 1050, 615],
            "commercial_street": [1000, 410, 1750, 580],
            "workshop_market": [1040, 580, 1750, 760],
            "player_home_yard": [100, 450, 585, 770],
            "wild_entrance": [0, 760, 620, 1120],
            "river_corridor": [400, 250, 1792, 1152],
            "upper_overlook": [1200, 0, 1792, 315],
        },
        "buildings": {
            "town_hall": {"footprint": [730, 285, 970, 385], "entrance": [850, 410], "fronts_to": "central_plaza"},
            "restaurant_bakery": {"footprint": [1060, 430, 1305, 540], "entrance": [1185, 570], "fronts_to": "commercial_street"},
            "tailor_shop": {"footprint": [1280, 445, 1505, 550], "entrance": [1400, 580], "fronts_to": "commercial_street"},
            "greenhouse_flower_shop": {"footprint": [1040, 605, 1220, 700], "entrance": [1130, 600], "fronts_to": "workshop_market"},
            "pottery_workshop": {"footprint": [1240, 610, 1410, 700], "entrance": [1320, 600], "fronts_to": "workshop_market"},
            "carpentry_workshop": {"footprint": [1440, 620, 1590, 735], "entrance": [1515, 610], "fronts_to": "workshop_market"},
            "player_residence": {"footprint": [235, 505, 500, 625], "entrance": [370, 675], "yard": [100, 450, 585, 770], "fronts_to": "residential_lane"},
        },
        "tree_distribution": {
            "residential_courtyard": ["magnolia", "osmanthus", "cherry", "peach", "persimmon"],
            "civic_landscape": ["ginkgo", "red_maple", "white_birch", "chinese_parasol", "oak"],
            "warm_orchard_edge": ["orange", "lemon", "mandarin", "pear", "peach", "cherry"],
            "wet_riverbank": ["weeping_willow"],
            "mountain_wild_edge": ["chestnut", "walnut", "oak"],
            "reserved_later_regions": ["fig", "olive", "pomegranate"],
        },
        "assembly_gate": [
            "confirm river centerline and bank envelope",
            "confirm bridge endpoints touch both banks",
            "confirm plaza is one continuous paved polygon",
            "confirm each building entrance has a connected road",
            "confirm residence yard is enclosed and connected",
            "confirm waterfall source, lip, body and base pool are vertically ordered",
            "confirm tree crowns do not overlap reserved entrances or each other unnaturally",
        ],
    }


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    plan = draw_plan()
    plan.save(OUT / "A_spatial_plan_v3_1792x1152.png", quality=95)
    (OUT / "spatial_plan_manifest.json").write_text(json.dumps(manifest(), ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "README.md").write_text(
        "# 初始小镇空间规划 V3\n\n"
        "本目录只包含地形、河流、高差、道路、功能分区和建筑位置规划，不包含正式Sprite拼接。\n\n"
        "进入下一阶段前，应先确认 `A_spatial_plan_v3_1792x1152.png` 与 `spatial_plan_manifest.json` 中的连续河道、桥梁两岸连接、瀑布上游水源、道路连通、住宅庭院及功能分区。\n",
        encoding="utf-8",
    )
    zip_base = ROOT / "outputs" / "山野食记-初始小镇空间规划-v3"
    if zip_base.with_suffix(".zip").exists():
        zip_base.with_suffix(".zip").unlink()
    shutil.make_archive(str(zip_base), "zip", OUT)
    print(OUT)


if __name__ == "__main__":
    main()
