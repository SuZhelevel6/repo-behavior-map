function routeRow(el,id,l,sub){
 const b=btn(el,'',()=>openFlow(id),'routeRow')
 make(b,'span',id,'id')
 const t=row(b,'');make(t,'b',l);make(t,'small',sub)
 make(b,'span','→','arr')
 return b
}
function guideChapter(opts){
 if(!chapters.length){para(stage,'未发现当前可用的行为记录。请在底稿中完成取证并重新生成。','soft');return}
 const number=c=>String(chapters.indexOf(c)+1).padStart(2,'0')
 const split=row(stage,'booksplit')
 const menu=make(split,'aside',null,'bookmenu')
 make(menu,'div',chapters.length+' 章　/　选择功能','kicker')
 const side=row(menu,'topicIndex')
 const view=row(split,'chapter')
 const menuItems=[]
 const select=dropdown(menu,'选择需求章节',chapters.map(c=>[c.id,number(c)+'　'+c.title]),opts.chapter||chapters[0].id,v=>draw(v))
 for(const c of chapters){
  const item=btn(side,'',()=>draw(c.id))
  make(item,'small',number(c));make(item,'span',c.title);menuItems.push([c.id,item])
 }
 function draw(id){
  const c=chapters.find(x=>x.id===id)||chapters[0]
  select.value=c.id
  for(const [k,el] of menuItems)el.setAttribute('aria-pressed',String(k===c.id))
  view.replaceChildren()
  const group=labelBlock(view,'CHAPTER '+number(c)+'　  /　  '+c.facts.length+' 条细分行为',c.title,c.intro)
  para(group,c.focus,'keyline')
  const jump=row(view,'jump-set')
  flowChoices(view,jump,c.flows)
  if(c.other_flows.length){
    const more=fold(view,'其他功能复用本章行为的路径　'+c.other_flows.length)
    flowChoices(more,row(more,'jump-set'),c.other_flows)
  }
  for(const item of c.rows){
   const lane=row(view,'rule')
   make(lane,'h3',item.title)
   const txt=row(lane,'')
   para(txt,item.rule);if(item.ids.some(k=>fState(get('facts',k))==='待核实'))badge(txt,'待核实')
   const rc=row(txt,'keys')
   for(const i of item.ids)idButton(rc,i).title=get('facts',i).event
  }
  const footer=row(view,'soft')
  make(footer,'b','走查建议')
  para(footer,c.walk)
  for(const g of c.gaps.filter(k=>issueById.has(k)))issueButton(footer,g,g+' · '+gaps.find(x=>x.id===g).title+' ↗','issue-short')
  const foldout=fold(view,'本章全部行为与证据　'+c.facts.length+' 条')
  filterList(foldout,c.facts.map(k=>get('facts',k)).map(r=>({r,status:fState(r)})),z=>JSON.stringify(z.r),(el,{r,status})=>statusRow(el,r.event+'　·　'+r.when,r.action+' → '+r.outcome,r.id,hasDocs?[status,rev(r.id)]:[status],()=>openRecord('facts',r.id)))
  const next=row(view,'between')
  const n=chapters.indexOf(c)
  if(n>0)btn(next,'← 上一章',()=>draw(chapters[n-1].id))
  if(n<chapters.length-1)btn(next,'下一章　'+chapters[n+1].title+' →',()=>draw(chapters[n+1].id))
  if(n===chapters.length-1)btn(next,'查看遗漏与复核　→',()=>choose('risks'))
  if(view.isConnected&&stage.getBoundingClientRect().top<0)stage.scrollIntoView({block:'start'})
 }
 draw(opts.chapter||chapters[0].id)
}

