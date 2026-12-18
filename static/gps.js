(() => {
  const view = document.querySelector("#gps-view");
  if (!view) return;
  const data = JSON.parse(document.querySelector("#gps-data").textContent);
  const [map, profile] = [...view.querySelectorAll("canvas")].map(c => c.getContext("2d"));
  const status = document.querySelector("#gps-readout");
  const field = name => document.querySelector('[name="' + name + '"]');
  const total = data.lines.reduce((n, line) => n + line.length, 0);
  const rad = Math.PI / 180;
  let samples = [];
  function marker(ctx, x, y, text, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, 2 * Math.PI);
    ctx.fill();
    ctx.fillText(text, x + 10, y - 8);
  }
  const base = document.createElement("canvas");
  base.width = map.canvas.width;
  base.height = map.canvas.height;
  function draw() {
    samples = [];
    for (const ctx of [map, profile]) {
      ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
      ctx.font = "18px sans-serif";
      ctx.fillStyle = "#143c45";
      ctx.strokeStyle = "#087366";
      ctx.lineWidth = 4;
    }
    const start = Number(field("start")?.value || 0);
    const stop = total - Number(field("end")?.value || 0);
    let index = 0, km = 0, west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
    let low = Infinity, high = -Infinity;
    function bounds([x,y]) {
      west = Math.min(west,x); east = Math.max(east,x);
      south = Math.min(south,y); north = Math.max(north,y);
    }
    const lines = data.lines.map(line => line.filter(() => {
      const i = index++;
      return i >= start && i < stop;
    })).filter(line => line.length);
    if (!lines.length || lines.some(line => line.length < 2)) {
      status.textContent = "Adjust trimming to leave at least two points in each retained segment.";
      return;
    }
    const keep = [...document.querySelectorAll('[name=keep]:checked')].map(el => Number(el.value));
    const marks = data.marks.map((p,i) => ({p,i})).filter(({i}) => !field("start") || keep.includes(i));
    marks.forEach(({p}) => bounds(p));
    lines.forEach(line => line.forEach(bounds));
    const cos = Math.cos((north + south) * rad / 2);
    const scale = Math.min(810 / Math.max(1e-9,(east-west)*cos), 410 / Math.max(1e-9,north-south));
    const x = lon => 470 + (lon-(east+west)/2)*scale*cos;
    const y = lat => 245 - (lat-(north+south)/2)*scale;
    map.fillText("↑ N", 14, 26);
    map.setLineDash((field("origin")?.value || view.dataset.origin) === "Planned" ? [4,7] : []);
    for (const line of lines) {
      map.beginPath();
      line.forEach(([lon,lat,z],i) => {
        if (i) {
          const [a,b] = line[i-1];
          const h = Math.sin((lat-b)*rad/2)**2 + Math.cos(lat*rad)*Math.cos(b*rad)*Math.sin((lon-a)*rad/2)**2;
          km += 12742 * Math.asin(Math.sqrt(Math.min(1,h)));
        }
        if (z !== null) { low = Math.min(low,z); high = Math.max(high,z); }
        samples.push({km,z,x:x(lon),y:y(lat),first:i===0});
        map.lineTo(x(lon),y(lat));
      });
      map.stroke();
    }
    const first = samples[0], last = samples[samples.length-1];
    marker(map,first.x,first.y,"Start","#156438");
    marker(map,last.x,last.y,Math.hypot(first.x-last.x,first.y-last.y)<20 ? "Loop" : "End","#ab361b");
    marks.forEach(({p,i}) => marker(map,x(p[0]),y(p[1]),String(i+1),"#6736a3"));
    const copy = base.getContext("2d");
    copy.clearRect(0,0,940,490);
    copy.drawImage(map.canvas,0,0);
    status.textContent = km.toFixed(2) + " km · " + samples.length + " points · " + lines.length +
      (lines.length === 1 ? " segment" : " segments");
    if (!Number.isFinite(low)) {
      profile.fillText("No elevation data", 24, 45);
      return;
    }
    profile.fillText(Math.round(high)+" m", 6, 28);
    if (low !== high) profile.fillText(Math.round(low)+" m", 6, 212);
    profile.fillText("0 km", 90, 246);
    profile.fillText(km.toFixed(2)+" km", 810, 246);
    profile.beginPath();
    let gap = true;
    for (const p of samples) {
      if (p.z === null) { gap = true; continue; }
      const px = 90 + 810*p.km/(km || 1);
      const py = 210 - 185*(p.z-low)/(high-low || 1);
      if (gap || p.first) profile.moveTo(px,py);
      else profile.lineTo(px,py);
      gap = false;
    }
    profile.stroke();
  }
  profile.canvas.addEventListener("pointermove", event => {
    if (!samples.length) return;
    const rect = profile.canvas.getBoundingClientRect();
    const target = ((event.clientX-rect.left)*940/rect.width-90)/810*samples[samples.length-1].km;
    let left = 0, right = samples.length-1;
    while (left < right) {
      const mid = (left+right) >> 1;
      if (samples[mid].km < target) left = mid+1;
      else right = mid;
    }
    const p = samples[left];
    map.clearRect(0,0,940,490);
    map.drawImage(base,0,0);
    marker(map,p.x,p.y,"","#db5200");
    status.textContent = p.km.toFixed(2)+" km · "+(p.z === null ? "Elevation unavailable" : Math.round(p.z)+" m");
  });
  profile.canvas.addEventListener("pointerleave",draw);
  document.querySelectorAll("[name=start],[name=end],[name=keep],[name=origin]").forEach(el => el.addEventListener("input",draw));
  draw();
})();
