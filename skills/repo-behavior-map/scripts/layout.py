"""Deterministic layered drawing for a single evidence-backed user task.

Break cycles for ranking only. Every input edge, including retries, self-loops,
parallel alternatives and long bypasses, has a separate visible route.
"""
from collections import defaultdict
from heapq import heappop, heappush
import unicodedata


def units(text):
    """Conservative text measurement in ems, also for unspaced CJK and identifiers."""
    def size(c):
        if unicodedata.combining(c):
            return 0
        if unicodedata.east_asian_width(c) in 'WF' or ord(c) >= 0x2000:
            return 1.08
        if c in 'il:. /':
            return .5
        return .92 if c.isupper() or c in 'mw' else .72
    return sum(size(c) for c in text)


def wrap(text, limit):
    words = ' '.join(text.split())
    lines, line, length = [], '', 0
    for c in words:
        size = units(c)
        if line and length + size > limit and c not in '。，、；！？.,;:)]）':
            pos = line.rfind(' ')
            if pos > 0 and units(line[:pos]) >= limit * .55 and c != ' ':
                lines.append(line[:pos].strip())
                line = line[pos + 1:]
            else:
                lines.append(line.rstrip())
                line = ''
            length = units(line)
        if line or c != ' ':
            line += c
            length += size
    if line:
        lines.append(line.rstrip())
    # Balance the final two rows so ordinary short labels do not leave one orphan glyph.
    if len(lines)>1 and units(lines[-1])<limit*.3 and len(lines[-2])>3:
        prev=lines[-2]
        k=len(prev)-1
        while k>2 and units(prev[k:]+lines[-1])<limit*.48:
            k-=1
        if prev[k:].isascii() and ' ' in prev:
            k=prev.rfind(' ')+1
        if not prev[k:].isascii() or prev[k-1:k]==' ':
            lines[-2:]=[prev[:k].strip(),(prev[k:]+lines[-1]).strip()]
    return lines


def ranks(graph, width):
    """Longest forward path with a width budget. No recursion on large projects."""
    edges = graph['edges']
    count = len(graph['nodes'])
    after = defaultdict(list)
    for i, e in enumerate(edges):
        after[e['source']].append(i)
    back, visiting, visited = set(), {0}, {0}
    stack = [(0, iter(after[0]))]
    while stack:
        u, children = stack[-1]
        i = next(children, None)
        if i is None:
            stack.pop()
            visiting.remove(u)
            continue
        v = edges[i]['target']
        if v in visiting:
            back.add(i)
        elif v not in visited:
            visiting.add(v)
            visited.add(v)
            stack.append((v, iter(after[v])))
    indegree = [0] * count
    for i, e in enumerate(edges):
        if i not in back:
            indegree[e['target']] += 1
    rank, sizes = [0] * count, defaultdict(int)
    ready = [(0, 0)]
    while ready:
        level, u = heappop(ready)
        while sizes[level] >= width:
            level += 1
        rank[u] = level
        sizes[level] += 1
        for i in after[u]:
            if i in back:
                continue
            v = edges[i]['target']
            rank[v] = max(rank[v], level + 1)
            indegree[v] -= 1
            if indegree[v] == 0:
                heappush(ready, (rank[v], v))
    return rank, back


def _arrange(rows, widths, before, after, gap):
    """Minimize exchanges, then pull nodes towards the centre of their neighbours."""
    def neighbour_mean(item, links, positions):
        ns = links[item]
        return sum(positions[v] for v in ns) / len(ns) if ns else positions[item]

    order = {k: i for row in rows for i, k in enumerate(row)}
    for _ in range(3):
        for sequence, links in ((rows[1:], before), (rows[-2::-1], after)):
            for row in sequence:
                row.sort(key=lambda v: neighbour_mean(v, links, order))
                for i, k in enumerate(row):
                    order[k] = i

    span = max(sum(widths[k] + gap for k in row) - gap for row in rows)
    coords = {}

    def distribute(row, desired):
        # Bounded isotonic regression with intervals for differently sized boxes.
        left = 0
        offsets, blocks = [], []
        for k, want in zip(row, desired):
            half = widths[k] / 2
            offsets.append(left + half)
            blocks.append((want - offsets[-1], 1))
            while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
                y, b = blocks.pop()
                x, a = blocks.pop()
                blocks.append(((x * a + y * b) / (a + b), a + b))
            left += 2 * half + gap
        spare = span - left + gap
        move = [min(spare, max(0, x)) for x, n in blocks for _ in range(n)]
        for k, x, delta in zip(row, offsets, move):
            coords[k] = x + delta

    for row in rows:
        distribute(row, [span / 2] * len(row))
    for _ in range(3):
        for sequence, links in ((rows[-2::-1], after), (rows[1:], before)):
            for row in sequence:
                distribute(row, [neighbour_mean(k, links, coords) for k in row])
    return coords, span


