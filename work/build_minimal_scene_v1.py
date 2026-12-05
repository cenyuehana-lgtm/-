from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
TILES = ROOT / "outputs" / "terrain_tileset_v6"
V3 = ROOT / "outputs" / "architecture_reference_v3" / "B_standardized"
V4 = ROOT / "outputs" / "environment_asset_v4"
V5 = ROOT / "outputs" / "tree_asset_v5" / "B_trees"
V1 = ROOT / "outputs" / "initial_town_slice_v1"
CHARACTER = ROOT / "outputs" / "asset_test_v1" / "B_assets" / "characters" / "preview_field_composite_6x4.png"
OUT = ROOT / "outputs" / "minimal_playable_scene_v3"
W, H, TILE = 24, 16, 32
VW, VH = 768, 512


ASSETS = {
    "player_house": V1 / "assets" / "buildings" / "player_residence.png",
    "grocery": ROOT / "outputs" / "initial_town_slice_v4" / "assets" / "buildings" / "grocery_store.png",
    "bridge": V4 / "B_facilities" / "standardized" / "bridge_wood.png",
    "tree_magnolia": V5 / "landscape" / "magnolia.png",
    "tree_cherry": V5 / "fruit" / "cherry" / "flowering.png",
    "flowers_white": V4 / "B_vegetation" / "standardized" / "flowers_white.png",
    "shrub": V4 / "B_vegetation" / "standardized" / "shrub_hydrangea.png",
    "flowerbed": V4 / "B_facilities" / "standardized" / "flowerbed_cottage.png",
    "bench": V4 / "B_facilities" / "standardized" / "bench_wood.png",
    "fence": V4 / "B_facilities" / "standardized" / "fence_straight.png",
    "rock_mossy": V4 / "B_vegetation" / "standardized" / "rock_mossy.png",
    "lamp": V4 / "B_facilities" / "standardized" / "lamp_village.png",
}


def load(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def tile(name: str) -> Image.Image:
    return load(TILES / "tiles" / f"{name}.png")


def paste_scaled(base: Image.Image, im: Image.Image, x: int, y: int, scale: float = 1.0, anchor="bottom"):
    if scale != 1.0:
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.NEAREST)
    if anchor == "bottom":
        base.alpha_composite(im, (round(x - im.width / 2), round(y - im.height)))
    else:
        base.alpha_composite(im, (x, y))


