#!/usr/bin/env python3
"""
RescueLink: offline local emergency-team chat hub.
Python standard library only. For a real deployment, use trusted local networks,
protect the host, and do not treat this prototype as a certified emergency system.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import sqlite3, json, os, secrets, hashlib, time, uuid, socket, urllib.parse

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB_PATH = ROOT / "rescue_link.db"
TEAM_CODE = os.environ.get("RESCUELINK_TEAM_CODE", "2468")
SENSOR_TOKEN = os.environ.get("RESCUELINK_SENSOR_TOKEN", "sensor-demo-token")
PORT = int(os.environ.get("PORT", "8765"))
SESSIONS = {}  # token -> callsign; in-memory sessions reset on restart
MAX_BODY = 64 * 1024

def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS messages(
          id TEXT PRIMARY KEY, callsign TEXT NOT NULL, channel TEXT NOT NULL,
          body TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'chat',
          created REAL NOT NULL, location TEXT DEFAULT '')""")
        con.execute("""CREATE TABLE IF NOT EXISTS sensors(
          id INTEGER PRIMARY KEY AUTOINCREMENT, sensor TEXT NOT NULL,
          kind TEXT NOT NULL, value TEXT NOT NULL, unit TEXT DEFAULT '',
          status TEXT DEFAULT 'INFO', created REAL NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS members(
          callsign TEXT PRIMARY KEY, last_seen REAL NOT NULL, location TEXT DEFAULT '')""")

def now():
    return time.time()

def clean_text(s, limit=500):
    return " ".join(str(s or "").replace("\x00", "").split())[:limit]

