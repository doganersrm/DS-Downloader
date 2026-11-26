import json, sqlite3, time
from bridge import DATA
class History:
    def __init__(self,path=None):
        DATA.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path or DATA/'history.sqlite3')
        self.db.execute('CREATE TABLE IF NOT EXISTS history (gid TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS staged (gid TEXT PRIMARY KEY, expires REAL NOT NULL)'); self.db.commit()
    def update(self,items):
        for gid,d in items.items():
            if d.get('status') not in ('complete','removed','error'): continue
            # Do not copy source URLs, cookies or credentials into history.
            safe={k:v for k,v in d.items() if k not in ('files','errorMessage')}
            safe['files']=[{'path':f.get('path','')} for f in d.get('files',[])]
            self.db.execute('INSERT INTO history VALUES (?,?,?) ON CONFLICT(gid) DO UPDATE SET data=excluded.data, updated=excluded.updated WHERE history.data<>excluded.data',(gid,json.dumps(safe),time.time()))
        self.db.commit()
    def all(self): return {gid:json.loads(d) for gid,d in self.db.execute('SELECT gid,data FROM history ORDER BY updated DESC LIMIT 1000')}
    def remove(self,gid): self.db.execute('DELETE FROM history WHERE gid=?',(gid,)); self.db.commit()
    def stage(self,gid,expires): self.db.execute('INSERT OR REPLACE INTO staged VALUES (?,?)',(gid,expires)); self.db.commit()
    def unstage(self,gid): self.db.execute('DELETE FROM staged WHERE gid=?',(gid,)); self.db.commit()
    def pending(self): return dict(self.db.execute('SELECT gid,expires FROM staged'))
    def close(self): self.db.close()
