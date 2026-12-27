"""Black-box functional tests. Only writes disposable root + output siblings."""
import json,os,subprocess,sys,tempfile,unittest,copy,re,shutil,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent.parent
PACKAGE=Path(os.environ.get('RBM_PACKAGE',HERE/'skills'/'repo-behavior-map'))
APP=PACKAGE/'scripts/rbm.py'

def cli(*args,packet=None,code=0):
    data=(json.dumps(packet,ensure_ascii=False) if not isinstance(packet,str) else packet) if packet is not None else None
    p=subprocess.run([sys.executable,'-B',str(APP),*map(str,args)],input=data,capture_output=True,text=True,timeout=40)
    if p.returncode!=code:
        raise AssertionError(f'{args}, code={p.returncode}; {p.stdout[:300]} {p.stderr[:500]}')
    if code==2:assert 'Traceback' not in p.stderr,p.stderr
    return p.stdout if code!=2 else p.stderr

def sample():
    return {
      'facts':[
        dict(id='B01',feature='输入 / 登录',event='打开示例',when='点击入口',action='显示示例。',outcome='有默认输入',related=['B02'],evidence=['Form.kt:3']),
        dict(id='B02',feature='输入 / 登录',event='确认',when='输入六位数',action='显示通过。',outcome='通过提示',evidence=[{'path':'Form.kt','start':4,'needle':'== 6'}])],
      'expectations':[dict(id='R1',units=['D:2'],text='六位通过')],
      'checks':[dict(id='T1',expectation='R1',facts=['B02'],result='符合',reason='显式判断六位',probe='比较五位、六位、七位')],
      'reverse':[dict(id='B01',label='未写',reason='没有指定预填'),dict(id='B02',label='已写',reason='六位时提示')],
      'units_review':[dict(id='D:1',label='背景',reason='标题'),dict(id='D:2',label='已拆',reason='只有一条')],
      'flows':[dict(id='UX1',title='确认输入',start='首页',edges=[{'from':'首页','to':'编辑','via':'B01'},{'from':'编辑','to':'首页','via':'B02'}])],
      'files_review':[dict(ids=['Form.kt','Other.kt'],label='已查',reason='目标已核对')],
      'gaps':[dict(id='G1',text='未测试硬件')]}

