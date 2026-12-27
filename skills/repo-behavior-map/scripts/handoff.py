"""Rebuild a new local workspace from a portable export, only against matching source inputs."""
from model import (obj, arr, text, need, ident, apply_patch, public_data, MAIN, KIND, VERSION)
import re

def restore(s,original):
    need(s['seq']==1 and not any(s[k] for k in KIND),'恢复必须使用刚初始化的空工作目录')
    need(obj(original,'可移交报告').get('version')==VERSION,'分析报告格式版本不匹配')
    old=obj(original.get('meta'),'报告元信息')
    for k in ('scope','topic','variant','snapshot'):
        need(old.get(k)==s['meta'][k],f'恢复时 {k} 不一致，请确认来源、主题、变体和文件内容')
    need(not original.get('stale'),'请先在原工作区处理过期记录，再移交')
    need(original.get('units')==list(s['units'].values()),'原文及位置与当前副本不一致')
    packet={'memo':'从同一输入快照恢复记录','snapshot':old['snapshot']}
    expected={}
    for k in KIND:
        packet[k]=[]
        for r in arr(original.get(k),k):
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
        need(s[k][i]['evidence'][n]['hash']==h,'恢复的证据片段摘要不一致：'+i)
    for note in arr(original.get('notes',[]),'notes'):
        obj(note,'审核意见','target text author seq snapshot')
        for k in ['target','text','author','snapshot']:text(note.get(k),'notes.'+k)
        need(type(note.get('seq'))==int and note['seq']>0,'审核批次序号无效')
        need(re.fullmatch('[a-f0-9]{64}',note['snapshot']),'审核记录快照无效')
        s['notes'].append(note)
    d=public_data(s)
    for k in ('decisions','classifications','progress'):
        need(d[k]==original.get(k),'恢复结果与原报告不符：'+k)
    packet['notes']=s['notes']
    return memo,events,packet
