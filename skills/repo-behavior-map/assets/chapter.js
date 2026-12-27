function routeRow(el,id,l,sub){
 const b=btn(el,'',()=>openFlow(id),'routeRow')
 make(b,'span',id,'id')
 const t=row(b,'');make(t,'b',l);make(t,'small',sub)
 make(b,'span','→','arr')
 return b
}
