import os
import random
import time
import asyncio
from typing import Set, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
import uvicorn

app = FastAPI()

# OPTIONAL: Set this to your Mac's local IP so the TV display can show a correct "Join" link.
# Example run:
#   PUBLIC_HOST=192.168.1.23 python3 grinch_party.py
PUBLIC_HOST = os.getenv("PUBLIC_HOST")  # e.g. "192.168.1.23"

STATE = {
    "names": [],
    "last_pick": None,
    "timer_seconds": 15 * 60,
    "timer_start": time.time(),

    # NEW: spades
    "spades_winner": "—",
    "spades_score": "—",

    # NEW: question pool (each item is {"q": "...", "a": "..."})
    "qa_pool": [],
    "current_q": "—",
    "current_a": "—",
    "answer_revealed": False,
    "qa_index": -1,

    # NEW: timer cycle trigger
    "last_cycle_fired": 0,

}


clients: Set[WebSocket] = set()

# Serve /static/* so your background image loads
from fastapi.staticfiles import StaticFiles

app.mount("/static", StaticFiles(directory="static"), name="static")



def compute_timer_remaining(now: Optional[float] = None) -> int:
    if now is None:
        now = time.time()

    elapsed = int(now - STATE["timer_start"])
    if elapsed <= 0:
        return STATE["timer_seconds"]

    # counts down and hits 0 exactly at boundary
    rem = STATE["timer_seconds"] - (elapsed % STATE["timer_seconds"])
    if rem == STATE["timer_seconds"]:
        rem = 0
    return rem



def join_url_from_request_host(host: str) -> str:
    # If PUBLIC_HOST is provided, use it for the join/admin URL shown on the TV.
    # Otherwise, fall back to request host (which might be localhost on the TV).
    if PUBLIC_HOST:
        return f"http://{PUBLIC_HOST}:8000/join"
    return f"http://{host}/join"

def pick_next_qa():
    pool = STATE["qa_pool"]
    if not pool:
        STATE["current_q"] = "—"
        STATE["current_a"] = "—"
        STATE["answer_revealed"] = False
        return

    STATE["qa_index"] = (STATE["qa_index"] + 1) % len(pool)  # sequential
    item = pool[STATE["qa_index"]]
    STATE["current_q"] = item["q"]
    STATE["current_a"] = item["a"]
    STATE["answer_revealed"] = False



async def broadcast():
    now = time.time()
    payload = {
        "names": STATE["names"],
        "last_pick": STATE["last_pick"],
        "timer_seconds": STATE["timer_seconds"],
        "timer_remaining": compute_timer_remaining(now),
        "server_time": int(now),
        "spades_winner": STATE["spades_winner"],
        "spades_score": STATE["spades_score"],
        "current_q": STATE["current_q"],
        "current_a": STATE["current_a"],
        "answer_revealed": STATE["answer_revealed"],
        "qa_count": len(STATE["qa_pool"]),

    }

    dead = []
    for ws in clients:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)

    for ws in dead:
        clients.discard(ws)


@app.on_event("startup")
async def start_background_broadcaster():
    async def loop():
        while True:
            now = time.time()

            # detect timer cycle changes
            elapsed = int(now - STATE["timer_start"])
            if elapsed > 0:
                cycle = elapsed // STATE["timer_seconds"]
                # fire only once per cycle boundary (when timer "goes off")
                if cycle > STATE["last_cycle_fired"]:
                    STATE["last_cycle_fired"] = cycle
                    pick_next_qa()  # <-- THIS is the auto question pop

            await broadcast()
            await asyncio.sleep(1)

    asyncio.create_task(loop())



# ---------- HTML (Display / Admin / Join) ----------

