"""Each browser session owns a random, separate SQLite database and cache."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from .config import ROOT, RAW_FIELDS

class Store:
    def __init__(self, session_id, root=None):
        if not re.fullmatch(r'[0-9a-f]{32}', session_id): raise ValueError('Invalid session id')
        folder = Path(root or ROOT / 'storage')
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.path = folder / f'{session_id}.sqlite'
        self.db = sqlite3.connect(self.path, timeout=30)
        os.chmod(self.path, 0o600)
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS records (review_id TEXT PRIMARY KEY, input_hash TEXT NOT NULL, record TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS excluded (id INTEGER PRIMARY KEY, record TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cache (cache_key TEXT PRIMARY KEY, result TEXT NOT NULL, usage TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, review_id TEXT, cache_key TEXT, status TEXT, message TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS themes (id INTEGER PRIMARY KEY, model TEXT, prompt_version TEXT, data TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS corrections (id INTEGER PRIMARY KEY, review_id TEXT, field TEXT, prediction TEXT, correction TEXT, reason TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS theme_reviews (snapshot TEXT, theme_id TEXT, decision TEXT, note TEXT, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(snapshot,theme_id));
        CREATE TABLE IF NOT EXISTS theme_merges (snapshot TEXT, source_id TEXT, target_id TEXT, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(snapshot,source_id));
        CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT);
        ''')
        self.db.commit()
    def close(self): self.db.close()
    def set_metadata(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',(key,json.dumps(value,ensure_ascii=False))); self.db.commit()
    def get_metadata(self,key,default=None):
        r=self.db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
        return json.loads(r[0]) if r else default
    @staticmethod
    def input_hash(row):
        data = {k:row.get(k,'') for k in RAW_FIELDS}
        return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    def replace(self, records, excluded):
        with self.db:
            self.db.execute('DELETE FROM records'); self.db.execute('DELETE FROM excluded'); self.db.execute('DELETE FROM themes')
            self.db.executemany('INSERT INTO records VALUES (?,?,?)',[(r['review_id'],self.input_hash(r),json.dumps(r,ensure_ascii=False)) for r in records])
            self.db.executemany('INSERT INTO excluded(record) VALUES (?)',[(json.dumps(r,ensure_ascii=False),) for r in excluded])
    def records(self): return [json.loads(r[0]) for r in self.db.execute('SELECT record FROM records ORDER BY rowid')]
    def excluded(self): return [json.loads(r[0]) for r in self.db.execute('SELECT record FROM excluded ORDER BY id')]
    def get_cache(self,key):
        r=self.db.execute('SELECT result,usage FROM cache WHERE cache_key=?',(key,)).fetchone()
        return (json.loads(r[0]),json.loads(r[1])) if r else None
    def put_cache(self,key,result,usage):
        with self.db: self.db.execute('INSERT OR REPLACE INTO cache(cache_key,result,usage) VALUES (?,?,?)',(key,json.dumps(result,ensure_ascii=False),json.dumps(usage)))
    def attempt(self,rid,key,status,message=''):
        with self.db: self.db.execute('INSERT INTO attempts(review_id,cache_key,status,message) VALUES (?,?,?,?)',(rid,key,status,message[:500]))
    def attempts(self):
        return [dict(zip(('review_id','cache_key','status','message','created'),x)) for x in self.db.execute('SELECT review_id,cache_key,status,message,created FROM attempts ORDER BY id')]
    def save_themes(self,model,version,themes):
        with self.db: self.db.execute('INSERT INTO themes(model,prompt_version,data) VALUES (?,?,?)',(model,version,json.dumps(themes,ensure_ascii=False)))
    def latest_themes(self):
        row=self.db.execute('SELECT data FROM themes ORDER BY id DESC LIMIT 1').fetchone()
        return json.loads(row[0]) if row else []
    def set_theme_review(self,snapshot,theme_id,decision,note=''):
        if decision not in ('pending','approved','rejected'): raise ValueError('Invalid theme decision')
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO theme_reviews(snapshot,theme_id,decision,note) VALUES (?,?,?,?)',
                            (snapshot,theme_id,decision,note))
    def theme_reviews(self,snapshot):
        return {r[0]:{'decision':r[1],'note':r[2]} for r in self.db.execute('SELECT theme_id,decision,note FROM theme_reviews WHERE snapshot=?',(snapshot,))}
    def merge_theme(self,snapshot,source_id,target_id):
        if source_id==target_id: raise ValueError('Choose two different themes')
        links=self.theme_merges(snapshot)
        cursor=target_id
        visited=set()
        while cursor in links:
            if cursor==source_id or cursor in visited: raise ValueError('This merge would create a cycle')
            visited.add(cursor); cursor=links[cursor]
        if cursor==source_id: raise ValueError('This merge would create a cycle')
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO theme_merges(snapshot,source_id,target_id) VALUES (?,?,?)',
                            (snapshot,source_id,target_id))
            self.db.execute('DELETE FROM theme_reviews WHERE snapshot=? AND theme_id IN (?,?)',(snapshot,source_id,target_id))
    def theme_merges(self,snapshot):
        return {r[0]:r[1] for r in self.db.execute('SELECT source_id,target_id FROM theme_merges WHERE snapshot=?',(snapshot,))}
    def save_correction(self, review_id, field, prediction, correction, reason):
        with self.db: self.db.execute('INSERT INTO corrections(review_id,field,prediction,correction,reason) VALUES (?,?,?,?,?)',(review_id,field,prediction,correction,reason))
    def corrections(self):
        cols=('review_id','field','prediction','correction','reason','created')
        return [dict(zip(cols,row)) for row in self.db.execute('SELECT review_id,field,prediction,correction,reason,created FROM corrections ORDER BY id')]
    def replace_corrections(self, rows):
        from .ingestion import redact
        with self.db:
            self.db.execute('DELETE FROM corrections')
            self.db.executemany('INSERT INTO corrections(review_id,field,prediction,correction,reason) VALUES (?,?,?,?,?)',
                                [tuple(redact(r.get(k,'')) for k in ('review_id','field','prediction','correction','reason')) for r in rows])
    def delete(self):
        self.close()
        self.path.unlink(missing_ok=True)