def build_map_data() -> dict:
    # The slice is organized like a small town district: a readable north-south
    # street, two independent lots with front yards, a central paved node, a
    # river at the southern edge, and one bridge that continues the street.
    ground = []
    for y in range(H):
        row = []
        for x in range(W):
            row.append("grass_center_b" if (x * 13 + y * 5) % 37 in (0, 1, 2) else "grass_center_a")
        ground.append(row)

    river_x = range(W)
    water = {(x, 11): ("water_center_b" if x % 5 == 0 else "water_center_a") for x in river_x}
    banks = {(x, y): "bank_n" for x in river_x for y in (10, 12)}
    flipped_banks = [f"{x},12" for x in river_x]

    # Highland is a shallow upper-left terrace with a short visible stair run.
    cliffs = {(x, 3): "cliff_face_center" for x in range(0, 4)}
    cliffs[(0, 3)] = "cliff_end_w"
    cliffs[(3, 3)] = "cliff_end_e"
    stairs = {(3, 4): "stairs_01", (3, 5): "stairs_02", (3, 6): "stairs_03"}

    road = {}
    # Plaza node in front of the two lots.
    for x in range(8, 16):
        for y in range(6, 9):
            road[(x, y)] = "plaza_stone_a" if (x + y) % 3 else "plaza_stone_b"
    road[(15, 8)] = "stone_center_b"
    # House lane: a short branch with a proper front walk, not a road behind the facade.
    for x in range(3, 9):
        road[(x, 9)] = "stone_center_a"
    for y in (8, 9):
        road[(8, y)] = "stone_center_a"
    # Shop front walk joins the main street at a right-angle node.
    for x in range(13, 19):
        road[(x, 9)] = "stone_center_a"
    # Stair landing joins the upper terrace to the town street.
    for x, y in [(3, 7), (4, 7), (5, 7), (6, 7), (7, 7), (7, 8), (6, 6)]:
        road[(x, y)] = "stone_center_a"
    # Stone approaches end on dry land. The existing wooden deck spans the
    # river diagonally, so its walkable footprint follows that same angle.
    road[(17, 10)] = "stone_center_a"
    road[(14, 12)] = "stone_center_a"
    for x, y in [(14, 13), (14, 14), (13, 14), (13, 15)]:
        road[(x, y)] = "stone_center_a"
    road_crops = {"17,10": [0, 15], "14,12": [17, 32]}
    bridge = {
        "sprite": {"id": "river_bridge", "asset": "bridge", "x": 512, "y": 435, "scale": 0.86},
        "north_landing": [558, 331],
        "south_landing": [465, 409],
        "deck_centerline": [[558, 331], [530, 348], [505, 363], [482, 389], [465, 409]],
        "half_width": 17,
    }

    building_collisions = [
        {"id": "player_house", "rect": [135, 170, 350, 294], "entrance": [240, 318]},
        {"id": "grocery_store", "rect": [475, 142, 700, 274], "entrance": [585, 298]},
    ]
    sprites = [
        {"id": "player_house", "asset": "player_house", "x": 240, "y": 320, "scale": 0.46, "anchor_y": 320, "z": 10},
        {"id": "grocery_store", "asset": "grocery", "x": 585, "y": 298, "scale": 0.48, "anchor_y": 298, "z": 10},
        {"id": "tree_back", "asset": "tree_magnolia", "x": 78, "y": 156, "scale": 0.42, "anchor_y": 156, "z": 5},
        {"id": "tree_upper_right", "asset": "tree_magnolia", "x": 704, "y": 126, "scale": 0.32, "anchor_y": 126, "z": 5},
        {"id": "tree_front", "asset": "tree_cherry", "x": 720, "y": 448, "scale": 0.38, "anchor_y": 448, "z": 15},
        {"id": "shrub_lot", "asset": "shrub", "x": 365, "y": 330, "scale": 0.34, "anchor_y": 330, "z": 12},
        {"id": "flowers_lot", "asset": "flowers_white", "x": 118, "y": 330, "scale": 0.34, "anchor_y": 330, "z": 12},
        {"id": "flowerbed_plaza", "asset": "flowerbed", "x": 402, "y": 300, "scale": 0.36, "anchor_y": 300, "z": 12},
        {"id": "bench_plaza", "asset": "bench", "x": 432, "y": 305, "scale": 0.38, "anchor_y": 305, "z": 12},
        {"id": "fence_house", "asset": "fence", "x": 118, "y": 322, "scale": 0.35, "anchor_y": 322, "z": 12},
        {"id": "lamp_plaza", "asset": "lamp", "x": 420, "y": 244, "scale": 0.34, "anchor_y": 244, "z": 12},
        {"id": "rock_right", "asset": "rock_mossy", "x": 742, "y": 430, "scale": 0.42, "anchor_y": 430, "z": 12},
    ]
    return {
        "width": W, "height": H, "tile_size": TILE, "viewport": [VW, VH],
        "layers": [
            {"order": 1, "id": "ground", "source": "ground"},
            {"order": 2, "id": "water", "source": "water"},
            {"order": 3, "id": "elevation", "source": "cliffs/stairs"},
            {"order": 4, "id": "roads", "source": "road"},
            {"order": 5, "id": "banks", "source": "banks"},
            {"order": 6, "id": "decoration", "source": "map-decorations"},
            {"order": 7, "id": "buildings_facilities", "source": "sprites"},
            {"order": 8, "id": "vegetation_props", "source": "sprites"},
            {"order": 9, "id": "actors", "source": "player+npcs"},
            {"order": 10, "id": "foreground_dynamic", "source": "runtime"},
        ],
        "ground": ground, "water": {f"{x},{y}": n for (x, y), n in water.items()},
        "banks": {f"{x},{y}": n for (x, y), n in banks.items()},
        "flipped_banks": flipped_banks,
        "cliffs": {f"{x},{y}": n for (x, y), n in cliffs.items()},
        "stairs": {f"{x},{y}": n for (x, y), n in stairs.items()},
        "road": {f"{x},{y}": n for (x, y), n in road.items()},
        "blocked_tiles": [[x, y] for x, y in sorted(cliffs)],
        "stair_tiles": [[x, y] for x, y in stairs],
        "bridge": bridge,
        "river_water_y": [335, 401],
        "road_crops": road_crops,
        "height_regions": [{"id": "highland", "bounds": [0, 0, 4, 3], "height": 2}, {"id": "town", "bounds": [0, 3, 24, 11], "height": 1}, {"id": "river_valley", "bounds": [0, 13, 24, 16], "height": 0}],
        "building_collisions": building_collisions,
        "entries": [
            {"id": "player_house_entrance", "position": [240, 318], "target": "player_house"},
            {"id": "grocery_store_entrance", "position": [585, 298], "target": "grocery_store"},
            {"id": "bridge_north_entry", "position": bridge["north_landing"], "target": "river_bridge"},
            {"id": "bridge_south_entry", "position": bridge["south_landing"], "target": "river_bridge"},
        ],
        "collision": {
            "blocked_tiles": "blocked_tiles",
            "water_band": "river_water_y",
            "water_crossing": "bridge",
            "building_rectangles": "building_collisions",
            "height_source": "height_regions",
        },
        "occlusion": {"anchor": "foot_y", "sort": ["anchor_y", "z"], "dynamic_foreground": True},
        "sprites": sprites,
        "player": {"x": 430, "y": 286, "speed": 2.3, "collision_radius": 11, "height": 1},
    }