class Product(unittest.TestCase):
    # The original compatibility suite exercises the explicitly requested audit workflow.
    def invoke(self,*args,**kwargs):
        if '--doc' in args:
            self.comparison=True
        options=['--compare'] if self.comparison else []
        return cli(*args,*options,**kwargs)
    def setUp(self):
        self.comparison=False
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name).resolve()
        self.root=self.dir/'repo';self.out=self.dir/'report'
        self.doc=self.dir/'demo.md';self.doc.write_text('# 验证\n只能输入6位。\n')
        self.mod=self.root/'app'
        self.mod.mkdir(parents=True)
        self.first=self.mod/'Form.kt'
        self.first.write_text('// base\nfun show() {\n  text.setText("abc")\n  if (length == 6) submit()\n}\n')
        self.other=self.mod/'Other.kt';self.other.write_text('fun reserve(){}\n')
        self.outside=self.root/'private2'
        self.outside.mkdir();(self.outside/'Trip.kt').write_text('UNRELATED_DO_NOT_READ')
    def init(self,docs=True,extras=()):
        return self.invoke('init',self.root,'--out',self.out,'--scope','app',*(['--doc','D='+str(self.doc)] if docs else []),*extras)
    def save(self,obj,code=0,flags=()):
        return self.invoke('apply',self.out,'-',*flags,packet=obj,code=code)
    def exported(self):
        return json.loads((self.out/'review.json').read_text())
    def seq(self):return json.loads(self.invoke('status',self.out,'--json'))['seq']
    def full(self):
        self.init();self.save(sample())
    def test_scoped_snapshot(self):
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.full()
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertNotIn('UNRELATED_DO_NOT_READ',str(self.exported()))
        for p in self.out.iterdir():
            if p.is_file():
                self.assertNotIn(str(self.root),p.read_text())
                self.assertNotIn('private2',p.read_text())
        self.invoke('read',self.out,'private2/Trip.kt',code=2)
        self.invoke('read',self.out,'../../Trip.kt',code=2)
        self.assertIn('4\t',self.invoke('read',self.out,'Form.kt','--end','600'))
        self.assertNotIn('。。',(self.out/'ux.md').read_text())
        self.invoke('check',self.out,'--strict')
    def test_symlinks_hardlinks_and_path(self):
        f=self.outside/'Trip.kt'
        (self.mod/'Link.kt').symlink_to(f)
        (self.mod/'dir').symlink_to(self.outside)
        os.link(f,self.mod/'Hard.kt')
        (self.mod/'.env').write_text('NO')
        (self.mod/'secrets.json').write_text('NO')
        self.init(False)
        self.assertEqual(self.exported()['progress']['files']['total'],2)
        for name in ['app/Link.kt','app/dir/Trip.kt','app/Hard.kt']:
            self.invoke('read',self.out,name,code=2)
        for scope in ['..','app/../private2','app/dir',str(self.mod)]:
            self.invoke('init',self.root,'--out',self.dir/'attempt','--scope',scope,code=2)
        q=self.outside/'r.md';q.write_text('secret')
        self.invoke('refresh',self.out,'--doc','D='+str(q),code=2)
        self.assertFalse((self.dir/'attempt').exists())
    def test_illegal_output(self):
        for d in [self.root,self.root/'results',self.dir,self.mod]:
            self.invoke('init',self.root,'--out',d,code=2)
        d=self.dir/'notempty';d.mkdir();(d/'data').write_text('keep')
        self.invoke('init',self.root,'--out',d,code=2)
        self.assertEqual((d/'data').read_text(),'keep')
    def test_html_injection_and_redaction(self):
        self.other.write_text('storePassword = "demo-unsafe"\n')
        self.init()
        payload=sample()
        payload['facts'][0]['event']='</script><img src=x onerror=alert(1)>'
        self.save(payload)
        page=(self.out/'report.html').read_text()
        self.assertNotIn('</script><img',page)
        self.assertNotIn('demo-unsafe',page)
        self.assertNotIn('demo-unsafe',self.invoke('read',self.out,'Other.kt'))
        self.assertNotIn('<img',(self.out/'requirements.md').read_text())
        snippet=re.search(r'<script type="application/json" id="model">(.*?)</script>',page,re.S).group(1)
        self.assertEqual(json.loads(snippet),self.exported())
    def test_duplicate_and_empty_rejected(self):
        self.init()
        for p in ['{"facts":[],"facts":[]}',dict(foo=[]),dict(facts=[{}]),dict(facts=42),dict(facts=[]),'[1,2,3]',dict(checks=[dict(id='-')]),dict(facts=[sample()['facts'][0]]*2)]:
            self.save(p,2)
        self.assertEqual(self.seq(),1)
    def test_rollback_bad_references(self):
        self.init()
        for ref in ['Other.kt:400','Trip.kt:1','Form.kt:1-0','/bad/path:1',{'path':'Form.kt','start':3,'needle':'== 6'},{'path':'Form.kt','start':0},{'path':'Form.kt','start':True}]:
            p=sample()
            p['facts'][1]['evidence']=[ref]
            self.save(p,2)
            self.assertEqual(self.seq(),1)
            self.assertEqual(self.exported()['facts'],[])
    def test_invalid_graph(self):
        self.init()
        for t,k,v in [('facts','related',['B03']),('checks','expectation','MISSING'),('checks','facts',[]),('expectations','units',['D:19']),('flows','start','不连通'),('units_review','id','D:000'),('reverse','label','已写'),('facts','status','运行确认')]:
            p=sample();p[t][0][k]=v
            self.save(p,2)
            self.assertEqual(self.seq(),1)
    def test_distinct_issues(self):
        self.init()
        p=sample()
        r=p.pop('reverse')
        self.save(p)
        self.assertEqual(self.exported()['progress']['reverse']['counts'],{'待归类':2})
        self.assertEqual(len(json.loads(self.invoke('next',self.out,'reverse'))['items']),2)
        self.invoke('check',self.out,'--strict',code=3)
        self.save(dict(reverse=r))
        self.invoke('check',self.out,'--strict')
        self.assertEqual(self.exported()['classifications'],{'B01':'未写','B02':'已写'})
        self.assertIn('B01', (self.out/'audit.md').read_text())
    def test_independent_source_and_document(self):
        self.init(False)
        data=sample()
        for k in ('expectations','reverse','units_review','checks'):data.pop(k)
        self.save(data)
        self.invoke('check',self.out,'--strict')
        self.assertFalse(self.exported()['documents'])
        self.assertFalse(self.exported()['classifications'])
        self.invoke('refresh',self.out,'--doc','D='+str(self.doc))
        self.assertEqual(self.exported()['progress']['reverse']['total'],2)
        self.invoke('check',self.out,'--strict',code=3)
    def test_block_implicit_pass(self):
        self.init();p=sample()
        f=p['facts'][1];f['status']='待核实';f['open']=['外部不可见']
        self.save(p,2)
        p['checks'][0]['result']='待验';p['reverse'][1]['label']='待定'
        self.save(p);self.assertEqual(self.exported()['decisions']['R1'],'待验')
    def test_veto(self):
        self.full()
        alt=dict(sample()['checks'][0],id='T2',result='相反',reason='另一入口拒绝')
        self.save(dict(checks=[alt]))
        a=self.exported()
        self.assertEqual(a['decisions']['R1'],'相反')
        self.assertEqual(a['classifications']['B02'],'复核')
        self.save(dict(base=self.seq(),reverse=[dict(id='B02',label='不同',reason='两条判断冲突')]))
        self.invoke('check',self.out,'--strict')
    def test_resume_and_version(self):
        self.init();p=sample()
        self.save(p,flags=['--dry-run'])
        self.assertEqual(self.seq(),1)
        self.save(p,flags=['--defer'])
        self.assertEqual(self.seq(),2)
        self.assertEqual(self.exported()['seq'],1)
        self.invoke('render',self.out)
        self.assertEqual(self.exported()['seq'],2)
        self.save(p)
        self.assertEqual(self.seq(),2)
        self.save(dict(base=1,notes=[dict(target='B01',text='已确认')]),2)
        self.assertTrue('B01' in self.invoke('history',self.out,'--seq',2))
    def test_document_changed(self):
        self.full()
        self.invoke('note',self.out,'R1','保留这条审阅意见')
        self.doc.write_text('# 验证\n只能输入8位。\n')
        self.invoke('check',self.out,code=2)
        self.invoke('render',self.out,code=2)
        self.save({'memo':'old','gaps':[dict(id='G2',text='x')]},2)
        self.invoke('refresh',self.out)
        state=self.exported()
        self.assertEqual(state['decisions']['R1'],'复核')
        self.assertIn('checks/T1',state['stale'])
        self.assertIn('units_review/D:2',state['stale'])
        self.assertEqual(state['notes'][0]['text'],'保留这条审阅意见')
        self.assertNotIn('facts/B02',state['stale'])
        self.invoke('check',self.out,'--strict',code=3)
        self.assertTrue(json.loads(self.invoke('next',self.out,'stale'))['total']>=3)
        self.assertIn('复核',(self.out/'audit.md').read_text())
        patch=sample();patch['base']=self.seq()
        patch['expectations'][0]['text']='八位通过'
        patch['checks'][0].update(result='相反',reason='仍判断六位',probe='八位不会触发')
        patch['reverse'][1]['label']='不同'
        self.save(patch)
        self.assertEqual(self.exported()['decisions']['R1'],'相反')
        self.invoke('check',self.out,'--strict')
    def test_code_change_and_removal(self):
        self.full()
        self.first.write_text('short\n')
        self.invoke('check',self.out,code=2)
        self.invoke('refresh',self.out)
        a=self.exported()
        self.assertTrue(all(k in a['stale'] for k in ['facts/B02','checks/T1','reverse/B02','flows/UX1','files_review/app/Form.kt']))
        self.assertEqual(a['decisions']['R1'],'复核')
        self.first.unlink()
        self.invoke('refresh',self.out)
        self.assertEqual(self.exported()['changes']['removed'],['app/Form.kt'])
        self.assertEqual(self.exported()['decisions']['R1'],'复核')
        self.invoke('render',self.out)
    def test_branch_discovery_requires_review(self):
        self.full()
        (self.mod/'New.kt').write_text('fun submit() {}')
        self.invoke('refresh',self.out)
        self.assertEqual(self.exported()['changes']['added'],['app/New.kt'])
        self.assertIn('checks/T1',self.exported()['stale'])
    def test_unchanged_refresh(self):
        self.full()
        self.assertEqual(self.seq(),2)
        for key in ('R1','T1'):
            result=json.loads(self.invoke('query',self.out,key))['items']
            self.assertEqual({r['record']['id'] for r in result},{'R1','D:2','B02','T1'})
        self.invoke('refresh',self.out)
        self.assertEqual(self.seq(),2)
    def test_retire_guard(self):
        self.full()
        rm=lambda k,i:dict(kind=k,id=i,reason='确认无须保留在当前视图')
        self.save({'base':2,'retire':[rm('facts','B01')]},2)
        self.save({'base':2,'retire':[rm('gaps','G1')]})
        self.assertEqual(self.exported()['gaps'],[])
        self.assertIn('gaps/G1',self.exported()['retired'])
    def test_unique_shortnames(self):
        (self.mod/'inner').mkdir();(self.mod/'inner/Form.kt').write_text('other')
        self.init()
        self.invoke('read',self.out,'Form.kt',code=2)
        self.assertIn('other',self.invoke('read',self.out,'app/inner/Form.kt'))
    def test_scope_no_cross_recovery(self):
        self.full()
        old=self.exported()['meta']['snapshot']
        (self.outside/'Trip.kt').write_text('nothing')
        self.invoke('refresh',self.out)
        self.assertEqual(self.exported()['meta']['snapshot'],old)
        self.invoke('check',self.out,'--strict')
    def test_generated_and_test_paths(self):
        m=self.mod/'src/main/java/dev/component/test';m.mkdir(parents=True)
        (m/'TestFragment.kt').write_text('/* except */\nimport dep.onClick\nfun render(){\nLifecycleEventEffect(Lifecycle.Event.ON_STOP) {\nclearUndoState()\n}\n}\n')
        d=self.mod/'build';d.mkdir();(d/'cache.kt').write_text('hidden')
        self.init(False)
        result=json.loads(self.invoke('next',self.out,'hints','--path','TestFragment'))
        self.assertIn('TestFragment.kt',str(result))
        self.assertIn('LifecycleEventEffect',str(result))
        self.assertNotIn('except',str(result))
        self.assertNotIn('onClick',str(result))
        self.assertFalse(any(r['path'].endswith('cache.kt') for r in json.loads((self.out/'inventory.json').read_text())['files']))
    def test_review_import_is_bound_and_idempotent(self):
        self.full()
        original=self.exported()
        packet=dict(snapshot=original['meta']['snapshot'],notes=[dict(target='B01',text='此项应补定义',author='报告审阅')])
        self.invoke('import-notes',self.out,'-',packet=packet)
        seq=self.seq()
        self.invoke('import-notes',self.out,'-',packet=packet)
        self.assertEqual(self.seq(),seq)
        self.assertEqual(len(self.exported()['notes']),1)
        self.assertEqual(self.exported()['decisions'],original['decisions'])
        self.invoke('import-notes',self.out,'-',packet=dict(packet,snapshot='wrong'),code=2)
        self.invoke('import-notes',self.out,'-',packet=dict(packet,retire=[]),code=2)
        self.invoke('import-notes',self.out,'-',packet=dict(notes=packet['notes']),code=2)

    def test_narrow_change_and_lost_file(self):
        self.full()
        self.other.write_text('fun reserve(){ return }\n')
        self.invoke('refresh',self.out)
        self.assertEqual(self.exported()['decisions']['R1'],'符合')
        self.assertIn('files_review/app/Other.kt',self.exported()['stale'])
        self.invoke('check',self.out,'--strict',code=3)
        self.first.write_text(self.first.read_text().replace('length == 6','length == 8'))
        self.invoke('refresh',self.out)
        self.assertEqual(self.exported()['checks'][0]['result'],'复核')
        self.assertEqual(self.exported()['checks'][0]['prior_value'],'符合')
        packet=sample();packet['base']=self.seq()
        self.save(packet,2)
        self.assertEqual(self.exported()['checks'][0]['result'],'复核')

    def test_lost_doc_line_is_not_silently_passed(self):
        self.full(); self.doc.write_text('# 仅标题\n')
        self.invoke('refresh',self.out);self.invoke('check',self.out,'--strict',code=3)
        self.assertEqual(self.exported()['decisions']['R1'],'复核')
        self.assertNotIn('D:2',[v['id'] for v in self.exported()['units']])
        self.assertIn('expectations/R1',self.exported()['stale'])

    def test_no_public_link_in_private_snapshots(self):
        self.full()
        self.assertNotIn('github.com/',(self.out/'requirements.md').read_text())
        self.assertNotIn(str(self.root),(self.out/'report.html').read_text())
        self.invoke('init',self.root,'--out',self.dir/'second','--github','x/y','--revision','unverified',code=2)

    def test_import_requires_hash_agreement(self):
        self.init(False)
        older=self.dir/'old'
        older.mkdir()
        shutil.copy2(self.out/'inventory.json',older/'inventory.json')
        rules=older/'rules.json'
        rules.write_text(json.dumps(dict(scope='app',rules=[dict(r,evidence=[dict(path='app/Form.kt',start=3,end=4)]) for r in sample()['facts']])))
        inv=json.loads((older/'inventory.json').read_text())
        inv['files'][0]['sha256']='abc'
        (older/'inventory.json').write_text(json.dumps(inv))
        self.invoke('import-v02',self.out,rules,code=2)
        shutil.copy2(self.out/'inventory.json',older/'inventory.json')
        self.invoke('import-v02',self.out,rules)
        self.assertEqual(len(self.exported()['facts']),2)
        self.assertEqual(self.exported()['progress']['reverse']['total'],0)

    def test_concurrent_updates_and_recovery(self):
        self.full()
        jobs=[]
        for idx in range(2):
            filename=self.dir/('notes%d.json'%idx)
            filename.write_text(json.dumps({'base':2,'notes':[dict(target='B02',text=f'并发输入 {idx}')]}))
            jobs.append(subprocess.Popen([sys.executable,'-B',str(APP),'apply',str(self.out),str(filename)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
        for job in jobs:job.communicate(timeout=20)
        self.assertEqual(sorted(j.returncode for j in jobs),[0,2])
        self.assertEqual(self.seq(),3)
        self.assertEqual(len(self.exported()['notes']),1)
        p=subprocess.Popen([sys.executable,'-B',str(APP),'apply',str(self.out),'-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        p.stdin.write(b'{"facts":[');p.stdin.flush()
        p.terminate();p.communicate(timeout=10)
        self.assertEqual(self.seq(),3)
        (self.out/'review.json').write_text('incomplete')
        self.invoke('render',self.out)
        self.assertEqual(self.exported()['seq'],3)
        self.assertEqual(self.exported()['decisions'],{'R1':'符合'})

    def test_duplicate_hash_source_anchor_guard(self):
        self.full()
        areas=self.exported()['facts'][1]['evidence']
        self.assertEqual(len(areas[0]['hash']),64)
        shifted=sample()['facts'][1]
        shifted['evidence'][0]['start']=2
        self.save(dict(base=2,facts=[shifted]),2)
        self.assertEqual(self.seq(),2)

    def test_empty_and_unknown_scan(self):
        tiny=self.dir/'empty';tiny.mkdir()
        (tiny/'a.unrecog').write_text('hello')
        self.invoke('init',tiny,'--out',self.out)
        self.assertEqual(self.exported()['progress']['files']['total'],0)
        self.assertIn('a.unrecog',(self.out/'INDEX.md').read_text())
        self.invoke('check',self.out,'--strict',code=3)
    def test_handoff(self):
        self.full()
        self.invoke('note',self.out,'B01','原项目审核过')
        original=self.exported()
        root_copy=self.dir/'repo2';shutil.copytree(self.root,root_copy)
        new=self.dir/'new'
        self.invoke('init',root_copy,'--scope','app','--doc','D='+str(self.doc),'--out',new)
        self.invoke('restore',new,self.out/'review.json','--dry-run')
        self.assertEqual(json.loads(self.invoke('status',new,'--json'))['seq'],1)
        self.invoke('restore',new,self.out/'review.json')
        rebuilt=json.loads((new/'review.json').read_text())
        self.assertEqual(rebuilt['facts'],original['facts'])
        self.assertEqual(rebuilt['notes'],original['notes'])
        self.assertEqual(rebuilt['decisions'],original['decisions'])
        self.assertEqual(rebuilt['progress'],original['progress'])
        self.assertEqual(rebuilt['flows'],original['flows'])
        self.invoke('restore',new,self.out/'review.json',code=2)
        self.invoke('check',new,'--strict')
    def test_handoff_rejects_tampering(self):
        self.full()
        new=self.dir/'other'
        self.invoke('init',self.root,'--scope','app','--doc','D='+str(self.doc),'--out',new)
        raw=self.exported()
        raw['facts'][0]['evidence'][0]['hash']='fake'
        self.invoke('restore',new,'-',packet=raw,code=2)
        raw=self.exported()
        raw['decisions']['R1']='相反'
        self.invoke('restore',new,'-',packet=raw,code=2)
        self.assertEqual(json.loads(self.invoke('status',new,'--json'))['seq'],1)
    def test_handoff_must_match_scope(self):
        self.full()
        other=self.dir/'wide';self.invoke('init',self.root,'--doc','D='+str(self.doc),'--out',other)
        self.invoke('restore',other,self.out/'review.json',code=2)
        self.assertEqual(json.loads(self.invoke('status',other,'--json'))['seq'],1)
    def test_doc_shadow_rejects_expired_input(self):
        self.full()
        self.doc.write_text('# 新标题\n只允许8位\n')
        self.invoke('refresh',self.out)
        new=self.dir/'new'
        self.invoke('init',self.root,'--scope','app','--doc','D='+str(self.doc),'--out',new)
        self.invoke('restore',new,self.out/'review.json',code=2)
    def test_joint_module_evidence(self):
        for name in ['left','right']:
            f=self.mod/name
            f.mkdir()
            (f/'build.gradle.kts').write_text('// marker\n')
            (f/(name+'.kt')).write_text('fun step() { next() }\n')
        self.init()
        data=sample()
        data['facts'][0]['evidence']=['left.kt:1','right.kt:1']
        data['facts'][1]['evidence']=['right.kt:1']
        self.save(data)
        mm=self.exported()['module_map']
        self.assertEqual(mm['by_fact'],{'B01':['app/left','app/right'],'B02':['app/right']})
        self.assertEqual(mm['by_flow'],{'UX1':['app/left','app/right']})
        self.assertIn('[B01](requirements.md#r-B01)',(self.out/'modules.md').read_text())
        self.assertIn('[UX1](ux.md#r-UX1)',(self.out/'modules.md').read_text())
        rows=json.loads(self.invoke('next',self.out,'modules','--path','left'))['items']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['pending'],2)
        self.assertEqual(rows[0]['facts'],['B01'])
        self.assertEqual(rows[0]['flows'],['UX1'])
        (self.mod/'left'/'left.kt').unlink()
        self.invoke('refresh',self.out)
        next_map=self.exported()['module_map']
        self.assertNotIn('B01',next_map['by_fact'])
        self.assertNotIn('UX1',next_map['by_flow'])
        self.assertNotIn('requirements.md#r-B01',(self.out/'modules.md').read_text())

    def test_module_boundaries_and_indices(self):
        self.full()
        mm=self.exported()['module_map']
        self.assertEqual(len(mm['groups']),1)
        g=mm['groups'][0]
        self.assertEqual(g['id'],'app')
        self.assertEqual((g['files'],g['reviewed'],g['unrelated'],g['pending']),(2,2,0,0))
        self.assertNotIn('private2',(self.out/'modules.md').read_text())
        self.assertEqual(g['facts'],['B01','B02'])
        self.assertEqual(g['flows'],['UX1'])
        original=(self.out/'modules.md').read_text()
        self.invoke('render',self.out)
        self.assertEqual((self.out/'modules.md').read_text(),original)

    def test_split_typescript_python_example(self):
        repo=self.dir/'web fixture'
        ui=repo/'client'
        api=repo/'api'
        ui.mkdir(parents=True)
        api.mkdir()
        (ui/'package.json').write_text('{}\n')
        (api/'pyproject.toml').write_text('[project]\nname = "fixture"\n')
        (ui/'save.ts').write_text('async function save() {\n  const r = await fetch("/save", {method: "POST"})\n  if (r.status === 409) showToast("已存在")\n}\n')
        (api/'routes.py').write_text('@app.post("/save")\ndef save():\n    if duplicate(): return "duplicate", 409\n    return "ok", 200\n')
        self.doc.write_text('重复提交时提示已存在。\n')
        self.invoke('init',repo,'--out',self.out,'--doc','W='+str(self.doc))
        hints=json.loads(self.invoke('next',self.out,'hints'))['items']
        self.assertTrue(any(h['path']=='api/routes.py' and h['type']=='入口' for h in hints))
        self.assertTrue(any(h['path']=='client/save.ts' and h['type']=='对外动作' for h in hints))
        self.save(dict(
            facts=[dict(id='B1',feature='保存',event='请求保存',when='服务收到重复请求',action='返回 409',outcome='响应为重复',evidence=['routes.py:1-3']),
                   dict(id='B2',feature='保存',event='处理保存结果',when='收到 409',action='显示提示',outcome='文案为已存在',evidence=['save.ts:2-3'])],
            flows=[dict(id='U1',title='重复提交',start='提交',edges=[dict(via='B1',**{'from':'提交','to':'收到 409'}),dict(via='B2',**{'from':'收到 409','to':'提示已存在'})])],
            expectations=[dict(id='R1',units=['W:1'],text='重复提交时提示已存在')],
            checks=[dict(id='T1',facts=['B1','B2'],expectation='R1',result='符合',reason='同一路径和返回码，前端文案吻合',probe='用成功响应和冲突响应各核对一次')],
            reverse=[dict(id=k,label='已写',reason='重复提交的处理') for k in ('B1','B2')],
            units_review=[dict(id='W:1',label='已拆',reason='重复提交反馈')],
            files_review=[dict(ids=['routes.py','save.ts'],label='已查',reason='已检查交接'),dict(ids=['package.json','pyproject.toml'],label='无关',reason='只有项目标题')]))
        self.invoke('check',self.out,'--strict')
        d=self.exported()
        self.assertEqual(d['module_map']['by_flow']['U1'],['api','client'])
        self.assertEqual(d['module_map']['by_fact']['B2'],['client'])
        self.assertEqual(d['decisions']['R1'],'符合')
        (api/'routes.py').write_text((api/'routes.py').read_text().replace('409','400'))
        self.invoke('refresh',self.out)
        d=self.exported()
        self.assertEqual(d['decisions']['R1'],'复核')
        self.assertNotIn('U1',d['module_map']['by_flow'])
    def test_stable_republication(self):
        self.full()
        rows=[p for p in self.out.iterdir() if p.is_file()]
        before={p:p.read_bytes() for p in rows}
        for seed in ['1','2','3','11']:
            r=subprocess.run([sys.executable,'-B',str(APP),'render',str(self.out),'--compare'],
                             env=dict(os.environ,PYTHONHASHSEED=seed),capture_output=True)
            self.assertEqual(r.returncode,0)
            self.assertEqual(before,{p:p.read_bytes() for p in rows})
        self.assertEqual(list(self.exported()['index']['by_flow']),['B01','B02'])
if __name__=='__main__':unittest.main(verbosity=2)
