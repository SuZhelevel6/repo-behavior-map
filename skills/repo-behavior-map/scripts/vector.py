"""Offline SVG. All coordinates and attributes except escaped titles are generated here."""
from html import escape
from layout import arrange


def aria(text):
    return escape(text).replace('\n', '&#10;').replace('\r', '&#13;').replace('\t', '&#9;')


# Arrow, fill, type, border. Endings are classified by the author, never by word matching.
INK = {
    'start': ('#193652', '#193652', '#ffffff', '#193652'),
    'main': ('#305fc1', '#edf4ff', '#143f85', '#8ab0ef'),
    'alt': ('#007664', '#e6f6f0', '#05594d', '#66b6a4'),
    'wait': ('#6749aa', '#f3effe', '#513394', '#ae9ddc'),
    'stop': ('#aa4925', '#fff3eb', '#873416', '#e09b7b'),
    'success': ('#087461', '#087461', '#ffffff', '#087461'),
    'unknown': ('#835715', '#fff6da', '#704508', '#bc8a36'),
}


def path(points):
    """Remove coincident/collinear turns and round orthogonal bends."""
    poly = []
    for x, y in points:
        p = round(x, 1), round(y, 1)
        if poly and p == poly[-1]:
            continue
        if len(poly) > 1 and any(poly[-2][i] == poly[-1][i] == p[i] for i in (0, 1)):
            poly.pop()
        poly.append(p)
    d = ['M%g %g' % poly[0]]
    for a, b, c in zip(poly, poly[1:], poly[2:]):
        x, y = b
        prev = abs(a[0]-x) + abs(a[1]-y)
        post = abs(c[0]-x) + abs(c[1]-y)
        r = min(7, prev/2, post/2)
        d.append('L%g %gQ%g %g %g %g' % (
            x + (a[0]-x)*r/prev, y + (a[1]-y)*r/prev, x, y,
            x + (c[0]-x)*r/post, y + (c[1]-y)*r/post))
    d.append('L%g %g' % poly[-1])
    return ''.join(d)


def words(x, y, lines, color, size):
    start = y - (len(lines)-1) * (size+5)/2 + .35*size
    return ''.join(f'<text x="{x:g}" y="{start + n*(size+5):g}" text-anchor="middle" '
                   f'font-size="{size}" font-weight="600" fill="{color}">{escape(t)}</text>'
                   for n, t in enumerate(lines))


def diagram_svg(graph, prefix, compact=False, standalone=False):
    box = arrange(graph, compact)
    width, height = box['width'], box['height']
    shape = 'compact' if compact else 'wide'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" class="rb-graph {shape}" '
             f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
             'font-family="PingFang SC,Microsoft YaHei,system-ui,sans-serif" '
             f'role="group" aria-label="{aria(graph["title"])}">',
             f'<title>{escape(graph["title"])}</title>', '<defs>']
    for name, (line, _, _, _) in INK.items():
        parts.append(f'<marker id="{prefix}-{name}" markerWidth="10" markerHeight="10" refX="9.4" '
                     'refY="5" orient="auto" markerUnits="userSpaceOnUse">'
                     f'<path d="M0 0L10 5 0 10 2 5Z" fill="{line}"/></marker>')
    parts += ['</defs>', '<rect width="100%" height="100%" fill="#fff"/>', '<g transform="translate(18 0)">']
    labels = []
    button = '' if standalone else ' role="button" tabindex="0"'
    for i, (points, (x, y, w, h, lines)) in enumerate(box['lines'], 1):
        e = graph['edges'][i-1]
        tone = e['tone']
        line = INK[tone][0]
        dash = ' stroke-dasharray="6 4"' if e['uncertain'] else ''
        d = path(points)
        parts.append(f'<path class="rb-under" data-step="{i}" d="{d}" stroke="white" stroke-width="5.6" fill="none"/>')
        parts.append(f'<path class="rb-link" data-step="{i}" stroke="{line}" '
                     f'fill="none" stroke-width="2.35" d="{d}" '
                     f'marker-end="url(#{prefix}-{tone})"{dash}/>')
        # A second arrow on a long return/gutter makes the travel direction visible
        # without placing a label on top of another branch.
        for (ax,ay),(bx,by) in zip(points,points[1:]):
            if ax==bx and ay-by>180 and abs(ax-x)>w/2+8:
                mid=(ay+by)/2
                parts.append(f'<path class="rb-direction" data-step="{i}" fill="{line}" '
                             f'd="M{ax:g} {mid-6:g}l-4.5 10 4.5-2 4.5 2Z"/>')
        labels.append(f'<g class="rb-tag" data-step="{i}"{button} aria-label="{aria(e["label"])}">'
                      f'<title>{escape(e["label"])}</title>'
                      f'<rect x="{x-w/2:g}" y="{y-h/2:g}" width="{w:g}" height="{h:g}" rx="5" fill="#fff"/>'
                      f'{words(x, y, lines, line, 16)}</g>')
    parts.extend(labels)
    for i, (x, y, w, h, lines) in enumerate(box['nodes']):
        n = graph['nodes'][i]
        _, fill, color, stroke = INK[n['tone']]
        shape = n['shape']
        x1, x2, y1, y2 = x-w/2, x+w/2, y-h/2, y+h/2
        parts.append(f'<g class="rb-node" data-state="{i}"{button} aria-label="{aria(n["text"])}">'
                     f'<title>{escape(n["text"])}</title>')
        attrs = f'fill="{fill}" stroke="{stroke}" stroke-width="1.8"'
        if shape == 'gate':
            parts.append(f'<path d="M{x1+16:g} {y1:g}H{x2-16:g}L{x2:g} {y:g}L{x2-16:g} {y2:g}'
                         f'H{x1+16:g}L{x1:g} {y:g}Z" {attrs}/>')
        else:
            radius = h/2 if shape == 'end' or i == 0 else 9
            parts.append(f'<rect x="{x1:g}" y="{y1:g}" width="{w:g}" height="{h:g}" rx="{radius:g}" {attrs}/>')
        parts.append(words(x, y, lines, color, 18) + '</g>')
    return ''.join(parts) + '</g></svg>'
