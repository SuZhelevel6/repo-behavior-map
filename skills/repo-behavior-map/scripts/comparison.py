"""The comparison is a per-command opt-in, never inferred from available documents."""
from sources import need, snapshot

SECTIONS = ('units', 'units_review', 'expectations', 'checks', 'reverse')


def for_reader(state, compare):
    """Keep prior audit work private but make a normal export portable without its original PRD."""
    if compare or not state['docs']:
        return state
    result = dict(state, docs={}, local=dict(state['local'], documents={}))
    for key in SECTIONS:
        result[key] = {}
    meta = result['meta'] = dict(state['meta'])
    meta['snapshot'] = snapshot(meta, state['files'], {})
    for key in ('retired', 'stale'):
        result[key] = {i: v for i, v in state[key].items() if i.partition('/')[0] not in SECTIONS}
    result['changes'] = {k: v for k, v in state['changes'].items() if k != 'units'}
    # Notes written in comparison mode may quote the original even on a shared fact.
    result['notes'] = [n for n in state['notes'] if n['snapshot'] == meta['snapshot']]
    return result


def guard(packet, state, compare):
    if compare or not isinstance(packet, dict):
        return
    need(not any(packet.get(k) for k in (*SECTIONS, 'documents')) and not any(
        isinstance(entry, dict) and entry.get('kind') in SECTIONS
        for entry in (packet.get('retire') or [])), '原稿核对需要本次明确指定 --compare')
    for note in packet.get('notes') or []:
        if isinstance(note, dict):
            need(not any(note.get('target') in state[k] for k in ('expectations', 'checks')),
                 '请在 --compare 模式下批注原稿核对记录')
