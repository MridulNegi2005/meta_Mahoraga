const rad = Math.PI / 180;
const wearCache = new Map();

// Fixed marks in material coordinates: they travel with the metal, not the
// screen, and never flicker into a new random pattern during rotation.
function surfaceWear(key) {
  if (wearCache.has(key)) return wearCache.get(key);
  let seed = [...key].reduce((value, char) => (value * 31 + char.charCodeAt(0)) >>> 0, 73);
  const random = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const marks = Array.from({ length: 4 }, (_, index) => {
    const u = .15 + random() * .7, v = .15 + random() * .7;
    const width = .06 + random() * .18, height = .06 + random() * .2;
    return Array.from({ length: 7 }, (_, corner) => {
      const a = corner * Math.PI * 2 / 7;
      const roughness = .5 + random() * .5;
      return [Math.max(.035, Math.min(.965, u + Math.cos(a) * width * roughness)),
        Math.max(.035, Math.min(.965, v + Math.sin(a) * height * roughness)), index % 2];
    });
  });
  wearCache.set(key, marks);
  return marks;
}

export function wheelGeometry(settings, rotation) {
  const yaw = settings.yaw * rad, pitch = settings.pitch * rad, roll = settings.roll * rad;
  function project(x, y) {
    const vertical = y * Math.cos(pitch);
    const pitchedDepth = y * Math.sin(pitch);
    const side = x * Math.cos(yaw) - pitchedDepth * Math.sin(yaw);
    const depth = x * Math.sin(yaw) + pitchedDepth * Math.cos(yaw) + settings.z;
    const scale = settings.scale * settings.perspective / Math.max(80, settings.perspective + depth);
    return { x: (side * Math.cos(roll) - vertical * Math.sin(roll)) * scale,
      y: (side * Math.sin(roll) + vertical * Math.cos(roll)) * scale, depth, scale };
  }
  const elements = [];
  function polygon(key, points, kind) {
    const projected = points.map(([x, y]) => project(x, y));
    const depth = projected.reduce((sum, p) => sum + p.depth, 0) / projected.length;
    const patina = ["", ""];
    for (const mark of surfaceWear(key)) {
      const path = mark.map(([u,v], index) => {
        const x = points[0][0]*(1-u)*(1-v)+points[1][0]*u*(1-v)+points[2][0]*u*v+points[3][0]*(1-u)*v;
        const y = points[0][1]*(1-u)*(1-v)+points[1][1]*u*(1-v)+points[2][1]*u*v+points[3][1]*(1-u)*v;
        const p = project(x,y);
        return `${index ? "L" : "M"}${p.x} ${p.y}`;
      }).join(" ")+"Z";
      patina[mark[0][2]] += path;
    }
    elements.push({ key, kind, depth,
      patina,
      edges:`M${projected[0].x} ${projected[0].y}L${projected[1].x} ${projected[1].y}M${projected[3].x} ${projected[3].y}L${projected[2].x} ${projected[2].y}`,
      path: projected.map((p, i) => `${i ? "L" : "M"}${p.x} ${p.y}`).join(" ") + "Z",
      near: Math.max(0, Math.min(1, .5 - (depth - settings.z) / 360)) });
  }
  // Short sections can pass in front of the hub independently of the far rim.
  for (let i = 0; i < 96; i++) {
    const a = i * Math.PI / 48 + rotation * rad, b = (i + 1) * Math.PI / 48 + rotation * rad;
    polygon("rim-" + i, [[153*Math.cos(a),153*Math.sin(a)],
      [153*Math.cos(b),153*Math.sin(b)],[136*Math.cos(b),136*Math.sin(b)],
      [136*Math.cos(a),136*Math.sin(a)]], "rim");
  }
  for (let i = 0; i < 8; i++) {
    const a = (rotation + i * 45 - 90) * rad;
    const local = (r, w) => [r*Math.cos(a)-w*Math.sin(a),r*Math.sin(a)+w*Math.cos(a)];
    // Split each spoke so its hidden root and visible near end sort separately.
    for (let j = 0; j < 12; j++) {
      const r1 = j * 190 / 12, r2 = (j + 1) * 190 / 12;
      polygon(`spoke-${i}-${j}`, [local(r1,-5.5),local(r2,-5.5),local(r2,5.5),local(r1,5.5)], "spoke");
    }
    const p = project(...local(190,0));
    elements.push({ key:"orb-"+i, kind:"orb", index:i, ...p,
      depth:p.depth-18, shade:Math.max(0,(p.depth-settings.z)/190)*.2 });
  }
  const hub = project(0,0);
  elements.push({ key:"hub",kind:"hub",...hub,depth:hub.depth-18 });
  // Painter order: large camera depth first, nearest visible surfaces last.
  return elements.sort((a,b) => b.depth-a.depth);
}
