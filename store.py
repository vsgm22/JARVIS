"""Dispositivos pareados, códigos de pareamento e época (SQLite)."""
import hashlib, secrets, sqlite3, time, uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, name TEXT, public_key BLOB,
  revoked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS codes(hash TEXT PRIMARY KEY, expires REAL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value INTEGER);
"""

def _hash(code):
    return hashlib.sha256(code.encode()).hexdigest()

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript(SCHEMA)

    def new_code(self, ttl=300):
        code = secrets.token_hex(8)
        self.db.execute("INSERT INTO codes VALUES(?,?)", (_hash(code), time.time() + ttl))
        return code

    def use_code(self, code):
        """Uso único: apaga o código ao validar."""
        cur = self.db.execute("DELETE FROM codes WHERE hash=? AND expires>?",
                              (_hash(code), time.time()))
        return cur.rowcount == 1

    def add_device(self, name, public_key):
        device_id = str(uuid.uuid4())
        self.db.execute("INSERT INTO devices(id,name,public_key) VALUES(?,?,?)",
                        (device_id, name, public_key))
        return device_id

    def active_key(self, device_id):
        row = self.db.execute("SELECT public_key FROM devices WHERE id=? AND revoked=0",
                              (device_id,)).fetchone()
        return row[0] if row else None

    def devices(self):
        return self.db.execute("SELECT id,name,revoked FROM devices").fetchall()

    def revoke(self, device_id):
        cur = self.db.execute("UPDATE devices SET revoked=1 WHERE id=?", (device_id,))
        return cur.rowcount == 1

    def next_epoch(self):
        self.db.execute("INSERT INTO meta VALUES('epoch',1) "
                        "ON CONFLICT(key) DO UPDATE SET value=value+1")
        return self.db.execute("SELECT value FROM meta WHERE key='epoch'").fetchone()[0]