def build_preview(data: dict) -> Image.Image:
    im = Image.new("RGBA", (VW, VH))
    for y in range(H):
        for x in range(W):
            im.alpha_composite(tile(data["ground"][y][x]), (x * TILE, y * TILE))
    for key, name in data["water"].items():
        x, y = map(int, key.split(",")); im.alpha_composite(tile(name), (x * TILE, y * TILE))
    for key, name in data["banks"].items():
        x, y = map(int, key.split(","))
        bank = tile(name)
        if key in data["flipped_banks"]:
            bank = ImageOps.flip(bank)
        im.alpha_composite(bank, (x * TILE, y * TILE))
    for key, name in data["cliffs"].items():
        x, y = map(int, key.split(",")); im.alpha_composite(tile(name), (x * TILE, y * TILE))
    for key, name in data["stairs"].items():
        x, y = map(int, key.split(",")); im.alpha_composite(tile(name), (x * TILE, y * TILE))
    for key, name in data["road"].items():
        x, y = map(int, key.split(","))
        top, bottom = data["road_crops"].get(key, (0, TILE))
        im.alpha_composite(tile(name).crop((0, top, TILE, bottom)), (x * TILE, y * TILE + top))
    bridge = data["bridge"]["sprite"]
    paste_scaled(im, load(ASSETS[bridge["asset"]]), bridge["x"], bridge["y"], bridge["scale"])
    # Sort independent objects by foot anchor.
    obj = []
    for s in data["sprites"]:
        obj.append((s["anchor_y"], s["z"], s))
    obj.append((data["player"]["y"], 20, {"id": "player", "asset": "player", "x": data["player"]["x"], "y": data["player"]["y"], "scale": 1.0}))
    for _, _, s in sorted(obj, key=lambda item: item[:2]):
        src = ASSETS[s["asset"]]
        paste_scaled(im, load(src), s["x"], s["y"], s.get("scale", 1.0))
    return im


def write_runtime(data: dict):
    runtime = OUT / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    assets = runtime / "assets"
    assets.mkdir(exist_ok=True)
    for key, path in ASSETS.items():
        shutil.copy2(path, assets / f"{key}.png")
    for p in (TILES / "tiles").glob("*.png"):
        shutil.copy2(p, assets / p.name)
    (runtime / "map_data.js").write_text("window.MAP_DATA = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")
    (runtime / "scene.js").write_text(RUNTIME_JS, encoding="utf-8")
    (runtime / "index.html").write_text(RUNTIME_HTML, encoding="utf-8")
    (runtime / "README.md").write_text(
        "# 山野食记最小可运行场景 V3\n\n"
        "解压后用浏览器打开 `runtime/index.html`。用方向键或 WASD 移动，沿木桥斜向跨河。\n",
        encoding="utf-8",
    )