DISPLAY_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Grinch Party Display</title>
  <style>
  body {
    margin:0;
    font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial;
    background: url('/static/grinchNDog.jpeg') center/cover no-repeat fixed;
    color:#eaffea;
    overflow:hidden;
  }
  body::before{
    content:"";
    position:fixed; inset:0;
    background: rgba(0,0,0,0.35);
    pointer-events:none;
  }

  /* NEW: right-side layout so we don't cover the Grinch face */
  .wrap{
    position:relative;
    z-index:1;
    height:100vh;
    box-sizing:border-box;
    padding: 28px;
    display:flex;
    justify-content:flex-start;   /* push UI to the left */
    align-items:stretch;
  }

  .panel{
    width: 45vw;               /* UI takes left side only */
    max-width: 720px;
    min-width: 520px;
    display:grid;
    grid-template-columns: 1fr;
    gap: 18px;
  }

  .card{
    border: 1px solid rgba(120,255,120,0.22);
    border-radius: 22px;
    padding: 20px;
    background: rgba(15, 30, 15, 0.48);
    backdrop-filter: blur(10px);
    box-shadow: 0 10px 30px rgba(0,0,0,0.35);
  }

  .row2{
    display:grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
  }

  .big { font-size: 56px; font-weight: 780; letter-spacing: 1px; }
  .label { opacity:0.85; font-size: 16px; margin-bottom: 8px; }
  .timer { font-size: 70px; font-weight: 900; }
  .pick { font-size: 42px; font-weight: 900; margin-top: 8px; }

  .sub { opacity:0.9; font-size: 16px; }
  .footer { opacity:0.75; font-size: 13px; margin-top: 10px; }

  /* Pills container won’t get huge; scrolls instead */
  .list{
    display:flex;
    flex-wrap:wrap;
    gap:10px;
    margin-top: 10px;
    max-height: 170px;        /* NEW: shorter so it won’t cover face */
    overflow:auto;
    padding-right: 6px;
  }
  .pill{
    padding: 9px 12px;
    border-radius: 999px;
    border: 1px solid rgba(120,255,120,0.22);
    background: rgba(0,0,0,0.28);
    font-weight: 650;
    font-size: 14px;
  }

  .join{
    margin-top: 10px;
    font-size: 15px;
    padding: 10px 12px;
    border-radius: 16px;
    border: 1px solid rgba(120,255,120,0.22);
    background: rgba(0,0,0,0.25);
    display:inline-block;
  }

  /* Spades section */
  .spadesTitle{
    font-size: 18px;
    font-weight: 850;
    margin: 0 0 8px 0;
  }
  .spadesBig{
    font-size: 34px;
    font-weight: 900;
    margin: 0;
  }
  .spadesMeta{
    margin-top: 6px;
    opacity: 0.9;
    font-size: 15px;
  }
  
  /* right column is the standout question area */
.rightCol{
  display:flex;
  align-items:stretch;
}

/* standout question card */
.qCard{
  width:100%;
  border-radius: 26px;
  padding: 28px;
  background: linear-gradient(180deg, rgba(0,0,0,0.55), rgba(10,25,10,0.55));
  border: 2px solid rgba(255, 80, 80, 0.35);        /* accent border */
  box-shadow: 0 18px 60px rgba(0,0,0,0.55),
              0 0 40px rgba(255, 80, 80, 0.10);     /* subtle glow */
  backdrop-filter: blur(12px);
  display:flex;
  flex-direction:column;
}

/* make question pop */
.qTitle{
  font-size: 20px;
  font-weight: 900;
  letter-spacing: 0.5px;
  opacity: 0.95;
  display:flex;
  align-items:center;
  gap:10px;
}
.qText{
  margin-top: 14px;
  font-size: 56px;
  font-weight: 950;
  line-height: 1.08;
  text-shadow: 0 10px 30px rgba(0,0,0,0.55);
}
.qAnswer{
  margin-top: 18px;
  font-size: 36px;
  font-weight: 900;
  opacity: 0.95;
  display:none; /* revealed via admin */
}
.qMeta{
  margin-top: 16px;
  font-size: 18px;
  opacity: 0.85;
}
</style>

