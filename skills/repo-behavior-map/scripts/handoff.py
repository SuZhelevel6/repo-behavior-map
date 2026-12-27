"""Rebuild a new local workspace from a portable export, only against matching source inputs."""
from model import (obj, arr, text, need, ident, apply_patch, public_data, MAIN, KIND, VERSION)
import re

def restore(s,original):
    need(s['seq']==1 and not any(s[k] for k in KIND),'恢复必须使用刚初始化的空工作目录')
    need(obj(original,'可移交报告').get('version') in (VERSION,'0.5.0','0.4.0'),'分析报告格式版本不匹配')
    old_edition=original['version']=='0.4.0'
    old=obj(original.get('meta'),'报告元信息')
    for k in ('scope','topic','variant','snapshot'):
        need(old.get(k)==s['meta'][k],f'恢复时 {k} 不一致，请确认来源、主题、变体和文件内容')
    need(not original.get('stale'),'请先在原工作区处理过期记录，再移交')
    need(original.get('units')==list(s['units'].values()),'原文及位置与当前副本不一致')
    packet={'memo':'从同一输入快照恢复记录','snapshot':old['snapshot']}
    expected={}
    for k in KIND:
        packet[k]=[]
        for r in arr(original.get(k,[]),k):
            obj(r,k)
            if k=='files_review' and r.get('label')=='待归类':continue
            if k in ('facts','checks'):
                for j,e in enumerate(arr(r.get('evidence'),k+'.evidence')):
                    obj(e,'evidence')
                    expected[(k,r['id'],j)]=e.pop('hash')
            packet[k].append(r)
    for key,reason in obj(original.get('retired',{}),'retired').items():
        kind,sep,idx=key.partition('/')
        need(sep and kind in MAIN,'非法归档编号')
        ident(idx,'归档');s['retired'][key]=text(reason,'归档说明')
    if any(packet[k] for k in KIND):
        memo,events=apply_patch(s,packet)
    else:
        memo,events=packet['memo'],['移交元信息']
    for (k,i,n),h in expected.items():
        from sources import legacy_digest
        e=s[k][i]['evidence'][n]
        need(e['hash']==h or (old_edition and legacy_digest(s,e)==h),'恢复的证据片段摘要不一致：'+i)
    for note in arr(original.get('notes',[]),'notes'):
        obj(note,'审核意见','target text author seq snapshot')
        for k in ['target','text','author','snapshot']:text(note.get(k),'notes.'+k)
        need(type(note.get('seq'))==int and note['seq']>0,'审核批次序号无效')
        need(re.fullmatch('[a-f0-9]{64}',note['snapshot']),'审核记录快照无效')
        s['notes'].append(note)
    d=public_data(s)
    for k in ('decisions','classifications'):
        need(d[k]==original.get(k),'恢复结果与原报告不符：'+k)
    if old_edition:
        for k in ('files','facts','units','reverse','expectations','checks','flows','gaps','stale'):
            need(d['progress'][k]==original.get('progress',{}).get(k),'旧报告进度与恢复结果不符：'+k)
    else:
        for k in ('progress','reachability','module_map','index'):
            need(d[k]==original.get(k),'恢复结果与原报告不符：'+k)
    packet['notes']=s['notes']
    return memo,events,packet

def supplements(s,dirname):
    """Convert the optional v0.4 human-edited data records into native v0.5 inputs."""
    from workspace import from_file
    from sources import no_link_dirs
    from pathlib import Path
    folder=no_link_dirs(dirname)
    root=Path(s['local']['root'])
    need(s['meta']['scope']=='.' and root not in folder.parents and root!=folder,'旧增补需来自同版整仓交付目录，不可从源码树导入')
    need(folder.is_dir(),'找不到旧增补目录')
    def read(key):
        file=folder/(key+'.json')
        if not file.exists():return []
        return arr(from_file(file),key)
    pack={'base':s['seq'],'memo':'转入同快照的旧版导读、复核和旧编号映射'}
    chapters=[]
    for raw in read('chapters'):
        obj(raw,'chapters')
        chapters.append({k:raw[k] for k in ['id','title','intro','focus','rows','facts','flows','gaps','walk'] if k in raw})
    if chapters:pack['chapters']=chapters
    issues=[]
    for row in read('gaps'):
        obj(row,'gaps')
        prior=s['gaps'].get(row['id'])
        need(prior and row['title'] in prior['text'] and row['note'] in prior['text'],'复核项与原始底稿不符，请核对同一数据版本')
        issues.append(dict(id=row['id'],text=row['note'],title=row['title'],category=row['category'],
                           priority=row['priority'],question=row['question'],test=row['test'],facts=row['facts'],
                           flows=[row['flow']] if row.get('flow') else []))
    if issues:pack['gaps']=issues
    lookup=[]
    for n,row in enumerate(read('crosswalk'),1):
        obj(row,'crosswalk')
        lookup.append(dict(id='History-'+str(n),sample=row['sample'],previous=row['id'],event=row['previous'],when=row['when'],targets=row['targets']))
    if lookup:pack['crosswalk']=lookup
    need(chapters or issues or lookup,'指定目录没有可迁移的 JSON 记录')
    return pack