def _tracks(spans):
    # Split stems of distinct families into separate tracks only when they overlap.
    lines, which = [], {}
    for family, xs in sorted(spans.items(), key=lambda pair: min(pair[1])):
        a, b = min(xs), max(xs)
        if b - a < .5:
            which[family] = 0
            continue
        channel = next((n for n, end in enumerate(lines) if end + 5 < a), len(lines))
        if channel == len(lines):
            lines.append(b)
        else:
            lines[channel] = b
        which[family] = channel
    return which, max(1, len(lines))


def arrange(graph, compact=False):
    nodes, edges = graph['nodes'], graph['edges']
    rank, back = ranks(graph, 2 if compact else 6)
    top = 2 * max(rank)
    rows = [[] for _ in range(top + 1)]
    titles, widths, heights = {}, {}, {}
    before, after = defaultdict(list), defaultdict(list)
    gap = 13 if compact else 25
    def place(key, level, label=None, state=False):
        rows[level].append(key)
        if label:
            chars = (8.6 if state else 8) if compact else (13 if state else 12)
            lines = wrap(label, chars)
            titles[key] = lines
            width = max(map(units, lines)) * (18 if state else 16)
            widths[key] = max(116 if state else 44, round(width) + (46 if state else 16))
            heights[key] = len(lines) * (24 if state else 21) + (23 if state else 7)
        else:
            widths[key], heights[key] = 10, 0

    for k, node in enumerate(nodes):
        place(k, rank[k] * 2, node['text'], True)

    paths, tags, outside = {}, {}, []
    outgoing = defaultdict(int)
    for i, e in enumerate(edges):
        u, v = e['source'], e['target']
        low, high = 2 * rank[u], 2 * rank[v]
        # Bound the number of dummy cells when a task contains very long jumps.
        if i in back or high - low > 96:
            outside.append(i)
            continue
        # Spread a wide fan-out vertically by putting later labels close to their targets.
        near_exit = outgoing[u] >= (2 if compact else 6)
        outgoing[u] += 1
        label_at = high - 1 if near_exit else low + 1
        chain = paths[i] = [u]
        for level in range(low + 1, high):
            key = (i, level)
            if level == label_at:
                tags[i] = key
                place(key, level, (e['warning'] + ' · ' if e['warning'] else '') + e['label'])
            else:
                place(key, level)
            chain.append(key)
        chain.append(v)
        for a, b in zip(chain, chain[1:]):
            after[a].append(b)
            before[b].append(a)
    x, span = _arrange(rows, widths, before, after, gap)
    # Reserve an outside return channel, shared only by disjoint vertical intervals.
    returning, leaving, lanes, side = defaultdict(list), defaultdict(list), [], {}
    for i in sorted(outside, key=lambda k: min(rank[edges[k]['target']], rank[edges[k]['source']])):
        e = edges[i]
        u, v = e['source'], e['target']
        left = min(rank[u], rank[v])
        n = next((j for j, (last, _) in enumerate(lanes) if last < left), len(lanes))
        if n == len(lanes):
            lanes.append((-1, 0))
        lines = wrap((e['warning'] + ' · ' if e['warning'] else '') + e['label'], 7 if compact else 11)
        w = max(60, round(16 * max(map(units, lines))) + 16)
        h = 21 * len(lines) + 7
        lanes[n] = max(rank[u], rank[v]), max(lanes[n][1], w)
        titles['side', i] = lines
        side[i] = n, w, h
        leaving[u].append(i)
        returning[v].append(i)

    lane_x = []
    for _, width in lanes:
        lane_x.append(span + gap + width / 2)
        span += width + gap
    y, stems, turn, incoming = {}, {}, {}, {}
    level_heights = [max(heights[v] for v in row) for row in rows]
    cursor = 22
    for level, row in enumerate(rows):
        headroom = [i for u in row for i in returning[u]]
        tailroom = [i for u in row for i in leaving[u]]
        for i in headroom:
            incoming[i] = cursor
            cursor += 15
        if headroom:
            cursor += 8
        height = level_heights[level]
        if level % 2 == 0:
            # A self-loop label can be taller than the state it returns to.
            height = max([height] + [side[i][2] + 8 for i in tailroom])
        for item in row:
            y[item] = cursor + height / 2
        cursor += height
        if tailroom:
            cursor += 12
        for i in tailroom:
            turn[i] = cursor
            cursor += 15
        if level == top:
            break
        families = defaultdict(list)
        for a in row:
            for b in after[a]:
                families[b if level % 2 else a].extend((x[a], x[b]))
        channel, count = _tracks(families)
        for a in row:
            for b in after[a]:
                stems[a, b] = cursor + 15 + 10 * channel[b if level % 2 else a]
        cursor += (30 if level % 2 else 26) + 10 * (count - 1)
    coords = [(x[i], y[i], widths[i], heights[i], titles[i]) for i in range(len(nodes))]
    lines = []
    for i, e in enumerate(edges):
        u, v = e['source'], e['target']
        y1, y2 = y[u] + heights[u] / 2, y[v] - heights[v] / 2
        if i in side:
            n, w, h = side[i]
            ox = lane_x[n]
            a, b = x[u] + widths[u] / 5, x[v] + widths[v] / 5
            coords_i = [(a,y1), (a,turn[i]), (ox,turn[i]), (ox,incoming[i]), (b,incoming[i]), (b,y2)]
            tag = (ox,(turn[i]+incoming[i])/2,w,h,titles['side',i])
        else:
            coords_i = [(x[u],y1)]
            for a, b in zip(paths[i], paths[i][1:]):
                sy = stems[a,b]
                coords_i.extend([(x[a],sy),(x[b],sy)])
            coords_i.append((x[v],y2))
            k = tags[i]
            tag = x[k],y[k],widths[k],heights[k],titles[k]
        lines.append((coords_i, tag))
    plan = dict(width=round(span + 36), height=round(cursor + 22), nodes=coords, lines=lines)
    return plan if compact else landscape(plan)


