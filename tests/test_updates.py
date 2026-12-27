"""Incremental edits, compatibility and reporting regressions."""
from pathlib import Path
from test_v04 import cli,APP
from test_05 import edge,trace,example,save,get
import unittest,tempfile,json,hashlib,sqlite3,os,shutil,zipfile
class Iteration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.root=self.base/'repo'
        self.out=self.base/'session'
        self.release=self.base/'包'
        self.file=self.root/'Portal.kt'
        save(self.file,'package store\nfun onCreate()=action()\nfun action()=render()\n')
    def snapshot(self):
        return get(self.out/'review.json')
    def basic(self):
        cli('init',self.root,'--out',self.out)
        a=example('B')
        b=example('C','Portal.kt:3')
        p=dict(facts=[a,b],flows=[dict(id='U',title='主线',start='s',edges=[edge()]),dict(id='U2',title='次要路径',start='s',edges=[edge(t='other'),edge(f='other',k='C')])],
         chapters=[dict(id='Ch',title='申请',intro='正常提交',focus='分支',walk='对照系统',facts=['B','C'],flows=['U'])],
         traces=[trace(edge())],gaps=[dict(id='G',text='测试',facts=['B'],traces=['Trace1'])],files_review=[dict(id='Portal.kt',reason='入口',label='已查')])
        cli('apply',self.out,'-',packet=p)
        return p
    def test_impact_is_read_only(self):
        self.basic()
        old=self.snapshot()
        impact=json.loads(cli('impact',self.out,'B'))
        self.assertEqual(set(impact['additional_review']),{'flows/U','flows/U2','gaps/G','traces/Trace1','chapters/Ch'})
        self.assertEqual(self.snapshot(),old)
        self.assertEqual(json.loads(cli('status',self.out,'--json'))['seq'],old['seq'])
    def test_focused_paths_preferred(self):
        self.basic()
        ch=self.snapshot()['guide']['chapters'][0]
        self.assertEqual(ch['flows'],['U'])
        self.assertEqual(ch['other_flows'],['U2'])
    def test_deferred_delivery_refresh(self):
        self.basic()
        cli('note',self.out,'B','note')
        cli('apply',self.out,'-','--defer',packet={'gaps':[dict(id='G2',text='dry')]})
        self.assertNotIn('G2',[g['id']for g in self.snapshot()['gaps']])
        cli('deliver',self.out,'--to',self.release)
        self.assertIn('G2',[g['id']for g in self.snapshot()['gaps']])
        for f in self.out.iterdir():
            if f.is_file():self.assertEqual(f.read_bytes(),(self.release/f.name).read_bytes())
    def test_revalidation_order(self):
        patch=self.basic()
        patch['facts'][0]['outcome']='文案变了'
        cli('apply',self.out,'-',packet=dict(base=2,facts=patch['facts'],chapters=patch['chapters']),code=2)
        self.assertEqual(self.snapshot()['seq'],2)
        cli('apply',self.out,'-',packet=dict(base=2,**patch))
        cli('check',self.out,'--strict')
    def test_old_evidence_redaction(self):
        self.file.write_text('package store\nval SECRET_KEY = "old-fixture"\nfun test()=Unit\n')
        self.basic()
        d=self.snapshot();d['version']='0.4.0'
        e=d['facts'][0]['evidence'][0]
        e['hash']=hashlib.sha256(self.file.read_text().splitlines()[1].encode()).hexdigest()
        clone=self.base/'another'
        cli('init',self.root,'--out',clone)
        cli('restore',clone,'-',packet=d)
        self.assertNotEqual(get(clone/'review.json')['facts'][0]['evidence'][0]['hash'],e['hash'])
        self.assertNotIn('old-fixture',(clone/'report.html').read_text())
    def test_legacy_workspace_upgrade_uses_real_source(self):
        self.basic();db=self.out/'.rbm/records.sqlite3'
        with sqlite3.connect(db) as con:
            obj=json.loads(con.execute('SELECT content FROM state').fetchone()[0])
            obj['version']='0.4.0'
            for k in ('chapters','reviews','traces','experiments','crosswalk','discovery'):obj.pop(k,None)
            obj['gaps']={}
            con.execute('UPDATE state SET content=?',(json.dumps(obj),))
        cli('render',self.out)
        self.assertEqual(self.snapshot()['version'],'0.5.0')
        self.assertTrue(self.snapshot()['engineering']['entries'])
        cli('note',self.out,'B','本地确认')
        with sqlite3.connect(db)as con:
            self.assertEqual(json.loads(con.execute('SELECT content FROM state').fetchone()[0])['version'],'0.5.0')
    def test_empty_test_does_not_become_production(self):
        self.basic()
        r=trace(edge(role='test',note='非生产'))
        cli('apply',self.out,'-',packet=dict(base=2,traces=[r],gaps=[dict(id='G',text='测试',facts=['B'],traces=['Trace1'])]))
        c=self.snapshot()['reachability']['traces'][0]
        self.assertEqual(c['result'],'仅非生产路径')
        self.assertTrue(c['comparison']['path'][0]['substitute'])
        self.assertFalse(c['path'])
    def test_tabular_escaping(self):
        p=self.basic()
        p['facts'][0].update(event='=SUM(1,1)')
        cli('apply',self.out,'-',packet=dict(base=2,**p))
        cli('deliver',self.out,'--to',self.release)
        import csv
        with (self.release/'tables/01-behaviors.csv').open(encoding='utf-8-sig',newline='')as f:
            rows=list(csv.reader(f))
            self.assertTrue(rows[1][2].startswith("'="))
    def test_same_outputs_two_deliveries(self):
        self.basic()
        d2=self.base/'second'
        for dst in (self.release,d2):cli('deliver',self.out,'--to',dst)
        self.assertEqual((self.release/'review-bundle.zip').read_bytes(),(d2/'review-bundle.zip').read_bytes())
    def test_export_uses_dynamic_scope_labels(self):
        self.basic()
        d=self.snapshot()
        self.assertGreater(len(d['guide']['chapters']),0)
        self.assertEqual(d['progress']['units']['total'],0)
        other=self.base/'other-report'
        cli('init',self.root,'--out',other,'--title','Sample Catalog','--topic','Order edits')
        page=(self.out/'report.html').read_text()
        alternate=(other/'report.html').read_text()
        for key in ('Sample Catalog','Order edits'):
            self.assertIn(key,alternate)
            self.assertNotIn(key,page)
        self.assertNotEqual(d['meta']['snapshot'],get(other/'review.json')['meta']['snapshot'])
if __name__=='__main__':unittest.main(verbosity=2)
