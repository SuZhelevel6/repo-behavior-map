const aux=data.guide
const {chapters,gaps}=aux
const registered=gaps.filter(g=>g.origin==='登记').length
const eng=data.engineering, reach=data.reachability
const issueById=new Map(gaps.map(x=>[x.id,x])),models=new Map(reach.traces.map(x=>[x.id,x]))
entries.queue=issueById
entries.signals=new Map(reach.candidates.map(x=>[x.id,x]))
const controls={}
const nav={home:'项目全貌',manual:'需求文档',flows:'UX 流程',reach:'可达性',risks:'遗漏与复核'}
if(hasDocs)nav.expectations='原文核对'
Object.assign(nav,{modules:'模块关系',facts:'行为检索',proof:'证据与范围'})
const extraTabs={reverse:'expectations',units:'expectations',co:'modules',issues:'proof',test:'proof',prior:'proof',experimental:'proof',hooks:'proof'}
function dest(el,href,label,cls='src'){
 const a=make(el,'a',label,cls);a.href=href;a.target='_blank';a.rel='noopener noreferrer';return a
}
function labelBlock(el,lead,title,desc){
 const cap=row(el,'section-cap')
 if(lead)make(cap,'div',lead,'kicker')
 make(cap,'h2',title)
 if(desc)para(cap,desc,'sub')
 return cap
}
function tiny(t,n){return t.length>n?t.slice(0,n)+'…':t}
function idButton(el,i,l,cls='id'){
 return btn(el,l||i,()=>openRecord('facts',i,dialog.open),cls)
}
function issueButton(el,i,l,cls='jump'){
 return btn(el,l||i,()=>openRecord(get('gaps',i)?'gaps':'queue',i,dialog.open),cls)
}
function jumpRecord(el,t,k,label,cls='jump'){
 return btn(el,label||k,()=>openRecord(t,k,dialog.open),cls)
}
function sectionLinks(el,k){
 const choices={expectations:[['expectations','原文到实现'],['reverse','实现到原文'],['units','导入行']],
  modules:[['modules','工程直接依赖'],['co','跨模块行为证据']],
  proof:[['proof','分析范围'],['test','测试方法'],['hooks','入口索引'],['issues','文件与待办']]}
 if(data.crosswalk.length)choices.proof.push(['prior','历史编号'])
 if(data.experiments.length)choices.proof.push(['experimental','对照实验'])
 const type=extraTabs[k]||k
 if(!choices[type])return
 const top=row(el,'seg')
 for(const [q,name] of choices[type])btn(top,name,()=>choose(q)).setAttribute('aria-pressed',String(k===q))
}
function flowChoices(holder,bar,ids){
 for(const id of ids.slice(0,5))btn(bar,id+'　'+get('flows',id).title,()=>openFlow(id),'jump')
 if(ids.length>5)dropdown(bar,'查看其他关联流程',[['','其他 '+(ids.length-5)+' 条路径'],...ids.slice(5).map(i=>[i,i+' '+get('flows',i).title])],'',k=>{if(k)openFlow(k)})
}
function where(el,site){
 if(!site)return
 cite(el,[{path:site.path,start:site.line,end:site.line}],false)
}
function getBrief(it){
 return it?[it.event,it.outcome].filter(Boolean).join(' → '):''
}
function overview(){
 const intro=row(stage,'intro'),left=row(intro,'lead'),right=row(intro,'teaser')
 const run=p.pending.length?'阶段结果':'已知清单已处理'
 make(left,'div',(m.scope==='.'?'全项目':'指定目录')+'   /   '+run+'   /   '+(hasDocs?'原文对照':'现状还原'),'eyebrow')
 make(left,'h1',m.title)
 const headline=m.topic||chapters.slice(0,4).map(x=>x.title).join(' · ')||'已完成盘点，尚待登记行为。'
 para(left,tiny(headline,135))
 const actions=row(left,'lead-actions')
 if(aux.starters.length)btn(actions,'查看交互全图　→',()=>openFlow(aux.starters[0]),'primary')
 else btn(actions,'检查分析范围　→',()=>choose('proof'),'primary')
 if(chapters.length)btn(actions,'按功能读需求',()=>choose('manual'),'secondary')
 const first=reach.traces.find(x=>x.result==='仅非生产路径')||reach.traces.find(x=>x.result==='限定阻断')||reach.traces.find(x=>x.result!=='模型可达'&&x.result!=='复核')||reach.traces.find(x=>x.result==='模型可达')
 const sample=reach.candidates.find(x=>x.status==='待检查')
 const g=gaps[0]
 if(first){
  const t=get('traces',first.id)
  make(right,'div','条件追踪   /   '+first.result,'eyebrow')
  make(right,'h2',tiny(t.title,55))
  const box=row(right,'choice-box')
  for(const [labelBody,value] of [['起点',t.start],['目标',t.goal]]){
   const b=jumpRecord(box,'traces',t.id,' ','pick');b.replaceChildren();make(b,'small',labelBody);make(b,'b',tiny(value,19)+' ↗')
  }
  jumpRecord(right,'traces',t.id,'检查路径和阻断条件　→','more')
 }else if(sample){
  make(right,'div','优先反查   /   '+sample.kind,'eyebrow');make(right,'h2',sample.target)
  para(right,tiny(sample.why,90))
  jumpRecord(right,'signals',sample.id,'看来源与测试   →','more')
 }else if(g){
  make(right,'div','本次复核   /   '+g.category,'eyebrow');make(right,'h2',tiny(g.title,52));para(right,tiny(g.note,80))
  issueButton(right,g.id,'查看依据与验证方法　→','more')
 }else{
  make(right,'div','当前范围   /   '+m.variant,'eyebrow');make(right,'h2',m.scope==='.'?'从入口回查具体行为':m.scope)
  para(right,'已识别 '+eng.entries.length+' 处入口或声明、'+eng.tests.length+' 个测试或基准定义。')
  btn(right,'查看入口   →',()=>choose('hooks'),'more')
 }
 const stats=row(stage,'numbers')
 for(const [n,label,key] of [[chapters.length,'需求章节','manual'],[data.facts.length,'行为记录','facts'],[data.flows.length,'交互流程','flows'],[reach.traces.length,'条件追踪','reach'],[registered||gaps.length,registered?'登记复核项':'复核提示','risks']]){
   const b=btn(stats,'',()=>choose(key));make(b,'b',String(n));make(b,'span',label)
 }
 if(p.pending.length){
   const r=row(stage,'warning-header')
   make(r,'b','未结事项');para(r,p.pending.join('，'))
   btn(r,'查看待办 →',()=>choose('issues'),'more')
 }
 const split=row(stage,'home-split'),a=row(split,''),b=row(split,'')
 labelBlock(a,'01 / 用户路径',aux.cross.length?'跨功能与分支路径':'从任务出发')
 for(const id of aux.starters.slice(0,5)){
  const f=get('flows',id),q=aux.paths.find(v=>v.id===id)
  routeRow(a,id,f.title,tiny(q.topics.join(' · '),70)+'　/　'+q.transitions+' 条转换')
 }
 if(!aux.starters.length)para(a,'暂时没有有效的多步路径。','sub')
 labelBlock(b,'02 / 复核重点',gaps.length?'建议先看这几处':'现有证据')
 for(const x of gaps.slice(0,3)){
  const b1=issueButton(b,x.id,' ','gaplink');b1.replaceChildren()
  const group=row(b1,'row');make(group,'b',tiny(x.title,54));make(group,'small',x.category,'id')
  make(b1,'span',tiny(x.note,85),'sub')
 }
 if(gaps.length)btn(b,'查看复核清单与关联提示　→',()=>choose('risks'),'more')
 else para(b,'未登记新的复核问题。清单不代表发现了全部业务分支。','sub')
 const note=row(stage,'home-note')
 make(note,'b',p.files.total+' 个候选文件　·　'+data.source_summary.modules+' 个分组　·　'+aux.branches+' 条当前转换')
 para(note,'当前有 '+(p.facts.counts['待核实']||0)+' 条待核实行为，记录了 '+aux.runtimes+' 条带运行依据的行为。'+(hasDocs?'原文判断仅适用于本次导入的材料。':'没有导入需求，不判断是否符合。')+'静态路径和测试定义不等于用户实际运行结果。','sub')
 btn(note,'查看证据范围　→',()=>choose('proof'),'more')
}
function priorityPage(){
 labelBlock(stage,'登记 '+registered+' 项　/　另有 '+(gaps.length-registered)+' 条关联提示','遗漏与复核清单','自动汇集的扫描线索、路径结果和原文差异可能指向同一问题。按来源筛选，不能直接合计为缺陷数。')
 const bar=row(stage,'chipbar'),list=row(stage,''),chips=[]
 function paint(which){
  list.replaceChildren()
  for(const [key,b] of chips)b.setAttribute('aria-pressed',String(key===which))
  const filtered=gaps.filter(g=>match(g,which))
  pageList(list,filtered,(parent,g)=>{
   const line=issueButton(parent,g.id,' ','riskrow');line.replaceChildren()
   const id=row(line,'');make(id,'span',g.id,'id');make(id,'small',g.priority)
   const text=row(line,'');make(text,'b',g.title);make(text,'span',tiny(g.note,152),'sub')
   const end=row(line,'risk-tail');make(end,'span',g.category,'status '+(g.priority==='优先复核'?'warn':'info'));make(end,'small',g.origin+' ↗')
  })
 }
 const match=(x,k)=>k==='全部'||[x.priority,x.category,x.origin==='登记'?'仅登记':'仅自动提示'].includes(k)
 for(const k of unique(['全部',...(registered&&registered!==gaps.length?['仅登记','仅自动提示']:[]),...gaps.map(x=>x.priority),...gaps.map(x=>x.category)]).slice(0,25)){
  const b=btn(bar,k+' '+gaps.filter(x=>match(x,k)).length,()=>paint(k));chips.push([k,b])
 }
 paint('全部')
}
function gapDetail(g,h){
 make(h,'span',g.category,'status info');make(h,'span',g.priority,'status')
 make(h,'h2',g.title);para(detail,g.note,'keyline')
 make(detail,'h3','需要判断');para(detail,g.question)
 make(detail,'h3','怎样复核');para(detail,g.test)
 if(g.id.startsWith('doc:'))jumpRecord(detail,'expectations',g.id.slice(4),'查看原始陈述　→')
 if(g.signal)jumpRecord(detail,'signals',g.signal,'查看生产者和接收点　→')
 if(g.traces.length){make(detail,'h3','条件追踪');for(const k of g.traces)jumpRecord(detail,'traces',k,get('traces',k).title)}
 if(g.flows.length){make(detail,'h3','对应路径');flowChoices(detail,row(detail,'jump-set'),g.flows)}
 if(g.facts.length){make(detail,'h3','代码依据');refs(detail,'facts',g.facts)}
}
function moreForFact(id){
 const tasks=gaps.filter(x=>x.facts.includes(id))
 const traces=data.traces.filter(t=>t.entry===id||t.edges.some(e=>e.via===id))
 if(traces.length){make(detail,'h3','条件追踪');for(const t of traces)jumpRecord(detail,'traces',t.id,t.title+' · '+models.get(t.id).result)}
 if(tasks.length){
  make(detail,'h3','关联复核项')
  for(const g of tasks)issueButton(detail,g.id,g.id+'　'+g.title,'issue-short')
 }
 const a=data.experiments.filter(x=>x.facts.includes(id))
 if(a.length){make(detail,'h3','相关对照');for(const x of a)jumpRecord(detail,'experiments',x.id,x.title)}
}
function docIntro(k){
 if(k==='expectations'){
  labelBlock(stage,'原文 → 实现',p.expectations.total+' 项陈述，'+(p.expectations.counts['相反']||0)+' 项存在相反证据','同一预期可有多个入口或判断。原文、适用前提和证据均可单独展开。')
 }else if(k==='reverse'){
  labelBlock(stage,'实现 → 原文',(p.reverse.counts['未写']||0)+' 条行为在所选材料中没有明确规定','另有 '+(p.reverse.counts['部分']||0)+' 条只有部分说明。请先核对材料的版本和适用范围。')
 }else labelBlock(stage,'从段落反查','原文片段','各片段按来源代号与实际行号排列。')
}