def landscape(plan):
    """Fold a tall chart into connected columns at sparse cuts, without splitting a box.

    The states in every column still read top down. An edge crossing a cut is
    carried round the bottom, up its own gutter and down into the next column.
    Preserving horizontal order at both ends keeps parallel channels nested.
    """
    from bisect import bisect_left, bisect_right
    from math import sqrt
    w, h = plan['width'], plan['height']
    if h < 590 or h < 1.15 * w:
        return plan
    boxes = plan['nodes'] + [tag for _,tag in plan['lines']]
    banned = [(y-b/2-4,y+b/2+4) for x,y,a,b,t in boxes]
    vertical, horizontal = [], []
    for points, _ in plan['lines']:
        for (x,y),(u,v) in zip(points,points[1:]):
            if y == v:
                # Even a straight continuation has a vertex at this height.
                horizontal.append(y)
            else:
                vertical.append((min(y,v),max(y,v),x))
    banned.extend((y-4,y+4) for y in horizontal)
    candidates = []
    last = 0
    starts = sorted(a for a,b,x in vertical)
    ends = sorted(b for a,b,x in vertical)
    for a,b in sorted(banned):
        if a > last + .5:
            cut = (last+a)/2
            cost = bisect_left(starts,cut) - bisect_right(ends,cut)
            if 0 < cost <= 8:
                candidates.append((cut,cost))
        last = max(last,b)
    goal = min(8, max(2, round(sqrt(1.6*h/w))))
    cuts = []
    for k in range(1, goal):
        ideal = k*h/goal
        options = [(abs(p-ideal) + (count-1)*.095*h/goal,p)
                   for p,count in candidates if abs(p-ideal)<.32*h/goal]
        if options:
            cuts.append(min(options)[1])
    if not cuts:
        return plan
    margins = [0,*cuts,h]
    def col(y):
        return bisect_right(cuts, y)
    def channels(cut):
        return sorted({x for a,b,x in vertical if a < cut <= b})
    tracks = [channels(cut) for cut in cuts]
    room = 23 + max(map(len,tracks))*16
    # Compute actual extents: later columns need not reserve earlier return rails.
    extents = [[w,0] for _ in range(len(cuts)+1)]
    def include(i, a, b):
        bounds = extents[i]
        bounds[0] = min(bounds[0],a)
        bounds[1] = max(bounds[1],b)
    for x,y,a,b,t in boxes:
        include(col(y), x-a/2, x+a/2)
    for points,_ in plan['lines']:
        for x,y in points:
            include(col(y), x, x)
    for i, lane in enumerate(tracks):
        include(i, min(lane), max(lane))
        include(i+1, min(lane), max(lane))
    offsets, cursor = [], 0
    for i, (a,b) in enumerate(extents):
        offsets.append(cursor-a)
        cursor += b-a
        if i < len(tracks):
            cursor += 74 + (len(tracks[i])-1)*18
    def move(box):
        x,y,a,b,t = box
        i = col(y)
        return (x+offsets[i], y-margins[i]+room, a,b,t)
    def via(i,x):
        lane = tracks[i]
        depth = len(lane)-1-lane.index(x)
        high = room-17-16*lane.index(x)
        low = room+margins[i+1]-margins[i]+17+16*depth
        side = offsets[i]+extents[i][1]+37+18*depth
        return [(x+offsets[i],low),(side,low),(side,high),(x+offsets[i+1],high)]
    lines = []
    for path, label in plan['lines']:
        coords = []
        for n,(x,y) in enumerate(path):
            a = col(y)
            coords.append((x+offsets[a],y+room-margins[a]))
            if n == len(path)-1:
                break
            b = col(path[n+1][1])
            for i in range(a,b):
                coords.extend(via(i,x))
            for i in range(a-1,b-1,-1):
                coords.extend(reversed(via(i,x)))
        lines.append((coords,move(label)))
    height = max(b-a for a,b in zip(margins,margins[1:])) + 2*room
    # Discard folds that would reduce the useful scale on a laptop.
    if max(cursor/1.65,height) >= max(w/1.65,h):
        return plan
    return dict(width=round(cursor+36),height=round(height),
                nodes=list(map(move,plan['nodes'])),lines=lines)
