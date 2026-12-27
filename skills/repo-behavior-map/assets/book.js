/* The graph is rendered in Python. Selection never creates, replaces or reorders edges. */
function setupBook(){
 const root=$('rb-book'),lab=$('technical'),maps=$('rb-start')
 const charts=aux.reader.diagrams,figures=Array.from(maps.querySelectorAll('.rb-figure'))
 const picker=$('rb-task'),menu=$('rb-path'),fit=$('rb-fit'),directory=$('rb-contents')
 let index=0,scale=1,expanded=false,activeNode=null,restoreY=0,drag=null,moved=false
 const figure=()=>figures[index]
 const canvas=()=>figure()?.querySelector('.rb-canvas')
 const surface=()=>figure()?.querySelector('.rb-surface')
 function resize(){
  const area=canvas(),layer=surface()
  if(!area||!area.clientWidth)return
  const w=area.clientWidth,tools=maps.querySelector('.rb-tools')
  const available=Math.max(155,window.innerHeight-tools.offsetHeight-(expanded?18:root.querySelector('nav').offsetHeight+26))
  const phone=w<780&&(!expanded||available>w)
  layer.classList.toggle('narrow',phone)
  const graph=layer.querySelector(phone?'.compact':'.wide')
  const {width,height}=graph.viewBox.baseVal
  const native=expanded?Math.min(w,available*width/height):Math.min(w,width*1.12)
  const px=Math.max(1,Math.floor(native*scale))
  layer.style.width=px+'px'
  const natural=Math.ceil(height*px/width)
  area.style.height=(expanded?available:scale>1?Math.min(available,natural):natural+1)+'px'
  area.classList.toggle('zoomed',scale>1)
  $('rb-reset').textContent=Math.round(100*scale)+'%'
  $('rb-more').disabled=scale>=8
  $('rb-less').disabled=scale<=1
 }
 function zoom(n,cx,cy){
  const area=canvas(),layer=surface(),rect=area.getBoundingClientRect(),old=layer.getBoundingClientRect()
  const x=cx??(rect.left+rect.width/2),y=cy??Math.max(rect.top,Math.min(innerHeight,rect.bottom)/2+Math.max(0,rect.top)/2)
  const rx=(x-old.left)/old.width,ry=(y-old.top)/old.height
  const was=scale
  scale=Math.min(8,Math.max(1,n))
  resize()
  if(scale===1){area.scrollTop=area.scrollLeft=0;return}
  const now=layer.getBoundingClientRect()
  area.scrollLeft+=now.left+rx*now.width-x
  area.scrollTop+=now.top+ry*now.height-y
  if(cx===undefined&&was===1&&rect.top>=0)area.scrollTop=0
 }
 function fullscreen(on){
  if(!fit||on===expanded)return
  if(on)restoreY=window.scrollY
  expanded=on;scale=1
  maps.classList.toggle('full',on);document.documentElement.classList.toggle('rb-locked',on)
  for(const el of [root.querySelector('nav'),...maps.parentNode.children]){
   if(el!==maps)el.inert=on
  }
  fit.textContent=on?'返回文档':'一屏全图'
  fit.setAttribute('aria-pressed',String(on))
  canvas().scrollTop=canvas().scrollLeft=0
  resize()
  if(!on)window.scrollTo(0,restoreY)
 }
 function technical(){
  fullscreen(false);root.hidden=true;lab.hidden=false
 }
 function jump(part){
  if(dialog.open)dialog.close()
  fullscreen(false);lab.hidden=true;root.hidden=false
  resize()
  if(part==='top'||part==='rb-start')window.scrollTo(0,0)
  else $(part)?.scrollIntoView({block:'start'})
 }
 function show(num){
  figures[index].hidden=true
  index=num;scale=1;activeNode=null
  figure().hidden=false
  if(picker)picker.value=String(index)
  const g=charts[index]
  menu.replaceChildren(new Option('全部分支',''))
  const options=(title,records,kind)=>{
   if(!records.length)return
   const group=make(menu,'optgroup');group.label=title
   for(const [i,p] of records.entries())group.append(new Option(p.title+(p.uncertain?' · 待验':''),kind+i))
  }
  options('场景路径',g.routes,'r')
  options('判断分支',g.choices,'e')
  menu.hidden=menu.options.length<=1
  clear()
  canvas().scrollLeft=canvas().scrollTop=0
  resize()
 }
 function flow(id){
  const num=id===undefined?0:charts.findIndex(x=>x.id===id)
  if(!charts[num])return false
  jump('rb-start');show(num)
  return true
 }
 function focusBranch(node=null){
  const g=charts[index],lit=new Set(),picked=new Set()
  const selected=menu.value,v=Number(selected.slice(1))
  // For an edge, traverse predecessors and successors separately so that a
  // reconvergence never selects the opposite side of a fork. Retries can loop.
  function walk(first,from,to,boundary){
   const adjacent=new Map()
   g.edges.forEach((e,i)=>{
    if(!adjacent.has(e[from]))adjacent.set(e[from],[])
    adjacent.get(e[from]).push(i)
   })
   const todo=[first],seen=new Set()
   while(todo.length){
    const n=todo.pop()
    if(seen.has(n))continue
    seen.add(n);lit.add(n)
    if(n===boundary)continue
    for(const i of adjacent.get(n)||[]){picked.add(i+1);todo.push(g.edges[i][to])}
   }
  }
  if(selected.startsWith('r')){
   for(const i of g.routes[v].steps){const e=g.edges[i-1];lit.add(e.source);lit.add(e.target);picked.add(i)}
  }else if(selected.startsWith('e')||node!==null){
   const i=selected?g.choices[v].edge:null,e=i?g.edges[i-1]:null
   if(i)picked.add(i)
   walk(e?e.source:node,'target','source',e?.target)
   walk(e?e.target:node,'source','target',e?.source)
  }
  const enabled=lit.size>0
  for(const el of surface().querySelectorAll('[data-state]')){
   const key=Number(el.dataset.state)
   el.classList.toggle('faded',enabled&&!lit.has(key))
   el.classList.toggle('chosen',key===node)
   el.setAttribute('aria-pressed',String(key===node))
  }
  for(const el of surface().querySelectorAll('[data-step]')){
   const hit=picked.has(Number(el.dataset.step))
   el.classList.toggle('faded',enabled&&!hit)
   el.classList.toggle('lit',enabled&&hit)
  }
  activeNode=node
  $('rb-clear').disabled=!enabled
 }
 function clear(){menu.value='';focusBranch()}
 function activate(el){
  const item=el.closest('[data-state],[data-step]')
  if(!item)return
  if(item.hasAttribute('data-state')){
   const value=Number(item.dataset.state);menu.value=''
   focusBranch(value===activeNode?null:value)
  }else openRecord('facts',charts[index].edges[Number(item.dataset.step)-1].via)
 }
 if(figures.length){
  if(picker)picker.onchange=()=>show(Number(picker.value))
  menu.onchange=()=>focusBranch()
  $('rb-clear').onclick=clear
  $('rb-less').onclick=()=>zoom(scale/1.35)
  $('rb-more').onclick=()=>zoom(scale*1.35)
  $('rb-reset').onclick=()=>zoom(1)
  fit.onclick=()=>fullscreen(!expanded)
  maps.addEventListener('keydown',e=>{
   if((e.key==='Enter'||e.key===' ')&&e.target.closest('svg')){
    e.preventDefault();activate(e.target)
   }
  })
  maps.addEventListener('click',e=>{if(e.detail<=1&&!moved)activate(e.target)})
  maps.addEventListener('dblclick',e=>{
   if(e.target.closest('svg')&&!dialog.open)zoom(scale>1?1:2,e.clientX,e.clientY)
  })
  maps.addEventListener('pointerdown',e=>{
   moved=false
   const c=canvas()
   if(scale<=1||e.pointerType==='touch'||e.button!==0||!c.contains(e.target))return
   drag={x:e.clientX,y:e.clientY,left:c.scrollLeft,top:c.scrollTop,id:e.pointerId}
  })
  maps.addEventListener('pointermove',e=>{
   if(!drag||e.pointerId!==drag.id)return
   const dx=e.clientX-drag.x,dy=e.clientY-drag.y
   if(!moved&&Math.hypot(dx,dy)<5)return
   const c=canvas()
   if(!moved){moved=true;c.setPointerCapture(drag.id)}
   c.scrollLeft=drag.left-dx;c.scrollTop=drag.top-dy
  })
  for(const name of ['pointerup','pointercancel'])window.addEventListener(name,()=>{drag=null})
  window.addEventListener('resize',resize)
  window.addEventListener('afterprint',resize)
  window.addEventListener('keydown',e=>{
   if(e.key!=='Escape'||dialog.open||root.hidden)return
   if(expanded)fullscreen(false)
   else if(activeNode!==null||menu.value)clear()
   else zoom(1)
  })
  show(0)
 }
 if(directory)directory.onchange=()=>{if(directory.value)jump('rb-topic-'+directory.value)}
 root.addEventListener('click',e=>{
  const a=e.target.closest('a,button')
  if(!a)return
  if(a.dataset.page)choose(a.dataset.page)
  if(a.dataset.fact)openRecord('facts',a.dataset.fact)
  if(a.dataset.expected)openRecord('expectations',a.dataset.expected)
  if(a.hash&&a.hash===location.hash){e.preventDefault();directOpen()}
 })
 $('return-book').onclick=()=>jump('rb-start')
 return {technical,jump,flow}
}
