
(() => {
  const map = window.MAP_DATA;
  const canvas = document.getElementById('game');
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  const img = {};
  const names = new Set(Object.values(map.ground).flat ? [] : []);
  const needed = ['player_house','grocery','bridge','tree_magnolia','tree_cherry','flowers_white','shrub','flowerbed','bench','fence','rock_mossy','lamp'];
  for (const k of needed) { img[k] = new Image(); img[k].src = `assets/${k}.png`; }
  const tileNames = new Set();
  for (const rows of [map.ground, map.water, map.banks, map.cliffs, map.stairs, map.road]) {
    if (Array.isArray(rows)) rows.flat().forEach(n => tileNames.add(n)); else Object.values(rows).forEach(n => tileNames.add(n));
  }
  tileNames.delete('bridge_deck');
  for (const k of tileNames) { img[k] = new Image(); img[k].src = `assets/${k}.png`; }
  img.player = new Image(); img.player.src = 'assets/player.png';
  const keys = {};
  addEventListener('keydown', e => { keys[e.key.toLowerCase()] = true; if (['arrowup','arrowdown','arrowleft','arrowright',' '].includes(e.key.toLowerCase())) e.preventDefault(); });
  addEventListener('keyup', e => keys[e.key.toLowerCase()] = false);
  const p = {...map.player};
  const blocked = new Set(map.blocked_tiles.map(a => a.join(',')));
  const bridge = new Set(map.bridge_tiles.map(a => a.join(',')));
  const stairs = new Set(map.stair_tiles.map(a => a.join(',')));
  function tileAt(x,y){ return `${Math.floor(x/map.tile_size)},${Math.floor(y/map.tile_size)}`; }
  function canWalk(x,y){
    const r = p.collision_radius;
    const pts = [[x-r,y],[x+r,y],[x,y-r],[x,y+r]];
    for (const [px,py] of pts) {
      const tx=Math.floor(px/map.tile_size), ty=Math.floor(py/map.tile_size);
      if(tx<0||ty<0||tx>=map.width||ty>=map.height) return false;
      const k=`${tx},${ty}`;
      if(blocked.has(k) && !bridge.has(k) && !stairs.has(k)) return false;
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
  function drawWorld(){
    ctx.clearRect(0,0,768,512);
    for(let y=0;y<map.height;y++)for(let x=0;x<map.width;x++)drawTile(map.ground[y][x],x,y);
    for(const [k,n] of Object.entries(map.water)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for(const [k,n] of Object.entries(map.banks)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for(const [k,n] of Object.entries(map.cliffs)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for(const [k,n] of Object.entries(map.stairs)){const [x,y]=k.split(',').map(Number);drawTile(n,x,y)}
    for(const [k,n] of Object.entries(map.road)){const [x,y]=k.split(',').map(Number);drawTile(n==='bridge_deck'?'stone_center_b':n,x,y)}
    const objects=[];
    for(const s of map.sprites)objects.push({...s,kind:'sprite'});
    objects.push({id:'player',asset:'player',x:p.x,y:p.y,scale:1,anchor_y:p.y,z:20,kind:'player'});
    objects.sort((a,b)=>(a.anchor_y-b.anchor_y)||(a.z-b.z));
    for(const s of objects){
      const source=img[s.asset]; if(!source.complete)continue;
      const scale=s.scale||1, w=Math.round(source.width*scale), h=Math.round(source.height*scale);
      ctx.drawImage(source,Math.round(s.x-w/2),Math.round(s.y-h),w,h);
    }
    ctx.fillStyle='rgba(20,35,30,.76)';ctx.fillRect(10,10,250,28);ctx.fillStyle='#fff5de';ctx.font='13px system-ui';ctx.fillText('山野食记 · Tileset最小场景',18,29);
  }
  function loop(){update();drawWorld();requestAnimationFrame(loop)}
  Promise.all(Object.values(img).map(i=>new Promise(r=>{i.onload=r;i.onerror=r}))).then(loop);
})();