RUNTIME_HTML = """<!doctype html>
<html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>山野食记 · 最小可运行场景</title>
<style>html,body{margin:0;background:#1f312d;color:#f8f0df;font-family:system-ui,sans-serif;height:100%;display:grid;place-items:center}#wrap{display:flex;flex-direction:column;gap:10px;align-items:center}canvas{width:768px;height:512px;image-rendering:pixelated;image-rendering:crisp-edges;border:4px solid #d7c39a;box-shadow:0 12px 40px #08110f}small{opacity:.85}</style>
</head><body><div id=\"wrap\"><canvas id=\"game\" width=\"768\" height=\"512\"></canvas><small>方向键 / WASD 移动 · 可走台阶与桥梁 · 水面、悬崖和建筑不可通行</small></div><script src=\"map_data.js\"></script><script src=\"scene.js\"></script></body></html>"""


RUNTIME_JS = r"""
(() => {
  const map = window.MAP_DATA;
  const canvas = document.getElementById('game');
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  const img = {};
  const needed = ['player_house','grocery','bridge','tree_magnolia','tree_cherry','flowers_white','shrub','flowerbed','bench','fence','rock_mossy','lamp'];
  for (const k of needed) { img[k] = new Image(); img[k].src = `assets/${k}.png`; }
  const tileNames = new Set();
  for (const rows of [map.ground, map.water, map.banks, map.cliffs, map.stairs, map.road]) {
    if (Array.isArray(rows)) rows.flat().forEach(n => tileNames.add(n)); else Object.values(rows).forEach(n => tileNames.add(n));
  }
  for (const k of tileNames) { img[k] = new Image(); img[k].src = `assets/${k}.png`; }
  img.player = new Image(); img.player.src = 'assets/player.png';
  const keys = {};
  addEventListener('keydown', e => { keys[e.key.toLowerCase()] = true; if (['arrowup','arrowdown','arrowleft','arrowright',' '].includes(e.key.toLowerCase())) e.preventDefault(); });
  addEventListener('keyup', e => keys[e.key.toLowerCase()] = false);
  const p = {...map.player};
  const blocked = new Set(map.blocked_tiles.map(a => a.join(',')));
  const flippedBanks = new Set(map.flipped_banks);
  const [waterTop, waterBottom] = map.river_water_y;
  const {deck_centerline: deckCenterline, half_width: bridgeWidth} = map.bridge;
  const stairs = new Set(map.stair_tiles.map(a => a.join(',')));
  function onBridge(x, y) {
    for (let i = 1; i < deckCenterline.length; i++) {
      const [fromX, fromY] = deckCenterline[i - 1];
      const [toX, toY] = deckCenterline[i];
      const segmentX = toX - fromX, segmentY = toY - fromY;
      const dx = x - fromX, dy = y - fromY;
      const t = Math.max(0, Math.min(1, (dx * segmentX + dy * segmentY) / (segmentX ** 2 + segmentY ** 2)));
      if ((dx - t * segmentX) ** 2 + (dy - t * segmentY) ** 2 <= bridgeWidth ** 2) return true;
    }
    return false;
  }
  function canWalk(x,y){
    const r = p.collision_radius;
    const pts = [[x,y],[x-r,y],[x+r,y],[x,y-r],[x,y+r]];
    for (const [px,py] of pts) {
      const tx=Math.floor(px/map.tile_size), ty=Math.floor(py/map.tile_size);
      if(tx<0||ty<0||tx>=map.width||ty>=map.height) return false;
      const k=`${tx},${ty}`;
      if(blocked.has(k) && !stairs.has(k)) return false;
      if(py >= waterTop && py < waterBottom && !onBridge(px, py)) return false;
    }
    for (const b of map.building_collisions) {
      const [x0,y0,x1,y1]=b.rect;
      if(x+r>x0&&x-r<x1&&y+r>y0&&y-r<y1) return false;
    }
    return true;
  }
  function update(){
    let dx=0,dy=0;
    if(keys['arrowleft']||keys['a'])dx-=1; if(keys['arrowright']||keys['d'])dx+=1;
    if(keys['arrowup']||keys['w'])dy-=1; if(keys['arrowdown']||keys['s'])dy+=1;
    if(dx||dy){ const l=Math.hypot(dx,dy)||1; dx=dx/l*p.speed; dy=dy/l*p.speed; if(canWalk(p.x+dx,p.y))p.x+=dx; if(canWalk(p.x,p.y+dy))p.y+=dy; }
  }
  function drawTile(name,x,y){ctx.drawImage(img[name],x*32,y*32,32,32)}
  function drawSprite(sprite) {
    const source = img[sprite.asset];
    const scale = sprite.scale || 1;
    const width = Math.round(source.width * scale), height = Math.round(source.height * scale);
    ctx.drawImage(source, Math.round(sprite.x - width / 2), Math.round(sprite.y - height), width, height);
  }
  function drawWorld(){
    ctx.clearRect(0,0,768,512);
    for(let y=0;y<map.height;y++)for(let x=0;x<map.width;x++)drawTile(map.ground[y][x],x,y);
    for(const [k,n] of Object.entries(map.water)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for (const [key, name] of Object.entries(map.banks)) {
      const [x, y] = key.split(',').map(Number);
      if (flippedBanks.has(key)) {
        ctx.save();
        ctx.translate(x * 32, (y + 1) * 32);
        ctx.scale(1, -1);
        drawTile(name, 0, 0);
        ctx.restore();
      } else {
        drawTile(name, x, y);
      }
    }
    for(const [k,n] of Object.entries(map.cliffs)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for(const [k,n] of Object.entries(map.stairs)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for (const [key, name] of Object.entries(map.road)) {
      const [x, y] = key.split(',').map(Number);
      const [top, bottom] = map.road_crops[key] || [0, 32];
      const height = bottom - top;
      ctx.drawImage(img[name], 0, top, 32, height, x * 32, y * 32 + top, 32, height);
    }
    drawSprite(map.bridge.sprite);
    const objects=[];
    for(const s of map.sprites)objects.push({...s,kind:'sprite'});
    objects.push({id:'player',asset:'player',x:p.x,y:p.y,scale:1,anchor_y:p.y,z:20,kind:'player'});
    objects.sort((a,b)=>(a.anchor_y-b.anchor_y)||(a.z-b.z));
    for (const sprite of objects) drawSprite(sprite);
    ctx.fillStyle='rgba(20,35,30,.76)';ctx.fillRect(10,10,250,28);ctx.fillStyle='#fff5de';ctx.font='13px system-ui';ctx.fillText('山野食记 · Tileset最小场景',18,29);
  }
  function loop(){update();drawWorld();requestAnimationFrame(loop)}
  Promise.all(Object.values(img).map(i=>new Promise(r=>{i.onload=r;i.onerror=r}))).then(loop);
})();
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # The confirmed character sheet is a 6×4 preview atlas. Extract one 48×64
    # frame so the runtime and static preview use the same independent sprite.
    player_path = OUT / "player.png"
    sheet = load(CHARACTER)
    frame_w, frame_h = sheet.width // 6, sheet.height // 4
    sheet.crop((0, 0, frame_w, frame_h)).save(player_path)
    ASSETS["player"] = player_path
    data = build_map_data()
    (OUT / "map_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    preview = build_preview(data)
    preview.convert("RGB").save(OUT / "A_minimal_scene_768x512.png")
    preview.resize((1536, 1024), Image.Resampling.NEAREST).convert("RGB").save(OUT / "B_minimal_scene_1536x1024_nearest.png")
    write_runtime(data)
    zip_base = ROOT / "outputs" / "山野食记-最小可运行场景-v3"
    shutil.make_archive(str(zip_base), "zip", OUT)
    print(OUT)


if __name__ == "__main__":
    main()
