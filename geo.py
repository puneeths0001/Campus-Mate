# geo.py - a small location component that refreshes BY ITSELF while the page is open.
# (streamlit-geolocation only reads your position when you tap its button, so nothing could update every 5 minutes.)
# No extra package is needed: this file writes a tiny web page to a folder and Streamlit loads it as a component.
from pathlib import Path
import streamlit.components.v1 as components

_HTML = r"""<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;font-family:Inter,system-ui,sans-serif;color:#fff;background:transparent}
button{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.4);color:#fff;border-radius:999px;
       padding:9px 18px;font-size:14px;cursor:pointer}
button:hover{background:rgba(255,255,255,.28)}
#s{font-size:13px;margin-top:8px;opacity:.85}
</style></head><body>
<button id="b">📍 Allow location</button>
<div id="s">Tap once and allow location in your browser. After that it refreshes by itself.</div>
<script>
function send(type, data){ window.parent.postMessage(Object.assign({isStreamlitMessage: true, type: type}, data), "*"); }
var every = 60, timer = null, started = false;
var S = document.getElementById("s"), B = document.getElementById("b");

function report(){
  navigator.geolocation.getCurrentPosition(function(p){
    var c = p.coords;
    S.textContent = "Location is ON · accuracy ±" + Math.round(c.accuracy) + " m · updated " + new Date().toLocaleTimeString();
    send("streamlit:setComponentValue", {value: {lat: c.latitude, lon: c.longitude, acc: c.accuracy, ts: Date.now()}, dataType: "json"});
  }, function(e){
    S.textContent = "Could not get your location: " + e.message + ". Check the browser's location permission.";
  }, {enableHighAccuracy: true, timeout: 20000, maximumAge: 0});
}
function start(){
  if (!navigator.geolocation){ S.textContent = "This browser has no location support."; return; }
  started = true; B.style.display = "none";
  report();
  clearInterval(timer); timer = setInterval(report, every * 1000);
}
B.onclick = start;
window.addEventListener("message", function(ev){
  if (ev.data && ev.data.type === "streamlit:render"){
    var a = ev.data.args || {};
    if (a.every && a.every !== every){ every = a.every; if (started){ clearInterval(timer); timer = setInterval(report, every * 1000); } }
  }
});
if (navigator.permissions){      // permission already given before: start without another tap
  navigator.permissions.query({name: "geolocation"}).then(function(r){ if (r.state === "granted") start(); }).catch(function(){});
}
send("streamlit:componentReady", {apiVersion: 1});
send("streamlit:setFrameHeight", {height: 90});
</script></body></html>"""

_DIR = Path(__file__).parent / "_geo_component"
_DIR.mkdir(exist_ok=True)
(_DIR / "index.html").write_text(_HTML, encoding="utf-8")
_comp = components.declare_component("campus_geo", path=str(_DIR))

def watch_location(every=60, key="geo"):
    """Returns {'lat', 'lon', 'acc', 'ts'} (ts = milliseconds) or None until the student allows location.
    While the page is open, the browser sends a fresh reading every `every` seconds and the page re-runs."""
    return _comp(every=every, key=key, default=None)