</head>
<body>
  <div class="wrap">
    <div class="panel">

      <div class="card">
        <div class="label">Current time</div>
        <div id="clock" class="big">--:--:--</div>

        <div style="height:14px"></div>

        <div class="label">Shot o’clock in</div>
        <div id="timer" class="timer">--:--</div>
        <div class="sub" id="interval"></div>

        <div class="join" id="joinLink">Join: ...</div>
        <div class="footer">Tip: Fullscreen this on the TV.</div>
      </div>

      <div class="row2">
        <div class="card">
          <div class="label">Random pick</div>
          <div id="pick" class="pick">—</div>
          <div class="sub" id="count">0 names loaded</div>

          <div style="height:12px"></div>

          <div class="label">Names</div>
          <div class="list" id="names"></div>
        </div>

        <div class="card">
          <div class="spadesTitle">♠ Spades — Current Winners</div>
          <p class="spadesBig" id="spadesWinner">—</p>
          <div class="spadesMeta" id="spadesScore">Score: —</div>
          <div class="spadesMeta" id="spadesNote">Next: update from /admin</div>
        </div>
      </div>
      
      <!-- RIGHT SIDE (STANDOUT QUESTION AREA) -->
     <div class="rightCol">
          <div class="qCard">
            <div class="qTitle">🎯 Question of the Round</div>
    
            <div id="questionText" class="qText">—</div>
    
            <div id="answerText" class="qAnswer">—</div>
    
            <div id="questionMeta" class="qMeta">0 questions loaded</div>
    
            <div style="flex:1"></div>
    
            <div class="footer">Auto-changes when timer hits 0 • Reveal answer in /admin</div>
          </div>
     </div>


    </div>
  </div>

<script>
  const wsProto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${wsProto}://${location.host}/ws`);

  let baseRemaining = 0;
  let baseServerTime = 0;
  let intervalSeconds = 0;
  let lastState = null;

  function pad(n){ return String(n).padStart(2,'0'); }
  function fmtMMSS(sec){
    const m = Math.floor(sec/60), s = sec%60;
    return `${pad(m)}:${pad(s)}`;
  }

  function render(state){
    lastState = state;
    baseRemaining = state.timer_remaining;
    baseServerTime = state.server_time;
    intervalSeconds = state.timer_seconds;

    document.getElementById('interval').textContent = `Interval: ${Math.round(state.timer_seconds/60)} minutes`;
    document.getElementById('pick').textContent = state.last_pick ? state.last_pick : "—";
    document.getElementById('count').textContent = `${state.names.length} names loaded`;
    document.getElementById('spadesWinner').textContent = state.spades_winner || "—";
    document.getElementById('spadesScore').textContent = `Score: ${state.spades_score || "—"}`;
    document.getElementById('questionText').textContent = state.current_q || "—";
    document.getElementById('questionMeta').textContent = `${state.qa_count || 0} questions loaded`;


    const box = document.getElementById('names');
    box.innerHTML = "";
    state.names.slice(0, 80).forEach(n => {
      const d = document.createElement('div');
      d.className = 'pill';
      d.textContent = n;
      box.appendChild(d);
    });
    
    const ans = document.getElementById('answerText');
    if (state.answer_revealed) {
      ans.style.display = "block";
      ans.textContent = state.current_a || "—";
    } else {
      ans.style.display = "none";
    }

    // Ask server what link to show (works even if PUBLIC_HOST is set)
    fetch('/api/join_url').then(r => r.json()).then(data => {
      document.getElementById('joinLink').textContent = `Join: ${data.join_url}`;
    }).catch(()=>{});
  }

  

  ws.onmessage = (e) => render(JSON.parse(e.data));
  
  
    // Fallback: keep display updated even if websocket doesn't deliver
  async function poll(){
    try{
        const r = await fetch("/api/state");
        const state = await r.json();
        render(state);
    }catch(e){}
    }
    setInterval(poll, 500);
    poll();


  // Local ticking clock + timer based on last server state
  setInterval(() => {
    // Clock (local browser time looks best)
    const now = new Date();
    document.getElementById('clock').textContent = now.toLocaleTimeString();

    if (!lastState) return;

    const nowSec = Math.floor(Date.now()/1000);
    const delta = nowSec - baseServerTime;
    let remaining = baseRemaining - delta;

    // keep it cycling smoothly without needing new packets
    if (intervalSeconds > 0) {
      remaining = ((remaining % intervalSeconds) + intervalSeconds) % intervalSeconds;
    }
    document.getElementById('timer').textContent = fmtMMSS(Math.max(0, remaining));
  }, 250);
