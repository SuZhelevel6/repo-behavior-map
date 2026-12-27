'use strict';
(()=>{
const $=i=>document.getElementById(i);
const data=JSON.parse($('model').textContent),m=data.meta,p=data.progress,hasDocs=data.units.length>0;
const tables=['facts','expectations','checks','units','flows','reverse','units_review','gaps'];
const entries=Object.fromEntries(tables.map(t=>[t,new Map(data[t].map(r=>[r.id,r]))]));
const get=(t,k)=>entries[t]?.get(k);
const listed=(obj,key)=>Object.prototype.hasOwnProperty.call(obj,key)?obj[key]:[];
const linkIndex=(table,key)=>listed(data.index[table],key);
const stale=(t,k)=>data.stale[t+'/'+k]||[];
const fState=r=>stale('facts',r.id).length?'复核':r.status;
const cState=r=>stale('checks',r.id).length?'复核':r.result;
const rev=k=>data.classifications[k]||'待归类';
const rubrics={facts:'现状需求',flows:'UX 路径',modules:'模块关系',expectations:'需求核对',reverse:'行为反查',units:'原文',checks:'核对记录',gaps:'缺口',issues:'进度与待办'};
const stage=$('stage'),dialog=$('drawer'),detail=$('detail');
const drafts=new Map()
function updateBadge(){
 $('notes-panel').textContent=drafts.size?'审核意见　'+drafts.size+' 条待导出':'审核意见'
}
function exportDrafts(){
 if(!drafts.size)return;
 const notes=[...drafts].map(([target,text])=>({target,text,author:'报告审阅'}))
 const payload={memo:'从离线报告导入审核意见',snapshot:m.snapshot,notes}
 const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'})
 const url=URL.createObjectURL(blob),a=document.createElement('a')
 a.href=url;a.download='review-notes-'+m.snapshot.slice(0,10)+'.json'
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500)
}
function noteForm(el,key){
 const box=make(el,'details',null,'reviewInput')
 const heading=make(box,'summary',drafts.has(key)?'编辑审核草稿':'为此项写审核意见')
 const f=make(box,'textarea')
 f.rows=3;f.maxLength=6000;f.placeholder='例如：该规定只适用于生产版，请按版本分别核对。'
 f.setAttribute('aria-label','为 '+key+' 写审核意见')
 f.value=drafts.get(key)||''
 const bar=row(box),save=btn(bar,'导出本页全部草稿',exportDrafts)
 save.disabled=!drafts.size
 f.addEventListener('input',()=>{
  const content=f.value.trim()
  if(content)drafts.set(key,content);else drafts.delete(key)
  updateBadge();heading.textContent=content?'编辑审核草稿':'为此项写审核意见';save.disabled=!drafts.size
 })
 para(box,'草稿只保存在当前页面。刷新或关闭前，请导出并交给 Codex 载入。不要填写密码或个人资料。','fineprint')
 if(drafts.has(key))box.open=true
}
function notesPanel(){
 prev=[];detail.replaceChildren();$('trail').textContent='审核意见';$('back').disabled=true
 make(detail,'h2','审核意见')
 para(detail,'打开行为或需求详情可以逐项批注，也可以在此记录项目意见。导出后将 JSON 交给 Codex，由它核对快照并保存意见。意见不会自动改变原来的判断。','sub')
 noteForm(detail,'project')
 const area=row(detail,'between'),draft=make(area,'h3','待导出 '+drafts.size+' 条')
 const exportAll=btn(area,'导出全部草稿',exportDrafts);exportAll.disabled=!drafts.size
 const panel=row(detail,'')
 function refreshList(){
  panel.replaceChildren();draft.textContent='待导出 '+drafts.size+' 条';exportAll.disabled=!drafts.size
  for(const [k,v] of drafts){
   const kind=['facts','expectations','checks','gaps'].find(t=>get(t,k))
   if(kind)btn(panel,k,()=>openRecord(kind,k),'id')
   else make(panel,'b','项目')
   para(panel,v,'soft')
  }
 }
 refreshList()
 detail.querySelector('textarea').addEventListener('input',refreshList)
 if(data.notes.length){
  make(detail,'h3','已载入意见')
  for(const n of data.notes)para(detail,n.target+'　'+n.author+'　'+n.text+'　｜　'+n.snapshot.slice(0,12),'soft')
 }
 if(!dialog.open)dialog.showModal();dialog.scrollTop=0
}
$('notes-panel').onclick=notesPanel
document.title=m.title+' ｜ 项目行为分析';
function make(parent,tag,s,cls){
 const el=document.createElement(tag);if(s!==null&&s!==undefined)el.textContent=s;if(cls)el.className=cls;parent.append(el);return el;
}
const para=(e,s,cl)=>make(e,'p',s,cl);
const btn=(e,t,fn,cl)=>{const b=make(e,'button',t,cl);b.type='button';b.addEventListener('click',fn);return b};
const row=(e,cl='row')=>make(e,'div',null,cl);
function badge(parent,s){
 const c=['符合','源码确认','运行确认','已写','已查','已拆','已知清单已处理'].includes(s)?'ok':
 ['相反','不同'].includes(s)?'bad':['待定','歧义','复核','部分','待验','未见','待核实','待澄清','待查','待归类','阶段结果'].includes(s)?'warn':s==='未写'?'info':'';
 return make(parent,'span',s,'status '+c);
}
function dropdown(e,label,choices,current,on){
 const box=make(e,'select');box.setAttribute('aria-label',label);
 for(const [k,str] of choices){const item=make(box,'option',str);item.value=k}
 box.value=current;box.addEventListener('change',()=>on(box.value));return box;
}
function fold(parent,title,open=false){
 const wrapper=make(parent,'details');make(wrapper,'summary',title);wrapper.open=open;return wrapper;
}
function unique(xs){return [...new Set(xs)]}
function textIn(str,q){return !q||String(str).toLocaleLowerCase().includes(q.trim().toLocaleLowerCase())}
function cite(parent,evs,obsolete){
 if(!evs?.length){para(parent,'没有附加代码坐标。','sub');return}
 for(const e of evs){
  const a=row(parent,'cite'),label=e.path+':'+e.start+'–'+e.end;
  if(m.github&&/^[a-z0-9_-]+\/[a-z0-9_.-]+$/i.test(m.github)&&/^[0-9a-f]{40}$/i.test(m.revision)&&!obsolete){
   const l=make(a,'a',label,'src');l.href='https://github.com/'+m.github+'/blob/'+m.revision+'/'+e.path.split('/').map(encodeURIComponent).join('/')+'#L'+e.start+'-L'+e.end;l.target='_blank';l.rel='noopener noreferrer'
  }else make(a,'span',label,'src');
  if(e.needle)make(a,'small','已核对锚点　'+e.needle);
 }
}
function refs(el,kind,ids){
 const area=row(el,'refs');
 for(const i of unique(ids)){
  const r=get(kind,i);
  const label=r?(r.event||r.title||r.text||r.reason||''):'已变动';
  if(r)btn(area,i+'　'+(label.length>30?label.slice(0,30)+'…':label),()=>openRecord(kind,i,true));
  else make(area,'span',i+'（待定位）','sub');
 }
}
function openFlow(id){
 if(dialog.open)dialog.close();
 choose('flows',{flow:id},true)
}
function citeChecks(parent,records){
 for(const c of records){
  const area=make(parent,'section',null,'block');
  const cap=row(area);make(cap,'b',c.id,'id');badge(cap,cState(c));
  if(stale('checks',c.id).length)para(area,'原判定已暂停。'+stale('checks',c.id).join('、'),'warnbox');
  para(area,c.reason);
  make(area,'h4','反例或验证方法');para(area,c.probe,'sub');
  const exp=get('expectations',c.expectation);
  if(exp)btn(area,'查看预期 '+exp.id+'　'+exp.text,()=>openRecord('expectations',exp.id,true));
  if(c.facts.length){
   make(area,'h4','实际行为');
   for(const f of c.facts){
    const fact=get('facts',f);
    const b=btn(area,'',()=>openRecord('facts',f,true),'line');
    const n=row(b,'');
    make(n,'span',f+'　'+fact.event,'id');
    make(n,'span',fact.when+' → '+fact.action+' → '+fact.outcome,'body');
    badge(b,fState(fact));
   }
  }
  if(c.evidence.length){make(area,'h4','额外代码依据');cite(area,c.evidence,stale('checks',c.id).length)}
 }
}
let prev=[];
function openRecord(t,id,push=false){
 const r=get(t,id);if(!r)return;
 if(!push)prev=[];
 if(prev.length>40)prev.shift();
 if(!prev.length||prev.at(-1).id!==id||prev.at(-1).t!==t)prev.push({t,id});
 $('back').disabled=prev.length<2;$('trail').textContent=rubrics[t]||'详情';detail.replaceChildren();
 const header=row(detail,'infohead');
 make(header,'span',id,'id');
 if(t!=='units')noteForm(detail,id)
 const st=stale(t,id);
 if(st.length)para(detail,'复核前保留下列旧记录。'+st.join('、'),'warnbox');
 if(t==='facts'||t==='reverse'){
  const f=get('facts',id),tag=get('reverse',id);
  badge(header,fState(f));if(hasDocs)badge(header,rev(id));
  make(header,'h2',f.event);make(header,'span',f.feature,'sub');
  const grid=row(detail,'facts-grid');
  for(const [l,k] of [['前置条件','when'],['触发','event'],['动作','action'],['反馈或下一状态','outcome']]){
   const part=row(grid,'');make(part,'small',l);make(part,'span',f[k]);
  }
  if(hasDocs){
    make(detail,'h3','原文归属');para(detail,tag?tag.reason:'该行为尚未独立核对，已关联需求也不能自动关闭。','soft')
    if(stale('reverse',id).length)para(detail,'反查已过期，请重读需求。','warnbox');
  }
  if(f.open.length){make(detail,'h3','待核实');for(const e of f.open)para(detail,e,'warnbox')}
  if(f.runtime){make(detail,'h3','运行依据');para(detail,f.runtime)}
  make(detail,'h3','代码证据');
  const owners=listed(data.module_map.by_fact,id)
  if(owners.length){
   const bar=row(detail,'refs')
   for(const name of owners)btn(bar,name+' ↗',()=>{dialog.close();choose('modules',{module:name})},'id')
  }
  cite(detail,f.evidence,stale('facts',id).length);
  const checks=linkIndex('by_fact',id);
  if(checks.length){make(detail,'h3','关联的预期与判断');citeChecks(detail,checks.map(k=>get('checks',k)))}
  const fs=linkIndex('by_flow',id);
  if(fs.length){make(detail,'h3','所在流程');const a=row(detail);for(const fl of fs)btn(a,get('flows',fl).title,()=>openFlow(fl))}
  if(f.related.length){make(detail,'h3','相邻行为');refs(detail,'facts',f.related)}
 }else if(t==='expectations'){
  badge(header,data.decisions[id]);make(header,'h2',r.text);if(r.feature)make(header,'span',r.feature,'sub');
  if(r.when)para(detail,r.when);
  make(detail,'h3',st.length?'当前原文位置（可能已移动）':'原文');
  for(const u of r.units){
   const unit=get('units',u),box=row(detail,'soft');
   if(unit)btn(box,u+'　'+data.documents[unit.doc].name,()=>openRecord('units',u,true));
   para(box,unit?unit.text:'该原文位置已不存在。');
  }
  const checks=linkIndex('by_expected',id);
  if(checks.length)citeChecks(detail,checks.map(k=>get('checks',k)));else para(detail,'尚未给出实现判断。','warnbox')
 }else if(t==='checks'){
  make(header,'h2','对应预期　'+r.expectation);citeChecks(detail,[r]);
 }else if(t==='units'){
  const note=get('units_review',id);
  badge(header,stale('units_review',id).length?'复核':(note?.label||'待归类'));
  make(header,'h2',data.documents[r.doc].name+'　第 '+r.line+' 行');
  para(detail,r.text,'soft');
  if(note)para(detail,note.reason,'sub');
  make(detail,'h3','拆出的预期');refs(detail,'expectations',linkIndex('by_unit',id));
 }else if(t==='gaps'){make(header,'h2','待查问题');para(detail,r.text)}
 const opinions=data.notes.filter(n=>n.target===id)
 if(opinions.length){make(detail,'h3','人工意见');for(const n of opinions)para(detail,n.author+'　'+n.text+'　｜　'+n.snapshot.slice(0,12),'soft')}
 if(!dialog.open)dialog.showModal();dialog.scrollTop=0
}
$('close').onclick=()=>dialog.close();
$('back').onclick=()=>{if(prev.length<2)return;prev.pop();const last=prev.at(-1);openRecord(last.t,last.id,true)}
dialog.addEventListener('click',e=>{if(e.target===dialog){const z=dialog.getBoundingClientRect();if(e.clientX<z.left||e.clientX>z.right||e.clientY<z.top||e.clientY>z.bottom)dialog.close()}});
function statusRow(parent,main,body,extra,tags,callback){
 const it=btn(parent,'',callback,'line');
 const a=row(it,'');make(a,'span',extra,'context');make(a,'h4',main);
 if(body)make(a,'span',body,'body')
 const z=row(it,'tail');for(const t of tags.filter(Boolean))badge(z,t)
 return it;
}
function pageList(container,items,paint,chunk=24){
 let p=0
 const draw=()=>{
   container.replaceChildren()
   if(!items.length){para(container,'这个筛选范围内暂无记录。','empty');return}
   for(const x of items.slice(p,p+chunk))paint(container,x)
   if(items.length>chunk){
    const bar=row(container,'pages')
    const step=delta=>{p+=delta;draw();container.scrollIntoView({block:'start'})}
    btn(bar,'上一页',()=>step(-chunk)).disabled=!p
    make(bar,'small',String(p+1)+'–'+Math.min(p+chunk,items.length)+' / '+items.length)
    btn(bar,'下一页',()=>step(chunk)).disabled=p+chunk>=items.length
   }
 }
 draw()
}
function filterList(parent,items,fetch,draw,opts={}){
 const box=row(parent,'filters'),input=make(box,'input');
 input.placeholder=opts.label||'搜索事件、规则编号、条件或文件';input.type='search';input.setAttribute('aria-label',input.placeholder);
 let str=opts.q||'',state=opts.state||'*';input.value=str
 const states=unique(items.map(z=>z.status).filter(Boolean));
 const count=make(parent,'div',null,'fineprint'),list=row(parent,'item-list')
 const refresh=()=>{
  const subset=items.filter(z=>(state==='*'||z.status===state)&&textIn(fetch(z),str))
  count.textContent='显示 '+subset.length+' / '+items.length+' 条'
  pageList(list,subset,draw)
 }
 if(states.length){
  if(!states.includes(state))state='*';
  dropdown(box,'按状态筛选',[['*','全部状态'],...states.map(x=>[x,x+'  '+items.filter(z=>z.status===x).length])],state,v=>{state=v;refresh()})
 }
 input.addEventListener('input',()=>{str=input.value;refresh()})
 refresh()
}
function featureList(kind,opts){
 const objects=kind==='expectations'?data.expectations:data.facts
 const layout=row(stage,'layout'),side=make(layout,'aside'),view=row(layout,'');
 const chooseField=r=>r.feature||'其他'
 const grouped=new Map()
 for(const r of objects){
  const group=chooseField(r).split(/\s*\/\s*/)[0]
  if(!grouped.has(group))grouped.set(group,new Map())
  const mp=grouped.get(group),f=chooseField(r);mp.set(f,(mp.get(f)||0)+1)
 }
 make(side,'div','按业务功能浏览','side-title');
 const tree=row(side,'tree'),buttons=[]
 function render(value,scope){
   view.replaceChildren()
   const filtered=objects.filter(r=>!value||(scope==='top'?chooseField(r).split(/\s*\/\s*/)[0]===value:chooseField(r)===value))
   for(const [b,v,k] of buttons)b.setAttribute('aria-pressed',String(v===value&&k===scope))
   make(view,'h2',value||rubrics[kind])
   const info={facts:'按触发条件和反馈展开，点击条目查看证据和关联。',expectations:'从原文到预期，再核对每种条件下的实际动作。相反证据优先。',reverse:'每条行为都有独立归属。重点看未写、部分、待定和未归类。'}
   para(view,info[kind],'sub')
   if(!filtered.length){
    para(view,kind==='expectations'?'已导入原文，尚未拆出预期。':'还没有登记行为。请先依据代码写入事实。','empty');return
   }
   const items=filtered.map(r=>({r,status:kind==='facts'?fState(r):kind==='reverse'?rev(r.id):data.decisions[r.id]}))
   filterList(view,items,z=>JSON.stringify(z.r)+' '+(get('reverse',z.r.id)?.reason||'')+
     (kind==='expectations'?linkIndex('by_expected',z.r.id).map(x=>JSON.stringify(get('checks',x))).join(' '):''),
    (a,{r,status})=>{
      if(kind==='expectations'){
       const ids=linkIndex('by_expected',r.id),c=get('checks',ids.find(i=>cState(get('checks',i))===status)||ids[0]);
       statusRow(a,r.text,(r.when?'适用条件　'+r.when+'\n':'')+(c?c.reason:'等待核对')+(ids.length>1?'　另含 '+(ids.length-1)+' 个判断':''),[r.id,r.feature,r.units.join('、')].filter(Boolean).join('　'),[status],()=>openRecord(kind,r.id))
      }else{
       let extra=[r.id,r.feature].join('　')
       const body=kind==='reverse'?get('reverse',r.id)?.reason||'尚未核对':r.action+' → '+r.outcome
       const tags=[status]
       if(kind==='facts'&&hasDocs)tags.push(rev(r.id))
       statusRow(a,r.event+'　·　'+r.when,body,extra,tags,()=>openRecord(kind,r.id))
      }
    },value?{}:opts)
 }
 function addChoice(node,caption,count,value,k){
  const b=btn(node,'',()=>render(value,k),k==='leaf'?'level':'')
  make(b,'span',caption);make(b,'small',String(count));buttons.push([b,value,k])
 }
 addChoice(tree,'全部',objects.length,'','all')
 for(const [group,mp] of grouped){
   if(mp.size===1&&mp.has(group)){addChoice(tree,group,mp.get(group),group,'top');continue}
   const el=fold(tree,group,false)
   addChoice(el,'整个分类',[...mp.values()].reduce((a,b)=>a+b,0),group,'top')
   for(const [f,n] of mp)addChoice(el,f.split(/\s*\/\s*/).slice(1).join(' / ')||group,n,f,'leaf')
 }
 render('','all')
}
function units(opts){
 make(stage,'h2','原文与拆分依据')
 para(stage,'原文逐行保留。点开可查看同一段拆出的所有预期。','sub')
 const items=data.units.map(u=>({u,status:stale('units_review',u.id).length?'复核':get('units_review',u.id)?.label||'待归类'}))
 filterList(stage,items,x=>x.u.id+' '+x.u.text,(e,{u,status})=>statusRow(e,u.text,'',u.id+'　'+data.documents[u.doc].name+'　关联 '+linkIndex('by_unit',u.id).length+' 项预期',[status],()=>openRecord('units',u.id)),opts)
}
function branchMap(parent,flow){
 const outgoing=new Map()
 for(const edge of flow.edges){
  if(!outgoing.has(edge.from))outgoing.set(edge.from,[])
  outgoing.get(edge.from).push(edge)
 }
 const shown=new Map(),queue=[flow.start]
 const diagram=make(parent,'div',null,'map')
 const jump=(at,r)=>{const n=shown.get(at);if(!n)return;n.scrollIntoView({block:'center'});n.focus({preventScroll:true})}
 for(let i=0;i<queue.length;i++){
  const name=queue[i];if(shown.has(name)||!outgoing.has(name))continue
  const block=make(diagram,'section',null,'lane')
  const title=btn(block,name,()=>jump(name),'place')
  title.setAttribute('aria-label','定位状态 '+name)
  shown.set(name,title)
  const list=row(block,'decisions')
  for(const e of outgoing.get(name)){
    const r=get('facts',e.via)
    const branch=row(list,'lane-path')
    const step=btn(branch,'',()=>openRecord('facts',e.via),'fact-button')
    const header=row(step,'tagrow');make(header,'span',e.via,'id')
    if(hasDocs)badge(header,rev(e.via))
    if(fState(r)!=='源码确认')badge(header,fState(r))
    make(step,'b',r.event);make(step,'span',r.when,'sub')
    const terminal=!outgoing.has(e.to)
    if(!terminal){
       const label=e.to===name?'↻ '+e.to:e.to+' ↘'
       btn(branch,label,()=>jump(e.to),'destination')
       if(!queue.includes(e.to))queue.push(e.to)
    }else make(branch,'span',e.to,'terminal')
  }
 }
}
function flows(opts){
 make(stage,'h2','交互路径')
 if(!data.flows.length)para(stage,'尚未记录跨步骤的连线。已有行为可按各自的条件和结果查阅。','soft')
 const inPath=new Set(data.flows.flatMap(f=>f.edges.map(e=>e.via)))
 if(data.flows.length){
  let flow=get('flows',opts.flow)||data.flows[0],path=[],mode='walk'
  const panel=row(stage,'flow-choice'),wrap=make(panel,'label','切换流程')
  dropdown(wrap,'切换流程',data.flows.map(f=>[f.id,f.title]),flow.id,k=>{flow=get('flows',k);path=[];draw()})
  const actions=row(panel)
  const walk=btn(actions,'逐步查看',()=>{mode='walk';draw()})
  const map=btn(actions,'查看全图',()=>{mode='map';draw()})
  const previous=btn(actions,'退一步',()=>{path.pop();draw()}),reset=btn(actions,'回到起点',()=>{path=[];draw()})
  const holder=row(stage,'')
  function draw(){
    holder.replaceChildren();previous.disabled=reset.disabled=!path.length
    walk.setAttribute('aria-pressed',String(mode==='walk'))
    map.setAttribute('aria-pressed',String(mode==='map'))
    previous.hidden=reset.hidden=mode==='map'
    const st=stale('flows',flow.id)
    if(st.length)para(holder,'流程待复核，以下为历史路径。'+st.join('、'),'warnbox')
    if(flow.description)para(holder,flow.description,'sub')
    if(mode==='map'){
     para(holder,'从左到右看状态、触发条件与去向。点击条件核对证据，点击带箭头的去向可跳至对应状态。','fineprint')
     branchMap(holder,flow)
     return
    }
    const here=path.length?path.at(-1).to:flow.start
    if(path.length){
     const breadcrumb=row(holder,'chain')
     btn(breadcrumb,flow.start,()=>{path=[];draw()})
     if(path.length>6)make(breadcrumb,'small','… 已走 '+path.length+' 步')
     for(let i=Math.max(0,path.length-6);i<path.length;i++){
       make(breadcrumb,'span','→','sub')
       btn(breadcrumb,path[i].to,()=>{path=path.slice(0,i+1);draw()})
     }
     const walked=fold(holder,'已选分支　'+path.length+' 步')
     for(const e of path){
      const x=make(walked,'div',null,'step'),r=get('facts',e.via)
      make(x,'h4',e.from+' → '+e.to)
      para(x,r.event+'，'+r.when+'。'+r.outcome)
      btn(x,e.via+'　查看依据',()=>openRecord('facts',e.via))
     }
    }
    const choices=flow.edges.filter(x=>x.from===here)
    const head=row(holder,'flow-head')
    make(head,'small',choices.length?'当前状态　/　'+choices.length+' 条后续分支':'本条路径的记录终点')
    make(head,'h3',here)
    if(!choices.length)para(head,'可退回上一步查看其他选择。未记录的后续行为仍需另行查证。','sub')
    const branches=row(holder,'branches')
    choices.forEach(e=>{
      const r=get('facts',e.via),c=row(branches,'branch')
      const hh=row(c,'between')
      btn(hh,r.id+'　依据',()=>openRecord('facts',r.id),'id')
      if(hasDocs)badge(hh,rev(r.id))
      if(fState(r)!=='源码确认')badge(hh,fState(r))
      make(c,'h4',r.event)
      const cond=row(c,'condition');make(cond,'small','在此条件下');make(cond,'div',r.when)
      const ac=row(c,'');make(ac,'small','动作');make(ac,'div',r.action)
      const ef=row(c,'');make(ef,'small','反馈');make(ef,'div',r.outcome)
      const next=btn(c,'',()=>{path.push(e);draw();holder.scrollIntoView({block:'nearest'})},'route')
      make(next,'span',e.to);make(next,'span',e.to===here?'↻':'→')
    })
    const all=fold(holder,'本流程全部分支　'+flow.edges.length)
    all.classList.add('grouped')
    for(const edge of flow.edges){
     const r=get('facts',edge.via)
     statusRow(all,edge.from+' → '+edge.to,r.when+' ｜ '+r.action+' → '+r.outcome,r.id+'　'+r.event,[fState(r)],()=>openRecord('facts',r.id))
    }
  }
  draw()
 }
 const list=data.facts.filter(r=>!inPath.has(r.id))
 if(list.length){
   const rest=fold(stage,'独立交互步骤　'+list.length+' 条尚未编入跨步路径',!data.flows.length)
   filterList(rest,list.map(r=>({r,status:fState(r)})),x=>JSON.stringify(x.r),(el,{r,status})=>statusRow(el,r.event,r.when+' → '+r.action+' → '+r.outcome,r.id+'　'+r.feature,[status],()=>openRecord('facts',r.id)))
 }
}
function modules(opts){
 const mm=data.module_map
 const groups=[...mm.groups].sort((a,b)=>b.facts.length-a.facts.length||b.pending-a.pending||a.id.localeCompare(b.id))
 const layout=row(stage,'layout'),side=make(layout,'aside'),view=row(layout,'')
 make(side,'div','工程分组　/　引用行为数','side-title')
 const tree=row(side,'tree'),links=[]
 const named=id=>id==='.'?'根目录':id
 const add=(label,n,id)=>{
   const b=btn(tree,'',()=>draw(id))
   make(b,'span',label);make(b,'small',String(n));links.push([b,id])
 }
 const allFacts=Object.keys(mm.by_fact),allFlows=Object.keys(mm.by_flow)
 const shared=(k,ids)=>ids.filter(i=>listed(mm[k],i).length>1)
 const cross=shared('by_fact',allFacts)
 if(groups.length>1)add('跨模块',cross.length,null)
 for(const g of groups)add(named(g.id),g.facts.length,g.id)
 function draw(id){
   view.replaceChildren()
   const pick=groups.find(g=>g.id===id)
   for(const [b,k] of links)b.setAttribute('aria-pressed',String(id===k))
   make(view,'h2',pick?named(id):'跨模块的行为与路径')
   para(view,'按工程清单或目录分组。相同的行为或流程引用了这些模块，调用方向和编译依赖还需单独查证。过期记录不计入。','sub')
   const ids=pick?pick.facts:cross
   const paths=pick?pick.flows:shared('by_flow',allFlows)
   if(pick){
     const band=row(view,'module-band')
     make(band,'b',pick.files+' 个候选文件')
     for(const [lab,num] of [['已查',pick.reviewed],['无关',pick.unrelated],['待处理',pick.pending]])badge(band,lab+' '+num)
   }else if(groups.length){
     const total=groups.filter(r=>r.facts.length).length
     make(view,'div',groups.length+' 个工程分组中有 '+total+' 个出现在行为证据里。'+ids.length+' 条行为、'+paths.length+' 条流程涉及多个模块。','module-band')
   }
   if(!ids.length&&!paths.length){
     para(view,pick?'当前没有以本组文件为证据的行为。可在「进度与待办」检查文件处置情况。':'当前范围内尚未记录跨模块证据。','empty')
     return
   }
   if(paths.length){
     make(view,'h3','涉及的 UX 路径　'+paths.length)
     const deck=row(view,'module-journeys')
     pageList(deck,paths,(parent,k)=>{
        const f=get('flows',k),item=btn(parent,'',()=>openFlow(k),'module-path')
        make(item,'span',k+'　'+f.title+' ↗')
        const line=row(item,'module-strip')
        for(const n of listed(mm.by_flow,k))make(line,'small',named(n),n===id?'focus-mod':'')
     },4)
   }
   if(ids.length){
    make(view,'h3',(pick?'关联行为':'共同引用多个模块的行为')+'　'+ids.length)
    const list=ids.map(k=>({r:get('facts',k),status:fState(get('facts',k)),names:listed(mm.by_fact,k)}))
    filterList(view,list,e=>e.names.join(' ')+' '+JSON.stringify(e.r),(el,{r,status,names})=>{
     statusRow(el,r.event+'　·　'+r.when,names.map(named).join('　＋　'),r.id+'　'+r.feature,[status],()=>openRecord('facts',r.id))
    },{label:'搜索模块名、行为或证据路径'})
   }
 }
 draw(opts.module??(groups.length===1?groups[0].id:null))
}
function issues(){
 make(stage,'h2','进度与待办')
 para(stage,'这里按已知输入记录进度。处理完文件、引用或候选行，不能证明已发现所有需求。','sub')
 const pending=p.pending
 const info=make(stage,'div',pending.length?pending.join('，'):'当前清单已处置。仍请核对下方未决条件和证据边界。','soft')
 function jump(label,t,stat){btn(shortcuts,label,()=>choose(t,{state:stat}))}
 const shortcuts=row(stage)
 if(hasDocs){
   for(const k of ['待查','未见','待验','歧义','相反'])if(p.expectations.counts[k])jump('预期'+k+' '+p.expectations.counts[k],'expectations',k)
   for(const k of ['未写','部分','待归类','待定'])if(p.reverse.counts[k])jump('行为'+k+' '+p.reverse.counts[k],'reverse',k)
 }
 const items=Object.entries(data.stale)
 if(items.length){
  const st=fold(stage,'失效的旧记录　'+items.length,true)
  pageList(row(st,''),items,(el,[target,why])=>{
   const i=target.indexOf('/'),k=target.slice(0,i),id=target.slice(i+1)
   const kind=k==='units_review'?'units':k
   if(kind==='flows'&&get(kind,id))statusRow(el,id,why.join('、'),'交互路径',['复核'],()=>openFlow(id))
   else if(get(kind,id))statusRow(el,id,why.join('、'),rubrics[kind]||'复核',['复核'],()=>openRecord(kind,id))
   else para(el,target+'　'+why.join('、'))
  })
 }
 if(data.changes&&Object.values(data.changes).some(x=>x.length)){
  const box=fold(stage,'最近一次输入变化')
  for(const [k,v] of Object.entries({added:'新增',changed:'变动',removed:'不再登记',units:'原文位置变化',direct_facts:'直接影响的事实',neighbors:'相邻行为'})){
   if(data.changes[k]?.length){make(box,'h4',v+'　'+data.changes[k].length);para(box,data.changes[k].join('、'),'src')}
  }
 }
 if(data.gaps.length){const z=fold(stage,'全局缺口　'+data.gaps.length,true);for(const e of data.gaps)para(z,e.id+'　'+e.text)}
 const open=data.facts.filter(f=>f.open.length)
 if(open.length){
  const z=fold(stage,'待验证问题　涉及 '+open.length+' 条行为')
  pageList(row(z,''),open,(el,f)=>statusRow(el,f.event,f.open.join('、'),f.id,[fState(f)],()=>openRecord('facts',f.id)))
 }
 const b=fold(stage,'文件处置　'+data.files_review.length)
 make(b,'p',Object.entries(p.files.counts).map(([k,n])=>k+' '+n).join('　'),'sub')
 filterList(b,data.files_review.map(r=>({r,status:r.label})),x=>x.r.id+' '+x.r.reason,(el,{r,status})=>{
   const x=row(el,'between');make(x,'div',r.id,'src');badge(x,status)
   if(r.reason)para(el,r.reason,'sub')
 },{label:'按源文件或处置说明查找'})
 const missed=fold(stage,'未识别 '+data.unknown.length+' 项，跳过 '+data.skipped.length+' 项')
 para(missed,'跳过整个目录只算一项。清单依靠扩展名、路径和内容类型筛选。','sub')
 pageList(row(missed,''),[...data.unknown,...data.skipped],(el,f)=>para(el,f.path+'　'+f.reason,'src'))
 if(data.notes.length){
  const a=fold(stage,'审核记录　'+data.notes.length,true)
  for(const n of data.notes){
   make(a,'small',n.author+'　'+n.target+'　记录于 '+n.snapshot.slice(0,12))
   para(a,n.text)
  }
 }
 const old=Object.entries(data.retired)
 if(old.length){const z=fold(stage,'已归档的历史编号　'+old.length);for(const [name,why] of old)para(z,name+'　'+why)}
}
$('tagline').textContent='本地快照　'+m.snapshot.slice(0,12)+'　/　记录版本 '+data.seq
$('title').textContent=m.title
$('scope').textContent=(m.scope==='.'?'整仓可取证':'只读目录　'+m.scope)+(m.topic?'　/　'+m.topic:'')
$('caption').textContent=(hasDocs?'原文对照':'无文档还原')+'　·　'+(/^[a-f0-9]{40}$/i.test(m.revision)?m.revision.slice(0,10):m.revision)+'　·　变体 '+m.variant
$('workstate').textContent=p.work_state;$('workstate').className='status '+(p.pending.length?'warn':'ok')
$('source').textContent='项目行为分析 '+data.version+'　/　静态推断不代表运行验收'
$('notice').textContent=(p.stale?'有 '+p.stale+' 条旧记录待复核。':'')+(p.facts.counts['待核实']?'另有 '+p.facts.counts['待核实']+' 条行为待核实。':'')+
 (hasDocs?'判断仅适用于已列出的场景。原文、行为和反例分别留存。':'未指定需求基线。下列行为来自当前实现，产品原意需另行核实。')
const controls={}
function choose(which,opts={},scroll=true){
 stage.replaceChildren()
 for(const [k,el] of Object.entries(controls)){
  if(which===k)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')
 }
 if(['facts','reverse','expectations'].includes(which))featureList(which,opts)
 if(which==='flows')flows(opts)
 if(which==='modules')modules(opts)
 if(which==='units')units(opts)
 if(which==='issues')issues()
 if(scroll)stage.scrollIntoView({block:'start'})
}
const pages=hasDocs?['facts','flows','modules','expectations','reverse','units','issues']:['facts','flows','modules','issues']
for(const k of pages)controls[k]=btn($('tabs'),rubrics[k],()=>choose(k))
function metric(label,value,description,target='issues',state='*'){
 const a=btn($('stats'),'',()=>choose(target,{state}))
 make(a,'span',label);make(a,'b',String(value));make(a,'small',description)
}
metric('现状行为',p.facts.total,'涉及 '+new Set(data.facts.map(r=>r.feature)).size+' 个功能条目','facts')
metric('交互路径',p.flows,'关联 '+new Set(data.flows.flatMap(f=>f.edges.map(e=>e.via))).size+' 条行为','flows')
if(hasDocs){
 metric('预期场景',p.expectations.total,'来自 '+p.units.total+' 个原文片段','expectations')
 const risk=p.expectations.counts['相反']||0
 metric('存在反例',risk,'按预期汇总，不重复计数','expectations',risk?'相反':'*')
 const count=p.reverse.counts['未写']||0
 metric('原文未写',count,'另有 '+(p.reverse.counts['部分']||0)+' 条只写了部分','reverse',count?'未写':'*')
}else metric('候选文件',p.files.total,'未识别 '+data.unknown.length+' 项')
metric('旧记录待复核',p.stale,'有 '+p.gaps+' 条全局缺口')
choose(p.facts.total?'facts':(hasDocs?'units':'issues'),{},false)
})();
