#!/usr/bin/env python3
"""Bounded in-memory controls. No SQL, Python, or command from the target is executed.
Run this file from a delivered bundle for offline repetition. See --help.
"""
import json, re, sqlite3, sys, argparse
from pathlib import Path

def ensure(test,why):
    if not test:raise ValueError(why)
def rows_for(raw,key,fields):
    items=json.loads(raw.decode('utf-8-sig'))
    ensure(isinstance(items,list) and 0<len(items)<=25000,'只接受 1 至 25000 行的 JSON 对象数组')
    ensure(1<=len(fields)<=8 and key not in fields and len(set(fields))==len(fields),'请分别给出 ID 字段和 1 至 8 个不同的文本字段')
    results=[]
    for item in items:
        ensure(isinstance(item,dict) and type(item.get(key)) in (int,str),'ID 必须是字符串或整数')
        row=[str(item[key])]
        for k in fields:
            ensure(k in item and (isinstance(item[k],str) or item[k] is None),'缺少文本字段或内容类型不符')
            row.append(item[k] or '')
        results.append(row)
    return results

def experiment(kind,raw=None,key='id',fields=None,term=''):
    # Only fixed SQL or column indexes controlled by the field count.
    db=sqlite3.connect(':memory:')
    try:
        if kind=='relations':
            db.executescript("""
             PRAGMA foreign_keys=ON;
             CREATE TABLE parent(id TEXT PRIMARY KEY, label TEXT);
             CREATE TABLE category(id TEXT PRIMARY KEY);
             CREATE TABLE membership(item TEXT REFERENCES parent(id) ON DELETE CASCADE,
                category TEXT REFERENCES category(id) ON DELETE CASCADE, PRIMARY KEY(item,category));
             INSERT INTO category VALUES('A'),('B');
             INSERT INTO parent VALUES('x','old');
             INSERT OR IGNORE INTO membership VALUES('x','A'),('x','B');
            """)
            def state():return [r[0]for r in db.execute("SELECT category FROM membership WHERE item='x' ORDER BY category")]
            first=state()
            db.execute("INSERT INTO parent VALUES('x','new') ON CONFLICT(id) DO UPDATE SET label=excluded.label")
            db.execute("INSERT OR IGNORE INTO membership VALUES('x','B')")
            after=state()
            db.execute("DELETE FROM category WHERE id='A'")
            deleted=state()
            db.execute("DELETE FROM parent WHERE id='x'")
            return dict(initial=first,second=after,deleteA=deleted,deleteParent=state())
        ensure(kind=='fts4','未知对照类型')
        ensure(re.fullmatch(r'[\w-]{1,48}',term),'请给出单个普通搜索词')
        rows=rows_for(raw,key,fields or [])
        db.execute('CREATE VIRTUAL TABLE search USING fts4(itemId,'+','.join('t'+str(i)for i in range(len(fields)))+')')
        stmt='INSERT OR REPLACE INTO search VALUES('+','.join('?' for i in range(len(fields)+1))+')'
        def hits(q):
            return db.execute('SELECT count(*), count(DISTINCT itemId) FROM search WHERE search MATCH ?',('*'+q+'*',)).fetchone()
        def fill():
            db.executemany(stmt,rows)
            count,ids=db.execute('SELECT count(*), count(DISTINCT itemId) FROM search').fetchone()
            got,distinct=hits(term)
            return dict(rows=count,ids=ids,hits=got,distinct=distinct)
        once=fill();twice=fill()
        db.execute('DELETE FROM search')
        for v in ['oldlabel','newlabel']:db.execute(stmt,['sample',v]+['']*(len(fields)-1))
        return dict(first=once,second=twice,oldAfterRename=hits('oldlabel')[0],newAfterRename=hits('newlabel')[0])
    finally:db.close()

def run_probe(s,a):
    from sources import bytes_from,digest,no_link_dirs,valid_relative
    from model import file_id,text
    if a.kind=='fts4':
        ensure(a.data and a.fields and a.term,'fts4 需要 --data 文件 --fields 字段... --term 搜索词')
        p=file_id(s,a.data)
        ensure(s['files'][p]['language']=='JSON','索引对照仅支持已登记的 JSON 输入')
        raw=bytes_from(no_link_dirs(s['local']['root']),valid_relative(p))
        ensure(digest(raw)==s['files'][p]['sha256'],'数据已变化')
        data=experiment('fts4',raw,a.key,a.fields,a.term)
        t1,t2=data['first'],data['second']
        title='重复填充全文索引与同 ID 改名'
        steps='从 '+p+' 取 '+a.key+' 与 '+', '.join(a.fields)+'，向没有业务唯一键的 FTS4 模型连续插入两次相同数据，再独立修改一个样本标题。'
        observed=f"两轮索引行数 {t1['rows']} → {t2['rows']}，唯一 ID {t1['ids']} → {t2['ids']}。{a.term} 的命中行 {t1['hits']} → {t2['hits']}，命中 ID {t1['distinct']} → {t2['distinct']}。改名后旧词命中 {data['oldAfterRename']} 行。"
        boundary='仅适用于这个内存 FTS4 模型。实际索引键、清理、事务、分词与回查逻辑须在目标运行环境确认。'
        command='python3 controls.py fts4 --data 同版JSON路径 --key '+a.key+' --fields '+' '.join(a.fields)+' --term '+a.term
    else:
        data=experiment('relations')
        title='主记录更新与旧关系保留'
        steps='保留同一父行，第一轮写 A 与 B，第二轮只补入 B。再依次删除 A 和父行。'
        observed='初始 '+str(data['initial'])+'，第二轮 '+str(data['second'])+'，删除 A 后 '+str(data['deleteA'])+'，删父行后 '+str(data['deleteParent'])+'。'
        boundary='小型关系模型只模拟保留主记录、仅插入或忽略、级联删除的条件。未验证目标应用的实际事务、数据契约和运行反馈。'
        command='python3 controls.py relations'
    return dict(id=a.record,title=a.title or title,environment='独立 SQLite '+sqlite3.sqlite_version+' · 临时内存数据库',facts=a.facts or [],
                steps=steps,observed=observed,limits=boundary,command=command)

def arguments(p):
    p.add_argument('kind',choices=['fts4','relations'])
    p.add_argument('--data');p.add_argument('--key',default='id')
    p.add_argument('--fields',nargs='+');p.add_argument('--term',default='')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='独立 SQLite 条件对照，不加载任何目标脚本')
    arguments(parser);args=parser.parse_args()
    try:
        content=None
        if args.kind=='fts4':
            ensure(args.data,'请指定同版 JSON 数据文件')
            path=Path(args.data)
            ensure(path.suffix.lower()=='.json' and path.is_file() and not path.is_symlink() and path.stat().st_size<=4*1024*1024,'需要不超过 4 MiB 的 JSON 文件')
            content=path.read_bytes()
        print(json.dumps(dict(sqlite=sqlite3.sqlite_version,result=experiment(args.kind,content,args.key,args.fields,args.term)),ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,sqlite3.Error)as e:sys.exit('无法执行对照。'+str(e))
