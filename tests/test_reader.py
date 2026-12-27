"""End-to-end checks for the project-neutral reading edition and the optional audit."""
from pathlib import Path
import base64
import hashlib
import json
import re
import sqlite3
import sys
from unittest.mock import patch
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from test_v04 import APP, cli
from test_05 import edge

sys.path.insert(0, str(APP.parent))
from layout import arrange
from vector import diagram_svg
from reading import diagram


def sample():
    rules = [
        ('提交', '剩余名额为零', '候补确认', 'alt'),
        ('提交', '剩余名额 ≥ 1', '等待回执', 'main'),
        ('候补确认', '接受候补', '等待回执', 'alt'),
        ('候补确认', '取消', '保留草稿', 'stop'),
        ('等待回执', '请求超时', '重新确认', 'wait'),
        ('重新确认', '重试', '提交', 'main'),
        ('等待回执', '报名成功', '已登记', 'success'),
        ('等待回执', '候补成功', '已登记', 'success'),
        ('等待回执', '仍在排队', '等待回执', 'wait'),
    ]
    facts, edges = [], []
    for i, (a, when, b, tone) in enumerate(rules, 1):
        key = f'B{i}'
        facts.append(dict(id=key, feature='活动 / 报名', event=a, when=when,
                          action='更新状态', outcome=b, evidence=[f'form.py:{i}']))
        edges.append(edge(a,b,key,label=when,tone=tone))
    return dict(
        facts=facts,
        chapters=[dict(id='C1', title='报名与候补', intro='报名结果由回执决定。',
                       focus='区分两种名额', walk='分别测试余位为零和一',
                       rows=[dict(page='活动页',title='提交报名',kind='满额',rule='先展示候补确认。',ids=['B1']),
                             dict(page='活动页',title='提交报名',kind='有余位',rule='直接提交报名。',ids=['B2'])],
                       flows=['U'])],
        flows=[dict(id='Small',title='确认候补',start='候补确认',edges=edges[2:4]),
               dict(id='U',title='报名与候补',primary=True,start='提交',edges=edges,routes=[
                   dict(title='一个名额',steps=[2,7]),
                   dict(title='加入候补',steps=[1,3,8]),
                   dict(title='取消候补',steps=[1,4]),
                   dict(title='重试成功',steps=[2,5,6,2,7])])],
        files_review=[dict(id='form.py', label='已查', reason='核对判断与响应')])