</script>
</body>
</html>
"""

ADMIN_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Grinch Party Admin</title>
  <style>
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial; background:#0b0f0b; color:#eaffea; margin:0; padding:24px; }
    .row { display:flex; gap:12px; flex-wrap:wrap; }
    input, button { font-size:18px; padding:12px 14px; border-radius: 14px; border: 1px solid rgba(120,255,120,0.25); background: rgba(0,0,0,0.25); color:#eaffea; }
    button { cursor:pointer; }
    .card { border: 1px solid rgba(120,255,120,0.18); border-radius: 18px; padding: 18px; background: rgba(30,60,30,0.20); margin-top: 16px; }
    .msg { opacity:0.9; margin-top: 10px; }
    a { color:#b9ffb9; }
  </style>
</head>
<body>
  <h2>🎄 Grinch Party Admin</h2>
  <div class="card">
    <div class="row">
      <input id="name" placeholder="Add a name..." />
      <button onclick="addName()">Add</button>
      <button onclick="pick()">Random Pick</button>
      <button onclick="resetTimer()">Reset Timer</button>
    </div>

    <div class="row" style="margin-top:12px;">
      <input id="minutes" placeholder="Shot interval (minutes)" />
      <button onclick="setIntervalMin()">Set Interval</button>
      <button onclick="clearNames()">Clear Names</button>
    </div>
    
    <div class="row" style="margin-top:12px;">
      <input id="winner" placeholder="Spades winner (team/person)" />
      <input id="score" placeholder="Score (e.g., 250 - 180)" />
      <button onclick="setSpades()">Set Spades</button>
    </div>


    <div class="msg" id="msg"></div>
    <div class="msg" id="join"></div>
  </div>

<script>
  async function post(url, data){
    const r = await fetch(url, {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify(data || {})
    });
    return r.json();
  }
  function say(t){ document.getElementById('msg').textContent = t; }

  async function addName(){
    const n = document.getElementById('name').value.trim();
    if(!n) return;
    await post('/api/add_name', {name:n});
    document.getElementById('name').value = '';
    say(`Added: ${n}`);
  }
  async function pick(){
    const res = await post('/api/pick', {});
    say(res.ok ? `Picked: ${res.pick}` : res.error);
  }
  async function resetTimer(){
    await post('/api/reset_timer', {});
    say('Timer reset.');
  }
  async function clearNames(){
    await post('/api/clear_names', {});
    say('Names cleared.');
  }
  async function setIntervalMin(){
    const m = parseInt(document.getElementById('minutes').value, 10);
    if(!m || m < 1) return say('Enter a valid minutes value (>= 1).');
    await post('/api/set_interval', {minutes:m});
    say(`Interval set to ${m} minutes.`);
  }
  async function setSpades(){
  const winner = document.getElementById('winner').value.trim();
  const score = document.getElementById('score').value.trim();
  const res = await post('/api/set_spades', {winner, score});
  say(res.ok ? `Spades updated: ${winner} (${score})` : "Error updating spades");
}


  // show join link
  fetch('/api/join_url').then(r => r.json()).then(data => {
    document.getElementById('join').innerHTML = `People can add names at: <a href="${data.join_url}" target="_blank">${data.join_url}</a>`;
  });
</script>
</body>
</html>
"""

JOIN_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Join the List</title>
  <style>
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial; background:#080c08; color:#eaffea; margin:0; padding:24px; }
    input, button { font-size:20px; padding:12px 14px; border-radius: 14px; border: 1px solid rgba(120,255,120,0.25); background: rgba(0,0,0,0.25); color:#eaffea; }
    button { cursor:pointer; margin-left:10px; }
    .ok { opacity:0.9; margin-top:12px; }
  </style>
</head>
<body>
  <h2>🎅 Add your name</h2>
  <div>
    <input id="name" placeholder="Your name" />
    <button onclick="go()">Submit</button>
  </div>
  <p class="ok" id="msg"></p>

<script>
  async function go(){
    const n = document.getElementById('name').value.trim();
    if(!n) return;
    await fetch('/api/add_name', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({name:n})
    });
    document.getElementById('msg').textContent = "Added! You're in 🎩";
    document.getElementById('name').value = "";
  }
