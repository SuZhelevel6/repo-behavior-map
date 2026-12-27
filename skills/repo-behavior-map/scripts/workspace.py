"""Local transactional workspace. Inputs never require execution of checked-out code."""
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime,timezone
import json,sqlite3,os,sys,fcntl,tempfile
from model import VERSION,need,progress
from sources import no_link_dirs,check_root_and_output

def encode(obj,pretty=False):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2 if pretty else None,separators=None if pretty else (',',':'))

def read_json(b):
    def pairs(p):
        data=dict(p)
        need(len(data)==len(p),'JSON 含重复键，未写入')
        return data
    def bad(x):raise ValueError('无效数字 '+x)
    return json.loads(b,object_pairs_hook=pairs,parse_constant=bad)

def from_file(label):
    if label=='-':return read_json(sys.stdin.read())
    p=no_link_dirs(label)
    need(p.is_file() and p.stat().st_size<256*1024*1024,'提交文件不存在或大于 256 MiB')
    return read_json(p.read_text(encoding='utf-8-sig'))

def atomic(path,data):
    need(not path.is_symlink(),'拒绝覆盖符号链接 '+str(path))
    f=tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w',encoding='utf-8')
    try:
        with f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,path)
    finally:Path(f.name).unlink(missing_ok=True)

def directory(out):
    p=no_link_dirs(out)
    d=p/'.rbm'
    return p,d

@contextmanager
def locked(out,creating=False):
    out,private=directory(out)
    if creating:
        need(not out.exists() or (out.is_dir() and not any(out.iterdir())), '初次输出须用空目录。接续已有任务请使用 status 或 refresh')
        out.mkdir(mode=0o700,parents=True,exist_ok=True)
        private.mkdir(mode=0o700)
    db=private/'records.sqlite3'
    need(private.is_dir() and not private.is_symlink() and not db.is_symlink(),'不是有效的本地工作区或路径含符号链接')
    need(creating or db.is_file(),'工作区没有数据库')
    if db.exists():need(db.stat().st_nlink==1,'不接受数据库硬链接')
    for leaf in ['records.sqlite3-journal','records.sqlite3-wal','records.sqlite3-shm','lock']:
        a=private/leaf
        need(not a.is_symlink() and (not a.exists() or (a.is_file() and a.stat().st_nlink==1)),'工作区辅助文件异常')
    with (private/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        conn=sqlite3.connect(str(db),timeout=15)
        try:
            conn.execute('PRAGMA trusted_schema = OFF')
            if creating:
                conn.executescript('CREATE TABLE state(single INTEGER PRIMARY KEY, content TEXT NOT NULL);CREATE TABLE events (seq INTEGER PRIMARY KEY, time TEXT, memo TEXT, edits TEXT, payload TEXT);')
                s=None
            else:
                row=conn.execute('SELECT content FROM state WHERE single=1').fetchone()
                need(row,'没有成功的初始快照')
                s=read_json(row[0])
                if s.get('version')=='0.4.0':
                    from sources import scan_sources
                    from records import EXTRA
                    root=no_link_dirs(s['local']['root'])
                    check_root_and_output(root,out)
                    inv,signals,disc=scan_sources(root,s['meta']['scope'],s['inventory']['batch_size'])
                    for key in EXTRA:s[key]={}
                    s['version']=VERSION
                    if {r['path']:r['sha256']for r in inv['files']}=={k:v['sha256']for k,v in s['files'].items()}:
                        s['discovery']=disc;s['signals']=signals
                        from sources import read_source,legacy_digest,digest
                        cache={}
                        for kind in ('facts','checks'):
                            for i,r in s[kind].items():
                                if kind+'/'+i in s['stale']:continue
                                for e in r['evidence']:
                                    key=e['path']
                                    if key not in cache:cache[key]=read_source(s,key)
                                    current='\n'.join(cache[key][e['start']-1:e['end']])
                                    updated=digest(current.encode())
                                    if updated!=e['hash']:
                                        need(e['hash']==legacy_digest(s,e) and e.get('needle','') in current,'旧版证据需重新确认')
                                        e['hash']=updated
                    else:
                        s['discovery']={'risks':[],'edges':[],'tests':[],'entries':[],'previews':{},'readme':[],'docs':[],'problems':[],'unresolved':[],'declared_modules':[]}
                if s.get('version')=='0.5.0':
                    # New presentation fields are optional. Persist only on the next real edit.
                    s['version']=VERSION
                need(s.get('version')==VERSION,'工作区版本不同，请使用匹配版本或导入旧行为')
                check_root_and_output(s['local']['root'],out)
            yield out,conn,s
        finally:
            conn.close()
            fcntl.flock(lock,fcntl.LOCK_UN)

def commit(con,s,memo,edits,payload=None):
    time=datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    s['seq']+=1
    s['updated']=time
    with con:
        con.execute('INSERT INTO events VALUES(?,?,?,?,?)',(s['seq'],time,memo,encode(edits),encode(payload)))
        con.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(encode(s),))
    return s['seq']
