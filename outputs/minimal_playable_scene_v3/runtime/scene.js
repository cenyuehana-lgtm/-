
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
