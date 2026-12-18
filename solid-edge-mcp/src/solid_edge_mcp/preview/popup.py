"""Build sketch popup: the steps drawn one by one in an animated page, opened in its own Edge app window.

The page is one self-contained HTML file (no internet, no scripts from elsewhere) next to the still picture in
<data>\\previews. Edge runs it as an app window (no tabs / address bar) with its own profile folder, so the
window is its own process: a new sketch closes the old window first. No Edge: the default browser opens it.
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

from ..core.paths import DATA_DIR
from .simulate import Sim, from_mm

PROFILE_DIR = DATA_DIR / "preview_window"
EDGE_PATHS = (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
              r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
              r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe")
WINDOW = (1280, 820)

_proc: subprocess.Popen | None = None


def _edge() -> str | None:
    for p in EDGE_PATHS:
        path = os.path.expandvars(p)
        if os.path.isfile(path):
            return path
    return None


def write_page(sim: Sim, units: str, title: str, folder: Path) -> Path:
    """The animated page for `sim` (all lengths in mm inside; text in `units`)."""
    units = (units or "mm").lower()
    boxes = [b.box() for b in sim.bodies.values()]
    boxes = [b for b in boxes if b is not None]
    overall = None
    if boxes:
        overall = [round(from_mm(max(b[3 + i] for b in boxes) - min(b[i] for b in boxes), units), 4)
                   for i in range(3)]
    data = {"title": title, "units": units, "overall": overall, "frames": sim.frames,
            "not_drawn": [d["tool"] for d in sim.not_drawn],
            "made": datetime.now().strftime("%Y-%m-%d %H:%M")}
    # "<" escaped so no text (a body name ...) can end the script element
    payload = json.dumps(data).replace("<", "\\u003c")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"build_sketch_{datetime.now():%Y%m%d_%H%M%S_%f}.html"
    path.write_text(PAGE.replace("__DATA__", payload), encoding="utf-8")
    return path


def show(page: Path) -> bool:
    """Open the page in the popup window (replacing the last one). False if no window could be opened."""
    global _proc
    try:
        if _proc is not None and _proc.poll() is None:
            _proc.terminate()
            try:
                _proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        _proc = None
        if os.environ.get("SE_MCP_PREVIEW_WINDOW", "").lower() == "panel":
            return True                                                    # the chat panel opens its own window
        edge = _edge()
        if edge is None:
            os.startfile(str(page))                                        # type: ignore[attr-defined]
            return True
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        args = [edge, f"--app={Path(page).resolve().as_uri()}", f"--user-data-dir={PROFILE_DIR}",
                f"--window-size={WINDOW[0]},{WINDOW[1]}", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--disable-sync"]
        _proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except OSError:
        return False


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Build sketch</title>
<style>
 html,body{margin:0;height:100%;background:#1c1d20;color:#d6d8dc;font:13px Segoe UI,Arial,sans-serif;overflow:hidden}
 #top{position:absolute;left:0;right:300px;top:0;height:44px;display:flex;align-items:center;gap:14px;padding:0 16px}
 #ttl{font-size:16px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #size{color:#8fc1ff;white-space:nowrap}
 #note{color:#9a9da3;white-space:nowrap}
 #wrap{position:absolute;left:0;top:44px;right:300px;bottom:0}
 body.chat #wrap{bottom:var(--chat,190px)}
 #chat{display:none;position:absolute;left:0;right:300px;bottom:0;height:var(--chat,190px);border-top:1px solid #33353a;
       background:#202125;flex-direction:column}
 body.chat #chat{display:flex}
 #msgs{flex:1;overflow:auto;padding:8px 16px;line-height:1.45}
 .m{margin:4px 0;white-space:pre-wrap;word-wrap:break-word}
 .m.you{color:#9fc6ff}.m.you:before{content:'You: ';color:#6f7279}
 .m.claude{color:#e3e4e7}.m.info{color:#8a8d93;font-style:italic}.m.error{color:#ff8a80}
 #askrow{display:flex;gap:8px;padding:8px 12px 10px}
 #ask{flex:1;resize:none;height:38px;background:#2a2c31;color:#f0f1f3;border:1px solid #44474d;border-radius:6px;
      padding:8px 10px;font:inherit;outline:none}
 #ask:focus{border-color:#5b8def}
 #send{min-width:70px}
 #busy{color:#e8b84a;padding:0 16px 2px;min-height:16px;font-size:12px}
 #c{display:block;width:100%;height:100%;cursor:grab}
 #again{margin-left:auto;background:none;border:1px solid #44474d;color:#c9cbd0;padding:3px 10px}
 #side{position:absolute;right:0;top:0;bottom:0;width:300px;background:#232428;border-left:1px solid #33353a;
       display:flex;flex-direction:column}
 #side h3{margin:12px 14px 6px;font-size:13px;color:#fff;font-weight:600}
 #log{flex:1;overflow:auto;padding:0 6px 10px}
 .row{padding:4px 8px;border-radius:4px;cursor:pointer;color:#aeb1b7;line-height:1.35}
 .row:hover{background:#2c2e33}
 .row.on{background:#33456a;color:#fff}
 .row.done{color:#d6d8dc}
 .row.nd{color:#6f7279;font-style:italic}
 .row b{color:#8a8d93;font-weight:500;margin-right:6px}
 button{background:#2f3136;color:#e6e7ea;border:1px solid #44474d;border-radius:5px;padding:5px 12px;cursor:pointer;font:inherit}
 button:hover{background:#3a3d43}
</style></head><body>
<div id="top"><span id="ttl"></span><span id="size"></span><span id="note">Nothing is built yet</span>
 <button id="again" title="Replay (space = pause)">Replay</button></div>
<div id="wrap"><canvas id="c"></canvas></div>
<div id="chat"><div id="msgs"></div><div id="busy"></div>
 <div id="askrow"><textarea id="ask" placeholder="Tell Claude what to change, or say go to build... (Enter = send, Shift+Enter = new line)"></textarea>
 <button id="send">Send</button></div></div>
<div id="side"><h3>Steps</h3><div id="log"></div></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const F=D.frames, MM=D.units==='in'?25.4:1;
document.getElementById('ttl').textContent=D.title||'Build sketch';
function len(v){if(D.units!=='in')return (Math.round(v*10)/10)+' mm';
 const s=Math.round(v*16),w=Math.floor(s/16);let r=s%16,d=16;while(r&&r%2===0){r/=2;d/=2;}
 return (w?w:'')+(w&&r?' ':'')+(r?r+'/'+d:'')+(w||r?'':'0')+'"';}
if(D.overall)document.getElementById('size').textContent=D.overall.map(v=>len(v)).join(' x ')+'  (W x D x H)';
// states[k] = bodies after frame k (states[0] = before the first step)
const states=[{}];
for(const f of F){const s=Object.assign({},states[states.length-1]);for(const n of f.gone)delete s[n];
 for(const n in f.set)s[n]=f.set[n];states.push(s);}
// fit
let lo=[1e18,1e18,1e18],hi=[-1e18,-1e18,-1e18];
for(const s of states)for(const n in s)for(const g of [...s[n].solids,...s[n].cuts])for(const p of g.loop)
 for(const q of [p,[p[0]+g.vec[0],p[1]+g.vec[1],p[2]+g.vec[2]]])for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],q[k]);hi[k]=Math.max(hi[k],q[k]);}
if(lo[0]>hi[0]){lo=[-500,-500,-500];hi=[500,500,500];}
const ctr=lo.map((v,k)=>(v+hi[k])/2),span=Math.max(1,...hi.map((v,k)=>v-lo[k]));
let yaw=-0.52,pitch=0.35,zoom=1,VW=800,VH=600;
const cv=document.getElementById('c'),cx=cv.getContext('2d');
function proj(p){const x=p[0]-ctr[0],y=p[1]-ctr[1],z=p[2]-ctr[2];
 const X=x*Math.cos(yaw)-y*Math.sin(yaw),Y=x*Math.sin(yaw)+y*Math.cos(yaw);
 const Z=z*Math.cos(pitch)+Y*Math.sin(pitch),s=Math.min(VW,VH)*0.78/span*zoom;
 return [VW/2+X*s,VH/2-Z*s];}
function edges(g){const n=g.loop.length,t=g.loop.map(p=>[p[0]+g.vec[0],p[1]+g.vec[1],p[2]+g.vec[2]]),E=[];
 for(let i=0;i<n;i++)E.push([g.loop[i],g.loop[(i+1)%n]]);
 const sides=n<=8?[...Array(n).keys()]:[0,1,2,3].map(k=>Math.round(k*n/4)%n);
 for(const i of sides)E.push([g.loop[i],t[i]]);
 for(let i=0;i<n;i++)E.push([t[i],t[(i+1)%n]]);return E;}
function stroke(b,frac,col,w,dash){cx.strokeStyle=col;cx.lineWidth=w;cx.setLineDash(dash?[7,5]:[]);
 const E=[];for(const g of b)E.push(...edges(g));const m=E.length*frac;cx.beginPath();
 for(let i=0;i<E.length&&i<m;i++){const f=Math.min(1,m-i),a=proj(E[i][0]),c=proj(E[i][1]);
  cx.moveTo(a[0],a[1]);cx.lineTo(a[0]+(c[0]-a[0])*f,a[1]+(c[1]-a[1])*f);}cx.stroke();cx.setLineDash([]);}
function centre(b){let l=[1e18,1e18,1e18],h=[-1e18,-1e18,-1e18];for(const g of b.solids)for(const p of g.loop)
 for(const q of [p,[p[0]+g.vec[0],p[1]+g.vec[1],p[2]+g.vec[2]]])for(let k=0;k<3;k++){l[k]=Math.min(l[k],q[k]);h[k]=Math.max(h[k],q[k]);}
 return l.map((v,k)=>(v+h[k])/2);}
function label(n,b,alpha,placed){if(!b.solids.length)return;const q=proj(centre(b));cx.font='12px Segoe UI';
 const w=cx.measureText(n).width,r=[q[0]-w/2-4,q[1]-9,q[0]+w/2+4,q[1]+9];
 if(placed.some(o=>r[0]<o[2]&&o[0]<r[2]&&r[1]<o[3]&&o[1]<r[3]))return;placed.push(r);
 cx.globalAlpha=alpha;cx.fillStyle='rgba(28,29,32,.85)';cx.fillRect(r[0],r[1],r[2]-r[0],r[3]-r[1]);
 cx.fillStyle='#f0f1f3';cx.fillText(n,r[0]+4,q[1]+4);cx.globalAlpha=1;}
function floor(){cx.strokeStyle='#2a2c31';cx.lineWidth=1;const g=8,z=lo[2];
 for(let k=-g;k<=g;k++){const d=k*span/g/1.4;
  let a=proj([ctr[0]+d,ctr[1]-span/1.4,z]),b=proj([ctr[0]+d,ctr[1]+span/1.4,z]);cx.beginPath();cx.moveTo(...a);cx.lineTo(...b);cx.stroke();
  a=proj([ctr[0]-span/1.4,ctr[1]+d,z]);b=proj([ctr[0]+span/1.4,ctr[1]+d,z]);cx.beginPath();cx.moveTo(...a);cx.lineTo(...b);cx.stroke();}}
// timing: drawn steps 1.2 s, steps that change nothing quick
const dur=F.map(f=>Object.keys(f.set).length||f.gone.length?1.2:0.25),starts=[];let T=0;
for(const d of dur){starts.push(T);T+=d;}
let t=0,playing=true,speed=1,last=performance.now();
const log=document.getElementById('log');
F.forEach((f,i)=>{const r=document.createElement('div');r.className='row'+(f.drawn?'':' nd');
 const what=Object.keys(f.set).join(', ')||f.gone.map(n=>'- '+n).join(', ');
 r.innerHTML='<b>'+f.n+'</b>';r.appendChild(document.createTextNode(f.tool+(f.drawn?'':' (not drawn)')+(what?'  '+what:'')));
 r.onclick=()=>{t=starts[i]+dur[i]-0.001;playing=false;btn();};log.appendChild(r);});
const rows=[...log.children];
function cur(){let i=0;while(i<starts.length-1&&starts[i+1]<=t)i++;return i;}
function draw(){const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
 if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);}
 cx.setTransform(dpr,0,0,dpr,0,0);VW=W;VH=H;cx.clearRect(0,0,W,H);floor();
 if(!F.length)return;
 const i=cur(),frac=Math.min(1,(t-starts[i])/dur[i]),prev=states[i],now=states[i+1],f=F[i],end=t>=T-0.002;
 for(const n in prev){if(n in f.set||f.gone.includes(n))continue;stroke(prev[n].solids,1,'#c7cad0',1.3);stroke(prev[n].cuts,1,'#d65a5a',1.1,true);}
 for(const n of f.gone){cx.globalAlpha=1-frac;stroke(prev[n].solids,1,'#ff6b6b',1.6);cx.globalAlpha=1;}
 for(const n in f.set){const isNew=!(n in prev);if(!isNew){cx.globalAlpha=Math.max(0,1-frac*1.5);stroke(prev[n].solids,1,'#6b6e75',1);cx.globalAlpha=1;}
  stroke(now[n].solids,end?1:frac,end?'#c7cad0':(isNew?'#6aa9ff':'#e8b84a'),end?1.3:1.9);
  stroke(now[n].cuts,end?1:frac,'#ff6b6b',1.4,true);}
 const placed=[];
 if(end){for(const n in now)label(n,now[n],1,placed);}else{for(const n in f.set)label(n,now[n],Math.min(1,frac*2),placed);}
 rows.forEach((r,k)=>{r.classList.toggle('on',k===i&&!end);r.classList.toggle('done',k<i||end);});
 if(!end&&playing){const r=rows[i];const top=r.offsetTop-log.clientHeight/2;if(Math.abs(log.scrollTop-top)>40)log.scrollTop=top;}
 }
function tick(n){const dt=(n-last)/1000;last=n;if(playing){t=Math.min(T,t+dt*speed);if(t>=T){playing=false;btn();}}draw();requestAnimationFrame(tick);}
function btn(){}
document.getElementById('again').onclick=()=>{t=0;playing=true;btn();};
let drag=null;cv.onmousedown=e=>{drag=[e.clientX,e.clientY,yaw,pitch];cv.style.cursor='grabbing';};
window.onmouseup=()=>{drag=null;cv.style.cursor='grab';};
window.onmousemove=e=>{if(!drag)return;yaw=drag[2]+(e.clientX-drag[0])*0.008;pitch=Math.max(-1.4,Math.min(1.4,drag[3]+(e.clientY-drag[1])*0.008));};
cv.onwheel=e=>{e.preventDefault();zoom=Math.max(0.3,Math.min(6,zoom*(e.deltaY<0?1.12:1/1.12)));};
cv.ondblclick=()=>{yaw=-0.52;pitch=0.35;zoom=1;};
document.onkeydown=e=>{if(e.key===' '){if(t>=T)t=0;playing=!playing;e.preventDefault();}if(e.key==='Escape')window.close();};
if(D.not_drawn.length)document.getElementById('note').textContent='Nothing is built yet  |  not drawn: '+[...new Set(D.not_drawn)].join(', ');
requestAnimationFrame(tick);
// ---- chat box: only inside the chat panel's preview window (WebView2 host) ----
const host=window.chrome&&window.chrome.webview;
if(host){document.body.classList.add('chat');
 const msgs=document.getElementById('msgs'),ask=document.getElementById('ask'),busy=document.getElementById('busy');
 let live=null,since=0,timer=null;
 function add(kind,text){const d=document.createElement('div');d.className='m '+kind;d.textContent=text;msgs.appendChild(d);
  while(msgs.children.length>60)msgs.removeChild(msgs.firstChild);msgs.scrollTop=msgs.scrollHeight;return d;}
 function send(){const t=ask.value.trim();if(!t)return;host.postMessage({t:'send',text:t});ask.value='';}
 document.getElementById('send').onclick=send;
 ask.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}e.stopPropagation();};
 host.addEventListener('message',e=>{const m=e.data||{};
  if(m.t==='line'){if(m.kind==='claude'&&live){live.textContent=m.text;live=null;}
   else if(m.kind==='you'||m.kind==='claude'||m.kind==='error'||m.kind==='info')add(m.kind,m.text);}
  else if(m.t==='delta'){if(!live)live=add('claude','');live.textContent+=m.text;msgs.scrollTop=msgs.scrollHeight;}
  else if(m.t==='busy'){clearInterval(timer);if(m.busy){since=Date.now();
    timer=setInterval(()=>{busy.textContent='Claude is working... '+Math.round((Date.now()-since)/1000)+' s';},500);}
   else{busy.textContent='';live=null;}}});
 host.postMessage({t:'ready'});ask.focus();}
</script></body></html>
"""