def get_lan_ip():
    # Best-effort local address discovery; no data is sent.
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("192.0.2.1", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"

class Handler(BaseHTTPRequestHandler):
    server_version = "RescueLink/1.0"
    def log_message(self, fmt, *args):
        print("[RescueLink]", fmt % args)

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > MAX_BODY:
            raise ValueError("Request too large")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def auth(self):
        token = self.headers.get("Authorization", "").replace("Bearer ", "", 1)
        return SESSIONS.get(token), token

    def require_auth(self):
        callsign, token = self.auth()
        if not callsign:
            self.send_json({"error": "Session expired. Join the team again."}, 401)
            return None
        with db() as con:
            con.execute("INSERT INTO members(callsign,last_seen) VALUES(?,?) "
                        "ON CONFLICT(callsign) DO UPDATE SET last_seen=excluded.last_seen",
                        (callsign, now()))
        return callsign

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/health":
            self.send_json({"ok": True, "name": "RescueLink", "time": now()})
            return
        if path == "/api/messages":
            callsign = self.require_auth()
            if not callsign: return
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            after = float(query.get("after", ["0"])[0])
            channel = clean_text(query.get("channel", ["general"])[0], 30)
            with db() as con:
                rows = con.execute("SELECT * FROM messages WHERE created>=? AND channel=? ORDER BY created,id LIMIT 200",
                                   (after, channel)).fetchall()
            self.send_json({"messages": [dict(r) for r in rows], "server_time": now()})
            return
        if path == "/api/members":
            callsign = self.require_auth()
            if not callsign: return
            with db() as con:
                rows = con.execute("SELECT callsign,last_seen,location FROM members ORDER BY callsign").fetchall()
            self.send_json({"members": [dict(r) for r in rows], "server_time": now()})
            return
        if path == "/api/sensors":
            callsign = self.require_auth()
            if not callsign: return
            with db() as con:
                rows = con.execute("SELECT * FROM sensors ORDER BY id DESC LIMIT 50").fetchall()
            self.send_json({"sensors": [dict(r) for r in rows]})
            return
        if path == "/api/export":
            callsign = self.require_auth()
            if not callsign: return
            with db() as con:
                rows = con.execute("SELECT * FROM messages ORDER BY created").fetchall()
                sensors = con.execute("SELECT * FROM sensors ORDER BY id").fetchall()
            self.send_json({"format":"rescue-link-export-v1","messages":[dict(r) for r in rows],
                            "sensors":[dict(r) for r in sensors]})
            return
        if path == "/" or path.startswith("/web/"):
            rel = "index.html" if path == "/" else path[len("/web/"):]
            target = (WEB / rel).resolve()
            if not str(target).startswith(str(WEB.resolve())) or not target.is_file():
                self.send_error(404); return
            content = target.read_bytes()
            types = {".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"application/javascript; charset=utf-8"}
            self.send_response(200)
            self.send_header("Content-Type", types.get(target.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(content)))
            self.end_headers(); self.wfile.write(content)
            return
        self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            data = self.body()
        except Exception as e:
            self.send_json({"error": str(e)}, 400); return

        if path == "/api/join":
            callsign = clean_text(data.get("callsign"), 24)
            code = str(data.get("team_code", ""))
            if not callsign or len(callsign) < 2:
                self.send_json({"error":"Callsign must be at least 2 characters."},400); return
            if not secrets.compare_digest(code, TEAM_CODE):
                self.send_json({"error":"Incorrect team code."},403); return
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = callsign
            with db() as con:
                con.execute("INSERT INTO members(callsign,last_seen,location) VALUES(?,?,?) "
                            "ON CONFLICT(callsign) DO UPDATE SET last_seen=excluded.last_seen",
                            (callsign, now(), clean_text(data.get("location"), 100)))
            self.send_json({"token":token,"callsign":callsign})
            return

        if path == "/api/message":
            callsign = self.require_auth()
            if not callsign: return
            body = clean_text(data.get("body"), 1000)
            channel = clean_text(data.get("channel","general"),30) or "general"
            kind = data.get("kind","chat")
            if kind not in ("chat","sos","sensor","system"): kind = "chat"
            if not body:
                self.send_json({"error":"Message cannot be empty."},400); return
            msg_id = clean_text(data.get("id"), 80) or str(uuid.uuid4())
            created = float(data.get("created") or now())
            location = clean_text(data.get("location"),100)
            with db() as con:
                con.execute("INSERT OR IGNORE INTO messages(id,callsign,channel,body,kind,created,location) VALUES(?,?,?,?,?,?,?)",
                            (msg_id,callsign,channel,body,kind,created,location))
                if location:
                    con.execute("UPDATE members SET location=?,last_seen=? WHERE callsign=?",
                                (location,now(),callsign))
            self.send_json({"ok":True,"id":msg_id})
            return

        if path == "/api/location":
            callsign = self.require_auth()
            if not callsign: return
            location = clean_text(data.get("location"),100)
            with db() as con:
                con.execute("UPDATE members SET location=?,last_seen=? WHERE callsign=?",
                            (location,now(),callsign))
            self.send_json({"ok":True})
            return

        if path == "/api/sensor":
            if not secrets.compare_digest(self.headers.get("X-Sensor-Token",""), SENSOR_TOKEN):
                self.send_json({"error":"Invalid sensor token."},403); return
            sensor = clean_text(data.get("sensor","ESP32"),32)
            kind = clean_text(data.get("kind","reading"),32)
            value = clean_text(data.get("value"),100)
            unit = clean_text(data.get("unit"),20)
            status = clean_text(data.get("status","INFO"),10).upper()
            if status not in ("INFO","WARN","ALERT"): status="INFO"
            with db() as con:
                con.execute("INSERT INTO sensors(sensor,kind,value,unit,status,created) VALUES(?,?,?,?,?,?)",
                            (sensor,kind,value,unit,status,now()))
            if status in ("WARN","ALERT"):
                body = f"Sensor {sensor}: {kind} = {value} {unit} [{status}]"
                with db() as con:
                    con.execute("INSERT INTO messages(id,callsign,channel,body,kind,created,location) VALUES(?,?,?,?,?,?,?)",
                                (str(uuid.uuid4()),"SENSOR","general",body,"sensor",now(),""))
            self.send_json({"ok":True})
            return

        if path == "/api/import":
            callsign = self.require_auth()
            if not callsign: return
            if data.get("format") != "rescue-link-export-v1":
                self.send_json({"error":"Unsupported export format."},400); return
            msgs = data.get("messages",[])
            if not isinstance(msgs,list) or len(msgs)>5000:
                self.send_json({"error":"Import must contain at most 5000 messages."},400); return
            imported=0
            with db() as con:
                for m in msgs:
                    try:
                        cur = con.execute("INSERT OR IGNORE INTO messages(id,callsign,channel,body,kind,created,location) VALUES(?,?,?,?,?,?,?)",
                           (clean_text(m.get("id"),80),clean_text(m.get("callsign"),24),
                            clean_text(m.get("channel"),30),clean_text(m.get("body"),1000),
                            m.get("kind") if m.get("kind") in ("chat","sos","sensor","system") else "chat",
                            float(m.get("created") or now()),clean_text(m.get("location"),100)))
                        imported += max(cur.rowcount, 0)
                    except Exception: pass
            self.send_json({"ok":True,"imported":imported})
            return

        self.send_error(404)

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/leave":
            _, token = self.auth()
            if token: SESSIONS.pop(token,None)
            self.send_json({"ok":True}); return
        self.send_error(404)

if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("\n=== RESCUE LINK OFFLINE HUB ===")
    print(f"Local: http://127.0.0.1:{PORT}")
    print(f"LAN:   http://{get_lan_ip()}:{PORT}")
    print(f"Team code: {TEAM_CODE} (change it before use)")
    print("Stop with Ctrl+C\n")
    server.serve_forever()
