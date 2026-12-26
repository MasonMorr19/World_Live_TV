"""Share-tab audio source: caption the sound of a browser tab (YouTube, a TV stream page...).

Windows can refuse to let programs record the speakers (some drivers block loopback).
This side-steps it: a small page on http://127.0.0.1:8781 asks Chrome or Edge to share a
tab *with its audio*, turns the sound into 16 kHz mono and posts it here every half
second. Nothing is downloaded or saved from the video; the sound only passes through
memory to the captioner. Captions come back to the same page under the player, and to
the caption window as usual.

Only the Python standard library: http.server on the loopback address, no extra installs.
"""
from __future__ import annotations

import json
import queue
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

HOST = "127.0.0.1"
PORT = 8781
MAX_POST = 16000 * 4 * 10  # at most 10 s of float32 audio per post

PAGE = """<!doctype html>
<meta charset="utf-8"><title>World Live TV · tab captions</title>
<style>
body{font:20px system-ui,sans-serif;max-width:1000px;margin:1.5em auto;padding:0 1em;background:#0b1d33;color:#eef}
button{font:inherit;padding:.5em 1.1em;border-radius:10px;border:0;background:#13a05a;color:#fff;cursor:pointer}
button.stop{background:#b3412b}
#status{margin:.8em 0;color:#9cf}
#caps{margin-top:1em}.en{font-size:0.72em;color:#b9cce2;margin:2px 0 8px 1em;white-space:pre-wrap}.c{overflow-wrap:anywhere}
.c{font-size:30px;margin:.25em 0;line-height:1.35}
.c small{font-size:16px;opacity:.7;margin-right:.5em}
.ba{color:#7fe08a}.tt{color:#ffd166}.ru{color:#9cc9ff}
.err{color:#ff8a80}
ol{line-height:1.6}
</style>
<h1>World Live TV · tab captions</h1>
<ol>
<li>Open the video (YouTube or a TV stream) in another tab of <b>Chrome or Edge</b>.</li>
<li>Press <b>Share a tab</b>, choose only the intended spoken-program or permitted headset casting tab, and leave <b>"Also share tab audio"</b> ticked.</li>
<li>Play the video. Captions appear here and in the separate <a href="/view" target="_blank" rel="noopener">reading view</a>. No saved transcript.</li>
</ol>
<button id="go">Share a tab</button> <button id="stop" class="stop" hidden>Stop</button>
<div id="status">Not sharing yet.</div>
<div id="caps"></div>
<script>
const SR = 16000;
let ctx, stream, node, buf = [], timer, seen = 0, session = null;
const $ = id => document.getElementById(id);
function say(t, err){ $('status').textContent = t; $('status').className = err ? 'err' : ''; }

function down(input, rate){            // average to 16 kHz (rate is 44.1 or 48 kHz)
  const ratio = rate / SR, n = Math.floor(input.length / ratio), out = new Float32Array(n);
  for (let i = 0; i < n; i++){
    const a = Math.floor(i * ratio), b = Math.min(input.length, Math.floor((i + 1) * ratio));
    let s = 0; for (let j = a; j < b; j++) s += input[j]; out[i] = s / Math.max(1, b - a);
  }
  return out;
}

async function send(){
  if (!buf.length) return;
  const n = buf.reduce((k, a) => k + a.length, 0), all = new Float32Array(n);
  let o = 0; for (const a of buf){ all.set(a, o); o += a.length; } buf = [];
  try { await fetch('/audio', {method: 'POST', body: all.buffer}); }
  catch (e) { say('The captioner stopped (is live_subs.py still running?)', true); stop(); }
}

async function poll(){
  try {
    const r = await (await fetch('/captions?since=' + seen)).json();
    if (session !== null && r.session !== session) { while ($('caps').firstChild) $('caps').firstChild.remove(); seen=0; session=r.session; return; }
    session=r.session;
    for (const c of r.captions){
      if (c.kind === 'translation') {
        const row = Array.from($('caps').children).find(x => x.dataset.key === c.key);
        if (row) row.querySelector('.en').textContent = c.text;
        continue;
      }
      const d = document.createElement('div'); d.className = 'c ' + c.lang; d.dataset.key = c.key || '';
      const label = document.createElement('small'); label.textContent = c.label;
      const en = document.createElement('div'); en.className = 'en';
      d.append(label, document.createTextNode(c.text), en); $('caps').prepend(d);
    }
    seen = r.next;
    while ($('caps').children.length > 24) $('caps').lastChild.remove();
    if (r.error) say(r.error, true);
  } catch (e) {}
}
setInterval(poll, 700);

async function go(){
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({video: true, audio: true});
  } catch (e) { say('Sharing was cancelled.', true); return; }
  const videoTrack = stream.getVideoTracks()[0];
  if (!videoTrack || videoTrack.getSettings().displaySurface !== "browser") {
    say("Please choose a browser tab, not a screen or window.", true); stream.getTracks().forEach(t => t.stop()); return;
  }
  const tracks = stream.getAudioTracks();
  if (!tracks.length){
    say('That share has no sound: share a browser TAB and keep "Also share tab audio" ticked.', true);
    stream.getTracks().forEach(t => t.stop()); return;
  }
  stream.getVideoTracks().forEach(t => t.stop());   // only the sound is needed
  tracks[0].onended = stop;
  ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(new MediaStream(tracks));
  node = ctx.createScriptProcessor(4096, 1, 1);
  let last = 0;   // sent from the audio event too: browsers slow a hidden page's timers to one a minute
  node.onaudioprocess = e => {
    buf.push(down(e.inputBuffer.getChannelData(0), ctx.sampleRate));
    if (performance.now() - last > 500) { last = performance.now(); send(); }
  };
  const mute = ctx.createGain(); mute.gain.value = 0;  // keep the node running, add no echo
  src.connect(node); node.connect(mute); mute.connect(ctx.destination);
  timer = setInterval(send, 500);
  $('go').hidden = true; $('stop').hidden = false;
  say('Sharing the tab\\'s sound. Play the video.');
}

function stop(){
  clearInterval(timer);
  if (stream) stream.getTracks().forEach(t => t.stop());
  if (ctx) ctx.close();
  stream = ctx = null; buf = [];
  $('go').hidden = false; $('stop').hidden = true;
  say('Stopped. Press Share a tab to start again.');
}
$('go').onclick = go; $('stop').onclick = stop;
</script>
"""