const envLabel=env=>Object.entries(env).map(([k,v])=>k+' = '+JSON.stringify(v)).join(' · ')
const roleLabels={main:'生产',test:'测试',preview:'预览',unknown:'未证实',external:'外部',stop:'停止'}
function stepRecord(p,t,i,extra,style){
 const edge=t.edges[i-1]
 if(!edge)return
 const a=row(p,'route-step '+style),bar=row(a,'row')
 jumpRecord(bar,'facts',edge.via,edge.via,'id')
 make(bar,'b',edge.from+' → '+edge.to)
 make(bar,'small',roleLabels[edge.role])
 const pre=envLabel(edge.guard),after=envLabel(edge.set)
 if(pre)para(a,'要求　'+pre,'src')
 if(after)para(a,'写入　'+after,'src')
 if(edge.note&&!(extra||'').includes(edge.note))para(a,edge.note,'sub')
 if(extra)para(a,extra,style==='barrier'?'danger':'sub')
}
function traceDetail(t,header){
 const calc=models.get(t.id)
 badge(header,calc.result);make(header,'h2',t.title)
 para(detail,t.context,'keyline')
 const start=row(detail);make(start,'small','入口');idButton(start,t.entry,t.entry+' · '+get('facts',t.entry).event,'jump')
 para(detail,t.start+'  →  '+t.goal)
 if(envLabel(t.initial))para(detail,'起始条件　'+envLabel(t.initial),'src')
 para(detail,calc.reason+' 检查了 '+calc.visited+' 个状态组合。','sub')
 if(t.signal&&get('signals',t.signal))jumpRecord(detail,'signals',t.signal,'查看原始反查线索 →')
 if(calc.path.length){
  make(detail,'h3',calc.result==='模型可达'?'一条成立的路径':'有条件的候选路径')
  for(const step of calc.path)stepRecord(detail,t,step.edge,step.note,'present')
 }
 if(calc.blocked.length){
  make(detail,'h3','被排除的分支')
  for(const b of calc.blocked)stepRecord(detail,t,b.edge,b.kind+'　'+b.reason,'barrier')
  if(calc.omitted)para(detail,'另有 '+calc.omitted+' 个被排除分支。')
 }
 if(calc.comparison){
  const x=calc.comparison
  make(detail,'h3','对照实验 · 放开测试与预览')
  para(detail,'加入非生产步骤后的模型结果为“'+x.result+'”。这条对照路径不代表正式入口可达。','keyline')
  for(const step of x.path)stepRecord(detail,t,step.edge,(step.substitute?'非生产替代步骤　':'')+step.note,step.substitute?'barrier':'neutral')
 }
 const all=fold(detail,'查看模型中的 '+t.edges.length+' 条边',!calc.path.length)
 t.edges.forEach((x,i)=>stepRecord(all,t,i+1,'','neutral'))
 make(detail,'h3','怎样复查');para(detail,t.probe)
 para(detail,'结论只在上面的入口、守卫和代码版本下成立。未登记的外部注入、别名和其他入口仍需另查。','sub')
}
function signalDetail(r,header){
 badge(header,r.status);make(header,'h2',r.target);make(header,'span',r.kind,'sub')
 para(detail,r.why,'keyline')
 const answer=get('reviews',r.id)
 if(answer){
  make(detail,'h3',stale('reviews',r.id).length?'先前复核，已过期':'复核依据')
  para(detail,answer.reason)
  if(answer.facts.length)refs(detail,'facts',answer.facts)
  para(detail,'建议验证　'+answer.probe,'sub')
 }
 for(const k of r.traces)jumpRecord(detail,'traces',k,get('traces',k).title+' · '+models.get(k).result)
 for(const [k,l]of [['uses','使用或消费位置'],['production','可能的生产来源'],['nonproduction','测试、预览和替身']]){
  if(!r[k].length)continue
  const box=fold(detail,l+'　'+r[k].length,k==='uses'||r[k].length<=3)
  for(const q of r[k]){
   make(box,'small',q.source+' · '+q.variant)
   where(box,q)
  }
  const near=listed(r.overlap,k)
  if(near.length){para(box,'引用范围相交的行为','fineprint');refs(box,'facts',near)}
 }
}
function reachPage(){
 labelBlock(stage,'从入口走到目标　/　从结果找来源','流程可达性','先看生产操作能否产生页面所需的状态，再核对变体和参数。只有测试能构造的页面、仅有同名变量或缺少运行证据的路径要分开看。')
 const strip=row(stage,'counts')
 for(const [n,l]of [[reach.traces.length,'条件模型'],[p.reach.candidates,'复查线索'],[p.reach.open,'尚未处置'],[reach.traces.filter(t=>['限定阻断','仅非生产路径'].includes(t.result)).length,'受阻或仅非生产']]){
  const cell=row(strip,'');make(cell,'b',n);make(cell,'span',l)
 }
 if(reach.traces.length){
  make(stage,'h3','按给定条件回放')
  para(stage,'绿色只表示在登记模型中找到了路径。点开可以查看条件变化、被排除的分支和对应源码。','sub')
  pageList(row(stage,''),reach.traces,(el,x)=>{
   const t=get('traces',x.id)
   statusRow(el,t.title,t.context,t.id+'　'+t.start+' → '+t.goal,[x.result],()=>openRecord('traces',x.id))
  },12)
 }else para(stage,'暂时没有已登记的条件模型。仅凭线索无法判定用户是否能进入某个状态。','soft')
 make(stage,'h3','代码线索与复核')
 if(!reach.candidates.length){
  para(stage,'没有匹配已支持的词法模式。动态分发、远端开关和未支持的语言仍需按入口取证。','sub')
  return
 }
 filterList(stage,reach.candidates,r=>JSON.stringify(r)+' '+(get('reviews',r.id)?.reason||''),(el,r)=>{
   const proof=get('reviews',r.id)
   statusRow(el,r.target+'　·　'+r.kind,proof?.reason||r.why,r.uses[0].path+':'+r.uses[0].line+'　·　'+r.id,[r.status],()=>openRecord('signals',r.id))
 },{label:'搜索状态、方法、路径或候选编号'})
}
function experimentDetail(e,head){
 make(head,'h2',e.title)
 for(const [k,l] of [['environment','环境'],['steps','操作'],['observed','观察结果'],['limits','不能据此推出什么'],['command','复算说明']]){
  if(!e[k])continue
  make(detail,'h3',l);para(detail,e[k])
 }
 refs(detail,'facts',e.facts)
}