class Reader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / 'source'
        self.root.mkdir()
        self.file = self.root / 'form.py'
        self.file.write_text(''.join(f'answer_{i} = {i}\n' for i in range(1, 10)))
        self.out = self.base / 'work'
        self.dest = self.base / 'book'
        self.doc = self.base / 'requirement.md'
        self.doc.write_text('PRIVATE_REQUIREMENT_723\n')

    def init(self,*args,packet=None):
        cli('init',self.root,'--out',self.out,*args)
        cli('apply',self.out,'-',packet=packet or sample())

    def read(self, out=None):
        return json.loads(((out or self.out)/'review.json').read_text())

    def deliver(self, *args, dest=None, code=0):
        return cli('deliver',self.out,'--to',dest or self.dest,'--pdf','off',*args,code=code)

    def test_primary_paths_and_numbered_rules(self):
        self.init()
        self.deliver()
        view = self.read(self.dest)['guide']['reader']
        self.assertEqual([g['id'] for g in view['diagrams']],['U','Small'])
        graph = view['diagrams'][0]
        states = [n['text'] for n in graph['nodes']]
        for r,expected in zip(graph['routes'], ['已登记','已登记','保留草稿','已登记']):
            u = 0
            for index in r['steps']:
                e = graph['edges'][index-1]
                self.assertEqual(e['source'],u)
                u=e['target']
            self.assertEqual(states[u],expected)
        self.assertEqual([p['ids'] for p in view['features'][0]['groups'][0]['points']],[['B1'],['B2']])
        self.assertEqual(len(graph['edges']),9)
        self.assertEqual(sum(e['target']==states.index('已登记') for e in graph['edges']),2)
        html=(self.dest/'report.html').read_text()
        main=html.split('<div id="technical"')[0].split('<main id="rb-book">')[-1]
        self.assertLess(main.index('rb-graph wide'), main.index('<table>'))
        self.assertIn('<ol><li><b>满额。',main)
        self.assertNotIn('form.py:',main)
        self.assertNotIn('原稿核对',main)
        self.assertIn('余位',(self.dest/'product.md').read_text())
        self.assertNotIn('代码起点',(self.dest/'product.md').read_text())
        self.assertIn('剩余名额 ≥ 1',(self.dest/'ux.md').read_text())
        with zipfile.ZipFile(self.dest/'review-bundle.zip') as z:
            for k in ('001','002'):
                svg=z.read('review/diagrams/'+k+'.svg')
                self.assertEqual(svg,(self.dest/f'diagrams/{k}.svg').read_bytes())
                self.assertNotIn(b'<script',svg)
            self.assertNotIn('review/audit.md',z.namelist())

    def test_alternatives_without_a_custom_chapter(self):
        p=sample()
        p.pop('chapters')
        p['flows']=[dict(id='P',title='能否提交？',start='提交',edges=[edge('提交','等待回执','B2')])]
        self.init(packet=p)
        view=self.read()['guide']['reader']
        group=view['features'][0]['groups'][0]
        self.assertEqual((group['page'],group['title']),('活动','报名'))
        self.assertEqual(len(group['points']),9)
        self.assertEqual(view['diagrams'][0]['title'],'活动 / 报名')
        self.assertEqual(json.loads(cli('next',self.out,'branches'))['items'][0]['other_facts'],['B1'])
        self.assertEqual(len(view['diagrams'][0]['edges']),1)  # no guesses

    def test_duplicates_collapse_without_dropping_evidence(self):
        p=sample()
        first=p['chapters'][0]['rows'][0]
        p['chapters'][0]['rows'].append(dict(first,ids=['B3']))
        self.init(packet=p)
        v=self.read()['guide']['reader']['features'][0]
        self.assertEqual(v['groups'][0]['points'][0]['ids'],['B1','B3'])
        self.assertEqual(len(v['groups'][0]['points']),2)

    def test_false_paths_and_invalid_tone_rejected_atomically(self):
        cli('init',self.root,'--out',self.out)
        for steps in ([],[3,8],[0],[1,7],[1,True],[2,27]):
            data=sample()
            data['flows'][1]['routes'][0]['steps']=steps
            cli('apply',self.out,'-',packet=data,code=2)
        p=sample()
        p['flows'][1]['edges'][0]['tone']='url(#unsafe)'
        cli('apply',self.out,'-',packet=p,code=2)
        self.assertFalse(self.read()['flows'])

    def test_unknown_edges_are_visible_but_not_confirmed(self):
        p=sample()
        p['facts'][1].update(status='待核实',open=['等待外部验证'],evidence=[])
        self.init(packet=p)
        graph=self.read()['guide']['reader']['diagrams'][0]
        self.assertTrue(graph['routes'][0]['uncertain'])
        self.assertFalse(graph['routes'][1]['uncertain'])
        self.assertEqual(graph['edges'][1]['tone'],'unknown')
        self.deliver()
        xml=ET.parse(self.dest/'diagrams/001.svg')
        lines=[x for x in xml.iter() if x.get('class')=='rb-link']
        self.assertTrue(lines[1].get('stroke-dasharray'))

    def test_controlled_escaping_and_script_digest(self):
        p=sample()
        hostile='</script><img src=x> " & %%PAYLOAD%%'
        p['flows'][1]['edges'][0]['label']=hostile
        p['chapters'][0]['rows'][0]['rule']=hostile
        p['flows'][1]['title']=hostile
        self.init('--title',hostile,packet=p)
        self.deliver()
        page=(self.dest/'report.html').read_text()
        self.assertNotIn('<img src=x>',page)
        self.assertNotIn('<img src=x>',(self.dest/'ux.md').read_text())
        self.assertNotIn('<img src=x>',(self.dest/'product.md').read_text())
        js=re.findall(r'<script>(.*?)</script>',page,re.S)
        self.assertEqual(len(js),1)
        digest=base64.b64encode(hashlib.sha256(js[0].encode()).digest()).decode()
        self.assertIn("script-src 'sha256-"+digest+"'",page)
        graph=ET.parse(self.dest/'diagrams/001.svg')
        self.assertEqual(graph.getroot().get('aria-label'),hostile)

    def test_no_implicit_audit_even_with_document_argument(self):
        self.init('--doc','D='+str(self.doc))
        cli('check',self.out,'--strict')
        self.assertFalse((self.out/'audit.md').exists())
        self.assertEqual(json.loads(cli('next',self.out,'units'))['total'],0)
        self.assertEqual(json.loads(cli('next',self.out,'units','--compare'))['total'],1)
        cli('check',self.out,'--strict','--compare',code=3)
        cli('apply',self.out,'-',packet=dict(expectations=[dict(id='R',units=['D:1'],text='原文')]),code=2)
        self.deliver('--with-docs',code=2)
        self.deliver()
        d=self.read(self.dest)
        self.assertEqual(d['expectations'],[])
        self.assertEqual(d['documents'],{})
        self.assertFalse((self.dest/'tables/03-requirements.csv').exists())
        self.assertTrue((self.dest/'tables/03-product.csv').exists())
        self.assertFalse((self.dest/'audit.md').exists())
        with zipfile.ZipFile(self.dest/'review-bundle.zip') as z:
            self.assertTrue(all(b'PRIVATE_REQUIREMENT_723' not in z.read(k) for k in z.namelist()))

    def test_compare_is_one_invocation_and_normal_handoff_needs_no_original(self):
        self.init('--doc','D='+str(self.doc),'--compare')
        audit=dict(expectations=[dict(id='R',units=['D:1'],text='PRIVATE_COMPARE_NOTE')],
                   checks=[dict(id='Match',expectation='R',facts=['B1'],result='符合',
                                reason='已查依据',probe='复查余位')],
                   reverse=[dict(id='B1',label='已写',reason='可匹配'),
                            dict(ids=['B'+str(i)for i in range(2,10)],label='界外',reason='非本次约束')],
                   units_review=[dict(id='D:1',label='已拆',reason='原文')],
                   notes=[dict(target='B1',text='REVIEW_ONLY')])
        cli('apply',self.out,'-','--compare',packet=audit)
        explicit=self.base/'comparison'
        self.deliver('--compare',dest=explicit)
        self.assertTrue((explicit/'audit.md').is_file())
        self.assertIn('PRIVATE_COMPARE_NOTE',(explicit/'report.html').read_text())
        self.assertEqual(self.read(explicit)['decisions']['R'],'符合')
        self.doc.unlink()
        cli('check',self.out,'--strict')
        self.deliver()
        self.assertFalse((self.out/'audit.md').exists())
        self.assertNotIn('PRIVATE_COMPARE_NOTE',(self.dest/'report.html').read_text())
        self.assertNotIn('REVIEW_ONLY',(self.dest/'report.html').read_text())
        self.assertEqual(self.read(self.dest)['checks'],[])
        other=self.base/'other'
        cli('init',self.root,'--out',other)
        cli('restore',other,self.dest/'review.json')
        self.assertEqual(self.read(self.dest)['guide']['reader'],self.read(other)['guide']['reader'])
        cli('render',self.out,'--compare',code=2)
        self.doc.write_text('PRIVATE_REQUIREMENT_723\n')
        cli('render',self.out,'--compare')
        self.assertIn('REVIEW_ONLY',(self.out/'report.html').read_text())

    def test_legacy_workspace_and_export(self):
        self.init()
        db=self.out/'.rbm/records.sqlite3'
        legacy=self.read()
        legacy['version']='0.5.0'
        legacy['guide'].pop('reader')
        with sqlite3.connect(db) as c:
            old=json.loads(c.execute('SELECT content FROM state').fetchone()[0])
            old['version']='0.5.0'
            c.execute('UPDATE state SET content=?',(json.dumps(old),))
        cli('render',self.out)
        updated=self.read()
        self.assertEqual(updated['version'],'0.6.0')
        other=self.base/'other'
        cli('init',self.root,'--out',other)
        cli('restore',other,'-',packet=legacy)
        self.assertEqual(updated['guide']['reader'], self.read(other)['guide']['reader'])

    def test_flow_removed_from_preview_after_source_change(self):
        self.init()
        self.file.write_text(self.file.read_text().replace('answer_1','renamed'))
        cli('refresh',self.out)
        self.deliver('--partial')
        self.assertFalse(self.read(self.dest)['guide']['reader']['diagrams'])
        self.assertFalse((self.dest/'diagrams/001.svg').exists())
        self.assertIn('过期',(self.dest/'ux.md').read_text())


    def test_shared_fact_finds_renamed_fork_and_early_stop(self):
        p=sample()
        p['flows'].append(dict(id='Before',title='常用入口',start='已提交',
                               edges=[edge('已提交','请求已发','B2')]))
        self.init(packet=p)
        candidates=json.loads(cli('next',self.out,'branches','--path','Before'))['items']
        self.assertEqual(len(candidates),1)
        self.assertIn('B1',candidates[0]['other_facts'])
        self.assertIn('B7',candidates[0]['other_next'])
        self.assertEqual(len(self.read()['flows'][-1]['edges']),1)

    def test_public_entry_candidates_are_not_assertions(self):
        (self.root/'api.py').write_text('def exposed(data): return data\ndef _hidden(): pass\n')
        (self.root/'editor.ts').write_text('export class Editor {\nasync save() {}\nprivate reset() {}\n}\n')
        (self.root/'misc.ts').write_text('export const parse = () => true\n')
        cli('init',self.root,'--out',self.out)
        rows=json.loads(cli('next',self.out,'entries'))['items']
        self.assertEqual({r['symbol'] for r in rows},{'save','exposed','parse'})
        self.assertTrue(all('候选' in r['kind'] for r in rows))
        self.assertFalse(self.read()['facts'])

    def test_conservative_fallback_and_multiline_guard(self):
        p=sample()
        p['flows'][1]['edges'][1]['label']='剩余名额\n≥ 1'
        p['chapters']=[dict(id='Simple',title='申请',flows=['U'],rows=[
            dict(page='活动页',title='提交报名',rule='接受申请',ids=['B2'])])]
        self.init(packet=p)
        self.deliver()
        reader=self.read()['guide']['reader']
        self.assertEqual(len(reader['features']),1)
        ids={key for c in reader['features'] for g in c['groups'] for item in g['points'] for key in item['ids']}
        self.assertEqual(set('B'+str(i) for i in range(1,10)),ids)

    def test_optional_print_modes_do_not_run_checkout_binaries(self):
        from printing import convert, installed
        executable=self.root/'browser'
        executable.write_text('not a renderer')
        executable.chmod(0o700)
        self.assertIsNone(installed([executable],self.root))
        with patch('printing.engines',return_value=[]):
            self.assertIn('print_note',convert(self.base,self.root,'auto'))
            self.assertEqual(convert(self.base,self.root,'off'),{})
            with self.assertRaises(ValueError):
                convert(self.base,self.root,'required')