# Read-only caption display for a second monitor or Quest Browser. No audio-share controls.
VIEW_PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>World Live TV Caption Reading View</title>
<style>body{font:20px system-ui,sans-serif;background:#09182a;color:#eef;margin:16px}.c{font-size:clamp(18px,3vw,30px);margin:.6em 0;overflow-wrap:anywhere;border-bottom:1px solid #33455a;padding:0 0 .4em}.c small{color:#9fe6dd;margin-right:.6em}.en{font-size:.72em;color:#b9cce2;margin:.2em 0 .4em 1em}#status{color:#a2c9ed}</style>
<h1>Live bilingual captions</h1><p id="status">Waiting for shared speech. Read-only, no audio capture.</p><div id="caps"></div>
<script>let seen=0, session=null;const $=id=>document.getElementById(id);function say(t){$('status').textContent=t;}
""" + PAGE[PAGE.index("async function poll(){"):PAGE.index("async function go(){")].replace("seen = r.next;", "seen = r.next; if (r.captions.length) say('Recent bilingual captions (read-only).');") + """</script>"""


class TabSource:
    """Serves the page, receives tab audio, hands it to the captioner, keeps captions for the page."""

    def __init__(self, host: str = HOST, port: int = PORT):
        self.blocks: queue.Queue = queue.Queue(maxsize=200)
        self.captions: list[dict] = []
        self.next_event = 0
        self.session_id = secrets.token_hex(12)
        self.error: str | None = None
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer((host, port), self._handler())
        self.server.daemon_threads = True
        port = self.server.server_address[1]
        self.url = f"http://{host}:{port}/"
        self.origins = {f"http://{host}:{port}", f"http://localhost:{port}"}
        self.hosts = {f"{host}:{port}", f"localhost:{port}"}

    def _handler(self):
        src = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet console
                pass

            def _send(self, code: int, body: bytes, ctype: str):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.headers.get("Host") not in src.hosts:
                    self._send(403, b"wrong host", "text/plain"); return
                if self.path in ("/", "/index.html"):
                    self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif self.path == "/health":
                    with src.lock:
                        body = {"ready": True, "events": src.next_event, "has_error": bool(src.error)}
                    self._send(200, json.dumps(body).encode(), "application/json")
                elif self.path == "/view":
                    self._send(200, VIEW_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif self.path.startswith("/captions"):
                    try:
                        since = int(self.path.split("since=")[1]) if "since=" in self.path else 0
                    except ValueError:
                        since = 0
                    with src.lock:
                        base = src.next_event - len(src.captions)
                        new = src.captions[max(0, since-base):]
                        body = {"captions": new, "next": src.next_event, "session": src.session_id, "error": src.error}
                    self._send(200, json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json")
                else:
                    self._send(404, b"not found", "text/plain")

            def do_POST(self):
                if self.headers.get("Host") not in src.hosts:
                    self._send(403, b"wrong host", "text/plain"); return
                if self.path != "/audio":
                    return self._send(404, b"not found", "text/plain")
                # only the page itself may post sound (a different site can't feed the captioner)
                origin = (self.headers.get("Origin") or "").rstrip("/")
                if origin not in src.origins:
                    return self._send(403, b"wrong origin", "text/plain")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    self._send(400, b"bad audio size", "text/plain"); return
                if n <= 0 or n > MAX_POST or n % 4:
                    return self._send(400, b"bad audio", "text/plain")
                block = np.frombuffer(self.rfile.read(n), dtype="<f4").astype(np.float32)
                if src.blocks.full():  # captioner behind: drop the oldest, stay live
                    try:
                        src.blocks.get_nowait()
                    except queue.Empty:
                        pass
                src.blocks.put(block)
                self._send(204, b"", "text/plain")

        return H

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def add_caption(self, lang: str, label: str, text: str, key: str | None = None):
        with self.lock:
            self._append({"kind": "caption", "key": key or str(self.next_event), "lang": lang, "label": label, "text": text})

    def add_translation(self, key: str, text: str):
        with self.lock:
            self._append({"kind": "translation", "key": key, "lang": "en", "label": "EN", "text": text})

    def _append(self, event):
        self.captions.append(event)
        self.next_event += 1
        del self.captions[:-256]

    def fail(self, message: str):
        with self.lock:
            self.error = message

    def blocks_iter(self):
        """Audio blocks for run_live: waits for the page to send sound."""
        while True:
            yield self.blocks.get()