function dependenciesPage(){
 const edges=eng.edges
 labelBlock(stage,'使用方与目标','模块依赖与导入线索',edges.length+' 条范围内的静态配置或引用，仅统计双方都在范围内的边。显式声明、约定插件推断与包导入分开标注。0 条不能说明没有外部依赖。')
 if(eng.unresolved.length){
  const block=fold(stage,'只见声明、未解析或超出范围　'+eng.unresolved.length+' 项',!edges.length)
  pageList(row(block,''),eng.unresolved,(section,u)=>{make(section,'small',u.kind+' · '+u.reason);where(section,u)})
 }
 if(!edges.length){
   para(stage,'没有提取到可解析的本地跨工程引用。下方按证据所在的模块或目录查看。','soft')
   modules({});return
 }
 const groups=data.module_map.groups
 const field=row(stage,'controls-row'),zone=row(stage,'edge-block')
 let name=([...groups].sort((a,b)=>b.facts.length-a.facts.length).find(g=>edges.some(x=>x.owner===g.id||x.dest===g.id)))?.id||edges[0].owner,kind=''
 const pick=dropdown(field,'选择工程模块',groups.map(g=>[g.id,g.id==='.'?'项目根目录':g.id]),name,v=>{name=v;draw()})
 dropdown(field,'选择依赖类型',[['','全部配置'],...unique(edges.map(e=>e.group)).map(t=>[t,t])],kind,v=>{kind=v;draw()})
 function draw(){
  zone.replaceChildren()
  const array=edges.filter(e=>!kind||kind===e.group)
  const pivot=row(zone,'pivot')
  make(pivot,'b',name)
  const g=groups.find(y=>y.id===name)
  btn(pivot,(g?.facts.length||0)+' 条关联行为　↗',()=>choose('co',{module:name}))
  make(pivot,'small',(aux.tests_by_module[name]||0)+' 个测试或基准方法')
  const comp=eng.readme.find(x=>x.module===name)
  if(comp)para(zone,comp.internal===0?'README 没有范围内的可比较出边。':'README 可比直接依赖中，只有工程配置 '+comp.code_only.length+' 项，只有文档 '+comp.doc_only.length+' 项。','sub')
  const columns=row(zone,'edge-columns')
  function side(label,owner,target){
    const col=row(columns,'edge-column')
    const sides=array.filter(e=>e[owner]===name)
    const names=unique(sides.map(e=>e[target]))
    make(col,'h3',label+'　'+names.length)
    if(!names.length)para(col,'当前筛选下没有直接引用。','sub')
    for(const destKey of names){
      const block=row(col,'dep')
      btn(block,destKey,()=>{
       name=destKey;pick.value=name;draw();field.scrollIntoView({block:'nearest'})
      },'dep-key')
      for(const e of sides.filter(e=>e[target]===destKey)){
       const links=row(block,'keys')
       make(links,'small',e.kind+' · '+e.group)
       where(links,e)
       if(e.provider){make(links,'small','约定插件');where(links,e.provider)}
      }
    }
  }
  side('引用本模块','dest','owner')
  side('本模块直接引用','owner','dest')
 }
 draw()
}
function proof(){
 labelBlock(stage,'范围和证据','本次分析到了哪一步',m.scope+'　/　'+m.variant+'　/　'+m.revision)
 const tiles=row(stage,'tiles')
 for(const [n,l,c]of [[p.files.total,'候选文件',data.source_summary.lines+' 行，'+data.source_summary.modules+' 个工程分组'],[p.files.counts['已查']||0,'按任务检查',Object.entries(p.files.counts).map(([k,v])=>k+' '+v).join('、')],[aux.reviewed_files,'行为直接引用的文件',aux.evidence+' 个行为与核对坐标，允许复用'],[aux.isolated.length,'独立行为',aux.linked+' 条行为参与当前有效的多步路径']]){
  const it=row(tiles,'one')
  make(it,'b',String(n));make(it,'span',l);para(it,c,'sub')
 }
 para(stage,'已跳过 '+data.skipped.length+' 个路径，未识别 '+data.unknown.length+' 个文件。目录跳过按一项记录。分析范围按相对目录限定，工程依赖不是实际运行的证明。','soft')
 if(p.pending.length)para(stage,p.pending.join('，'),'warnbox')
 make(stage,'h3','候选行的处置')
 para(stage,'同一行可有多种线索。与源码证据行相交不等于语义已经验证。可按词法线索、入口和已登记文件逐项反查。','sub')
 const meters=row(stage,'meters')
 const max=Math.max(1,...Object.values(aux.signals))
 for(const [k,n] of Object.entries(aux.signals).sort((a,b)=>b[1]-a[1])){
  const el=row(meters,'meter');make(el,'span',k)
  const track=row(el,'track'),color=row(track,'fill');color.style.width=(100*n/max)+'%';make(el,'b',n)
 }
 if(aux.bridge_candidates.length){
  make(stage,'h3','可回查的同名端点')
  para(stage,'只用于发现可能遗漏的交接，没有据此自动创建用户路径。','sub')
  for(const b of aux.bridge_candidates.slice(0,20))para(stage,b.ends.join('、')+' → '+b.state+' → '+b.starts.join('、'))
 }
 if(eng.problems.length||eng.unresolved.length){
  const box=fold(stage,'解析未完成　'+(eng.problems.length+eng.unresolved.length))
  for(const e of [...eng.problems,...eng.unresolved])para(box,e.path+'　'+e.reason,'src')
 }
 const boundary=row(stage,'proof-panel')
 make(boundary,'b','证据边界')
 para(boundary,'已记录 '+aux.runtimes+' 条有运行依据的行为。其余按登记来源阅读。编译变体、动态注册、远端数据及生命周期调度都可能引入其他路径。')
 if(eng.declared_modules.length)para(boundary,'已从工程声明匹配 '+eng.declared_modules.length+' 个 Gradle 子项目。按文件清单的分组数可能不同。','sub')
 if(data.experiments.length)btn(boundary,'打开 '+data.experiments.length+' 项对照记录　→',()=>choose('experimental'),'more')
}
function methods(isEntry){
 const items=isEntry?eng.entries:eng.tests
 labelBlock(stage,isEntry?'反查源码入口':'验证线索',items.length+(isEntry?' 个入口与声明':' 个测试或基准定义'),isEntry?'按声明与事件定位。动态注册、别名和框架分发仍要追踪。':'识别到 '+items.filter(t=>t.ignore).length+' 项显式忽略的测试。方法定义不等于已运行。')
 filterList(stage,items.map(t=>({...t,status:t.ignore?'显式忽略':t.kind})),q=>[q.path,q.method,q.kind,q.symbol,q.variant].join(' '),(el,t)=>{
  const line=row(el,'testrow'),top=row(line,'row')
  badge(top,t.status);make(top,'small',t.module+(isEntry?' · '+t.plane+' · '+t.variant:''))
  make(line,'b',t.method||t.symbol,'method')
  where(line,t)
 },{label:'搜索模块、方法或文件名'})
}
function prior(){
 labelBlock(stage,'原始编号与本版','从前次分析回到当前记录','这里保留已核对的语义对应。仅同名、同坐标或同一个旧 ID 不能证明业务一致。')
 filterList(stage,data.crosswalk.map(z=>({...z,status:stale('crosswalk',z.id).length?'复核':z.sample})),x=>JSON.stringify(x),(e,x)=>{
  const a=row(e,'testrow'),b=row(a,'row');make(b,'small',x.sample+' · '+x.previous);make(b,'b',x.event);badge(b,x.status)
  if(x.when)para(a,x.when,'sub')
  if(x.reason)para(a,x.reason,'sub')
  const l=row(a,'keys');for(const id of x.targets)idButton(l,id,id+'　'+get('facts',id).event,'jump')
 },{label:'搜索前次编号、事件或条件'})
}
function choose(which,opts={},scroll=true){
 if(dialog.open)dialog.close()
 if(which==='manual'){reading.jump('rb-product');return}
 if(which==='flows' && reading.flow(opts.flow)){return}
 reading.technical()
 stage.replaceChildren()
 for(const [k,b] of Object.entries(controls)){
  if((extraTabs[which]||which)===k)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')
 }
 sectionLinks(stage,which)
 if(which==='home')overview()
 if(which==='risks')priorityPage()
 if(which==='reach')reachPage()
 if(['expectations','reverse','units'].includes(which))docIntro(which)
 if(['facts','reverse','expectations'].includes(which))featureList(which,opts)
 if(which==='units')units(opts)
 if(which==='co')modules(opts)
 if(which==='modules')dependenciesPage()
 if(which==='flows'){
   if(aux.starters.length){
    const quick=row(stage,'quick');make(quick,'b','推荐路径')
    for(const i of aux.starters.slice(0,4))btn(quick,tiny(get('flows',i).title,25),()=>openFlow(i),'jump')
   }
   flows({flow:opts.flow||aux.starters[0]})
 }
 if(which==='proof')proof()
 if(which==='test'||which==='hooks')methods(which==='hooks')
 if(which==='prior')prior()
 if(which==='experimental'){
   labelBlock(stage,'独立观察','对照实验','各项结论只对记录的实验环境和输入适用。')
   for(const e of data.experiments)statusRow(stage,e.title,e.observed,e.environment,[stale('experiments',e.id).length?'复核':'对照'],()=>openRecord('experiments',e.id))
 }
 if(which==='issues')issues()
 if(scroll)window.scrollTo(0,0)
}
function directOpen(){
 let part
 try{part=decodeURIComponent(location.hash.slice(1))}catch{return}
 if(!part||part==='top'||part.startsWith('rb-')&&$(part)&&$('rb-book').contains($(part))){
   reading.jump(part||'rb-start');return
 }
 if(get('flows',part)){openFlow(part);return}
 for(const t of ['facts','expectations','checks','traces','gaps','queue','signals','experiments','units']){
  if(get(t,part)){openRecord(t,part);return}
 }
 if(Object.hasOwnProperty.call(nav,part))choose(part)
}
$('source').textContent='repo-behavior-map · '+data.version+'　/　快照 '+m.snapshot.slice(0,12)+'　/　批次 '+data.seq
$('head-name').textContent=m.title
$('head-scope').textContent=m.scope==='.'?'全项目 · 行为与交互':'只读 '+m.scope
badge($('header-status'),p.work_state)
for(const [k,l] of Object.entries(nav))controls[k]=btn($('tabs'),l,()=>choose(k))
const reading=setupBook()
window.addEventListener('hashchange',directOpen)
directOpen()
