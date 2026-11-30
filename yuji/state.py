"""Local task journal. No audio, credentials, payment URLs or private replies."""
import json, sqlite3, time, uuid, re, os
from pathlib import Path

def scrub(value):
    if isinstance(value, str):
        value=re.sub(r'(?i)(?:upi|https?)://\S+', '[link omitted]', value)
        value=re.sub(r'(?i)\b(?:otp|password|passcode|upi pin|verification code|api key|token|secret)\b\s*(?:is|:|=)?\s*[^.!?\n]*','[private detail omitted]',value)
        value=re.sub(r'(?<!\d)(?:\d ?){6,}(?!\d)','[number omitted]',value)
        return value[:1600]
    if isinstance(value,dict): return {k:scrub(v) for k,v in value.items() if k not in ('url','otp','password','phone','token','secret','address','delivery_location','pickup','destination_address')}
    if isinstance(value,(list,tuple)): return [scrub(v) for v in value[:40]]
    return value if value is None or isinstance(value,(int,float,bool)) else str(value)[:300]

class Journal:
    def __init__(self,path):
        if path != ':memory:':
            Path(path).parent.mkdir(parents=True,exist_ok=True)
            fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600); os.close(fd); os.chmod(path,0o600)
        self.db=sqlite3.connect(path); self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, created REAL, updated REAL, request TEXT, status TEXT, stage TEXT, plan TEXT, parent TEXT); CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, task TEXT, at REAL, kind TEXT, data TEXT); CREATE TABLE IF NOT EXISTS flags(key TEXT PRIMARY KEY, value TEXT);''')
        self.db.execute("UPDATE tasks SET status='interrupted' WHERE status='running'"); self.db.commit()
    def start(self,request,parent=None):
        i=uuid.uuid4().hex; now=time.time(); self.db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?)',(i,now,now,scrub(request),'running','understand','{}',parent)); self.db.commit(); return i
    def event(self,i,kind,data):
        self.db.execute('INSERT INTO events(task,at,kind,data) VALUES(?,?,?,?)',(i,time.time(),kind,json.dumps(scrub(data),ensure_ascii=False))); self.db.commit()
    def update(self,i,stage=None,status=None,plan=None,parent=None):
        for key,value in [('stage',stage),('status',status),('plan',json.dumps(scrub(plan),ensure_ascii=False) if plan is not None else None),('parent',parent)]:
            if value is not None: self.db.execute(f'UPDATE tasks SET {key}=?, updated=? WHERE id=?',(value,time.time(),i))
        self.db.commit()
    def context(self,limit=12):
        rows=self.db.execute('SELECT * FROM tasks ORDER BY updated DESC LIMIT ?',(limit,)).fetchall(); return [self.describe(r) for r in rows]
    def describe(self,row):
        r=dict(row); r['plan']=json.loads(r['plan']); r['events']=[{'kind':x['kind'],'data':json.loads(x['data'])} for x in reversed(self.db.execute('SELECT kind,data FROM events WHERE task=? ORDER BY seq DESC LIMIT 18',(r['id'],)).fetchall())]; return r
    def find(self,query):
        terms=[x for x in re.findall(r'\w+',query.casefold()) if len(x)>2][:12]
        rows=self.db.execute('SELECT * FROM tasks ORDER BY updated DESC LIMIT 250').fetchall(); ranked=[]
        for r in rows:
            record=self.describe(r); hay=json.dumps(record,ensure_ascii=False).casefold(); score=sum(t in hay for t in terms)
            if score: ranked.append((score,record))
        return [r for _,r in sorted(ranked,key=lambda x:x[0],reverse=True)[:8]]
    def compact(self,rows,budget=18000):
        out=[]; remaining=budget
        for row in rows:
            item=dict(row); item['events']=[e for e in item['events'] if e['kind'] in ('verified_result','verified_cart','decision','product_decision','error','mutation_started','user_choice')][-6:]
            size=len(json.dumps(item,ensure_ascii=False))
            while size>remaining and item['events']:
                item['events'].pop(0); size=len(json.dumps(item,ensure_ascii=False))
            if size<=remaining: out.append(item); remaining-=size
        return out
    def flag(self,key,value=None):
        if value is not None:
            self.db.execute('INSERT OR REPLACE INTO flags VALUES(?,?)',(key,json.dumps(value))); self.db.commit()
        r=self.db.execute('SELECT value FROM flags WHERE key=?',(key,)).fetchone(); return json.loads(r[0]) if r else False
    def close(self): self.db.close()
