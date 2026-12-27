"""Build a reader's view from evidence IDs. No inferred transitions or product-specific templates."""
from collections import Counter, defaultdict


def feature(fact):
    parts = [part.strip() for part in fact['feature'].split('/') if part.strip()]
    return parts or [fact['feature']]


def heading(title, fallback):
    # Preserve old questions in the source record without making them the contents page.
    return fallback if title.rstrip().endswith(('?', '？')) else title


def sentence(fact):
    when, action, result = [fact[k].rstrip('。！？!?') for k in ('when', 'action', 'outcome')]
    return when + '，' + action + ('。' + result if action != result else '') + '。'


def chapter_view(chapter, facts):
    """Group rules by control, including any facts not summarized by the author."""
    groups, seen, by_group, points = [], set(), {}, {}
    title = heading(chapter['title'], feature(facts[chapter['facts'][0]])[0])
    def point(ids, item=None):
        fact = facts[ids[0]]
        path = feature(fact)
        page = ' / '.join(path[:-1]) or path[0]
        control = path[-1] if len(path) > 1 else fact['event']
        if item:
            page = item.get('page', page)
            control = heading(item['title'], control)
        key = (page, control)
        if key not in by_group:
            by_group[key] = dict(page=page, title=control, points=[])
            groups.append(by_group[key])
        kind = item.get('kind', '') if item else (fact['event'] if control != fact['event'] else '')
        rule = item['rule'] if item else sentence(fact)
        uncertain = any(facts[i]['status'] == '待核实' for i in ids)
        signature = (key, kind, rule, uncertain)
        if signature not in points:
            points[signature] = dict(kind=kind, rule=rule, ids=[], uncertain=uncertain)
            by_group[key]['points'].append(points[signature])
        linked = points[signature]['ids']
        linked.extend(k for k in ids if k not in linked)
        seen.update(ids)

    if chapter['custom_rows']:
        for row in chapter['rows']:
            point(row['ids'], row)
    for key in chapter['facts']:
        if key not in seen:
            point([key])
    return dict(id=chapter['id'], title=title, groups=groups,
                intro=chapter['intro'] if chapter['edited'] else '', flows=chapter['flows'])


def diagram(flow, facts, nonproduction=()):
    """Node identity is local to a task. Distinct edges remain addressable even with shared facts."""
    states = {flow['start']: 0}
    outgoing = Counter(e['from'] for e in flow['edges'])
    incoming = defaultdict(set)
    edges, choices = [], []
    sibling_labels = Counter()
    for entry in flow['edges']:
        for name in (entry['from'], entry['to']):
            states.setdefault(name, len(states))
        fact = facts[entry['via']]
        label = entry.get('label')
        if not label:
            label = fact['when'] if outgoing[entry['from']] > 1 else fact['event']
        sibling_labels[entry['from'], label] += 1
        tone = entry.get('tone', 'main')
        uncertain = fact['status'] == '待核实' or entry['via'] in nonproduction
        if uncertain:
            tone = 'unknown'
        incoming[entry['to']].add(tone)
        edges.append(dict(source=states[entry['from']], target=states[entry['to']],
                          via=entry['via'], label=label, tone=tone, uncertain=uncertain,
                          warning='仅非生产依据' if entry['via'] in nonproduction else '待核实' if uncertain else ''))
    for i, (raw, e) in enumerate(zip(flow['edges'], edges), 1):
        if outgoing[raw['from']] > 1:
            if sibling_labels[raw['from'], e['label']] > 1:
                fact = facts[e['via']]
                # Legacy records often share an event. Keep the actual discriminating condition.
                other = fact['when'] if e['label'] != fact['when'] else fact['event']
                if other != e['label']:
                    e['label'] += ' · ' + other
            choices.append(dict(edge=i, title=raw['from'] + ' · ' + e['label']))
    nodes = []
    for name, i in states.items():
        colors = incoming[name]
        tone = next(iter(colors)) if len(colors) == 1 else 'main'
        shape = 'end' if not outgoing[name] else 'gate' if outgoing[name] > 1 else 'step'
        nodes.append(dict(text=name, shape=shape, tone=tone if i else 'start'))
    routes = []
    for route in flow.get('routes', []):
        uncertain = any(edges[n - 1]['uncertain'] for n in route['steps'])
        routes.append(dict(route, uncertain=uncertain))
    first = facts[flow['edges'][0]['via']]
    return dict(id=flow['id'], title=heading(flow['title'], first['feature']),
                primary=flow.get('primary', False), nodes=nodes, edges=edges,
                routes=routes, choices=choices)


def branch_review(s):
    """Candidate checks for the agent. Matching words never add an edge to the diagram."""
    from model import current
    from paths import is_source
    peers = defaultdict(list)
    for key, fact in s['facts'].items():
        if current(s, 'facts', key):
            peers[fact['feature'], fact['event']].append(key)
    # Match a shared fact ID, not the spelling of states in different flows.
    # This catches a branch that disappeared from an overview when step names changed.
    groups, forks, continuations = {}, defaultdict(set), defaultdict(set)
    for key, flow in s['flows'].items():
        if not current(s, 'flows', key):
            continue
        by_state = defaultdict(list)
        for e in flow['edges']:
            by_state[e['from']].append(e)
        groups[key] = by_state
        for e in flow['edges']:
            forks[e['via']].update(q['via'] for q in by_state[e['from']])
            continuations[e['via']].update(q['via'] for q in by_state.get(e['to'], ()))

    for key, by_state in groups.items():
        for state, edges in by_state.items():
            here = {e['via'] for e in edges}
            candidates, labels, unconfirmed, next_facts = set(), [], [], set()
            for e in edges:
                f = s['facts'][e['via']]
                candidates.update(peers[f['feature'], f['event']])
                candidates.update(forks[e['via']])
                actual = {q['via'] for q in by_state.get(e['to'], ())}
                next_facts.update(continuations[e['via']] - actual)
                labels.append(e.get('label', f['when']))
                if f['status'] == '待核实' or not is_source(s, f):
                    unconfirmed.append(e['via'])
            extra = sorted(candidates - here)
            if len(edges) > 1 or extra or next_facts or unconfirmed:
                yield dict(flow=key, state=state, alternatives=labels,
                           destinations=[e['to'] for e in edges],
                           check_labels=len(set(labels)) != len(labels),
                           other_facts=extra, other_next=sorted(next_facts),
                           check_evidence=unconfirmed)


def compose(s, d, chapters, flow_map, ranked):
    facts = {f['id']: f for f in d['facts']}
    from paths import is_source
    nonproduction = {k for k, f in facts.items() if f['evidence'] and not is_source(s, f)}
    priority = [k for k, f in flow_map.items() if f.get('primary')]
    order = priority + [k for k in ranked if k not in priority]
    return dict(features=[chapter_view(c, facts) for c in chapters],
                diagrams=[diagram(flow_map[i], facts, nonproduction) for i in order],
                branches=list(branch_review(s)))