class Geometry(unittest.TestCase):
    def graph(self, edges):
        facts={str(i):dict(feature='申请',event='提交',when='前提',status='源码确认')for i in range(len(edges))}
        return diagram(dict(id='Task',title='提交申请',start=edges[0][0],
                            edges=[edge(a,b,str(i),label=c)for i,(a,b,c) in enumerate(edges)]), facts)

    def check(self,g):
        for compact in (False,True):
            plan=arrange(g,compact)
            self.assertEqual(len(g['edges']),len(plan['lines']))
            self.assertEqual(len(g['nodes']),len(plan['nodes']))
            boxes=plan['nodes']+[tag for _,tag in plan['lines']]
            for i,(x,y,w,h,t) in enumerate(boxes):
                self.assertGreaterEqual(x-w/2,-.1)
                self.assertLessEqual(x+w/2,plan['width'])
                self.assertGreaterEqual(y-h/2,0)
                self.assertLessEqual(y+h/2,plan['height'])
                for a,b,c,d,_ in boxes[i+1:]:
                    self.assertFalse(abs(x-a)<(w+c)/2-.1 and abs(y-b)<(h+d)/2-.1,(t,a,b))
            for e,(points,tag) in zip(g['edges'],plan['lines']):
                source,target=[plan['nodes'][e[k]] for k in ('source','target')]
                self.assertAlmostEqual(points[0][1],source[1]+source[3]/2)
                self.assertAlmostEqual(points[-1][1],target[1]-target[3]/2)
                for (x,y),(a,b) in zip(points,points[1:]):
                    self.assertTrue(x==a or y==b)
                    for j,(cx,cy,w,h,_) in enumerate(plan['nodes']):
                        if j in (e['source'], e['target']):continue
                        self.assertFalse(min(x,a)<cx+w/2 and max(x,a)>cx-w/2 and
                                         min(y,b)<cy+h/2 and max(y,b)>cy-h/2)
            ET.fromstring(diagram_svg(g,'verify',compact=compact,standalone=True))

    def test_cycle_merge_and_parallel_outcomes(self):
        self.check(self.graph([('首页','输入','点提交'),('输入','输入','继续输入'),('输入','确认','0 < 数量 ≤ 5'),
                               ('输入','确认','数量 > 5'),('确认','首页','返回'),('确认','通过','完成')]))

    def test_wide_skip_paths_and_unusual_text(self):
        names=['选项 '+str(i)for i in range(16)]
        events=[('入口',k,'长条件 / 多行\n选择 '+k)for k in names]+[(k,'结束','已完成')for k in names]
        self.check(self.graph(events+[('入口','结束','快速通道'), ('结束','入口','重新开始')]))

    def test_long_linear_graph_is_not_cropped_or_recursive(self):
        chain=[(str(i),str(i+1),'下一步')for i in range(1100)]
        g=self.graph(chain+[('5','1077','跳至结果')])
        for narrow in (False,True):
            layout=arrange(g,narrow)
            self.assertEqual(len(layout['nodes']),1101)
            self.assertEqual(len(layout['lines']),1101)