</script>
</body>
</html>
"""


# ---------- Routes ----------

@app.get("/")
def root():
    return RedirectResponse(url="/display")


@app.get("/display")
def display():
    return HTMLResponse(DISPLAY_HTML)


@app.get("/admin")
def admin():
    return HTMLResponse(ADMIN_HTML)


@app.get("/join")
def join():
    return HTMLResponse(JOIN_HTML)


@app.get("/favicon.ico")
def favicon():
    # stop the annoying 404 in logs
    return Response(status_code=204)


@app.get("/api/join_url")
def api_join_url(host: str = None):
    # host is from request headers (FastAPI fills it in via dependency injection style)
    # but easiest: just read from env when set; otherwise default to localhost.
    # We'll build using PUBLIC_HOST if provided.
    if PUBLIC_HOST:
        return {"join_url": f"http://{PUBLIC_HOST}:8000/join"}
    # fallback: what the current browser is using
    return {"join_url": "http://localhost:8000/join"}


@app.post("/api/add_name")
async def add_name(payload: dict):
    name = str(payload.get("name", "")).strip()
    if not name:
        return JSONResponse({"ok": False, "error": "Name required."}, status_code=400)
    if name not in STATE["names"]:
        STATE["names"].append(name)
    await broadcast()
    return {"ok": True}



@app.post("/api/set_spades")
async def set_spades(payload: dict):
    winner = str(payload.get("winner", "—")).strip() or "—"
    score = str(payload.get("score", "—")).strip() or "—"
    STATE["spades_winner"] = winner
    STATE["spades_score"] = score
    await broadcast()
    return {"ok": True}


@app.get("/api/state")
def api_state():
    now = time.time()
    return {
        "names": STATE["names"],
        "last_pick": STATE["last_pick"],
        "timer_seconds": STATE["timer_seconds"],
        "timer_remaining": compute_timer_remaining(now),
        "server_time": int(now),

        "spades_winner": STATE.get("spades_winner", "—"),
        "spades_score": STATE.get("spades_score", "—"),

        "current_q": STATE["current_q"],
        "current_a": STATE["current_a"],
        "answer_revealed": STATE["answer_revealed"],
        "qa_count": len(STATE["qa_pool"]),
    }




@app.post("/api/clear_names")
async def clear_names():
    STATE["names"] = []
    STATE["last_pick"] = None
    await broadcast()
    return {"ok": True}


@app.post("/api/pick")
async def pick():
    if not STATE["names"]:
        return JSONResponse({"ok": False, "error": "No names yet."}, status_code=400)
    choice = random.choice(STATE["names"])
    STATE["last_pick"] = choice
    await broadcast()
    return {"ok": True, "pick": choice}


@app.post("/api/reset_timer")
async def reset_timer():
    STATE["timer_start"] = time.time()
    await broadcast()
    return {"ok": True}


@app.post("/api/set_interval")
async def set_interval(payload: dict):
    minutes = int(payload.get("minutes", 15))
    minutes = max(1, min(240, minutes))
    STATE["timer_seconds"] = minutes * 60
    STATE["timer_start"] = time.time()
    await broadcast()
    return {"ok": True, "minutes": minutes}

@app.post("/api/add_qa")
async def add_qa(payload: dict):
    q = str(payload.get("q", "")).strip()
    a = str(payload.get("a", "")).strip()
    if not q or not a:
        return JSONResponse({"ok": False, "error": "Both question and answer are required."}, status_code=400)

    STATE["qa_pool"].append({"q": q, "a": a})

    # if nothing is showing yet, show the first question immediately
    if STATE["current_q"] == "—":
        pick_next_qa()

    await broadcast()
    return {"ok": True, "count": len(STATE["qa_pool"])}


@app.post("/api/reveal_answer")
async def reveal_answer():
    STATE["answer_revealed"] = True
    await broadcast()
    return {"ok": True}


@app.post("/api/hide_answer")
async def hide_answer():
    STATE["answer_revealed"] = False
    await broadcast()
    return {"ok": True}


@app.post("/api/clear_qa")
async def clear_qa():
    STATE["qa_pool"] = []
    STATE["qa_index"] = -1
    STATE["current_q"] = "—"
    STATE["current_a"] = "—"
    STATE["answer_revealed"] = False
    await broadcast()
    return {"ok": True}



@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    clients.add(websocket)
    try:
        while True:
            await asyncio.sleep(60)  # keep connection open
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(websocket)




if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
