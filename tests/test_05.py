"""Black-box tests for real CLI output, not the presence of template strings."""
import json,sys,os,tempfile,unittest,zipfile,subprocess,hashlib,copy,shutil,re,collections,sqlite3
from pathlib import Path
from test_v04 import cli,APP
def get(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,s):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
def example(i,path='Portal.kt:2',status=None):
    r=dict(id=i,feature='申请 / 提交',event='选择 '+i,when='准备就绪',action='更新状态',outcome='展示结果',evidence=[path])
    if status:r.update(status=status,open=['真实环境确认'])
    return r
def edge(f='s',t='end',k='B',**x):return {'from':f,'to':t,'via':k,**x}
def trace(*edges,key='Trace1',**fields):
    return dict(id=key,entry='B',title='提交路径',start='s',goal='end',context='普通读者，从未登录开始',probe='改成已登录后对比',edges=list(edges),**fields)

class Package(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='报告测试 A')
        self.addCleanup(tmp.cleanup)
        self.tmp=Path(tmp.name).resolve();self.root=self.tmp/'sources';self.portal=self.root/'Portal.kt'
        self.out=self.tmp/'work';self.dest=self.tmp/'read'
        save(self.portal,'package example\nfun onCreate() = launch()\nfun launch() { showToast("welcome") }\n')
    def file(self,p,s):save(self.root/p,s)
    def init(self,*options):return cli('init',self.root,'--out',self.out,*options)
    def st(self):return get(self.out/'review.json')
    def submit(self,code=0,**packet):return cli('apply',self.out,'-',code=code,packet=packet)
    def q(self,title,*args):return json.loads(cli('next',self.out,title,*args))['items']
    def publish(self,code=0,*args):return cli('deliver',self.out,'--to',self.dest,*args,code=code)
    def basic(self,**rest):
        self.init()
        payload=dict(facts=[example('B'),example('C','Portal.kt:3')],
            flows=[dict(id='U',start='s',title='申请',edges=[edge('s','step'),edge('step','end','C')])],
            files_review=[dict(id='Portal.kt',label='已查',reason='入口和反馈')])
        payload.update(rest)
        self.submit(**payload)
    def calc(self,*e,**x):
        obj=trace(*e,**x)
        return json.loads(cli('trace',self.out,'--file','-',packet=obj))[0]
    def kotlin(self):
        self.file('ui/src/main/kotlin/Card.kt','package demo\nfun render(x: ViewState) = when(x) {\nViewState.Empty -> blank()\nViewState.Ready -> list()\n}\n@Preview\nfun mock() { render(ViewState.Empty) }\n')
        self.file('ui/src/main/kotlin/Store.kt','package demo\nval store = changes.map(ViewState::Ready)\n')
        self.file('ui/src/androidTest/kotlin/CardTest.kt','package demo\n@Test\nfun empty() { render(ViewState.Empty) }\n')
    def test_producer_preview_test(self):
        self.kotlin();self.init()
        o=self.q('reach')
        self.assertEqual(len(o),1)
        self.assertEqual(o[0]['target'],'ViewState.Empty')
        self.assertEqual({x['source']for x in o[0]['nonproduction']},{'test','preview'})
        self.assertTrue(any(x['target']=='ViewState.Ready' and x['production'] for x in self.q('reach','--all')))
    def test_cross_module_constructor_refs(self):
        self.kotlin()
        self.file('api/src/main/kotlin/Writer.kt','package writer\nimport demo.ViewState\nval chosen = ViewState.Empty\n')
        self.init();self.assertEqual(self.q('reach'),[])
    def test_ignored_test_and_helper(self):
        self.file('app/src/test/FooTest.kt','@Ignore\n@Test\nfun paused() = println("run")\nprivate fun testMock() = Unit\n')
        self.file('pkg/tests/test_api.py','@pytest.mark.skip(reason="x")\ndef test_list(): pass\n')
        self.init()
        t=self.q('tests')
        self.assertEqual({x['method']for x in t},{'paused','test_list'})
        self.assertTrue(all(x['ignore']for x in t))
    def test_named_guard_off(self):
        self.file('app/view.kt','fun drive() { Screen(shouldDisplayTips = false) }\nfun Screen(shouldDisplayTips: Boolean) { if (shouldDisplayTips) show() }\n')
        self.init();self.assertEqual([x['kind']for x in self.q('reach')],['调用方固定关闭'])
        self.file('app/other.kt','fun other() = Screen(shouldDisplayTips = true)\n')
        cli('refresh',self.out)
        self.assertFalse(self.q('reach'))
    def test_variant(self):
        self.file('ui/src/demo/task.kt','package shop\n fun make()=CartState.Paid')
        self.file('ui/src/prod/screen.kt','package shop\nval t=when(x){ CartState.Paid -> ok() }')
        self.init()
        sig=self.q('reach')
        self.assertTrue(any(x['kind']=='变体错位' for x in sig),sig)
    def test_todo_hidden_in_comments_or_test(self):
        self.file('stub.kt','/* foo TODO() */\n// TODO()\nval x = "TODO()"\n@Preview\nfun testPreview() { TODO() }\nfun fail() = TODO("待办")\n')
        self.file('tests/Foo.kt','fun disabled()=TODO()')
        self.init();items=self.q('reach')
        self.assertEqual(len(items),1);self.assertEqual([i['line']for i in items[0]['uses']],[6])
    def test_missing_argument_nonempty_write(self):
        self.file('Reader.kt','fun entry(){\n val id=savedStateHandle.getStateFlow<String?>(\nkey = TASK_ID, null)\nsavedStateHandle[TASK_ID]=null\n}\n')
        self.init()
        self.assertEqual([x['kind'] for x in self.q('reach')],['未定位参数写入'])
        self.file('Sender.kt','fun produce(id:String) { bundle.putString(TASK_ID, id) }')
        cli('refresh',self.out)
        self.assertEqual(self.q('reach'),[])
    def test_disabled_button_requires_inspection(self):
        self.file('Submit.tsx','const btn = <button disabled={true} onClick={start}>Go</button>;\nconst other = <button disabled={false} />;\n')
        self.init()
        self.assertEqual([(x['kind'],x['uses'][0]['line'])for x in self.q('reach')],[('常量条件',1)])
    def test_state_string_js(self):
        self.file('View.tsx',"""const [phase,setPhase] = useState('ready')
if (phase === 'empty') { return empty() }
if (phase === 'ready') { return present() }
""")
        self.init();self.assertEqual([x['target']for x in self.q('reach')],['phase.empty'])
        self.file('View.tsx',(self.root/'View.tsx').read_text()+"setPhase('empty')\n")
        cli('refresh',self.out);self.assertEqual(self.q('reach'),[])
    def test_mixed_name_routing_no_execution(self):
        flag=self.tmp/'unexpected'
        self.file('blog.py','from pathlib import Path\nPath('+repr(str(flag))+').touch()\n@bp.route("/update")\ndef update(): return 200\n')
        self.file('README.rst','栏目\n=============\n内容\n')
        self.init();self.assertFalse(flag.exists())
        self.assertTrue(any(x['symbol']=='update' for x in self.q('entries')))
        self.assertEqual(self.q('docs')[0]['path'],'README.rst')
    def test_sensitive_mask(self):
        self.file('store.py','SECRET_KEY = "fake-private-key"\npassword = request.form["password"]\napi_key = "private-v"\nobj = {"access_token":"also-private"}\n')
        self.file('data.sql',"INSERT INTO sample VALUES('pbkdf2:sha256:"+str(3000)+"$dummyvalue$xxx');\n")
        self.init()
        text=cli('read',self.out,'store.py')
        self.assertNotIn('private',text);self.assertIn('request.form',text)
        self.assertNotIn('dummyvalue',cli('read',self.out,'data.sql'))
    def test_no_foreign_scope_data(self):
        self.kotlin()
        self.file('adjacent/do-not-touch/alien.py','def unknown_thing_only_here(): pass')
        self.init('--scope','ui/src/main')
        self.assertTrue(all('test' not in str(i).lower() for q in self.q('reach')for i in q['nonproduction']))
        self.publish(0,'--partial')
        for f in self.dest.rglob('*'):
            if f.is_file() and f.suffix!='.zip':self.assertNotIn(b'do-not-touch',f.read_bytes())
    def test_opaque_metadata(self):
        self.file('ignore.py','def invalid(:\n')
        self.init()
        self.assertTrue(self.st()['engineering']['problems'])
    def test_only_nonproduction(self):
        self.file('tests/mock.py','def example():return True\n')
        self.init()
        self.submit(facts=[example('B'),example('C','mock.py:1')])
        self.assertEqual(self.calc(edge(k='C'))['result'],'仅非生产路径')
        self.assertEqual(self.calc(edge(role='preview',note='预览注入'))['result'],'仅非生产路径')
    def test_bare_test_entry(self):
        self.file('tests/mock.py','def mock():return True\n')
        self.init();self.submit(facts=[example('B','mock.py:1')])
        self.assertEqual(self.calc(edge())['result'],'起点待证')
    def test_unknown_or_gated(self):
        self.basic()
        self.assertEqual(self.calc(edge(guard={'auth':True}))['result'],'条件待验')
        self.assertEqual(self.calc(edge(guard={'auth':True}),initial={'auth':False})['result'],'限定阻断')
        self.assertEqual(self.calc(edge(guard={'auth':True}),initial={'auth':1})['result'],'限定阻断')
        self.assertEqual(self.calc(edge(guard={'auth':'1'}),initial={'auth':1})['result'],'限定阻断')
        self.assertEqual(self.calc(edge(guard={'auth':True}),initial={'auth':True})['result'],'模型可达')
    def test_deterministic_cycle_change(self):
        self.basic()
        r=self.calc(edge(guard={'auth':True}),edge(t='s',k='C',set={'auth':True}),initial={'auth':False})
        self.assertEqual(r['result'],'模型可达')
        self.assertEqual([i['via']for i in r['path']],['C','B'])
        self.assertTrue(r['blocked'])
    def test_missing_bridge_and_hard_stop(self):
        self.basic()
        self.assertEqual(self.calc(edge(t='dead'),edge(f='other'))['result'],'链路缺口')
        self.assertEqual(self.calc(edge(role='stop',note='提前结束'))['result'],'限定阻断')
        self.assertEqual(self.calc(edge(role='external',note='外部回调'))['result'],'条件待验')
        self.assertEqual(self.calc(edge(role='unknown',note='未找到路由'))['result'],'条件待验')
    def test_assumed_persistent_value(self):
        self.basic()
        r=self.calc(edge(t='next',guard={'user':'owner'}),edge(f='next',guard={'user':'editor'}))
        self.assertEqual(r['result'],'限定阻断')
    def test_alternate_path_proven_best(self):
        self.basic()
        r=self.calc(edge(role='unknown',note='边尚不可证'),edge(t='middle'),edge(f='middle',k='C'))
        self.assertEqual(r['result'],'模型可达')
        self.assertEqual(len(r['path']),2)
    def test_no_fake_witness(self):
        self.basic()
        self.submit(facts=[example('D','Portal.kt:3','待核实')])
        self.assertEqual(self.calc(edge(k='D'))['result'],'条件待验')
        self.assertNotIn('。。',str(self.calc(edge(k='D',role='external',note='未提供。'))))
        self.assertEqual(self.calc(edge(k='D',role='stop',note='可能提前结束'))['result'],'条件待验')
    def test_review_reject_false_conclusion(self):
        self.kotlin();self.init()
        self.submit(facts=[example('B','Card.kt:3')])
        hint=self.q('reach')[0]['id']
        model=trace(edge(guard={'user':'member'}),initial={'user':'guest'},signal=hint)
        review=dict(id=hint,reason='条件假',probe='测试',trace='Trace1',verdict='已连通',facts=['B'])
        self.submit(code=2,traces=[model],reviews=[review])
        self.assertEqual(len(self.st()['traces']),0)
        review.update(verdict='限定阻断')
        self.submit(traces=[model],reviews=[review])
        self.assertEqual(self.q('reach'),[])
        self.assertEqual(self.st()['reachability']['traces'][0]['result'],'限定阻断')
        self.file('ui/src/main/kotlin/Other.kt','package demo\nval other=ViewState.Empty\n')
        cli('refresh',self.out)
        self.assertIn('traces/Trace1',self.st()['stale'])
        self.assertIn('reviews/'+hint,self.st()['stale'])
    def test_reject_broken_inputs(self):
        self.basic()
        for z in [trace(edge(guard={'x':None})),trace(edge(k='NoFact')),trace(edge(role='test')),trace(edge(),edge()),trace(edge(role='arbitrary'))]:
            self.submit(code=2,traces=[z])
        self.assertEqual(self.st()['traces'],[])
    def test_queue_gate(self):
        self.portal.write_text('fun onCreate() = launch()\nfun launch() = TODO()\nfun testExtra() = Unit\n')
        self.basic()
        self.assertEqual(self.st()['progress']['reach']['open'],1)
        self.publish(3)
        self.assertFalse(self.dest.exists())
        i=self.q('reach')[0]['id']
        self.submit(reviews=[dict(id=i,verdict='未实现',facts=['B'],reason='分支没有实现',probe='模拟入口')])
        self.publish()
        self.assertTrue((self.dest/'reachability.md').exists())

    def test_compared_path_via_fixture_loop(self):
        self.basic()
        r=self.calc(edge(t='table',set={'rows':False}),edge('table','table','C',role='test',note='夹具注入',set={'rows':True}),edge(f='table',guard={'rows':True}))
        self.assertEqual(r['result'],'仅非生产路径')
        self.assertEqual(r['production_result'],'限定阻断')
        self.assertTrue(not r['path'] and any(x.get('substitute') for x in r['comparison']['path']))
        self.assertEqual([x['via']for x in r['comparison']['path']],['B','C','B'])
    def test_fixture_not_sufficient(self):
        self.basic()
        r=self.calc(edge(t='next',role='test',note='单测'),edge(f='next',guard={'can':True}),initial={'can':False})
        self.assertNotEqual(r['result'],'仅非生产路径')
        self.assertEqual(r['comparison']['result'],'限定阻断')
    def test_forward_and_reverse_queries(self):
        self.basic()
        self.submit(traces=[trace(edge())])
        a=json.loads(cli('query',self.out,'B'))['items']
        self.assertIn('Trace1',[r['record']['id']for r in a])
        b=json.loads(cli('query',self.out,'Trace1'))['items']
        self.assertTrue(any(x['kind']=='result' for x in b))
    def test_scope_external_edges_visible(self):
        self.file('feature/area/impl/build.gradle.kts','dependencies {\n implementation(projects.core.outside)\n}\n')
        self.file('core/outside/build.gradle.kts','')
        self.init('--scope','feature/area/impl')
        self.assertEqual(self.st()['engineering']['edges'],[])
        self.assertEqual(self.st()['engineering']['unresolved'][0]['line'],2)
        self.assertNotIn('core/outside/',str(self.st()))
    def test_direct_edges_and_conventions(self):
        self.file('settings.gradle.kts','include(":core:domain")\ninclude(":app")\ninclude(":core:ui")\n')
        self.file('core/domain/build.gradle.kts','plugins {}')
        self.file('core/ui/build.gradle.kts','plugins {}')
        self.file('build-logic/src/main/kotlin/CustomFeatureConventionPlugin.kt','class CustomFeatureConventionPlugin { fun deps() { "implementation"(project(":core:ui")) } }')
        self.file('app/build.gradle.kts','plugins { alias(libs.plugins.sample.custom.feature) }\nimplementation(projects.core.domain)\n')
        self.init()
        groups=self.q('edges')
        self.assertEqual(len(groups),2)
        self.assertEqual({e['dest'] for e in groups},{'core/domain','core/ui'})
        self.assertTrue(any(x.get('provider') for x in groups))
    def test_local_package_edges(self):
        self.file('one/package.json','{"name":"@team/one","dependencies":{"@team/two":"workspace:*","external":"1"}}')
        self.file('two/package.json','{"name":"@team/two"}')
        self.file('one/main.ts',"import { label } from '@team/two'")
        self.init()
        self.assertEqual([(r['owner'],r['dest']) for r in self.q('edges')],[('one','two'),('one','two')])
    def test_ephemeral_experiment(self):
        self.file('rows.json',json.dumps([{'id':'r1','title':'Ada'},{'id':'r2','title':'Book'}]))
        self.basic(files_review=[dict(ids=['Portal.kt','rows.json'],label='已查',reason='记录')])
        cli('probe',self.out,'relations','--record','Exp1','--facts','B')
        self.assertTrue(self.st()['experiments'][0]['observed'])
        if any('ENABLE_FTS4' in x for (x,)in sqlite3.connect(':memory:').execute('pragma compile_options')):
            exp=json.loads(cli('probe',self.out,'fts4','--data','rows.json','--fields','title','--term','Ada'))
            self.assertIn('2 → 4',exp['observed'])
        cli('probe',self.out,'fts4','--data','../other.json','--fields','title','--term','Ada',code=2)
        self.publish()
        self.assertTrue((self.dest/'controls.py').is_file())
        self.assertNotIn('Ada',(self.dest/'review.json').read_text())
    def test_custom_guide_orphans(self):
        self.basic()
        self.submit(facts=[example('D')],chapters=[dict(id='Ch1',title='资料',intro='选项',focus='写入',walk='试试',
            rows=[dict(title='规则',rule='输入',ids=['B'])],flows=['U'])])
        d=self.st()
        self.assertEqual(d['guide']['isolated'],['D'])
        self.assertEqual(set(k for x in d['guide']['chapters']for k in x['facts']),{'B','C','D'})
        self.assertEqual(len(d['guide']['chapters']),2)
        self.assertIn('D', (self.out/'product.md').read_text())
        self.assertEqual([r['id']for r in self.q('unlinked')],['D'])
        self.assertNotIn('evidence',self.q('unlinked')[0])
        self.publish()
    def test_artifact_preserves_scope_and_offline_index(self):
        self.basic()
        self.submit(gaps=[dict(id='G1',text='判断边界',priority='优先复核',category='复查',question='实际如何',test='复现',facts=['B'],flows=['U'])])
        self.publish()
        archive=self.dest/'review-bundle.zip'
        with zipfile.ZipFile(archive)as z:
            self.assertIsNone(z.testzip());self.assertFalse(any('.rbm' in k or k.endswith('.sqlite3') for k in z.namelist()))
            z.extractall(self.tmp/'unpacked')
        folder=self.tmp/'unpacked/review'
        for name in ['reachability.md','product.md','coverage.md','review.md','ux.md','report.html','review.json','verify.py']:
            self.assertEqual((self.dest/name).read_bytes(),(folder/name).read_bytes())
        res=subprocess.run([sys.executable,'-B',str(folder/'verify.py')],capture_output=True)
        self.assertEqual(res.returncode,0,res.stderr)
        self.assertEqual(len(list((folder/'tables').glob('*.csv'))),14)
        self.assertNotIn(str(self.root),(folder/'report.html').read_text())
        (folder/'ux.md').write_text('changed')
        self.assertNotEqual(subprocess.run([sys.executable,'-B',str(folder/'verify.py')],capture_output=True).returncode,0)
    def test_empty_partial_delivery(self):
        self.init()
        self.publish(0,'--partial')
        self.assertEqual(get(self.dest/'review.json')['progress']['work_state'],'阶段结果')
        self.assertFalse(get(self.dest/'review.json')['documents'])
    def test_no_overwrite(self):
        self.basic()
        self.dest.mkdir()
        save(self.dest/'mine.txt','keep')
        self.publish(2)
        self.assertEqual((self.dest/'mine.txt').read_text(),'keep')
        for name in (self.out,self.root,self.root/'part',self.out/'sub'):
            cli('deliver',self.out,'--to',name,code=2)
    def test_excerpt_preserves_original_line_ids(self):
        self.file('Guide.md','# A\nreal\nomit\nend\n')
        self.init()
        file=self.tmp/'slice.md'
        cli('excerpt',self.out,'Guide.md','--lines','2,4','--to',file)
        cli('excerpt',self.out,'Guide.md','--lines','1,3','--to',file,code=2)
        self.assertEqual(file.read_text(),'\nreal\n\nend\n')
        cli('refresh',self.out,'--compare','--doc','G='+str(file))
        self.assertEqual([u['id']for u in self.st()['units']],['G:2','G:4'])
        self.publish(0,'--partial','--compare','--with-docs')
        self.assertEqual((self.dest/'inputs/01-G.md').read_text(),file.read_text())
    def test_tampered_derived_path(self):
        self.basic(traces=[trace(edge())])
        clone=self.tmp/'clone'
        cli('init',self.root,'--out',clone)
        d=self.st();d['reachability']['traces'][0]['result']='限定阻断'
        cli('restore',clone,'-',packet=d,code=2)
        self.assertFalse(get(clone/'review.json')['facts'])
        cli('restore',clone,self.out/'review.json')
        self.assertEqual(self.st()['reachability'],get(clone/'review.json')['reachability'])
    def test_stale_info_not_reused(self):
        self.basic(traces=[trace(edge())],gaps=[dict(id='G1',facts=['B'],text='文字')],chapters=[dict(id='Ch1',title='资料',intro='选项',focus='写入',walk='试试',facts=['B','C'])])
        self.portal.write_text('fun init(){}\nfun init2(){}\nfun init3(){}\n')
        cli('refresh',self.out)
        d=self.st()
        self.assertEqual(d['reachability']['traces'][0]['result'],'复核')
        self.assertFalse(d['guide']['chapters'])
        self.assertFalse(d['guide']['gaps'])
        self.assertFalse(d['guide']['linked'])
        self.publish(3)
        self.publish(0,'--partial')
    def test_mixed_mode_fallback_priorids(self):
        self.basic()
        self.submit(crosswalk=[dict(id='Prior1',sample='v1',previous='A',event='旧提交',targets=['B'])])
        self.publish()
        self.assertEqual(self.st()['crosswalk'][0]['targets'],['B'])
        self.submit(code=2,crosswalk=[dict(id='Prior2',sample='v1',previous='Z',event='没找到',targets=[])])
    def test_no_extra_cross_link_guessed(self):
        f1=dict(id='U1',start='s',title='申请',edges=[edge('s','下一步')])
        f2=dict(id='U2',start='下一步',title='提交',edges=[edge('下一步','f','C')])
        self.basic(flows=[f1,f2])
        self.assertEqual(len(self.q('bridges')),1)
        self.assertEqual(len(self.st()['flows']),2)
    def test_prior_formats(self):
        self.basic()
        old=self.st()
        old['version']='0.4.0'
        for key in ('guide','engineering','reachability','experiments','traces','chapters','reviews','crosswalk'):old.pop(key)
        old['progress'].pop('reach')
        new=self.tmp/'older'
        cli('init',self.root,'--out',new)
        cli('restore',new,'-',packet=old)
        self.assertEqual(get(new/'review.json')['facts'],old['facts'])
if __name__=='__main__':unittest.main(verbosity=2)
