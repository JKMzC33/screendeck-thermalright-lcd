const $ = (id) => document.getElementById(id);
let PIN = localStorage.getItem("sd_pin") || "";
let state = null;
let activeScreen = null;

function toast(msg){
  const t = $("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(()=>t.classList.remove("show"), 2200);
}
async function api(path, opts={}){
  opts.headers = Object.assign({"Content-Type":"application/json","X-Pin":PIN}, opts.headers||{});
  const res = await fetch(path, opts);
  if(res.status === 403){
    const pin = prompt("PIN for ScreenDeck");
    if(pin !== null){ PIN = pin; localStorage.setItem("sd_pin", pin); return api(path, opts); }
    throw new Error("PIN required");
  }
  const body = await res.json().catch(()=>({}));
  if(!res.ok) throw new Error(body.error || res.statusText);
  return body;
}
function makePill(text, kind){
  const s = document.createElement("span");
  s.className = "pill" + (kind ? " " + kind : "");
  s.textContent = text;
  return s;
}
function makeStat(label, value){
  const wrap = document.createElement("div");
  wrap.className = "stat-item";
  const k = document.createElement("span");
  k.className = "stat-k";
  k.textContent = label;
  const v = document.createElement("span");
  v.className = "stat-v";
  v.textContent = String(value);
  wrap.append(k, v);
  return wrap;
}

async function refresh(){
  try{
    state = await api("/api/state");
    $("livedot").className = "dot" + (state.running ? "" : " off");
    $("runpill").textContent = state.running ? "running" : "stopped";
    $("runpill").className = "pill " + (state.running ? "good" : "bad");
    $("devicename").textContent = `${state.device.name} · ${state.device.width}×${state.device.height}`;

    $("stats").replaceChildren(
      makeStat("fps", state.fps),
      makeStat("frames", state.device_stats.frames),
      makeStat("errors", state.device_stats.errors),
      makeStat("uptime", fmtUptime(state.uptime))
    );

    const chips = $("screens");
    if((!activeScreen || !state.screens.includes(activeScreen)) && state.screens.length){
      activeScreen = state.screen || state.screens[0];
    }
    const screenNodes = state.screens.map(id => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip" + (id === activeScreen ? " active" : "");
      btn.dataset.screen = id;
      btn.textContent = id;
      btn.addEventListener("click", () => showScreen(btn.dataset.screen));
      return btn;
    });
    chips.replaceChildren(...screenNodes);

    if(activeScreen){
      $("preview").src = `/api/preview.jpg?screen=${encodeURIComponent(activeScreen)}&t=${Date.now()}`;
    }

    const profileNodes = Object.entries(state.profiles).map(([id, label]) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = id === state.profile ? "primary" : "";
      btn.dataset.profile = id;
      btn.textContent = label;
      btn.addEventListener("click", () => setProfile(btn.dataset.profile));
      return btn;
    });
    $("profiles").replaceChildren(...profileNodes);

    const themeNodes = state.themes.map(t => {
      const opt = document.createElement("option");
      opt.value = t.id;
      opt.selected = t.id === state.theme.id;
      opt.textContent = `${t.name} · ${t.screen_count} screens`;
      return opt;
    });
    $("theme").replaceChildren(...themeNodes);
    const activeTheme = state.themes.find(t => t.id === state.theme.id);
    $("themedesc").textContent = activeTheme ? activeTheme.description : "";

    const healthEl = $("health");
    if(state.providers.length){
      const provNodes = state.providers.map(p => {
        const row = document.createElement("div");
        row.className = "prov";
        const meta = document.createElement("div");
        meta.className = "prov-meta";
        const nameSpan = document.createElement("span");
        nameSpan.textContent = p.name;
        const typeSpan = document.createElement("span");
        typeSpan.className = "prov-type";
        typeSpan.textContent = p.type;
        meta.append(nameSpan, typeSpan);
        if(p.error){
          const errDiv = document.createElement("div");
          errDiv.className = "prov-err";
          errDiv.textContent = p.error;
          meta.append(errDiv);
        }
        const statusPill = p.error ? makePill("error", "bad")
          : p.updated_at ? makePill("ok", "good")
          : makePill("waiting");
        row.append(meta, statusPill);
        return row;
      });
      healthEl.replaceChildren(...provNodes);
    }else{
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No providers configured.";
      healthEl.replaceChildren(p);
    }

  }catch(e){
    $("runpill").textContent = "offline";
    $("runpill").className = "pill bad";
  }
}
function fmtUptime(s){
  if(s<3600) return Math.round(s/60)+"m";
  if(s<86400) return Math.floor(s/3600)+"h "+(Math.floor(s/60)%60)+"m";
  return Math.floor(s/86400)+"d "+Math.floor(s/3600)%24+"h";
}
function showScreen(id){
  activeScreen = id;
  document.querySelectorAll(".chip").forEach(c => c.classList.toggle("active", c.dataset.screen === id));
  refresh();
}
async function setProfile(id){
  try{ await api("/api/profile",{method:"POST",body:JSON.stringify({id})}); toast("Profile: "+id); activeScreen=null; refresh(); }
  catch(e){ toast(e.message); }
}
$("theme").addEventListener("change", async (e)=>{
  try{ await api("/api/theme",{method:"POST",body:JSON.stringify({id:e.target.value})}); toast("Theme saved"); activeScreen=null; refresh(); }
  catch(err){ toast(err.message); }
});
$("configbox").addEventListener("input", ()=> $("configbox").dataset.dirty = "1");
$("configbox").addEventListener("focus", ()=>{ if(!$("configbox").value) loadConfig(); }, { once: true });
async function loadConfig(){
  try{
    const res = await api("/api/config");
    $("configbox").value = JSON.stringify(res.config, null, 2);
    delete $("configbox").dataset.dirty;
  }catch(e){ toast(e.message); }
}
async function saveConfig(){
  try{
    const patch = JSON.parse($("configbox").value);
    const res = await api("/api/config",{method:"POST",body:JSON.stringify(patch)});
    toast(res.restart_required ? "Saved. Restart the service." : "Saved");
    delete $("configbox").dataset.dirty; refresh();
  }catch(e){ toast(e.message); }
}
const pvalueLabel = ()=> {
  const t = $("ptype").value;
  const labels = {
    images: ["Folder path", "/home/you/Pictures", false],
    http: ["URL", "http://192.168.1.10/api/status", false],
    immich: ["Immich server", "http://127.0.0.1:2283", true],
    jellyfin: ["Jellyfin server", "http://127.0.0.1:8096", false],
    weather: ["Latitude, longitude", "52.23, 21.01", false],
    docker: ["Socket (optional)", "/var/run/docker.sock", false],
    system: ["Disk path (optional)", "/", false],
  };
  const [label, placeholder, second] = labels[t] || labels.system;
  $("pvalue-label").textContent = label;
  $("pvalue").placeholder = placeholder;
  $("pvalue2-label").hidden = !second;
  $("pvalue2").hidden = !second;
  if(second) $("pvalue2-label").textContent = "Album name or id";
};
$("ptype").addEventListener("change", pvalueLabel); pvalueLabel();
async function addProvider(){
  const type = $("ptype").value, value = $("pvalue").value.trim(), name = $("pname").value.trim();
  const item = {type, name: name || type, interval: 15};
  if(type==="images") item.dir = value;
  else if(type==="http") item.url = value;
  else if(type==="docker") item.socket = value;
  else if(type==="immich"){ item.base_url = value; item.album = $("pvalue2").value.trim(); }
  else if(type==="jellyfin") item.base_url = value;
  else if(type==="weather"){
    const [lat, lon] = value.split(",").map(v=>v.trim());
    item.latitude = Number(lat); item.longitude = Number(lon);
    if(!Number.isFinite(item.latitude) || !Number.isFinite(item.longitude)) return toast("Give latitude, longitude");
  }
  try{ const r = await api("/api/provider",{method:"POST",body:JSON.stringify(item)}); toast(r.restart_required?"Added. Restart the service.":"Added"); refresh(); }
  catch(e){ toast(e.message); }
}
$("btn-add-provider").addEventListener("click", addProvider);
$("btn-save-config").addEventListener("click", saveConfig);
$("btn-reload-config").addEventListener("click", loadConfig);
refresh();
setInterval(refresh, 5000);
