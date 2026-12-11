"""Build cocktail SVGs from glass templates + garnish templates.

Each cocktail = a copy of assets/svg/templates/glasses/<glass>/<glass>.svg with the drink colour,
froth, ice and garnish filled in. Garnish shapes are read from assets/svg/templates/garnishes/<name>.svg
(the inner <g id="<name>">), so the templates stay the single source of truth.

Usage:  python3 scripts/svg/build_cocktails.py [slug ...]     (no slug = build every cocktail defined below)
Rules:  assets/SVGSPEC.md sections 6-8.
"""
import math
import os
import random
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SVG = os.path.join(ROOT, 'assets', 'svg')
GARN = os.path.join(SVG, 'templates', 'garnishes')


# ------------------------------------------------------------------ helpers
def indent(s, n):
    return '\n'.join((' ' * n + l) if l.strip() else l for l in s.splitlines())


def fmt(v):
    return '%g' % round(v, 2)


def _inner_group(text, gid):
    """Return the inner markup of <g id="gid"> ... </g> (balanced). Comments are ignored."""
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    m = re.search(r'<g id="%s"[^>]*>' % re.escape(gid), text)
    if not m:
        raise KeyError(gid)
    depth, i = 1, m.end()
    for t in re.finditer(r'<g\b[^>]*?(/?)>|</g>', text[i:]):
        if t.group(0) == '</g>':
            depth -= 1
        elif not t.group(1):
            depth += 1
        if depth == 0:
            body = text[i:i + t.start()]
            lines = [l for l in body.splitlines() if l.strip()]
            pad = min(len(l) - len(l.lstrip()) for l in lines)
            return '\n'.join(l[pad:] for l in lines)
    raise ValueError('unbalanced group ' + gid)


_cache = {}


def garnish(name):
    if name not in _cache:
        _cache[name] = _inner_group(open(os.path.join(GARN, name + '.svg')).read(), name)
    return _cache[name]


def place(name, x, y, rot=0, sc=1, sx=None):
    t = f'translate({fmt(x)} {fmt(y)})'
    if rot:
        t += f' rotate({fmt(rot)})'
    if sx is not None:
        t += f' scale({fmt(sx)} {fmt(sc)})'
    elif sc != 1:
        t += f' scale({fmt(sc)})'
    return f'<g transform="{t}">\n{indent(garnish(name), 2)}\n</g>'


def cube(x, y, a, op):
    return (f'<g transform="translate({x} {y}) rotate({a}) scale(1.1)"><rect x="-8" y="-8" width="16" height="16" rx="3" '
            f'fill="#FFFFFF" fill-opacity="{op}" stroke="#9FC3D6" stroke-width="1.5"/>'
            f'<path d="M-5 -4 V2 M-5 -5 H1" stroke="#FFFFFF" stroke-width="1.6" stroke-linecap="round" opacity="0.9"/></g>')


def cubes(rows):
    """rows: list from TOP/back to BOTTOM/front of [(x, y, angle)]; opacity rises toward the front."""
    out, n = [], len(rows)
    for i, row in enumerate(rows):
        op = round(0.4 + 0.15 * i / max(n - 1, 1), 2)
        out += [cube(x, y, a, op) for x, y, a in row]
    return '\n'.join(out)


def chips(ref, x0, x1, y0, y1, step, seed):
    """Crushed ice: many <use> copies of a crushed-ice chip, overlapping, staggered rows."""
    r = random.Random(seed)
    out, y, row = [], y0, 0
    while y <= y1:
        x = x0 + (step / 2 if row % 2 else 0)
        while x <= x1:
            out.append(f'<use href="#{ref}" transform="translate({x + r.uniform(-1.8, 1.8):.1f} {y + r.uniform(-1.8, 1.8):.1f}) '
                       f'rotate({r.randint(0, 359)}) scale({r.uniform(0.95, 1.35):.2f})"/>')
            x += step
        y += step * 0.85
        row += 1
    return '\n'.join(out)


def bubbles(pts):
    return '<g id="bubbles" fill="none" stroke="#FFFFFF" stroke-width="0.8" opacity="0.75">' + ''.join(
        f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in pts) + '</g>'


def rim_crust(width, band, edge, crystal, seed=3):
    """Salt / sugar crust on the outside top of a glass rim. Origin = rim centre."""
    r = random.Random(seed)
    w = width / 2
    n = int(width / 2.2)
    pts = ' '.join(f'L{w - i * width / n:.1f} {r.uniform(3.4, 5.6):.1f}' for i in range(n + 1))
    crys = []
    for _ in range(int(width * 1.2)):
        x, y, sz = r.uniform(-w, w), r.uniform(-1.2, 4), r.uniform(1.0, 1.7)
        crys.append(f'<rect x="{x - sz / 2:.1f}" y="{y - sz / 2:.1f}" width="{sz:.1f}" height="{sz:.1f}" transform="rotate({r.randint(0, 89)} {x:.1f} {y:.1f})"/>')
    drops = []
    for _ in range(int(width / 4)):
        x, y, sz = r.uniform(-w, w), r.uniform(5.5, 8), r.uniform(0.7, 1.1)
        drops.append(f'<rect x="{x - sz / 2:.1f}" y="{y - sz / 2:.1f}" width="{sz:.1f}" height="{sz:.1f}"/>')
    return (f'<path d="M{-w - 0.5:g} -1.6 H{w + 0.5:g} {pts} Z" fill="{band}" stroke="{edge}" stroke-width="0.9" stroke-linejoin="round"/>\n'
            f'<g fill="{crystal}" stroke="{edge}" stroke-width="0.45">{"".join(crys)}</g>\n'
            f'<g fill="{crystal}" stroke="{edge}" stroke-width="0.45">{"".join(drops)}</g>')


def write_garnish_template(name, title, note, body, cx=64, cy=64, sc=3):
    open(os.path.join(GARN, name + '.svg'), 'w').write(f'''<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128" role="img" aria-label="{title}">
  <title>{title}</title>
  <!-- GARNISH TEMPLATE: {note}
       Copy the inner <g id="{name}"> into a cocktail and place it with transform="translate(x y) [rotate(a)] [scale(s)]".
       See assets/SVGSPEC.md section 6. -->
  <g transform="translate({cx} {cy}) scale({sc})">
    <g id="{name}">
{indent(body, 6)}
    </g>
  </g>
</svg>
''')
    _cache.pop(name, None)


# ------------------------------------------------------------------ builder
def build(slug, name, glass, comment, liquid, y=None, froth=None, layers='', ice='', in_glass='', veil=False,
          above_rim='', rim='', front='', defs=''):
    """
    liquid     drink colour; y = liquid level (default: template level). Liquid bottom stays at the template's inner bottom.
    froth      (colour, height) band on top of the liquid, drawn over the ice.
    layers     extra markup inside the glass clip right after #liquid (layers, bubbles, textures).
    ice        markup for #ice (inside the glass clip).
    in_glass   garnish inside the glass clip (submerged parts get a veil if veil=True).
    above_rim  markup before the rim garnish and #glass-outline (ice mounds, frozen domes...).
    rim        garnish slit onto the rim: drawn before #glass-outline so the rim cuts it.
    front      garnish drawn on top of everything (zests draped over the rim, salt/sugar rims, toppings).
    defs       extra <defs> content (chips, extra clipPaths).
    """
    s = open(os.path.join(SVG, 'templates', 'glasses', glass, glass + '.svg')).read()
    gname = re.search(r'<title>(.*?)</title>', s).group(1)
    s = s.replace(f'aria-label="{gname}"', f'aria-label="{name}"').replace(f'<title>{gname}</title>', f'<title>{name}</title>')
    s = re.sub(r'<!-- GLASS TEMPLATE.*?-->', f'<!-- {comment} -->', s, flags=re.S)
    s = s.replace(f'{glass}-clip', f'{slug}-clip')
    if defs:
        s = s.replace('  </defs>', indent(defs, 4) + '\n  </defs>', 1)
    m = re.search(r'<rect id="liquid" x="0" y="([\d.]+)" width="128" height="([\d.]+)" fill="#F2C14E"/>', s)
    y0, h0 = float(m.group(1)), float(m.group(2))
    bottom = y0 + h0
    ly = y0 if y is None else y
    s = s.replace(m.group(0), f'<rect id="liquid" x="0" y="{fmt(ly)}" width="128" height="{fmt(bottom - ly)}" fill="{liquid}"/>')
    s = re.sub(r'<rect id="liquid-surface" x="0" y="[\d.]+"', f'<rect id="liquid-surface" x="0" y="{fmt(ly)}"', s)
    inner = ''
    if layers:
        inner += '\n' + indent(layers, 4)
    inner += '\n    <g id="ice">' + ('\n' + indent(ice, 6) + '\n    ' if ice else '') + '</g>'
    if froth:
        col, h = froth
        inner += f'\n    <rect id="foam" x="0" y="{fmt(ly)}" width="128" height="{fmt(h)}" fill="{col}"/>'
    if in_glass:
        inner += '\n    <g id="garnish-in-glass">\n' + indent(in_glass, 6) + '\n    </g>'
    if veil:
        inner += f'\n    <rect id="liquid-veil" x="0" y="{fmt(ly + 1)}" width="128" height="{fmt(bottom - ly - 1)}" fill="{liquid}" opacity="0.35"/>'
    s = s.replace('\n    <g id="ice"/>', inner)
    if above_rim:
        s = s.replace('  <path id="glass-outline"', indent(above_rim, 2) + '\n  <path id="glass-outline"', 1)
    if rim:
        s = s.replace('  <path id="glass-outline"', '  <g id="garnish-rim">\n' + indent(rim, 4) + '\n  </g>\n  <path id="glass-outline"', 1)
    if front:
        s = s.replace('  <g id="garnish"/>', '  <g id="garnish-front">\n' + indent(front, 4) + '\n  </g>')
    else:
        s = s.replace('  <g id="garnish"/>\n', '')
    s = re.sub(r'\n[ ]*\n', '\n', s)
    os.makedirs(os.path.join(SVG, 'cocktails', slug), exist_ok=True)
    open(os.path.join(SVG, 'cocktails', slug, slug + '.svg'), 'w').write(s)


# ------------------------------------------------------------------ new garnish templates
def make_templates():
    # sugar rim: same crust construction as salt-rim, warm white
    write_garnish_template(
        'sugar-rim', 'Sugar Rim',
        'sugar crust for a 48px-wide rim: warm cream band with an irregular lower edge, dense sparkling crystals with warm-brown edges; '
        'origin = rim centre. Scale x to the rim width; draw in front of #glass-outline.',
        rim_crust(48, '#F3EBDB', '#9C8460', '#FFFDF6', seed=5), sc=2.4)
    # blackberry: cluster of drupelets
    drupes = [(-1.6, -4.6), (1.6, -4.6), (-3, -2), (0, -2.2), (3, -2), (-3.2, 0.7), (-0.1, 0.5), (3, 0.7), (-2.6, 3.3), (0.4, 3.2), (3, 3.3), (-1.3, 5.8), (1.6, 5.8), (0.2, 8)]
    body = '<ellipse cx="0" cy="1.6" rx="4.6" ry="7.2" fill="#2E0F33"/>\n'
    body += '<g fill="#3B1640" stroke="#1E0A22" stroke-width="0.5">' + ''.join(f'<circle cx="{x}" cy="{y}" r="1.75"/>' for x, y in drupes) + '</g>\n'
    body += '<g fill="#FFFFFF" opacity="0.5">' + ''.join(f'<circle cx="{x - 0.6}" cy="{y - 0.6}" r="0.4"/>' for x, y in drupes) + '</g>\n'
    body += '<path d="M-2.4 -6.2 L0 -7.4 L2.4 -6.2 L0 -5.6 Z" fill="#4E9A3A" stroke="#2F6B22" stroke-width="0.6" stroke-linejoin="round"/>\n'
    body += '<path d="M0 -7 L0.5 -9.4" stroke="#6B4A1A" stroke-width="1" stroke-linecap="round"/>'
    write_garnish_template('blackberry', 'Blackberry',
                           'blackberry: oval cluster of small tight drupelets (~10 x 17) with a calyx; origin = berry centre.', body, sc=5)


def recolour_template(src, name, title, note, mapping, sc):
    body = garnish(src)
    for a, b in mapping.items():
        body = body.replace(a, b)
    write_garnish_template(name, title, note, body, cy=100 if 'wedge' in name else 64, sc=sc)


def make_templates_batch4():
    lime = {'#5E8F1F': 'RIND', '#F3F7D9': 'PITH', '#A8D45A': 'FLESH', '#3F6B12': 'EDGE'}
    def wedge(name, title, rind, pith, flesh, edge, what):
        m = {k: {'RIND': rind, 'PITH': pith, 'FLESH': flesh, 'EDGE': edge}[v] for k, v in lime.items()}
        recolour_template('lime-wedge', name, title,
                          f'wedge cut from {what}: tip at origin (where the rim slit goes), rind on the outer arc, points up (-y), r=13. '
                          'Same shape as lime-wedge. Slit onto the rim.', m, 5)
    wedge('orange-wedge', 'Orange Wedge', '#F28C28', '#FFF1D6', '#F9B24A', '#B85C0A', 'an orange wheel')
    wedge('grapefruit-wedge', 'Grapefruit Wedge', '#F2B33D', '#FFF0E6', '#EE6F6A', '#B07A12', 'a pink grapefruit wheel')
    recolour_template('orange-zest', 'grapefruit-zest', 'Grapefruit Zest',
                      'strip of grapefruit peel (~26 x 10), origin = centre. Same shape as orange-zest. Drape over the rim or float on the drink.',
                      {'#F28C28': '#F2B33D', '#B85C0A': '#B07A12', '#FFF1D6': '#FFE3DA', '#D9701A': '#D9961E'}, 3.6)
    write_garnish_template('coffee-bean', 'Coffee Bean',
                           'roasted coffee bean (~6 x 8.5) seen from the flat side with its S-shaped crease; origin = centre. Usually three float on crema or foam.',
                           '<ellipse rx="3" ry="4.2" fill="#4A2814" stroke="#24120A" stroke-width="0.8"/>\n'
                           '<path d="M0.3 -3.6 C-1.6 -1.2 1.6 1.2 -0.3 3.6" fill="none" stroke="#1A0C05" stroke-width="0.9" stroke-linecap="round"/>\n'
                           '<ellipse cx="-1.4" cy="-1.5" rx="0.6" ry="1.3" fill="#FFFFFF" opacity="0.3"/>', sc=8)


def build_opaque(slug, name, glass, comment, liquid, surface='', ice='', rim='', front='', defs='', spear=''):
    """Opaque vessels (clay cup, copper mug, tiki): #liquid is the surface ellipse at the rim.
    surface  markup drawn on the liquid surface (bubbles); ice  cube tops poking above the surface;
    spear    garnish standing in the ice (#garnish-spear, drawn just before #ice so the ice hides its foot;
             kept out of #ice so the animation can add it at the garnish step);
    rim      garnish slit onto the rim (after the liquid); front  garnish on top of everything."""
    s = open(os.path.join(SVG, 'templates', 'glasses', glass, glass + '.svg')).read()
    gname = re.search(r'<title>(.*?)</title>', s).group(1)
    s = s.replace(f'aria-label="{gname}"', f'aria-label="{name}"').replace(f'<title>{gname}</title>', f'<title>{name}</title>')
    s = re.sub(r'<!-- GLASS TEMPLATE.*?-->', f'<!-- {comment} -->', s, flags=re.S)
    s = re.sub(r'(<ellipse id="liquid"[^>]*fill=")#F2C14E', r'\g<1>' + liquid, s)
    if defs:
        s = s.replace('  <g id="glass-back">', '  <defs>\n' + indent(defs, 4) + '\n  </defs>\n  <g id="glass-back">', 1)
    extra = ''
    if surface:
        extra += '  <g id="liquid-texture">\n' + indent(surface, 4) + '\n  </g>\n'
    if spear:
        extra += '  <g id="garnish-spear">\n' + indent(spear, 4) + '\n  </g>\n'
    extra += '  <g id="ice">' + ('\n' + indent(ice, 4) + '\n  ' if ice else '') + '</g>\n'
    if rim:
        extra += '  <g id="garnish-rim">\n' + indent(rim, 4) + '\n  </g>\n'
    s = s.replace('  <g id="ice"/>\n', extra)
    if front:
        s = s.replace('  <g id="garnish"/>', '  <g id="garnish-front">\n' + indent(front, 4) + '\n  </g>')
    else:
        s = s.replace('  <g id="garnish"/>\n', '')
    s = re.sub(r'\n[ ]*\n', '\n', s)
    os.makedirs(os.path.join(SVG, 'cocktails', slug), exist_ok=True)
    open(os.path.join(SVG, 'cocktails', slug, slug + '.svg'), 'w').write(s)


# ------------------------------------------------------------------ cocktails
CG = 'templates/glasses/cocktail-glass'
OF = 'M30 54 H98 L95 113 C95 116.5 93 118 90 118 H38 C35 118 33 116.5 33 113 Z'
OF_MOUND = 'M30 54 C34 46 48 42 64 42 C80 42 94 46 98 54 Z'


def crushed_old_fashioned(slug):
    """defs + ice + mound for an old-fashioned glass full of crushed ice (see navy-grog)."""
    chip = f'{slug}-ice-chip'
    defs = (f'<clipPath id="{slug}-mound-clip">\n  <path d="{OF_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    ice = chips(chip, 31, 99, 51, 100, 7.4, 1)
    mound = (f'<g id="ice-mound">\n  <path d="{OF_MOUND}" fill="#E8F2F7"/>\n'
             f'  <g clip-path="url(#{slug}-mound-clip)">\n{indent(chips(chip, 30, 100, 41, 56, 6, 2), 4)}\n  </g>\n</g>')
    return defs, ice, mound


HURRICANE_ICE = [
    [(64, 40, 8)],
    [(64, 53, -10)],
    [(57, 65, -5), (72, 66, 9)],
    [(51, 78, 6), (64, 79, -4), (77, 78, -8)],
    [(56, 92, 10), (72, 92, -6)],
]


def batch3():
    # Black Velvet — Champagne below, stout floated on top with a tan head
    build('black-velvet', 'Black Velvet', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Layered: Champagne (bubbly pale gold) below, stout floated on top with a tan head. Recipe has no garnish.',
          '#F1D98A', y=18,
          layers='<rect id="layer-stout" x="0" y="18" width="128" height="26" fill="#2A1A12"/>\n'
                 '<rect id="layer-boundary" x="0" y="43.3" width="128" height="1.4" fill="#8A6A3A" opacity="0.7"/>\n'
                 '<rect id="layer-stout-head" x="0" y="18" width="128" height="4" fill="#D9BE94"/>\n'
                 + bubbles([(58, 50, 0.8), (66, 54, 0.9), (61, 58, 0.7), (69, 48, 0.7), (63, 62, 0.8), (57, 46, 0.7)]))
    build('blood-and-sand', 'Blood and Sand', 'coupe',
          'Built from templates/glasses/coupe. Shaken Scotch, sweet vermouth, Cherry Heering, orange juice: deep brick red with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#A2342A', froth=('#D9826E', 2.5), front=place('orange-zest', 103, 37, -35))
    build('blue-hawaiian', 'Blue Hawaiian', 'hurricane',
          'Built from templates/glasses/hurricane. Shaken rum, blue curaçao, pineapple, cream of coconut, strained over fresh ice: creamy turquoise, overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge) with a cherry at its base (templates/garnishes/maraschino-cherry).',
          '#45BCCB', y=30, ice=cubes(HURRICANE_ICE),
          rim=place('pineapple-wedge', 81, 31, 15, 0.72),
          front=place('maraschino-cherry', 75, 17, -15, 0.85))
    build('bobby-burns', 'Bobby Burns', 'cocktail-glass',
          f'Built from {CG}. Stirred Scotch, sweet vermouth, Bénédictine: clear reddish amber, no froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#8C4A26', front=place('lemon-zest', 99, 25, -38))
    build('boulevardier', 'Boulevardier', 'cocktail-glass',
          f'Built from {CG}. Stirred bourbon, Campari, sweet vermouth: clear deep red, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#8E1F24', front=place('orange-zest', 99, 25, -38))

    defs, ice, mound = crushed_old_fashioned('bourbon-smash')
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 72, 52, 0, 0.85), 2) + '\n</g>'
    build('bourbon-smash', 'Bourbon Smash', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Bourbon, lemon, sugar, muddled blackberries and mint, double-strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: berry-tinted amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and blackberries on the ice mound (templates/garnishes/blackberry).',
          '#8E3B4A', y=57, defs=defs, ice=ice, above_rim=mint + '\n' + mound,
          front=place('blackberry', 52, 43, -20, 0.8) + '\n' + place('blackberry', 60, 41, 15, 0.8) + '\n' + place('blackberry', 86, 46, 10, 0.75))

    build('brandy-alexander', 'Brandy Alexander', 'coupe',
          'Built from templates/glasses/coupe. Shaken brandy, dark crème de cacao, cream: creamy tan with a cream froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#C49A72', y=40, froth=('#EFE2CC', 5), front=place('nutmeg-dust', 64, 42.5, 0, 1.15))

    # Brandy Crusta — sugar rim + long lemon peel lining the inside of the glass
    peel = ('<g id="lemon-peel-lining">\n'
            '  <path d="M0 30 H128 V44 C100 46 30 47 0 45 Z" fill="#F2CF1D"/>\n'
            '  <path d="M0 45 C30 47 100 46 128 44" fill="none" stroke="#FFF8D6" stroke-width="1.2"/>\n'
            '  <path d="M0 45.8 C30 47.8 100 46.8 128 44.8" fill="none" stroke="#B08F00" stroke-width="0.9"/>\n'
            '  <path d="M48 31 L60 45.5 M72 31 L84 45" fill="none" stroke="#C9A800" stroke-width="1" opacity="0.8"/>\n'
            '  <g fill="#D9B400"><circle cx="52" cy="35" r="0.6"/><circle cx="64" cy="37" r="0.6"/><circle cx="76" cy="35" r="0.6"/><circle cx="58" cy="41" r="0.5"/><circle cx="70" cy="40" r="0.5"/><circle cx="82" cy="39" r="0.5"/></g>\n'
            '</g>')
    peel_tail = ('<g id="lemon-peel-end">\n'
                 '  <path d="M84 31 C88 26 92 24 95 26 C98 28 96 32 92 31" fill="none" stroke="#B08F00" stroke-width="4.4" stroke-linecap="round"/>\n'
                 '  <path d="M84 31 C88 26 92 24 95 26 C98 28 96 32 92 31" fill="none" stroke="#F2CF1D" stroke-width="2.6" stroke-linecap="round"/>\n'
                 '</g>')
    build('brandy-crusta', 'Brandy Crusta', 'small-wine-glass',
          'Built from templates/glasses/small-wine-glass. Stirred brandy, maraschino, curaçao, lemon, bitters: clear amber; garnish: sugar rim (templates/garnishes/sugar-rim) and a long lemon peel lining the upper inside of the glass as one wide spiral band (seams show the spiral), its end curling over the rim; the drink fills up behind the peel (veiled).',
          '#C7782E', y=38, in_glass=peel, veil=True, rim=peel_tail,
          front=place('sugar-rim', 64, 30, 0, 1, sx=44 / 48))

    build('brandy-eggnog', 'Brandy Eggnog', 'wine-glass',
          'Built from templates/glasses/wine-glass. Shaken brandy, milk, cream, sugar, egg yolk: creamy pale yellow with a thick froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#F2E3B3', y=34, froth=('#FBF4DE', 4.5), front=place('nutmeg-dust', 64, 36.5, 0, 0.95))
    build('bronx', 'Bronx', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, sweet and dry vermouth, orange juice: orange amber with thin shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E39A4A', froth=('#F5CFA0', 2.5), front=place('orange-zest', 99, 25, -38))


OF_ICE = [
    [(57, 70, 18), (74, 69, -6)],
    [(45, 83, -12), (61, 84, 9), (78, 82, -4)],
    [(42, 95, 4), (56, 95, -8), (71, 95, 6), (85, 95, -3)],
]
HB_ICE = [  # highball, rim y=28, liquid from y=38, inner bottom y=106
    [(57, 46, 10), (74, 47, -6)], [(65, 59, -8)], [(53, 72, 5), (75, 73, 11)], [(63, 85, 7)],
    [(53, 96, -9), (75, 97, 4)],
]
WINE_ICE = [[(58, 40, 12), (73, 41, -8)], [(49, 52, -6), (64, 51, 8), (79, 52, -4)], [(57, 62, 5), (71, 62, -10)]]


def batch4():
    build('brooklyn', 'Brooklyn', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, dry vermouth, maraschino, Amer Picon: clear amber, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled by the drink.',
          '#B5652A', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    build('brown-derby', 'Brown Derby', 'coupe',
          'Built from templates/glasses/coupe. Shaken bourbon, grapefruit juice, honey syrup: hazy golden amber with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#D9984E', froth=('#F0CC96', 2.5), front=place('grapefruit-zest', 103, 37, -35))
    build('bull-shot', 'Bull Shot', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken vodka, cold beef bouillon, Worcestershire, Tabasco, celery salt, pepper, strained over fresh ice: cloudy savoury brown with pepper specks, overlapping cubes resting on the base (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#8C5A2E', ice=cubes(OF_ICE),
          layers='<g id="pepper-specks" fill="#3A2210" opacity="0.8"><circle cx="44" cy="70" r="0.6"/><circle cx="66" cy="68" r="0.5"/><circle cx="84" cy="72" r="0.6"/><circle cx="52" cy="78" r="0.5"/><circle cx="90" cy="86" r="0.5"/><circle cx="38" cy="92" r="0.5"/></g>')

    drizzle = ('<g id="chocolate-drizzle-inside" fill="none" stroke="#3B1D0E" stroke-width="2" stroke-linecap="round" opacity="0.85">\n'
               '  <path d="M47 24 C46 34 52 42 51 52 C50 62 44 68 44 80"/>\n'
               '  <path d="M81 24 C82 34 76 42 77 52 C78 62 84 70 83 82"/>\n'
               '  <path d="M58 24 C57 30 60 34 59 40"/>\n'
               '  <path d="M70 24 C71 31 68 36 69 44"/>\n'
               '</g>\n'
               '<g id="frozen-texture" fill="#FFFFFF" opacity="0.6"><circle cx="56" cy="50" r="0.8"/><circle cx="70" cy="58" r="0.7"/><circle cx="62" cy="72" r="0.8"/><circle cx="52" cy="84" r="0.7"/><circle cx="76" cy="86" r="0.8"/><circle cx="64" cy="94" r="0.7"/><circle cx="66" cy="40" r="0.6"/></g>')
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#B88A68" stroke="#957056" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.6"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="77" cy="19.5" r="0.6"/></g>\n'
            '</g>')
    top = ('<g id="chocolate-drizzle">\n'
           '  <path d="M48 19.5 C51 15 54 20 57 15.5 C60 12.5 63 18.5 66 14 C69 12 72 18 75 15 C77.5 13.5 79.5 17.5 80 20" fill="none" stroke="#3B1D0E" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>\n'
           '  <path d="M47 22 C46.5 24 47.5 25 47 27 M81 22 C81.5 24 80.5 25.5 81 28" fill="none" stroke="#3B1D0E" stroke-width="1.8" stroke-linecap="round"/>\n'
           '</g>')
    build('bushwacker', 'Bushwacker', 'hurricane',
          'Built from templates/glasses/hurricane. Blended dark rum, coffee liqueur, dark crème de cacao, cream of coconut, milk with ice: thick opaque frozen mocha with ice-crystal specks, domed above the rim; garnish: chocolate syrup drizzled over the top and running down the inside of the glass (drink-specific, no template).',
          '#B88A68', y=23, layers=drizzle, above_rim=dome, front=top)

    build('campari-spritz', 'Campari Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. Prosecco, Campari and a splash of soda over ice: bright red with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: orange slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled.',
          '#D8322A', y=34, ice=cubes(WINE_ICE),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1), (86, 38, 0.8)]),
          in_glass=place('orange-half-slice', 76, 37, 12, 1.2), veil=True)

    # Cantarito — opaque clay cup: ice tops poke above the surface, three citrus wedges on the rim
    ice = ('<g clip-path="url(#cantarito-surface-clip)">\n' + indent(
        '\n'.join([cube(54, 42.5, 14, 0.8), cube(72, 43, -10, 0.8)]), 2) + '\n</g>')
    build_opaque('cantarito', 'Cantarito', 'clay-cup',
                 'Built from templates/glasses/clay-cup (opaque: #liquid is the surface ellipse). Tequila, orange, grapefruit and lime juice, pinch of salt, topped with grapefruit soda over ice: pale pink-orange with bubbles, ice cube tops poking above the surface (templates/garnishes/ice-cube, clipped to the cup opening); garnish: citrus wedges slit onto the rim: lime (templates/garnishes/lime-wedge), orange (templates/garnishes/orange-wedge), grapefruit (templates/garnishes/grapefruit-wedge).',
                 '#F2A06A',
                 defs='<clipPath id="cantarito-surface-clip">\n  <path d="M44 0 H84 V37.4 H44 Z"/>\n</clipPath>',
                 surface='<g fill="none" stroke="#FFFFFF" stroke-width="0.7" opacity="0.8"><circle cx="46" cy="37" r="0.8"/><circle cx="80" cy="36.6" r="0.9"/><circle cx="58" cy="37.8" r="0.6"/></g>',
                 ice=ice,
                 rim=place('grapefruit-wedge', 58, 34, -8, 0.8) + '\n' + place('orange-wedge', 41, 37, -24, 0.8) + '\n' + place('lime-wedge', 87, 37, 22, 0.8))

    # cape-codder: see highballs()
    build('carajillo', 'Carajillo', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Licor 43 and espresso shaken hard, strained over fresh ice: dark coffee brown with a tan crema froth over the cubes (templates/garnishes/ice-cube); garnish: three coffee beans on the crema (templates/garnishes/coffee-bean).',
          '#4E2A16', ice=cubes(OF_ICE), froth=('#C8955C', 4.5),
          front=place('coffee-bean', 54, 67, 70, 0.75) + '\n' + place('coffee-bean', 64, 66.5, 100, 0.75) + '\n' + place('coffee-bean', 74, 67, 80, 0.75))
    build('cardinale', 'Cardinale', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, dry vermouth, Campari: clear bright red, no froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#C8323C', front=place('lemon-zest', 99, 25, -38))
    build('casino', 'Casino', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken Old Tom gin, maraschino, lemon, orange bitters, strained over fresh ice: pale hazy straw, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest) and a maraschino cherry dropped in, resting on the ice (templates/garnishes/maraschino-cherry), veiled.',
          '#E6DCA8', ice=cubes(OF_ICE), in_glass=place('maraschino-cherry', 50, 76, -10, 0.85), veil=True,
          front=place('lemon-zest', 92, 56, -30))


def make_templates_batch5():
    # raspberry: rounder and redder than the blackberry, hollow end at the top
    drupes = [(-2.6, -3), (0, -3.4), (2.6, -3), (-3.6, -0.4), (-1.2, -0.6), (1.2, -0.6), (3.6, -0.4),
              (-3.2, 2.2), (-0.6, 2), (2, 2.1), (-1.8, 4.5), (0.8, 4.5), (3.2, 2.6)]
    body = '<ellipse cx="0" cy="0.6" rx="5.2" ry="6.2" fill="#A3152E"/>\n'
    body += '<g fill="#D8314C" stroke="#8C1027" stroke-width="0.5">' + ''.join(f'<circle cx="{x}" cy="{y}" r="1.75"/>' for x, y in drupes) + '</g>\n'
    body += '<g fill="#FFFFFF" opacity="0.5">' + ''.join(f'<circle cx="{x - 0.6}" cy="{y - 0.6}" r="0.4"/>' for x, y in drupes) + '</g>\n'
    body += '<ellipse cx="0" cy="-5.2" rx="2" ry="0.9" fill="#6E0B1C"/>'
    write_garnish_template('raspberry', 'Raspberry', 'fresh raspberry: round cluster of red drupelets (~11 x 13) with the hollow end at the top; origin = berry centre.', body, sc=5)
    recolour_template('nutmeg-dust', 'cinnamon-dust', 'Ground Cinnamon',
                      'dusting of ground cinnamon specks, ~56 wide x 4 tall (same layout as nutmeg-dust, warmer red-brown), origin = centre. Place on the drink surface / foam.',
                      {'#7A4A22': '#9A4A1E', '#A06A38': '#C2703A'}, 2)
    write_garnish_template('mint-leaf', 'Mint Leaf',
                           'single mint leaf (~16 x 9) with a short stem pointing left; origin = leaf centre. Float it on the drink (squash y to ~0.6 to lie flat).',
                           '<path d="M-8 0 C-5 -5 3 -5.5 8 0 C3 5.5 -5 5 -8 0 Z" fill="#3FA34D" stroke="#23692E" stroke-width="1.1" stroke-linejoin="round"/>\n'
                           '<path d="M-10 0.6 L-8 0 H6.5 M-4 0 L-2 -3 M0 0 L2 -3.2 M3.5 0 L5 -2.4 M-4 0 L-2 3 M0 0 L2 3.2 M3.5 0 L5 2.4" fill="none" stroke="#23692E" stroke-width="0.7" stroke-linecap="round" opacity="0.8"/>', sc=5)
    # three green olives on a cocktail pick (same pick angle as olive-pick)
    body = '<path d="M-3 6 L17 -34" stroke="#A0703F" stroke-width="2" stroke-linecap="round"/>\n'
    body += '<circle cx="17" cy="-34" r="2.2" fill="#C1121F" stroke="#7F0A14" stroke-width="1"/>\n'
    for cx, cy in [(9.6, -19.2), (4.8, -9.6), (0, 0)]:
        body += (f'<ellipse cx="{cx}" cy="{cy}" rx="6.4" ry="5" transform="rotate(-63 {cx} {cy})" fill="#8DA33B" stroke="#5B6E1E" stroke-width="1.6"/>\n'
                 f'<circle cx="{cx + 2.4:g}" cy="{cy - 4.6:g}" r="1.9" fill="#D7301F" stroke="#8F1C12" stroke-width="0.7"/>\n'
                 f'<ellipse cx="{cx - 2.4:g}" cy="{cy + 0.8:g}" rx="1.1" ry="2.1" transform="rotate(-25 {cx - 2.4:g} {cy + 0.8:g})" fill="#FFFFFF" opacity="0.55"/>\n')
    write_garnish_template('olives-pick', 'Olives on a Pick',
                           'three green olives on a cocktail pick (same angle and origin as olive-pick: origin = lowest olive centre). Use for "green olives" (plural).',
                           body.strip(), cy=80, sc=2.2)


HB = 'M40.3 28 H87.7 L86 114 C86 117 84 118 82 118 H46 C44 118 42 117 42 114 Z'
HB_MOUND = 'M40.3 28 C44 20 53 17 64 17 C75 17 84 20 87.7 28 Z'


def crushed(slug, x0, x1, y0, y1, mound, mx0, mx1, my0, my1, step=7.4):
    chip = f'{slug}-ice-chip'
    defs = (f'<clipPath id="{slug}-mound-clip">\n  <path d="{mound}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    ice = chips(chip, x0, x1, y0, y1, step, 1)
    m = (f'<g id="ice-mound">\n  <path d="{mound}" fill="#E8F2F7"/>\n'
         f'  <g clip-path="url(#{slug}-mound-clip)">\n{indent(chips(chip, mx0, mx1, my0, my1, 6, 2), 4)}\n  </g>\n</g>')
    return defs, ice, m


def highballs():
    """The highball drinks, rebuilt on the highball template with the rim at y=28."""
    build('arnold-palmer', 'Arnold Palmer', 'highball',
          'Built from templates/glasses/highball. Iced tea and lemonade built over ice: cloudy tea amber, glass filled with overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#C88A3C', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10))
    build('batanga', 'Batanga', 'highball',
          'Built from templates/glasses/highball. Tequila and lime topped with cola over ice: dark cola brown with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: salt rim (templates/garnishes/salt-rim) and lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#4A2414', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), front=place('salt-rim', 64, 28),
          layers=bubbles([(46, 50, 1), (80, 60, 1.2), (48, 76, 0.9), (82, 84, 1), (60, 104, 0.8), (70, 42, 0.9), (45, 100, 1.1), (83, 98, 0.8), (64, 66, 0.9), (58, 90, 0.8)]))
    build('bay-breeze', 'Bay Breeze', 'highball',
          'Built from templates/glasses/highball. Vodka, cranberry and pineapple built over ice: cranberry pink-red, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#D2435A', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25))
    build('cape-codder', 'Cape Codder', 'highball',
          'Built from templates/glasses/highball. Vodka and cranberry built over ice: deep cranberry red, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#A81E36', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25))


def batch5():
    highballs()
    build('champs-elysees', 'Champs-Élysées', 'coupe',
          'Built from templates/glasses/coupe. Shaken cognac, green Chartreuse, lemon, sugar, Angostura: hazy pale gold with shaken froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#D4B85E', froth=('#EEDFAA', 2.5), front=place('lemon-zest', 103, 37, -35))

    defs, ice, mound = crushed('chartreuse-swizzle', 41, 87, 35, 105, HB_MOUND, 40, 88, 16, 30)
    frost = ('<g id="glass-frost" fill="#FFFFFF">\n'
             '  <g opacity="0.8"><circle cx="46" cy="44" r="0.7"/><circle cx="82" cy="52" r="0.6"/><circle cx="50" cy="66" r="0.6"/><circle cx="84" cy="78" r="0.7"/><circle cx="45" cy="90" r="0.6"/><circle cx="80" cy="100" r="0.6"/><circle cx="62" cy="36" r="0.6"/></g>\n</g>')
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 71, 24, 6, 0.55), 2) + '\n</g>'
    build('chartreuse-swizzle', 'Chartreuse Swizzle', 'highball',
          'Built from templates/glasses/highball. Green Chartreuse, pineapple, lime, falernum swizzled with crushed ice (templates/garnishes/crushed-ice-chip, multiplied) until the glass frosts, topped with more crushed ice mounded above the rim: yellow-green, frosted glass; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and grated nutmeg on the ice mound (templates/garnishes/nutmeg-dust).',
          '#A7BC2A', y=31, defs=defs, ice=ice, in_glass=frost, above_rim=mint + '\n' + mound,
          front=place('nutmeg-dust', 57, 21.5, -8, 0.32))

    build('cinderella', 'Cinderella', 'highball',
          'Built from templates/glasses/highball. Shaken orange, pineapple, lemon, grenadine, strained over ice and topped with soda: sunny orange with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F39A48', ice=cubes(HB_ICE), rim=place('pineapple-wedge', 80, 37, 6, 0.8),
          layers=bubbles([(46, 52, 1), (80, 62, 0.9), (50, 80, 0.8), (82, 88, 1), (62, 102, 0.8), (70, 42, 0.9), (56, 64, 0.8)]))

    rasp = ('<path d="M30 21 L100 27" stroke="#A0703F" stroke-width="2" stroke-linecap="round"/>\n'
            '<circle cx="100" cy="27" r="2" fill="#C1121F" stroke="#7F0A14" stroke-width="0.9"/>\n'
            + '\n'.join(place('raspberry', x, y, a, 0.85) for x, y, a in [(52, 21.5, -95), (63, 22.4, -88), (74, 23.4, -82)]))
    build('clover-club', 'Clover Club', 'cocktail-glass',
          'Built from templates/glasses/cocktail-glass. Gin, raspberry syrup, lemon, egg white, dry-shaken then shaken: pink with a thick egg-white foam; garnish: three fresh raspberries on a cocktail pick resting across the rim (templates/garnishes/raspberry).',
          '#E0607A', froth=('#F8E2E6', 5), front=rasp)

    build('coquito', 'Coquito', 'shot-glass',
          'Built from templates/glasses/shot-glass ("Small glass"). Blended rum, cream of coconut, evaporated and condensed milk, vanilla, served chilled: creamy off-white with a thin froth; garnish: ground cinnamon dusted on top (templates/garnishes/cinnamon-dust).',
          '#EFE3C8', froth=('#F8F1E2', 2.5), front=place('cinnamon-dust', 64, 81, 0, 0.5))
    build('corpse-reviver-1', 'Corpse Reviver No. 1', 'cocktail-glass',
          f'Built from {CG}. Stirred cognac, calvados, sweet vermouth: clear deep amber-brown, no froth. Recipe has no garnish.',
          '#8E4220')

    ribbon = ('<g id="cucumber-ribbon">\n'
              '  <path d="M45 30 C62 34 84 38 84 50 C84 62 45 58 45 72 C45 86 84 82 84 94 C84 102 62 103 50 101" fill="none" stroke="#2F6B22" stroke-width="6.2" stroke-linecap="round"/>\n'
              '  <path d="M45 30 C62 34 84 38 84 50 C84 62 45 58 45 72 C45 86 84 82 84 94 C84 102 62 103 50 101" fill="none" stroke="#DCEFBF" stroke-width="4" stroke-linecap="round"/>\n'
              '  <path d="M45 30 C62 34 84 38 84 50 C84 62 45 58 45 72 C45 86 84 82 84 94 C84 102 62 103 50 101" fill="none" stroke="#B7D98A" stroke-width="1.2" stroke-dasharray="1.2 3" stroke-linecap="round"/>\n'
              '</g>')
    build('cucumber-cooler', 'Cucumber Cooler', 'highball',
          'Built from templates/glasses/highball. Muddled cucumber, mint, lime and syrup, topped with soda over ice: pale cucumber green with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: long cucumber ribbon folded down the inside of the glass behind the ice (drink-specific, no template).',
          '#D3E7B4', ice=cubes(HB_ICE),
          layers=ribbon + '\n' + bubbles([(48, 50, 1), (80, 66, 0.9), (52, 84, 0.8), (78, 100, 1), (64, 44, 0.8)]))
    build('derby', 'Derby', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, peach bitters, mint: near-clear with a faint peach tint, no froth; garnish: single mint leaf floating on the drink (templates/garnishes/mint-leaf).',
          '#EFE4C6', in_glass=place('mint-leaf', 68, 32, -8, 0.9, sx=1.1))
    build('dirty-martini', 'Dirty Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Stirred vodka, dry vermouth, olive brine: cloudy pale olive, no froth; garnish: three green olives on a pick (templates/garnishes/olives-pick) leaning in the glass; submerged part veiled.',
          '#D6D3A6', in_glass=place('olives-pick', 60, 54, 0, 1.0), veil=True)
    build('division-bell', 'Division Bell', 'coupe',
          'Built from templates/glasses/coupe. Shaken mezcal, Aperol, maraschino, lime: hazy bright orange with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#E8803A', froth=('#F6BF8C', 2.5), front=place('grapefruit-zest', 103, 37, -35))


def make_templates_batch6():
    write_garnish_template('green-grape', 'Green Grape',
                           'single green grape (~10 x 11) with a stem nub on top; origin = grape centre. Spear on a pick or drop into the drink.',
                           '<ellipse rx="5" ry="5.6" fill="#B9D46A" stroke="#6E8A2A" stroke-width="1.1"/>\n'
                           '<ellipse cx="1.4" cy="1.2" rx="2.6" ry="3.2" fill="#A3C152" opacity="0.7"/>\n'
                           '<ellipse cx="-1.8" cy="-2" rx="1.2" ry="1.9" transform="rotate(-25 -1.8 -2)" fill="#FFFFFF" opacity="0.6"/>\n'
                           '<path d="M0 -5.4 L0.4 -7.2" stroke="#6B4A1A" stroke-width="1" stroke-linecap="round"/>', sc=7)


CO_MOUND = 'M44.6 22 C48 14 56 11 64 11 C72 11 80 14 83.4 22 Z'


def batch6():
    build('don-s-special-daiquiri', "Don's Special Daiquiri", 'coupe',
          'Built from templates/glasses/coupe. Shaken Jamaican and white rum, passion fruit and honey syrups, lime: hazy golden passion-fruit orange with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E6A13C', froth=('#F5D08E', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('earl-grey-marteani', 'Earl Grey MarTEAni', 'coupe',
          'Built from templates/glasses/coupe. Earl Grey–infused gin, lemon, sugar, egg white, dry-shaken then shaken: pale tea gold with a thick egg-white foam; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#DCC07E', y=39, froth=('#F8F1DE', 5), front=place('lemon-zest', 103, 37, -35))
    build('el-diablo', 'El Diablo', 'highball',
          'Built from templates/glasses/highball. Shaken reposado tequila, crème de cassis, lime, strained over ice and topped with ginger beer: rosy purple-red with bubbles, the cassis settling darker at the bottom, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#B04A62', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers='<rect id="layer-cassis" x="0" y="86" width="128" height="20" fill="#6E1E3E" opacity="0.75"/>\n'
                 '<rect x="0" y="80" width="128" height="6" fill="#6E1E3E" opacity="0.35"/>\n'
                 + bubbles([(46, 50, 1), (80, 58, 0.9), (50, 76, 0.8), (82, 70, 1), (64, 44, 0.8), (58, 64, 0.8)]))
    build('el-presidente', 'El Presidente', 'coupe',
          'Built from templates/glasses/coupe. Stirred white rum, blanc vermouth, orange curaçao, grenadine: clear rosy amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#DE7A4C', front=place('orange-zest', 103, 37, -35))

    grape = ('<g id="grape-pick">\n'
             '  <path d="M70 94 L90 44" stroke="#A0703F" stroke-width="2" stroke-linecap="round"/>\n'
             '  <circle cx="90" cy="44" r="2" fill="#C1121F" stroke="#7F0A14" stroke-width="0.9"/>\n'
             + indent(place('green-grape', 86.5, 53, 22, 1.05), 2) + '\n</g>')
    build('enzoni', 'Enzoni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Muddled green grapes, gin, Campari, lemon, sugar, shaken and double-strained over fresh ice: cloudy coral red with thin shaken froth, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: green grape on a pick leaning in the glass, the grape just above the rim (templates/garnishes/green-grape); pick drawn in front (submerged part veiled is not needed: it sits between ice and glass).',
          '#DE5A3E', froth=('#F09C82', 2), ice=cubes(OF_ICE), front=grape)

    build('espresso-tonic-spiked', 'Espresso Tonic (Spiked)', 'highball',
          'Built from templates/glasses/highball. Gin and tonic over ice with espresso poured slowly on top: layered, dark espresso band on top bleeding into pale bubbly tonic below, crema line on the surface, overlapping cubes (templates/garnishes/ice-cube); garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E9EFE6', ice=cubes(HB_ICE),
          layers='<rect id="layer-espresso" x="0" y="38" width="128" height="20" fill="#4E2A16"/>\n'
                 '<rect id="layer-blend" x="0" y="58" width="128" height="5" fill="#7A5236" opacity="0.85"/>\n'
                 '<rect x="0" y="63" width="128" height="5" fill="#B8A08A" opacity="0.6"/>\n'
                 '<rect id="crema" x="0" y="38" width="128" height="2.2" fill="#C8955C"/>\n'
                 + bubbles([(48, 76, 1), (80, 84, 0.9), (52, 98, 0.8), (78, 102, 1), (64, 90, 0.8), (46, 90, 0.7)]),
          front=place('orange-zest', 86, 31, -45, 0.85))

    build('final-ward', 'Final Ward', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, green Chartreuse, maraschino, lemon: hazy pale yellow-green with shaken froth. Recipe has no garnish.',
          '#CBC461', froth=('#E7E2A6', 2.5))
    build('florida', 'Florida', 'highball',
          'Built from templates/glasses/highball. Shaken orange, grapefruit, lemon, sugar, strained over ice and topped with soda: bright orange-yellow with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), behind #glass-outline.',
          '#F4AA3E', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95),
          layers=bubbles([(46, 52, 1), (80, 62, 0.9), (50, 80, 0.8), (82, 88, 1), (62, 102, 0.8), (70, 42, 0.9)]))

    defs, ice, mound = crushed('fog-cutter', 46, 82, 28, 106, CO_MOUND, 44, 84, 10, 24, step=10)
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 70, 24, 6, 0.53), 2) + '\n</g>'
    build('fog-cutter', 'Fog Cutter', 'collins',
          'Built from templates/glasses/collins. Shaken white rum, brandy, gin, orange, lemon, orgeat, poured over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, amontillado sherry floated on top: hazy orange-amber with a darker sherry layer at the top; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#E09440', y=24, defs=defs, ice=ice, above_rim=mint + '\n' + mound,
          layers='<rect id="layer-sherry" x="0" y="24" width="128" height="9" fill="#B0682A"/>\n'
                 '<rect x="0" y="33" width="128" height="4" fill="#B0682A" opacity="0.45"/>')
    build('french-blonde', 'French Blonde', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, Lillet Blanc, St-Germain, grapefruit, lemon bitters: hazy pale straw with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#EBD69A', froth=('#F7EBC6', 2.5), front=place('grapefruit-zest', 103, 37, -35))


def make_templates_batch7():
    onion = ('<circle r="4.6" fill="#F4F1E0" stroke="#A9A07A" stroke-width="1"/>\n'
             '<path d="M-2.6 -3.4 C-4 -1 -4 1.4 -2.6 3.6 M0 -4.4 C-1 -1.5 -1 1.5 0 4.4 M2.6 -3.4 C3.8 -1 3.8 1.4 2.6 3.6" fill="none" stroke="#D9D2B2" stroke-width="0.6"/>\n'
             '<path d="M0 -4.6 L0.4 -6.2" stroke="#A9A07A" stroke-width="0.9" stroke-linecap="round"/>\n'
             '<ellipse cx="-1.6" cy="-1.6" rx="1" ry="1.6" transform="rotate(-30 -1.6 -1.6)" fill="#FFFFFF" opacity="0.8"/>')
    write_garnish_template('cocktail-onion', 'Cocktail Onion',
                           'pickled pearl onion (~9 x 11): ivory with faint layer lines and a tip; origin = onion centre.', onion, sc=8)
    body = '<path d="M-3 6 L17 -34" stroke="#A0703F" stroke-width="2" stroke-linecap="round"/>\n'
    body += '<circle cx="17" cy="-34" r="2.2" fill="#C1121F" stroke="#7F0A14" stroke-width="1"/>\n'
    for cx, cy in [(10, -20), (5, -10), (0, 0)]:
        body += f'<g transform="translate({cx} {cy}) rotate(-27) scale(1.05)">\n' + indent(onion, 2) + '\n</g>\n'
    write_garnish_template('onions-pick', 'Cocktail Onions on a Pick',
                           'three pearl onions on a cocktail pick (same angle and origin as olive-pick: origin = lowest onion centre). Use for "cocktail onions".',
                           body.strip(), cy=80, sc=2.2)


def batch7():
    build('fuzzy-navel', 'Fuzzy Navel', 'highball',
          'Built from templates/glasses/highball. Peach schnapps and orange juice built over ice: opaque peachy orange, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), behind #glass-outline.',
          '#F6A23E', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95))
    build('garibaldi', 'Garibaldi', 'highball',
          'Built from templates/glasses/highball. Campari over ice topped with whipped, airy orange juice: Campari red at the bottom blending into fluffy orange with a frothy head, overlapping cubes (templates/garnishes/ice-cube); garnish: orange wedge slit onto the rim (templates/garnishes/orange-wedge).',
          '#F08A3A', y=36, froth=('#F9C27A', 6), ice=cubes(HB_ICE), rim=place('orange-wedge', 86, 32, 25),
          layers='<rect id="layer-campari" x="0" y="90" width="128" height="16" fill="#C21F2C"/>\n'
                 '<rect x="0" y="80" width="128" height="10" fill="#D8462E" opacity="0.8"/>\n'
                 '<rect x="0" y="72" width="128" height="8" fill="#E2602F" opacity="0.6"/>')
    build('gibson', 'Gibson', 'martini-glass',
          'Built from templates/glasses/martini-glass. Stirred gin and dry vermouth: near-clear, no froth; garnish: three cocktail onions on a pick (templates/garnishes/onions-pick) leaning in the glass; submerged part veiled.',
          '#EEF0E0', in_glass=place('onions-pick', 60, 52, 0, 1.15), veil=True)
    build('gimlet-vodka', 'Gimlet (Vodka)', 'coupe',
          'Built from templates/glasses/coupe. Shaken vodka, lime, sugar: hazy pale lime with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#DCE5A4', froth=('#EEF2CF', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('gin-and-it', 'Gin and It', 'cocktail-glass',
          f'Built from {CG}. Gin and sweet vermouth stirred briefly, no ice: clear ruby-amber, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#9C3826', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    head = ('<g id="fizz-head">\n'
            '  <path d="M42.6 36.5 C50 31 78 31 85.4 36.5 Z" fill="#FBF8EC" stroke="#DCD5BC" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="none" stroke="#DCD5BC" stroke-width="0.6"><circle cx="54" cy="34.5" r="0.9"/><circle cx="66" cy="33" r="0.8"/><circle cx="76" cy="34.6" r="0.9"/></g>\n'
            '</g>')
    build('gin-fizz', 'Gin Fizz', 'fizz-glass',
          'Built from templates/glasses/fizz-glass. Gin, lemon, sugar shaken hard, no ice in the glass, topped with soda: pale cloudy lemon with fine bubbles and a tall white fizz head rising just above the rim; garnish: lemon slice slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#EDE9C2', y=38, froth=('#FBF8EC', 8), above_rim=head, rim=place('lemon-wheel', 86, 34, 10, 0.85),
          layers=bubbles([(52, 60, 0.9), (74, 70, 0.8), (60, 84, 0.9), (70, 96, 0.8), (56, 102, 0.7), (78, 54, 0.8)]))
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 70, 40, 6, 0.62), 2) + '\n</g>'
    build('gin-gin-mule', 'Gin Gin Mule', 'highball',
          'Built from templates/glasses/highball. Muddled mint, lime, sugar, gin shaken and strained over ice, topped with ginger beer: hazy pale ginger-green with bubbles and mint flecks, overlapping cubes (templates/garnishes/ice-cube); garnish: mint sprig standing in the ice above the rim (templates/garnishes/mint-sprig).',
          '#D6D99A', ice=cubes(HB_ICE), above_rim=mint,
          layers='<g id="mint-flecks" fill="#4E9A3A" opacity="0.7"><circle cx="50" cy="56" r="0.7"/><circle cx="78" cy="68" r="0.6"/><circle cx="58" cy="90" r="0.7"/><circle cx="72" cy="48" r="0.6"/></g>\n'
                 + bubbles([(46, 52, 1), (82, 62, 0.9), (50, 80, 0.8), (80, 92, 1), (64, 102, 0.8)]))
    build('gin-sour', 'Gin Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Gin, lemon, sugar, egg white, dry-shaken then shaken, strained over ice: pale cloudy lemon with a thick egg-white foam over the cubes (templates/garnishes/ice-cube); garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#E2D08E', ice=cubes(OF_ICE), froth=('#FBF7E6', 6), front=place('lemon-zest', 92, 56, -30))
    build('ginger-lemonade-fizz', 'Ginger Lemonade Fizz', 'highball',
          'Built from templates/glasses/highball. Lemon, ginger syrup, soda over ice (no alcohol): pale cloudy gold with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#EEDC98', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10),
          layers=bubbles([(46, 50, 1), (80, 60, 0.9), (50, 78, 0.8), (82, 88, 1), (62, 102, 0.8), (70, 42, 0.9)]))
    build('godmother', 'Godmother', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Vodka and amaretto built over ice: clear warm amber, overlapping cubes resting on the base (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#CC8A3C', ice=cubes(OF_ICE))


def make_templates_batch8():
    r = random.Random(8)
    flakes = []
    for i in range(16):
        x, y = -26 + i * 3.5 + r.uniform(-1, 1), r.uniform(-1.4, 1.4)
        w, h = r.uniform(1.6, 2.8), r.uniform(0.9, 1.4)
        col = '#4A2412' if i % 3 else '#7A4524'
        flakes.append(f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="0.3" fill="{col}" transform="rotate({r.randint(-40, 40)} {x:.1f} {y:.1f})"/>')
    write_garnish_template('grated-chocolate', 'Grated Chocolate',
                           'grated dark-chocolate flakes, ~56 wide x 4 tall, origin = centre. Place on foam / drink surface (scale to the surface width).',
                           '\n'.join(flakes), sc=2)
    write_garnish_template('clove', 'Clove',
                           'whole clove seen head-on (~3.6 across), origin = centre. Stud citrus wheels with 3-5 of them.',
                           '<path d="M0 -1.8 L0.7 -0.7 L1.8 0 L0.7 0.7 L0 1.8 L-0.7 0.7 L-1.8 0 L-0.7 -0.7 Z" fill="#5A2E14" stroke="#2E160A" stroke-width="0.4" stroke-linejoin="round"/>\n'
                           '<circle r="0.7" fill="#8A4E26"/>', sc=14)
    ring = ('<circle r="11" fill="#F0C95A" stroke="#A8761E" stroke-width="1.4"/>\n'
            '<circle r="9.4" fill="none" stroke="#C99A34" stroke-width="1.6" stroke-dasharray="2.2 1.4"/>\n'
            '<path d="M0 -8 V-3.4 M5.7 -5.7 L2.4 -2.4 M8 0 H3.4 M5.7 5.7 L2.4 2.4 M0 8 V3.4 M-5.7 5.7 L-2.4 2.4 M-8 0 H-3.4 M-5.7 -5.7 L-2.4 -2.4" stroke="#FBE3A0" stroke-width="1" stroke-linecap="round"/>\n'
            '<circle r="3" fill="#E8F2F7" stroke="#A8761E" stroke-width="1"/>\n'
            '<g fill="#B07A2A" opacity="0.6"><circle cx="-6" cy="-3" r="0.6"/><circle cx="4" cy="6" r="0.6"/><circle cx="6.5" cy="-2" r="0.5"/></g>')
    write_garnish_template('dehydrated-pineapple', 'Dehydrated Pineapple',
                           'dried pineapple wheel (r11): golden, crinkled rim, cored centre; origin = centre. Stand it in the ice or slit it onto the rim.',
                           ring, sc=4)


def steam(xs, y0, seed=1):
    """Steam wisps rising from a hot drink (origin y0 = rim)."""
    out = []
    for i, x in enumerate(xs):
        d = 2.5 if i % 2 else -2.5
        out.append(f'<path d="M{x} {y0} C{x + d} {y0 - 5} {x - d} {y0 - 9} {x} {y0 - 14} C{x + d} {y0 - 18} {x - d} {y0 - 20} {x} {y0 - 22}" />')
    return '<g id="steam" fill="none" stroke="#B9CAD4" stroke-width="2" stroke-linecap="round" opacity="0.75">' + ''.join(out) + '</g>'


TM_MOUND = 'M41.6 26 C45 16 55 13 64 13 C73 13 83 16 86.4 26 Z'


def batch8():
    build('golden-cadillac', 'Golden Cadillac', 'cocktail-glass',
          f'Built from {CG}. Shaken Galliano, white crème de cacao, cream: creamy pale gold with a cream froth; garnish: grated chocolate on the froth (templates/garnishes/grated-chocolate).',
          '#F0DC92', y=31, froth=('#FBF3D6', 4), front=place('grated-chocolate', 64, 33, 0, 1.25))
    build('grand-margarita', 'Grand Margarita', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Shaken tequila blanco, Grand Marnier, lime: pale golden with thin shaken froth; garnish: salt rim around the whole rim (templates/garnishes/salt-rim, two copies side by side) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E9CC78', froth=('#F5E4B0', 2), rim=place('lime-wheel', 106, 22, 12, 0.9),
          front=place('salt-rim', 40, 26) + '\n' + place('salt-rim', 88, 26))
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#A8DDB0" stroke="#7FBF8C" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.7"><circle cx="52" cy="19" r="0.7"/><circle cx="60" cy="15" r="0.7"/><circle cx="77" cy="19.5" r="0.6"/></g>\n'
            '</g>')
    build('grasshopper-frozen', 'Grasshopper (Frozen)', 'hurricane',
          'Built from templates/glasses/hurricane. Blended green crème de menthe, white crème de cacao, vanilla ice cream with ice: thick opaque pastel mint green with ice-crystal specks, domed above the rim; garnish: mint leaf laid on top of the dome (templates/garnishes/mint-leaf).',
          '#A8DDB0', y=23, above_rim=dome, front=place('mint-leaf', 67, 13.5, -12, 0.9, sx=1.05),
          layers='<g id="frozen-texture" fill="#FFFFFF" opacity="0.7"><circle cx="56" cy="40" r="0.8"/><circle cx="70" cy="50" r="0.7"/><circle cx="62" cy="64" r="0.8"/><circle cx="52" cy="80" r="0.7"/><circle cx="76" cy="84" r="0.8"/><circle cx="64" cy="94" r="0.7"/><circle cx="58" cy="30" r="0.6"/></g>')
    build('green-tea-shot', 'Green Tea Shot', 'shot-glass',
          'Built from templates/glasses/shot-glass. Shaken Irish whiskey, peach schnapps, sweet & sour, topped with a splash of lemon-lime soda: hazy green-tea yellow with a thin fizzy froth. Recipe has no garnish.',
          '#C9C25E', froth=('#E4E0A6', 2))
    build('grzaniec-z-piwa-mulled-beer', 'Grzaniec z Piwa (Mulled Beer)', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Dark beer warmed with honey and spices, strained: deep amber-brown with a thin tan head, steam rising; garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), behind #glass-outline.',
          '#6E3616', y=28, froth=('#C9A27A', 2.5), rim=place('orange-half-slice', 84, 25, 180, 0.95),
          above_rim=steam([54, 66], 18))
    build('hanky-panky', 'Hanky Panky', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, sweet vermouth, Fernet-Branca: clear deep red-brown, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#74271C', front=place('orange-zest', 99, 25, -38))
    build('harvey-wallbanger', 'Harvey Wallbanger', 'highball',
          'Built from templates/glasses/highball. Vodka and orange juice over ice with Galliano floated on top: orange with a thin golden-yellow Galliano layer at the top, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice) with a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#F5A23A', ice=cubes(HB_ICE),
          layers='<rect id="layer-galliano" x="0" y="38" width="128" height="5" fill="#F2D23E"/>\n<rect x="0" y="43" width="128" height="3" fill="#F2D23E" opacity="0.5"/>',
          rim=place('orange-half-slice', 84, 31, 180, 0.95), front=place('maraschino-cherry', 72, 29, -12, 0.75))
    toddy = (place('lemon-wheel', 85, 22, 10, 0.95) + '\n'
             + '\n'.join(place('clove', 85 + dx, 22 + dy, 0, 1) for dx, dy in [(-4.5, -3), (3.5, -4.5), (4.5, 3), (-3.5, 4.5)]))
    build('hot-toddy', 'Hot Toddy', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Whisky, honey, lemon topped with hot water: clear warm golden amber, steam rising; garnish: lemon wheel studded with cloves (templates/garnishes/lemon-wheel + templates/garnishes/clove), slit onto the rim, behind #glass-outline.',
          '#D99A3E', y=30, rim=toddy, above_rim=steam([52, 64], 20))
    build('hotel-nacional', 'Hotel Nacional', 'coupe',
          'Built from templates/glasses/coupe. Shaken aged rum, pineapple, apricot brandy, lime, sugar: hazy apricot gold with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E8AA52', froth=('#F6D49A', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))

    chip = 'iba-tiki-ice-chip'
    defs = (f'<clipPath id="iba-tiki-mound-clip">\n  <path d="{TM_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    mound = (f'<path d="{TM_MOUND}" fill="#E8F2F7"/>\n'
             f'<path d="M44 26.5 C52 23 76 23 84 26.5" fill="none" stroke="#E7A24A" stroke-width="2" opacity="0.6"/>\n'
             f'<g clip-path="url(#iba-tiki-mound-clip)">\n{indent(chips(chip, 41, 87, 12, 28, 6, 2), 2)}\n</g>')
    build_opaque('iba-tiki', 'IBA Tiki', 'tiki-mug',
                 'Built from templates/glasses/tiki-mug (opaque: #liquid is the surface ellipse). Shaken white and aged rum, amaretto, Frangelico, maraschino, passion fruit, pineapple, lime, ginger, strained over pebbled ice: golden passion-fruit orange at the surface under a mound of pebbled ice (templates/garnishes/crushed-ice-chip, multiplied); garnish: citrus slice (lime wheel) slit onto the rim (templates/garnishes/lime-wheel) and a dehydrated pineapple wheel standing in the ice (templates/garnishes/dehydrated-pineapple).',
                 '#E9A440', defs=defs, ice=place('dehydrated-pineapple', 54, 13, -10, 0.95) + '\n' + mound,
                 rim=place('lime-wheel', 85, 23, 14, 0.85))


def make_templates_batch9():
    recolour_template('green-apple-slice', 'red-apple-slice', 'Red Apple Slice',
                      'half-moon slice of red apple (~24 x 12): cream flesh, seeds, red skin on the arc; flat edge at origin, arc up. Slit onto the rim. Same shape as green-apple-slice.',
                      {'#5E9E22': '#C0262E'}, 3.5)
    lime = {'#5E8F1F': '#E8C21A', '#F3F7D9': '#FFF8D6', '#A8D45A': '#F6E36A', '#3F6B12': '#A88A00'}
    recolour_template('lime-wedge', 'lemon-wedge', 'Lemon Wedge',
                      'wedge cut from a lemon wheel: tip at origin (where the rim slit goes), rind on the outer arc, points up (-y), r=13. Same shape as lime-wedge. Slit onto the rim.',
                      lime, 5)
    write_garnish_template('melon-slice', 'Honeydew Melon Slice',
                           'thick crescent slice of honeydew melon (~28 x 13): pale green flesh, darker green-yellow rind on the outer arc, pale seed cavity edge on the inner arc; origin = middle of the inner (cut) edge, arc up. Slit onto the rim.',
                           '<path d="M-14 0 C-13 -17 13 -17 14 0 C8 -6 -8 -6 -14 0 Z" fill="#D4EDA6" stroke="#6E8A2A" stroke-width="1.3" stroke-linejoin="round"/>\n'
                           '<path d="M-12.6 -2.6 C-11 -14.6 11 -14.6 12.6 -2.6" fill="none" stroke="#B8C964" stroke-width="2.2"/>\n'
                           '<path d="M-11 -2.2 C-6 -6.4 6 -6.4 11 -2.2" fill="none" stroke="#F4F9DC" stroke-width="1.6" stroke-linecap="round"/>\n'
                           '<path d="M-6 -8 C-3 -9.4 3 -9.4 6 -8" fill="none" stroke="#E6F4C6" stroke-width="1" stroke-linecap="round"/>', sc=3.8)
    write_garnish_template('cucumber-wheel', 'Cucumber Wheel',
                           'cucumber wheel (r9): dark green skin ring, pale flesh, seed star; origin = centre.',
                           '<circle r="9" fill="#E3F2C8" stroke="#2F6B22" stroke-width="1.8"/>\n'
                           '<circle r="7.4" fill="none" stroke="#B9DC8E" stroke-width="1"/>\n'
                           '<g fill="#F7FBEA" stroke="#B9DC8E" stroke-width="0.4"><ellipse cx="0" cy="-2.6" rx="0.9" ry="1.5"/><ellipse cx="2.4" cy="1.4" rx="0.9" ry="1.5" transform="rotate(120 2.4 1.4)"/><ellipse cx="-2.4" cy="1.4" rx="0.9" ry="1.5" transform="rotate(240 -2.4 1.4)"/></g>', sc=5)
    seeds = ''.join(f'<ellipse cx="{x}" cy="{y}" rx="0.35" ry="0.6" />' for x, y in [(-3, -3), (0, -4), (3, -3), (-4, 0), (4, 0), (-2.6, 3), (2.6, 3), (0, 1)])
    write_garnish_template('strawberry-slice', 'Strawberry Slice',
                           'strawberry cut lengthwise (~12 x 14): red edge, pale pink-white core, seeds, green calyx on top; origin = centre.',
                           '<path d="M0 7.5 C-4 6 -6.5 1 -6 -3 C-5.6 -6 -3 -7 0 -6 C3 -7 5.6 -6 6 -3 C6.5 1 4 6 0 7.5 Z" fill="#E0303E" stroke="#9A1220" stroke-width="1"/>\n'
                           '<path d="M0 5 C-2.6 3.6 -3.8 0 -3.4 -2.4 C-2.8 -4 -1 -4.2 0 -3.6 C1 -4.2 2.8 -4 3.4 -2.4 C3.8 0 2.6 3.6 0 5 Z" fill="#F7B7BE"/>\n'
                           '<path d="M0 -3.4 V3.6" stroke="#FCE3E6" stroke-width="1" stroke-linecap="round"/>\n'
                           f'<g fill="#F6E27A">{seeds}</g>\n'
                           '<path d="M-4.5 -6 L-1.4 -5.4 L0 -8.2 L1.4 -5.4 L4.5 -6 L2 -4.4 L0 -5 L-2 -4.4 Z" fill="#4E9A3A" stroke="#2F6B22" stroke-width="0.6" stroke-linejoin="round"/>', sc=6)


COL_ICE = [  # collins, rim y=22, liquid from y=30, inner bottom y=108
    [(57, 38, 10), (71, 39, -6)], [(64, 51, -8)], [(56, 63, 5), (72, 64, 11)], [(64, 76, 7)],
    [(56, 88, -9), (72, 89, 4)], [(64, 99, -4)],
]


def mug_ice(slug, pts):
    """Cube tops poking above the surface of an opaque copper mug (clip = mug opening above the surface line)."""
    defs = f'<clipPath id="{slug}-surface-clip">\n  <path d="M35 0 H87 V35.6 H35 Z"/>\n</clipPath>'
    ice = f'<g clip-path="url(#{slug}-surface-clip)">\n' + indent('\n'.join(cube(x, y, a, 0.8) for x, y, a in pts), 2) + '\n</g>'
    return defs, ice


def batch9():
    defs, ice = mug_ice('irish-mule', [(50, 40, 12), (66, 41.5, -8)])
    build_opaque('irish-mule', 'Irish Mule', 'copper-mug',
                 'Built from templates/glasses/copper-mug (opaque: #liquid is the surface ellipse). Irish whiskey, lime, ginger beer over ice: pale ginger gold with bubbles at the surface, ice cube tops poking up (templates/garnishes/ice-cube, clipped to the opening); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
                 '#E2C27A', defs=defs, ice=ice,
                 surface='<g fill="none" stroke="#FFFFFF" stroke-width="0.7" opacity="0.8"><circle cx="42" cy="35" r="0.8"/><circle cx="78" cy="34.6" r="0.9"/><circle cx="60" cy="36" r="0.6"/></g>',
                 rim=place('lime-wedge', 82, 37, 20, 0.85))
    build('jack-rose', 'Jack Rose', 'coupe',
          'Built from templates/glasses/coupe. Shaken calvados, lemon, grenadine: hazy rose pink with shaken froth; garnish: apple slice slit onto the rim (templates/garnishes/red-apple-slice).',
          '#DC5468', froth=('#F2A6B2', 2.5), rim=place('red-apple-slice', 102, 35, 14, 0.9))
    build('japanese-slipper', 'Japanese Slipper', 'cocktail-glass',
          f'Built from {CG}. Shaken Midori, Cointreau, lemon: bright melon green with thin shaken froth; garnish: honeydew melon slice slit onto the rim (templates/garnishes/melon-slice).',
          '#86C83A', froth=('#C6E79A', 2.5), rim=place('melon-slice', 99, 27, 16, 0.9))
    build('jasmine', 'Jasmine', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, Cointreau, Campari, lemon: hazy pale grapefruit pink with thin shaken froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#F0A494', froth=('#F8D0C6', 2.5), front=place('lemon-zest', 99, 25, -38))
    build('john-collins', 'John Collins', 'collins',
          'Built from templates/glasses/collins. Gin, lemon, sugar over ice topped with soda: pale cloudy lemon with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lemon slice slit onto the rim (templates/garnishes/lemon-wheel) with a maraschino cherry beside it (templates/garnishes/maraschino-cherry).',
          '#EEE6B8', ice=cubes(COL_ICE), rim=place('lemon-wheel', 81, 20, 10, 0.9),
          front=place('maraschino-cherry', 71, 22, -12, 0.75),
          layers=bubbles([(50, 46, 0.9), (78, 56, 0.8), (52, 82, 0.8), (76, 96, 0.9), (64, 104, 0.7), (60, 34, 0.8)]))
    defs, ice = mug_ice('kentucky-mule', [(50, 40, 12), (72, 41, -8)])
    build_opaque('kentucky-mule', 'Kentucky Mule', 'copper-mug',
                 'Built from templates/glasses/copper-mug (opaque: #liquid is the surface ellipse). Bourbon, lime, ginger beer over ice: amber ginger with bubbles at the surface, ice cube tops poking up (templates/garnishes/ice-cube, clipped to the opening); garnish: mint sprig standing in the drink (templates/garnishes/mint-sprig).',
                 '#C99A4E', defs=defs, ice=ice,
                 surface='<g fill="none" stroke="#FFFFFF" stroke-width="0.7" opacity="0.8"><circle cx="42" cy="35" r="0.8"/><circle cx="80" cy="34.6" r="0.9"/></g>',
                 rim=place('mint-sprig', 62, 37, 4, 0.62))
    build('kir-imperial', 'Kir Imperial', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Raspberry liqueur topped with Champagne: bubbly rosy pink, deeper at the bottom of the flute; garnish: raspberry dropped into the glass, resting at the bottom (templates/garnishes/raspberry), veiled.',
          '#E07A8C', y=18, in_glass=place('raspberry', 64, 59, 0, 0.75), veil=True,
          layers='<rect x="0" y="48" width="128" height="20" fill="#B83A58" opacity="0.5"/>\n'
                 + bubbles([(58, 28, 0.8), (68, 34, 0.9), (62, 42, 0.7), (70, 22, 0.7), (57, 48, 0.7), (66, 50, 0.8)]))
    build('last-word', 'Last Word', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, green Chartreuse, maraschino, lime: hazy pale chartreuse green with thin shaken froth. Recipe has no garnish.',
          '#C3CE68', froth=('#E2E6AA', 2.5))
    wedge = (place('lemon-wedge', 79, 78, 20, 0.95) + '\n'
             + '<g id="wedge-sugar" fill="#FFFDF6" stroke="#9C8460" stroke-width="0.35">'
             + ''.join(f'<rect x="{x}" y="{y}" width="1.1" height="1.1" transform="rotate(30 {x} {y})"/>' for x, y in [(80, 66), (83.5, 67), (86.5, 69.5), (77, 66.5), (81.5, 69.5), (88, 72.5), (85, 65), (78.5, 69)]) + '</g>')
    build('lemon-drop-shot', 'Lemon Drop Shot', 'shot-glass',
          'Built from templates/glasses/shot-glass. Shaken vodka, triple sec, lemon into a sugar-rimmed shot glass: hazy pale lemon with thin shaken froth; garnish: sugar rim (templates/garnishes/sugar-rim) and a sugared lemon wedge slit onto the rim (templates/garnishes/lemon-wedge, sprinkled with sugar crystals).',
          '#EFE39C', froth=('#F8F0C6', 2), rim=wedge, front=place('sugar-rim', 64, 72, 0, 1, sx=36 / 48))
    build('lillet-vive', 'Lillet Vive', 'wine-glass',
          'Built from templates/glasses/wine-glass. Lillet Blanc and tonic over ice and fruit: pale gold with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish (in the glass, with the ice): cucumber wheel (templates/garnishes/cucumber-wheel), strawberry slice (templates/garnishes/strawberry-slice) and mint leaves (templates/garnishes/mint-leaf); submerged parts veiled.',
          '#F0DE9E', y=34, ice=cubes(WINE_ICE),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (86, 38, 0.8)]),
          in_glass=place('cucumber-wheel', 50, 42, 0, 0.95) + '\n' + place('strawberry-slice', 78, 46, 15, 1.0) + '\n'
                   + place('mint-leaf', 62, 36, -20, 0.8) + '\n' + place('mint-leaf', 70, 60, 30, 0.7),
          veil=True)


def make_templates_batch10():
    r = random.Random(11)
    fl = []
    for _ in range(34):
        x, y = r.uniform(-23.5, 23), r.uniform(-1, 4.4)
        fl.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{r.uniform(0.8, 1.4):.1f}" height="{r.uniform(0.6, 1):.1f}" transform="rotate({r.randint(0, 89)} {x:.1f} {y:.1f})"/>')
    flecks = ''.join(fl)
    write_garnish_template('chili-salt-rim', 'Chili-Salt Rim',
                           'chili-salt crust for a 48px-wide rim (same construction as salt-rim): pale salmon band, white salt crystals, red chili flecks; origin = rim centre. Scale x to the rim width; draw in front of #glass-outline.',
                           rim_crust(48, '#F2D5C6', '#8E4A32', '#FFFFFF', seed=9) + f'\n<g fill="#D8341E">{flecks}</g>', sc=2.4)
    write_garnish_template('melon-ball', 'Melon Ball',
                           'scooped honeydew melon ball (r5) with a scoop-texture of tiny pits; origin = centre. Spear on a pick or drop into the drink.',
                           '<circle r="5" fill="#C9E893" stroke="#7FA040" stroke-width="1.1"/>\n'
                           '<g fill="#A9CF6E" opacity="0.8"><circle cx="1.6" cy="1.8" r="0.5"/><circle cx="-1.8" cy="2.2" r="0.45"/><circle cx="2.8" cy="-1" r="0.45"/><circle cx="0" cy="3.4" r="0.4"/><circle cx="-3" cy="0" r="0.4"/></g>\n'
                           '<ellipse cx="-1.8" cy="-2" rx="1.3" ry="1.9" transform="rotate(-30 -1.8 -2)" fill="#FFFFFF" opacity="0.65"/>', sc=7)


PITCHER_ICE = [
    [(48, 46, 8), (64, 45, -6), (80, 47, 10)],
    [(44, 60, -8), (58, 61, 6), (74, 60, -4)],
    [(50, 75, 10), (66, 76, -8), (80, 74, 5)],
    [(45, 90, -5), (60, 91, 8), (76, 90, -10)],
    [(52, 106, 6), (68, 107, -4), (81, 105, 9)],
]


def batch10():
    build('limoncello-spritz', 'Limoncello Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. Limoncello, Prosecco and soda over ice: bright pale lemon yellow with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish (in the glass, with the ice): lemon slice (templates/garnishes/lemon-wheel) and a small mint sprig (templates/garnishes/mint-sprig); submerged parts veiled.',
          '#F2DA56', y=34, ice=cubes(WINE_ICE),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (86, 38, 0.8), (52, 58, 0.8)]),
          in_glass=place('lemon-wheel', 77, 42, 0, 1.0) + '\n' + place('mint-sprig', 54, 50, -8, 0.5), veil=True)
    build('lynchburg-lemonade-pitcher', 'Lynchburg Lemonade (Pitcher)', 'pitcher',
          'Built from templates/glasses/pitcher. Tennessee whiskey, triple sec, lemon, ice, topped with lemon-lime soda: pale amber lemonade with bubbles, the pitcher full of overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheels floating among the ice (templates/garnishes/lemon-wheel), veiled.',
          '#E8C676', ice=cubes(PITCHER_ICE),
          layers=bubbles([(42, 50, 1), (86, 56, 0.9), (52, 84, 0.8), (84, 96, 1), (64, 112, 0.8), (70, 42, 0.9)]),
          in_glass=place('lemon-wheel', 54, 50, 0, 0.95) + '\n' + place('lemon-wheel', 77, 70, 0, 0.95) + '\n' + place('lemon-wheel', 58, 94, 0, 0.95), veil=True)
    build('manhattan', 'Manhattan', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, sweet vermouth, Angostura: clear deep reddish amber, no froth; garnish: maraschino cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#8C3618', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    build('margarita', 'Margarita', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Shaken tequila blanco, triple sec, lime: hazy pale lime with thin shaken froth; garnish: salt on half of the rim, the left half (templates/garnishes/salt-rim) and a lime wedge slit onto the right side of the rim (templates/garnishes/lime-wedge).',
          '#DCE09A', froth=('#EEF0C6', 2), rim=place('lime-wedge', 100, 30, 18, 0.9), front=place('salt-rim', 40, 26))
    build('martinez', 'Martinez', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, sweet vermouth, maraschino, orange bitters: clear ruby amber, no froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#9C3E24', front=place('lemon-zest', 99, 25, -38))
    build('mary-pickford', 'Mary Pickford', 'cocktail-glass',
          f'Built from {CG}. Shaken white rum, pineapple, maraschino, grenadine: hazy pink with a pineapple froth; garnish: maraschino cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#E6788A', froth=('#F6C2CA', 3), in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    pick = ('<g id="melon-ball-pick">\n'
            '  <path d="M68 70 L88 22" stroke="#A0703F" stroke-width="2" stroke-linecap="round"/>\n'
            '  <circle cx="88" cy="22" r="2" fill="#C1121F" stroke="#7F0A14" stroke-width="0.9"/>\n'
            + indent(place('melon-ball', 85, 30, 0, 1.1), 2) + '\n</g>')
    build('melon-ball', 'Melon Ball', 'highball',
          'Built from templates/glasses/highball. Vodka, Midori, pineapple over ice: bright melon green, overlapping cubes (templates/garnishes/ice-cube); garnish: melon ball on a pick leaning in the glass, the ball just above the rim (templates/garnishes/melon-ball).',
          '#A6D45E', ice=cubes(HB_ICE), front=pick)
    defs, ice = mug_ice('mexican-mule', [(50, 40, 12), (66, 41.5, -8)])
    build_opaque('mexican-mule', 'Mexican Mule', 'copper-mug',
                 'Built from templates/glasses/copper-mug (opaque: #liquid is the surface ellipse). Tequila blanco, lime, ginger beer over ice: pale ginger with bubbles at the surface, ice cube tops poking up (templates/garnishes/ice-cube, clipped to the opening); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
                 '#E8D492', defs=defs, ice=ice,
                 surface='<g fill="none" stroke="#FFFFFF" stroke-width="0.7" opacity="0.8"><circle cx="42" cy="35" r="0.8"/><circle cx="78" cy="34.6" r="0.9"/><circle cx="60" cy="36" r="0.6"/></g>',
                 rim=place('lime-wedge', 82, 37, 20, 0.85))
    build('mezcal-margarita', 'Mezcal Margarita', 'old-fashioned',
          'Built from templates/glasses/old-fashioned ("Rocks glass"). Shaken mezcal, Cointreau, lime, agave, strained over ice: hazy pale lime-gold with thin froth, overlapping cubes (templates/garnishes/ice-cube); garnish: chili-salt rim (templates/garnishes/chili-salt-rim).',
          '#D8D28C', froth=('#ECE8BE', 2), ice=cubes(OF_ICE), front=place('chili-salt-rim', 64, 54, 0, 1, sx=68 / 48))
    build('mezcal-negroni', 'Mezcal Negroni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Mezcal, Campari, sweet vermouth stirred over ice: clear deep red, overlapping cubes (templates/garnishes/ice-cube); garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#A01E22', ice=cubes(OF_ICE), front=place('orange-zest', 92, 56, -30))


def make_templates_batch11():
    write_garnish_template('cinnamon-stick', 'Cinnamon Stick',
                           'cinnamon quill (~5 x 34), vertical, origin = centre: rolled bark with seam lines and curled ends. Stand it in the drink (draw the part inside a clear glass veiled).',
                           '<rect x="-2.6" y="-17" width="5.2" height="34" rx="1.6" fill="#9A5228" stroke="#5E2E12" stroke-width="1"/>\n'
                           '<path d="M-0.6 -16 V16" stroke="#C07040" stroke-width="1" opacity="0.8"/>\n'
                           '<path d="M1.4 -15 V15" stroke="#6E3816" stroke-width="0.6" opacity="0.8"/>\n'
                           '<path d="M-2 -10 H2 M-2 -2 H2 M-2 7 H2" stroke="#6E3816" stroke-width="0.5" opacity="0.6"/>\n'
                           '<ellipse cx="0" cy="-17" rx="2.6" ry="1.1" fill="#7A3E1A" stroke="#5E2E12" stroke-width="0.6"/>\n'
                           '<path d="M-1.4 -17 C-0.6 -17.8 1 -17.6 1 -16.8" fill="none" stroke="#C07040" stroke-width="0.6"/>', sc=3)
    recolour_template('orange-zest', 'flamed-orange-zest', 'Flamed Orange Zest',
                      'strip of orange peel caramelised by flaming (~26 x 10): deeper orange with scorched brown edge and char spots; same shape as orange-zest. Drape over the rim.',
                      {'#F28C28': '#E0761C', '#B85C0A': '#5E300C', '#D9701A': '#6E3A10', '#FFF1D6': '#F6D9A8'}, 3.6)


def hb_crushed(slug):
    return crushed(slug, 42, 86, 34, 104, HB_MOUND, 40, 88, 16, 30, step=10)


def batch11():
    build('midori-sour', 'Midori Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken Midori, lemon, lime, sugar strained over ice with a splash of soda: bright melon green with thin froth and bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#88C83C', froth=('#C4E59A', 2), ice=cubes(OF_ICE), rim=place('lemon-wheel', 96, 50, 12, 0.95),
          front=place('maraschino-cherry', 86, 52, -12, 0.75),
          layers=bubbles([(40, 76, 0.9), (88, 84, 0.8), (50, 96, 0.8), (78, 100, 0.9)]))
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M21 36.5 C38 29 90 29 107 36.5 Z" fill="#CFDF8A" stroke="#ACC066" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.7"><circle cx="40" cy="34" r="0.8"/><circle cx="56" cy="32" r="0.7"/><circle cx="84" cy="33.6" r="0.8"/></g>\n'
            '  <g fill="#4E9A3A" opacity="0.7"><circle cx="48" cy="34.4" r="0.6"/><circle cx="90" cy="34.8" r="0.6"/></g>\n'
            '</g>')
    build('missionary-s-downfall', "Missionary's Downfall", 'coupe',
          'Built from templates/glasses/coupe. Blended white rum, peach brandy, lime, honey, mint, pineapple with crushed ice: thick opaque pale pineapple-green with ice-crystal specks and mint flecks, domed above the rim; garnish: mint sprig standing in the frozen drink (templates/garnishes/mint-sprig).',
          '#CFDF8A', y=37, above_rim=place('mint-sprig', 70, 35, 6, 0.55) + '\n' + dome,
          layers='<g id="frozen-texture"><g fill="#FFFFFF" opacity="0.7"><circle cx="34" cy="44" r="0.9"/><circle cx="58" cy="43" r="0.9"/><circle cx="82" cy="46" r="0.9"/><circle cx="52" cy="60" r="0.8"/><circle cx="76" cy="62" r="0.8"/></g>'
                 '<g fill="#4E9A3A" opacity="0.6"><circle cx="46" cy="50" r="0.7"/><circle cx="70" cy="55" r="0.7"/><circle cx="94" cy="44" r="0.6"/><circle cx="64" cy="48" r="0.6"/></g></g>')

    defs, ice, mound = hb_crushed('mojito')
    leaves = '\n'.join(place('mint-leaf', x, y, a, 0.8) for x, y, a in [(52, 52, 30), (74, 64, -40), (56, 82, -20), (72, 96, 50), (62, 72, 10)])
    build('mojito', 'Mojito', 'highball',
          'Built from templates/glasses/highball. Mint pressed with sugar and lime, rum, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with soda: near-clear pale lime with bubbles and muddled mint leaves among the ice (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and a lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E2EEC0', y=31, defs=defs, layers=leaves + '\n' + bubbles([(48, 60, 0.9), (80, 86, 0.8)]), ice=ice,
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound, rim=place('lime-wedge', 86, 32, 25))

    build('mudslide-shaken', 'Mudslide (Shaken)', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken vodka, coffee liqueur, Irish cream, strained over fresh ice: creamy coffee tan with a pale froth over the cubes (templates/garnishes/ice-cube); garnish: grated chocolate on the froth (templates/garnishes/grated-chocolate).',
          '#B08664', froth=('#DCC6AA', 3.5), ice=cubes(OF_ICE), front=place('grated-chocolate', 64, 67.5, 0, 1.0))

    stick = place('cinnamon-stick', 52, 26, -14, 1.0)
    build('mulled-wine', 'Mulled Wine', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Red wine heated with brandy, orange, honey and spices: deep ruby red, steam rising; garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), and a cinnamon stick standing in the drink (templates/garnishes/cinnamon-stick; the part under the surface is veiled, the part above the rim is clipped to sit above it).',
          '#6C1426', y=28, in_glass=stick, veil=True,
          defs='<clipPath id="mulled-wine-above-rim">\n  <rect x="0" y="0" width="128" height="22"/>\n</clipPath>',
          above_rim=steam([62, 72], 18) + f'\n<g id="cinnamon-above-rim" clip-path="url(#mulled-wine-above-rim)">\n{indent(stick, 2)}\n</g>',
          rim=place('orange-half-slice', 84, 25, 180, 0.95))
    build('negroni-sbagliato', 'Negroni Sbagliato', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Campari and sweet vermouth over ice topped with Prosecco: bright red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled.',
          '#B8242C', ice=cubes(OF_ICE), in_glass=place('orange-half-slice', 47, 64, -10, 1.3), veil=True,
          layers=bubbles([(40, 74, 0.9), (88, 80, 0.8), (52, 98, 0.8), (80, 96, 0.9), (64, 70, 0.7)]))

    defs, ice, mound = hb_crushed('nojito-strawberry')
    bits = '<g id="muddled-strawberry" fill="#C8202E" opacity="0.75"><circle cx="50" cy="96" r="1.6"/><circle cx="62" cy="100" r="1.4"/><circle cx="76" cy="94" r="1.6"/><circle cx="56" cy="88" r="1.2"/><circle cx="70" cy="102" r="1.3"/></g>'
    build('nojito-strawberry', 'Strawberry Nojito', 'highball',
          'Built from templates/glasses/highball. Muddled strawberries, mint, lime and syrup with crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with soda (no alcohol): pale strawberry pink with muddled fruit and mint leaves (templates/garnishes/mint-leaf); garnish: strawberry slit onto the rim (templates/garnishes/strawberry-slice) and a mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#EE8C96', y=31, defs=defs, ice=ice,
          layers=bits + '\n' + '\n'.join(place('mint-leaf', x, y, a, 0.75) for x, y, a in [(54, 56, 30), (74, 70, -40), (60, 84, 20)]),
          above_rim=place('mint-sprig', 62, 24, -6, 0.55) + '\n' + mound, rim=place('strawberry-slice', 85, 27, 18, 1.1))

    build('oaxaca-old-fashioned', 'Oaxaca Old Fashioned', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred reposado tequila, mezcal, agave, Angostura, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear warm amber; garnish: flamed orange zest draped over the rim (templates/garnishes/flamed-orange-zest).',
          '#B86E2C', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('flamed-orange-zest', 92, 56, -30))
    build('old-fashioned', 'Old Fashioned', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Sugar and bitters muddled, bourbon stirred over ice: clear deep amber, overlapping cubes (templates/garnishes/ice-cube); garnish: orange zest draped over the rim (templates/garnishes/orange-zest) and a cherry dropped in, resting on the ice (templates/garnishes/maraschino-cherry), veiled.',
          '#B0602A', ice=cubes(OF_ICE), in_glass=place('maraschino-cherry', 50, 76, -10, 0.85), veil=True,
          front=place('orange-zest', 92, 56, -30))
    build('old-pal', 'Old Pal', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, dry vermouth, Campari: clear red-amber, no froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#A8402A', front=place('lemon-zest', 99, 25, -38))


def make_templates_batch12():
    seeds = ''.join(f'<ellipse cx="{x}" cy="{y}" rx="0.7" ry="0.5" />' for x, y in [(-4.5, -0.6), (-2, 0.8), (0.6, -1), (3, 0.6), (5, -0.4), (-0.8, 1.6), (1.8, -1.8), (-3.4, -1.8)])
    write_garnish_template('passion-fruit-half', 'Half Passion Fruit',
                           'half passion fruit seen from slightly above (~20 x 13): wrinkled purple shell below, cut face (yellow-orange pulp with black seeds) on top; origin = centre of the cut face. Float it on the drink.',
                           '<path d="M-10 0 C-10 7 -5 11 0 11 C5 11 10 7 10 0 Z" fill="#5A2448" stroke="#341228" stroke-width="1.2" stroke-linejoin="round"/>\n'
                           '<path d="M-7 4 C-5 5 -3 4 -1 5.4 M2 6.4 C4 5.6 6 6.4 7.4 4.6" fill="none" stroke="#7A3A64" stroke-width="0.8" stroke-linecap="round"/>\n'
                           '<ellipse rx="10" ry="3.6" fill="#F7EAD0" stroke="#341228" stroke-width="1"/>\n'
                           '<ellipse rx="8.4" ry="2.8" fill="#F2AE24"/>\n'
                           f'<g fill="#1E120A">{seeds}</g>', sc=4.5)


def batch12():
    build('orange-blossom', 'Orange Blossom', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, orange juice, sweet vermouth: hazy orange amber with thin shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E68A42', froth=('#F6C28C', 2.5), front=place('orange-zest', 99, 25, -38))
    build('orgasm', 'Orgasm', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Amaretto, coffee liqueur, Irish cream and cream stirred over ice: opaque creamy tan, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#D0B08A', ice=cubes(OF_ICE))
    build('passion-fruit-spritz-0', 'Passion Fruit Spritz (0%)', 'wine-glass',
          'Built from templates/glasses/wine-glass. Passion fruit purée, lime, sugar topped with alcohol-free sparkling wine over ice: golden passion-fruit orange with bubbles and black seeds, overlapping cubes (templates/garnishes/ice-cube); garnish: half passion fruit floating on the drink, cut side up (templates/garnishes/passion-fruit-half).',
          '#F0B03C', y=36, ice=cubes(WINE_ICE),
          layers='<g id="passion-fruit-seeds" fill="#2A1A0E" opacity="0.8"><ellipse cx="50" cy="50" rx="0.8" ry="0.6"/><ellipse cx="78" cy="56" rx="0.8" ry="0.6"/><ellipse cx="62" cy="64" rx="0.8" ry="0.6"/><ellipse cx="70" cy="44" rx="0.7" ry="0.5"/><ellipse cx="56" cy="40" rx="0.7" ry="0.5"/></g>\n'
                 + bubbles([(46, 46, 1), (84, 48, 0.9), (60, 68, 0.8), (86, 40, 0.8)]),
          in_glass=place('passion-fruit-half', 70, 36, 6, 0.95))
    build('pegu-club', 'Pegu Club', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, orange curaçao, lime, Angostura and orange bitters: hazy pale orange-gold with thin shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E4BE6E', froth=('#F2DCA8', 2.5), rim=place('lime-wheel', 104, 20, 12, 0.95))
    build('perfect-martini', 'Perfect Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Stirred gin, dry and sweet vermouth: clear pale amber, no froth; garnish: lemon twist hooked over the rim, hanging into the drink (templates/garnishes/lemon-twist).',
          '#E6C68E', front=place('lemon-twist', 95, 36, 0, 0.85))
    pimms = (place('cucumber-wheel', 52, 48, 0, 0.9) + '\n' + place('strawberry-slice', 74, 60, 15, 1.0) + '\n'
             + place('orange-half-slice', 60, 80, -15, 1.0) + '\n' + place('mint-leaf', 72, 42, -30, 0.75))
    build('pimm-s-cup', "Pimm's Cup", 'highball',
          "Built from templates/glasses/highball. Pimm's No. 1 over ice with the fruit, topped with sparkling lemonade: clear reddish amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish (in the glass, with the ice): cucumber wheel (templates/garnishes/cucumber-wheel), strawberry slice (templates/garnishes/strawberry-slice), orange slice (templates/garnishes/orange-half-slice), mint leaf (templates/garnishes/mint-leaf), veiled; plus a mint sprig standing above the rim (templates/garnishes/mint-sprig).",
          '#B8562E', ice=cubes(HB_ICE), in_glass=pimms, veil=True, above_rim=place('mint-sprig', 66, 40, 6, 0.6),
          layers=bubbles([(46, 52, 1), (82, 66, 0.9), (50, 92, 0.8), (80, 100, 1)]))
    build('pisco-punch', 'Pisco Punch', 'wine-glass',
          'Built from templates/glasses/wine-glass. Shaken pisco, pineapple juice and syrup, lemon, cloves, strained over fresh ice and topped with white wine: hazy pale pineapple gold, overlapping cubes (templates/garnishes/ice-cube); garnish: pineapple wedge standing upright inside the drink, its top above the surface (templates/garnishes/pineapple-wedge) — the wine glass has no headroom above its rim, so per the rule the wedge goes inside the cocktail; submerged part veiled.',
          '#EED690', y=38, ice=cubes(WINE_ICE), in_glass=place('pineapple-wedge', 72, 54, 8, 0.92), veil=True)
    build('pussyfoot', 'Pussyfoot', 'coupe',
          'Built from templates/glasses/coupe. Shaken orange, lemon, grenadine, egg yolk (no alcohol): opaque rich orange with a thick froth; garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), behind #glass-outline.',
          '#F2A24A', y=40, froth=('#F8CE90', 4), rim=place('orange-half-slice', 101, 38, 180, 0.9))

    defs, ice, mound = hb_crushed('queen-s-park-swizzle')
    leaves = '\n'.join(place('mint-leaf', x, y, a, 0.8) for x, y, a in [(52, 96, 30), (72, 100, -40), (62, 90, 10), (78, 92, 40), (48, 102, -20)])
    build('queen-s-park-swizzle', "Queen's Park Swizzle", 'highball',
          "Built from templates/glasses/highball. Mint pressed in the glass, demerara rum, lime, demerara syrup swizzled with crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, Angostura floated on top: three layers — muddled mint at the bottom (templates/garnishes/mint-leaf), golden rum in the middle, red-brown bitters on top; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).",
          '#D8A858', y=31, defs=defs, ice=ice,
          layers='<rect id="layer-mint" x="0" y="86" width="128" height="20" fill="#7FA846" opacity="0.6"/>\n' + leaves + '\n'
                 '<rect id="layer-bitters" x="0" y="31" width="128" height="18" fill="#8E2A1C"/>\n'
                 '<rect x="0" y="49" width="128" height="6" fill="#8E2A1C" opacity="0.5"/>',
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound)
    build('rabo-de-galo', 'Rabo de Galo', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred cachaça, sweet vermouth, Cynar, Angostura, strained over fresh ice: clear deep red-brown, overlapping cubes (templates/garnishes/ice-cube); garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#7C301C', ice=cubes(OF_ICE), front=place('orange-zest', 92, 56, -30))


def batch13():
    cherry_in = place('maraschino-cherry', 64, 62, 0, 0.9)
    build('remember-the-maine', 'Remember the Maine', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, sweet vermouth, Cherry Heering, absinthe: clear deep cherry red-amber, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#7C2818', in_glass=cherry_in, veil=True)
    build('rob-roy-perfect', 'Rob Roy (Perfect)', 'cocktail-glass',
          f'Built from {CG}. Stirred Scotch, sweet and dry vermouth, Angostura: clear warm amber, no froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#B0602C', front=place('lemon-zest', 99, 25, -38))
    build('rose', 'Rose', 'cocktail-glass',
          f'Built from {CG}. Stirred dry vermouth, kirsch, raspberry syrup: clear pale rose pink, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#F0B0B4', in_glass=cherry_in, veil=True)
    build('roy-rogers', 'Roy Rogers', 'highball',
          'Built from templates/glasses/highball. Cola over ice with grenadine drizzled in: dark cola brown with bubbles, the grenadine sinking as a red tint at the bottom, overlapping cubes (templates/garnishes/ice-cube); garnish: maraschino cherry perched on the rim (templates/garnishes/maraschino-cherry). No alcohol.',
          '#4A2414', ice=cubes(HB_ICE), front=place('maraschino-cherry', 83, 26, -14, 0.85),
          layers='<rect id="layer-grenadine" x="0" y="88" width="128" height="18" fill="#9A1424" opacity="0.8"/>\n<rect x="0" y="80" width="128" height="8" fill="#9A1424" opacity="0.4"/>\n'
                 + bubbles([(46, 50, 1), (80, 60, 1.2), (48, 76, 0.9), (82, 84, 1), (70, 42, 0.9), (64, 66, 0.9)]))
    build('rum-old-fashioned', 'Rum Old Fashioned', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred aged rum, demerara syrup, Angostura and orange bitters, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear deep amber; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#A65A20', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('orange-zest', 92, 56, -30))
    build('rum-runner', 'Rum Runner', 'hurricane',
          'Built from templates/glasses/hurricane. Shaken aged and dark rum, banana and blackberry liqueurs, pineapple, orange, grenadine, strained over fresh ice: hazy red-orange, overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice) with a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#D85A30', y=30, ice=cubes(HURRICANE_ICE), rim=place('orange-half-slice', 80, 25, 180, 0.9),
          front=place('maraschino-cherry', 70, 21, -12, 0.8))

    defs, ice, mound = hb_crushed('rum-swizzle')
    build('rum-swizzle', 'Rum Swizzle', 'highball',
          'Built from templates/glasses/highball. Dark and gold rum, lime, falernum, sugar swizzled with crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, Angostura dashed on top: hazy amber with a red-brown bitters layer at the top; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#CC8A3E', y=31, defs=defs, ice=ice,
          layers='<rect id="layer-bitters" x="0" y="31" width="128" height="10" fill="#8E2A1C"/>\n<rect x="0" y="41" width="128" height="6" fill="#8E2A1C" opacity="0.45"/>',
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound)
    build('safe-sex-on-the-beach', 'Safe Sex on the Beach', 'highball',
          'Built from templates/glasses/highball. Peach nectar, orange and cranberry juice over ice (no alcohol): opaque coral red-orange, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim, curved side up (templates/garnishes/orange-half-slice), behind #glass-outline.',
          '#E8643E', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95))
    fruit = '\n'.join([place('orange-half-slice', 52, 44, -20, 0.6), place('lemon-wheel', 76, 50, 0, 0.5),
                       place('red-apple-slice', 60, 60, 25, 0.55), place('orange-half-slice', 80, 64, 30, 0.55),
                       place('red-apple-slice', 48, 54, -35, 0.5)])
    build('sangria', 'Sangria', 'wine-glass',
          'Built from templates/glasses/wine-glass ("Wine glass or Pitcher" maps to the wine glass). Red wine, brandy, triple sec, orange juice, sugar, chopped fruit, soda and ice: deep ruby red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: fruit pieces floating among the ice — small orange, lemon and apple pieces (templates/garnishes/orange-half-slice, lemon-wheel, red-apple-slice, scaled down), veiled.',
          '#7A1828', y=34, ice=cubes(WINE_ICE), in_glass=fruit, veil=True,
          layers=bubbles([(46, 44, 1), (84, 46, 0.9), (64, 68, 0.8)]))
    build('saturn', 'Saturn', 'coupe',
          'Built from templates/glasses/coupe ("Coupe or Tiki glass"). Flash-blended gin, lemon, passion fruit, falernum, orgeat with crushed ice: hazy golden passion-fruit yellow with a frothy top and ice-crystal specks; garnish: lemon peel draped over the rim (templates/garnishes/lemon-zest) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#EEC46C', y=39, froth=('#F8E2AC', 4), front=place('lemon-zest', 103, 37, -35) + '\n' + place('maraschino-cherry', 90, 33, -10, 0.8),
          layers='<g id="frozen-texture" fill="#FFFFFF" opacity="0.7"><circle cx="40" cy="50" r="0.8"/><circle cx="60" cy="56" r="0.8"/><circle cx="84" cy="50" r="0.8"/><circle cx="70" cy="62" r="0.7"/></g>')


def make_templates_batch14():
    petals = ''.join(f'<ellipse cx="0" cy="-5.2" rx="3.4" ry="5.6" transform="rotate({a})"/>' for a in range(0, 360, 60))
    inner = ''.join(f'<ellipse cx="0" cy="-3" rx="2.2" ry="3.4" transform="rotate({a})"/>' for a in range(30, 390, 60))
    write_garnish_template('gardenia', 'Gardenia',
                           'gardenia flower seen from above (~22 across): two rings of creamy white petals, pale yellow centre; origin = centre. Float it on the drink or ice (squash y ~0.7 for a side view).',
                           f'<g fill="#FFFDF4" stroke="#C9C2A6" stroke-width="0.8">{petals}</g>\n'
                           f'<g fill="#FBF6E2" stroke="#D6CFB0" stroke-width="0.6">{inner}</g>\n'
                           '<circle r="2" fill="#F2DC7A" stroke="#C9A93A" stroke-width="0.6"/>', sc=4.5)
    seeds = ''.join(f'<ellipse cx="{x}" cy="{y}" rx="0.6" ry="0.9" transform="rotate({a} {x} {y})"/>' for x, y, a in [(0, -1.8, 0), (1.7, -0.5, 70), (1, 1.5, 140), (-1, 1.5, 220), (-1.7, -0.5, 290)])
    write_garnish_template('jalapeno-slice', 'Jalapeño Slice',
                           'jalapeño ring (r5): dark green skin, pale green flesh, white pith and seeds; origin = centre. Float it on the drink or slit onto the rim.',
                           '<circle r="5" fill="#3E7A22" stroke="#244E12" stroke-width="0.9"/>\n'
                           '<circle r="3.8" fill="#B9D98C"/>\n'
                           '<circle r="2.6" fill="#E9F2D6" stroke="#CFE3B0" stroke-width="0.5"/>\n'
                           f'<g fill="#FFFBEA" stroke="#C9C2A6" stroke-width="0.3">{seeds}</g>', sc=8)


TB_MOUND = 'M16 54 C24 40 44 33 64 33 C84 33 104 40 112 54 Z'


def batch14():
    chip = 'scorpion-ice-chip'
    defs = (f'<clipPath id="scorpion-mound-clip">\n  <path d="{TB_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    mound = (f'<path d="{TB_MOUND}" fill="#E8F2F7"/>\n'
             f'<g clip-path="url(#scorpion-mound-clip)">\n  <path d="M18 54 C30 49 98 49 110 54 V56 H18 Z" fill="#F0A848" opacity="0.75"/>\n'
             f'{indent(chips(chip, 16, 112, 32, 56, 7, 4), 2)}\n</g>')
    build_opaque('scorpion', 'Scorpion', 'tiki-bowl',
                 'Built from templates/glasses/tiki-bowl ("Tiki bowl or Highball", opaque: #liquid is the surface ellipse). White rum, brandy, orange, lemon, orgeat briefly blended with crushed ice: hazy orange under a mound of crushed ice (templates/garnishes/crushed-ice-chip, multiplied); garnish: gardenia floating on the ice (templates/garnishes/gardenia), the first option of "gardenia or mint".',
                 '#F0A848', defs=defs, ice=mound, front=place('gardenia', 70, 38, 0, 1.1, sx=1.25))
    build('shandy', 'Shandy', 'pint-glass',
          'Built from templates/glasses/pint-glass. Lager topped with sparkling lemonade: pale golden with rising bubbles and a white head; garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#EED27A', y=26, froth=('#FBF6E4', 6), rim=place('lemon-wheel', 86, 18, 10, 0.95),
          layers=bubbles([(54, 44, 0.9), (70, 52, 0.8), (60, 66, 0.9), (74, 78, 0.8), (58, 90, 0.8), (68, 102, 0.7), (64, 112, 0.7), (50, 58, 0.7)]))

    defs, ice, mound = hb_crushed('sherry-cobbler')
    build('sherry-cobbler', 'Sherry Cobbler', 'highball',
          'Built from templates/glasses/highball. Amontillado and palo cortado sherry, sugar and pressed citrus, poured over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear sherry amber; garnish: orange and lemon wheels standing in the ice (templates/garnishes/orange-half-slice, lemon-wheel) and berries on the ice mound (templates/garnishes/raspberry, blackberry).',
          '#C88A3A', y=31, defs=defs, ice=ice,
          above_rim=place('lemon-wheel', 54, 20, -10, 0.9) + '\n' + place('orange-half-slice', 74, 22, 180, 0.95) + '\n' + mound,
          front=place('raspberry', 58, 20, -10, 0.7) + '\n' + place('blackberry', 67, 19, 15, 0.65) + '\n' + place('raspberry', 76, 21, 10, 0.7))
    build('siesta', 'Siesta', 'coupe',
          'Built from templates/glasses/coupe. Shaken tequila blanco, Campari, lime, grapefruit, sugar: hazy coral pink with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#EA7862', froth=('#F6B8A8', 2.5), front=place('grapefruit-zest', 103, 37, -35))
    build('snowball', 'Snowball', 'highball',
          'Built from templates/glasses/highball. Advocaat and lime over ice topped with sparkling lemonade: opaque creamy pale yellow with a light froth and bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#F4E4A0', froth=('#FBF4D6', 3), ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers=bubbles([(48, 60, 0.9), (80, 74, 0.8), (54, 96, 0.8)]))
    build('spicy-margarita', 'Spicy Margarita', 'old-fashioned',
          'Built from templates/glasses/old-fashioned ("Rocks glass"). Muddled jalapeño, tequila blanco, Cointreau, lime, agave, double-strained over ice: hazy pale lime with thin froth, overlapping cubes (templates/garnishes/ice-cube); garnish: jalapeño slice floating on the drink (templates/garnishes/jalapeno-slice) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#D8DC94', froth=('#ECEEC0', 2), ice=cubes(OF_ICE), rim=place('lime-wheel', 96, 50, 12, 0.95),
          front=place('jalapeno-slice', 56, 66.5, 0, 1.0, sx=1.3))
    build('spritzer', 'Spritzer', 'wine-glass',
          'Built from templates/glasses/wine-glass. Dry white wine over ice topped with soda: clear pale straw with bubbles, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#F2E8B4', y=34, ice=cubes(WINE_ICE),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1), (86, 38, 0.8)]))

    defs, ice, mound = crushed_old_fashioned('stinger-modern')
    build('stinger-modern', 'Stinger (Modern)', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken cognac and white crème de menthe strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear warm amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#D4A25C', y=57, defs=defs, ice=ice, above_rim=place('mint-sprig', 70, 50, 6, 0.75) + '\n' + mound)
    build('strawberry-margarita', 'Strawberry Margarita', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Shaken tequila blanco, triple sec, lime, strawberry purée: opaque strawberry pink-red with a pale froth; garnish: strawberry slit onto the rim (templates/garnishes/strawberry-slice).',
          '#E2506A', froth=('#F4A8B6', 2.5), rim=place('strawberry-slice', 104, 25, 18, 1.15))
    stick = place('cinnamon-stick', 52, 34, -12, 1.0)
    build('szarlotka', 'Szarlotka', 'highball',
          'Built from templates/glasses/highball. Żubrówka and cloudy apple juice over ice: hazy golden apple, overlapping cubes (templates/garnishes/ice-cube); garnish: apple slice slit onto the rim (templates/garnishes/red-apple-slice) and a cinnamon stick standing in the drink (templates/garnishes/cinnamon-stick; the part under the surface is veiled, the part above the rim is clipped).',
          '#E2B860', ice=cubes(HB_ICE), in_glass=stick, veil=True,
          defs='<clipPath id="szarlotka-above-rim">\n  <rect x="0" y="0" width="128" height="28"/>\n</clipPath>',
          above_rim=f'<g id="cinnamon-above-rim" clip-path="url(#szarlotka-above-rim)">\n{indent(stick, 2)}\n</g>',
          rim=place('red-apple-slice', 84, 30, 14, 0.9))


def make_templates_batch15():
    hatch = ''.join(f'<path d="M1.6 {y} L3.4 {y + 1.6} M3.4 {y} L1.6 {y + 1.6}"/>' for y in range(-16, 16, 3))
    write_garnish_template('pineapple-spear', 'Pineapple Spear',
                           'long pineapple spear (~7 x 34), vertical, origin = centre: pale yellow flesh, rind strip with hatching on the right, small leaves at the top. Stand it in the ice.',
                           '<path d="M-3.4 -17 H1.6 V17 H-3.4 Z" fill="#F9D65C" stroke="#C29A12" stroke-width="1" stroke-linejoin="round"/>\n'
                           '<path d="M1.6 -17 H3.6 V17 H1.6 Z" fill="#C58A3A" stroke="#6B4A1A" stroke-width="0.9" stroke-linejoin="round"/>\n'
                           f'<g stroke="#6B4A1A" stroke-width="0.5">{hatch}</g>\n'
                           '<path d="M-2 -14 V14" stroke="#FFF0A8" stroke-width="1" stroke-linecap="round"/>\n'
                           '<path d="M0 -17 C-1 -21 -3 -23 -5 -24 C-3 -21 -2 -19 -1.5 -17 Z M1 -17 C1.5 -21 3 -24 5 -25 C4 -22 3 -19 2.4 -17 Z" fill="#4E9A3A" stroke="#2F6B22" stroke-width="0.6" stroke-linejoin="round"/>', sc=3)
    leaves = ''.join(f'<path d="M{x} {y} C{x + d * 3} {y - 3} {x + d * 4} {y - 6} {x + d * 2} {y - 8} C{x + d} {y - 5} {x} {y - 3} {x} {y} Z"/>' for x, y, d in [(-1, -17, -1), (1, -18, 1), (0, -20, -0.6), (0.5, -21, 0.8)])
    write_garnish_template('celery-stalk', 'Celery Stalk',
                           'celery stalk (~8 x 50), vertical, origin = centre: pale green ribbed stalk widening at the base, leafy top. Stand it in a tall drink.',
                           '<path d="M-3 25 C-3.6 10 -2.6 -6 -1.8 -17 H1.8 C2.6 -6 3.6 10 3 25 Z" fill="#B8D884" stroke="#5E8A2E" stroke-width="1" stroke-linejoin="round"/>\n'
                           '<path d="M-1 24 C-1.4 10 -0.8 -4 -0.4 -16 M1.2 24 C1.4 10 1 -4 0.6 -16" fill="none" stroke="#8DB85A" stroke-width="0.7"/>\n'
                           f'<g fill="#5FA83A" stroke="#2F6B22" stroke-width="0.6" stroke-linejoin="round">{leaves}</g>', sc=2.2)


def batch15():
    chip = 'three-dots-and-a-dash-ice-chip'
    defs = (f'<clipPath id="three-dots-and-a-dash-mound-clip">\n  <path d="{TM_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    mound = (f'<path d="{TM_MOUND}" fill="#E8F2F7"/>\n'
             f'<path d="M44 26.5 C52 23 76 23 84 26.5" fill="none" stroke="#D8893A" stroke-width="2" opacity="0.6"/>\n'
             f'<g clip-path="url(#three-dots-and-a-dash-mound-clip)">\n{indent(chips(chip, 41, 87, 12, 28, 6, 3), 2)}\n</g>')
    cherries = ('<g id="cherry-pick">\n  <path d="M68 26 L90 9" stroke="#A0703F" stroke-width="1.8" stroke-linecap="round"/>\n'
                + '\n'.join(indent(place('maraschino-cherry', x, y, -20, 0.6), 2) for x, y in [(86, 14), (80.5, 18.2), (75, 22.4)]) + '\n</g>')
    build_opaque('three-dots-and-a-dash', 'Three Dots and a Dash', 'tiki-mug',
                 'Built from templates/glasses/tiki-mug ("Tiki glass", opaque: #liquid is the surface ellipse). Shaken rhum agricole, aged rum, falernum, allspice dram, honey, lime, orange, Angostura, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: amber at the surface; garnish: three cherries on a pick (templates/garnishes/maraschino-cherry — the "three dots") and a pineapple spear standing in the ice (templates/garnishes/pineapple-spear — the "dash").',
                 '#D8893A', defs=defs, spear=place('pineapple-spear', 52, 18, -8, 0.72), ice=mound, front=cherries)
    build('toronto', 'Toronto', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, Fernet-Branca, sugar, Angostura: clear deep amber-brown, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#8C4822', front=place('orange-zest', 99, 25, -38))
    build('twentieth-century', 'Twentieth Century', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, Lillet Blanc, white crème de cacao, lemon: hazy pale straw with shaken froth; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#E8DAA8', froth=('#F6EDCC', 2.5), front=place('lemon-zest', 103, 37, -35))
    build('vampiro', 'Vampiro', 'highball',
          'Built from templates/glasses/highball. Shaken tequila blanco, tomato, orange, lime, honey, Tabasco, salt, strained over fresh ice: opaque tomato red-orange, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#C8442E', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25))
    build('velvet-hammer', 'Velvet Hammer', 'cocktail-glass',
          f'Built from {CG}. Shaken Cointreau, white crème de cacao, cream: opaque creamy ivory with a cream froth. Recipe has no garnish.',
          '#F2E6CC', y=31, froth=('#FBF6EA', 4))
    stick = place('celery-stalk', 54, 44, -8, 1.15)
    build('virgin-mary', 'Virgin Mary', 'highball',
          'Built from templates/glasses/highball. Tomato juice, lemon, Worcestershire, Tabasco, celery salt, pepper stirred and strained over fresh ice (no alcohol): opaque tomato red with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: celery stalk standing in the drink (templates/garnishes/celery-stalk; the part under the surface is veiled, the part above the rim is clipped) and a lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#B42A1E', ice=cubes(HB_ICE), in_glass=stick, veil=True,
          defs='<clipPath id="virgin-mary-above-rim">\n  <rect x="0" y="0" width="128" height="28"/>\n</clipPath>',
          layers='<g id="pepper-specks" fill="#2A1408" opacity="0.8"><circle cx="48" cy="44" r="0.6"/><circle cx="72" cy="52" r="0.5"/><circle cx="82" cy="66" r="0.6"/><circle cx="56" cy="78" r="0.5"/><circle cx="76" cy="92" r="0.5"/></g>',
          above_rim=f'<g id="celery-above-rim" clip-path="url(#virgin-mary-above-rim)">\n{indent(stick, 2)}\n</g>',
          rim=place('lemon-wedge', 86, 32, 25))
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#F6ECC4" stroke="#DCCE96" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="74" cy="17" r="0.6"/></g>\n'
            '</g>')
    build('virgin-pina-colada', 'Virgin Piña Colada', 'hurricane',
          'Built from templates/glasses/hurricane. Blended pineapple juice, cream of coconut, lime with ice (no alcohol): thick opaque creamy pale yellow with ice-crystal specks, domed above the rim; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F6ECC4', y=23, above_rim=dome, rim=place('pineapple-wedge', 81, 31, 15, 0.72),
          layers='<g id="frozen-texture" fill="#FFFFFF" opacity="0.8"><circle cx="56" cy="40" r="0.8"/><circle cx="70" cy="50" r="0.7"/><circle cx="62" cy="64" r="0.8"/><circle cx="52" cy="80" r="0.7"/><circle cx="76" cy="84" r="0.8"/><circle cx="64" cy="94" r="0.7"/></g>')
    build('vodka-martini', 'Vodka Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Stirred vodka and dry vermouth: near-clear, no froth; garnish: lemon twist hooked over the rim, hanging into the drink (templates/garnishes/lemon-twist).',
          '#EEF1E6', front=place('lemon-twist', 95, 36, 0, 0.85))
    build('vodka-sour', 'Vodka Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Vodka, lemon, sugar, egg white, dry-shaken then shaken, strained over ice: pale cloudy lemon with a thick egg-white foam over the cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#E4D898', ice=cubes(OF_ICE), froth=('#FBF7E6', 6), rim=place('lemon-wheel', 96, 50, 12, 0.95))
    build('ward-eight', 'Ward Eight', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, lemon, orange, grenadine: hazy rosy amber with shaken froth; garnish: cherry dropped into the drink, resting at the bottom of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#D86A44', froth=('#F0AE92', 2.5), in_glass=place('maraschino-cherry', 64, 58, 0, 0.85), veil=True)


def batch16():
    defs, ice, mound = crushed_old_fashioned('whiskey-smash')
    build('whiskey-smash', 'Whiskey Smash', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Bourbon shaken with muddled lemon, sugar and mint, double-strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy lemony amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#D2A04E', y=57, defs=defs, ice=ice, above_rim=place('mint-sprig', 70, 50, 6, 0.75) + '\n' + mound)
    build('whisky-highball', 'Whisky Highball', 'highball',
          'Built from templates/glasses/highball. Scotch over ice topped with very cold soda: clear pale amber with lots of fine bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#E0B468', ice=cubes(HB_ICE), front=place('lemon-zest', 86, 31, -45, 0.85),
          layers=bubbles([(46, 48, 1), (80, 56, 0.9), (50, 70, 0.8), (82, 76, 1), (58, 92, 0.8), (76, 100, 0.9), (64, 62, 0.7), (48, 100, 0.8), (70, 42, 0.8)]))
    build('white-negroni', 'White Negroni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred gin, Suze, Lillet Blanc, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear pale golden yellow; garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#ECDC8E', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('lemon-zest', 92, 56, -30))
    build('woo-woo', 'Woo Woo', 'highball',
          'Built from templates/glasses/highball. Shaken vodka, peach schnapps, cranberry, strained over fresh ice: bright cranberry pink-red, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#D23E56', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25))
    build('wsciekly-pies-mad-dog', 'Wściekły Pies (Mad Dog)', 'shot-glass',
          'Built from templates/glasses/shot-glass. Layered: raspberry syrup at the bottom, clear vodka floated on top, Tabasco drops sinking through the vodka with faint red trails. Recipe has no garnish.',
          '#F1F3EA', y=78,
          layers='<rect id="layer-raspberry" x="0" y="94" width="128" height="12" fill="#B0122E"/>\n'
                 '<rect id="layer-boundary" x="0" y="93" width="128" height="1.4" fill="#C8405A" opacity="0.7"/>\n'
                 '<g id="tabasco-drops">\n'
                 '  <path d="M60 80 C60.5 83 59.5 85 60 88" fill="none" stroke="#D8341E" stroke-width="0.7" opacity="0.5"/>\n'
                 '  <path d="M68 80 C67.5 82 68.5 83 68 85" fill="none" stroke="#D8341E" stroke-width="0.7" opacity="0.5"/>\n'
                 '  <path d="M64 80 C64.5 84 63.5 87 64 91" fill="none" stroke="#D8341E" stroke-width="0.7" opacity="0.5"/>\n'
                 '  <g fill="#D8341E"><circle cx="60" cy="89" r="1.2"/><circle cx="68" cy="86" r="1.1"/><circle cx="64" cy="92" r="1.2"/></g>\n'
                 '</g>')


def make_templates_whiskey_sour():
    drops = [(-9, 0.2, 1.5), (-3, -0.8, 1.2), (3.5, 0.4, 1.6), (9.5, -0.4, 1.1)]
    body = ''.join(f'<ellipse cx="{x}" cy="{y}" rx="{r * 1.6:g}" ry="{r * 0.7:g}" fill="#8A2416" stroke="#5C140C" stroke-width="0.35"/>'
                   f'<ellipse cx="{x - r * 0.4:g}" cy="{y - r * 0.2:g}" rx="{r * 0.5:g}" ry="{r * 0.2:g}" fill="#C0503A" opacity="0.8"/>'
                   for x, y, r in drops)
    write_garnish_template('bitters-drops', 'Angostura Bitters Drops',
                           'a few drops of aromatic bitters dotted on foam, seen at a low angle (flattened ellipses, ~24 wide); origin = centre. '
                           'Place on the #foam surface (examples: whiskey-sour).', body, sc=4)


def batch_whiskey_sour():
    build('whiskey-sour', 'Whiskey Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Bourbon, lemon, sugar, egg white and Angostura, dry-shaken then shaken, double-strained over fresh ice: hazy golden whiskey with a thick white egg-white foam over the cubes (templates/garnishes/ice-cube); garnish: Angostura bitters drops on the foam (templates/garnishes/bitters-drops) and a maraschino cherry resting on the foam (templates/garnishes/maraschino-cherry).',
          '#D8AE5C', y=60, ice=cubes(OF_ICE), froth=('#FBF7EA', 9),
          front=place('bitters-drops', 56, 63, 0, 0.9) + '\n' + place('maraschino-cherry', 79, 59, -12, 0.8))


def batch_singapore_sling():
    build('singapore-sling', 'Singapore Sling', 'highball',
          'Built from templates/glasses/highball. Gin, Cherry Heering, Cointreau, Bénédictine, pineapple, lime, grenadine and Angostura, shaken and strained over fresh ice: hazy coral pink-red with a thin pale pink pineapple froth, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: pineapple slice slit onto the rim (templates/garnishes/pineapple-wedge) with a maraschino cherry beside it (templates/garnishes/maraschino-cherry).',
          '#E0605E', ice=cubes(HB_ICE), froth=('#F4B8AE', 3), rim=place('pineapple-wedge', 80, 37, 6, 0.8),
          front=place('maraschino-cherry', 70, 27, -12, 0.75))



def batch_moscow_mule():
    defs, ice = mug_ice('moscow-mule', [(48, 40.5, -10), (68, 41, 10)])
    build_opaque('moscow-mule', 'Moscow Mule', 'copper-mug',
                 'Built from templates/glasses/copper-mug (opaque: #liquid is the surface ellipse). Vodka and lime topped with ginger beer over ice: cloudy pale ginger-beer gold with bubbles at the surface, ice cube tops poking up (templates/garnishes/ice-cube, clipped to the opening); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
                 '#E4CB84', defs=defs, ice=ice,
                 surface='<g fill="none" stroke="#FFFFFF" stroke-width="0.7" opacity="0.8"><circle cx="41" cy="35.2" r="0.8"/><circle cx="58" cy="36" r="0.7"/><circle cx="79" cy="34.6" r="0.9"/><circle cx="74" cy="35.8" r="0.5"/></g>',
                 rim=place('lime-wedge', 82, 37, 20, 0.85))


FLUTE_BUBBLES = [(58, 26, 0.8), (68, 32, 0.9), (62, 42, 0.7), (70, 20, 0.7), (57, 50, 0.7), (66, 54, 0.8), (60, 14, 0.7)]
HB_BUBBLES = [(46, 50, 1), (80, 60, 1.1), (48, 78, 0.9), (82, 86, 1), (60, 102, 0.8), (70, 44, 0.9), (64, 66, 0.8)]


def batch17():
    """Twenty classics added 2026-12-09 (recipes posted through the admin API)."""
    cherry_cg = place('maraschino-cherry', 64, 62, 0, 0.9)
    build('pink-lady', 'Pink Lady', 'cocktail-glass',
          f'Built from {CG}. Gin, applejack, lemon, grenadine and egg white, dry-shaken then shaken: soft pink with a thick egg-white foam; garnish: maraschino cherry resting on the foam (templates/garnishes/maraschino-cherry).',
          '#E8899C', froth=('#FAE8EC', 5), front=place('maraschino-cherry', 76, 29, -12, 0.8))
    build('corn-n-oil', "Corn 'n' Oil", 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Falernum, lime and Angostura over ice with dark blackstrap rum floated on top: dark molasses brown ("oil") over a golden falernum band at the bottom (#layer-falernum), overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#4E2614', ice=cubes(OF_ICE), rim=place('lime-wedge', 94, 56, 22, 0.9),
          layers='<rect id="layer-falernum" x="0" y="92" width="128" height="12" fill="#C08A3A"/>\n'
                 '<rect id="layer-boundary" x="0" y="91.4" width="128" height="1.2" fill="#3A1C0E" opacity="0.6"/>')
    build('chilcano', 'Chilcano', 'highball',
          'Built from templates/glasses/highball. Pisco and lime topped with ginger ale and Angostura over ice: pale ginger gold with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E9CF86', ice=cubes(HB_ICE), rim=place('lime-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES))
    build('red-hook', 'Red Hook', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, Punt e Mes, maraschino: clear deep red-brown, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#7C2A1C', in_glass=cherry_cg, veil=True)
    build('seelbach', 'Seelbach', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Bourbon, Cointreau, Angostura and Peychaud\'s stirred, topped with Champagne: bubbly rosy amber; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E2A062', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('orange-zest', 80, 12, -40, 0.75))
    build('mexican-firing-squad', 'Mexican Firing Squad', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken reposado tequila, lime, grenadine, Angostura, strained over fresh ice: hazy pomegranate pink-red with thin shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#D9505E', froth=('#F09AA4', 2), ice=cubes(OF_ICE), rim=place('lime-wheel', 96, 50, 12, 0.95))
    build('blinker', 'Blinker', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, grapefruit juice, raspberry syrup: hazy coral pink with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#D86E5E', froth=('#F2B2A4', 2.5), front=place('grapefruit-zest', 103, 37, -35))
    build('ti-punch', "Ti' Punch", 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Rhum agricole, a squeezed lime coin and cane syrup stirred in the glass, served without ice: a short pour of near-clear pale straw. Recipe has no garnish.',
          '#EEE3B2', y=84)
    build('death-in-the-afternoon', 'Death in the Afternoon', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Absinthe topped with Champagne, which louches it: cloudy opalescent pale green with bubbles. Recipe has no garnish.',
          '#D9E4C4', y=14, layers=bubbles(FLUTE_BUBBLES))
    build('gin-rickey', 'Gin Rickey', 'highball',
          'Built from templates/glasses/highball. Gin and lime topped with soda over ice: near-clear with a faint lime tint and bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#EDF2D8', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('algonquin', 'Algonquin', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, dry vermouth, pineapple juice: hazy pale gold with a pineapple froth. Recipe has no garnish.',
          '#E3CB84', froth=('#F5E8BE', 3))
    build('cameron-s-kick', "Cameron's Kick", 'coupe',
          'Built from templates/glasses/coupe. Shaken Scotch, Irish whiskey, lemon, orgeat: hazy golden with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#DDB46A', froth=('#F2DCAA', 2.5), front=place('lemon-twist', 99, 46, 0, 0.85))
    build('widow-s-kiss', "Widow's Kiss", 'coupe',
          'Built from templates/glasses/coupe. Stirred calvados, Bénédictine, yellow Chartreuse, Angostura: clear deep golden amber, no froth; garnish: cherry dropped into the drink, resting at the bottom of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#B6782C', in_glass=place('maraschino-cherry', 64, 58, 0, 0.85), veil=True)
    build('diamondback', 'Diamondback', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, applejack, yellow Chartreuse: clear golden amber, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#C8963A', in_glass=cherry_cg, veil=True)
    build('revolver', 'Revolver', 'cocktail-glass',
          f'Built from {CG}. Stirred bourbon, coffee liqueur, orange bitters: clear dark mahogany, no froth; garnish: flamed orange zest draped over the rim (templates/garnishes/flamed-orange-zest).',
          '#5C2C16', front=place('flamed-orange-zest', 99, 25, -38))
    build('bitter-giuseppe', 'Bitter Giuseppe', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred Cynar, sweet vermouth, lemon, orange bitters, strained over fresh ice: clear near-black brown with a red cast, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#4A1E14', ice=cubes(OF_ICE), front=place('lemon-twist', 91, 64, 0, 0.85))
    build('little-italy', 'Little Italy', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, sweet vermouth, Cynar: clear deep reddish brown, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#6E2818', in_glass=cherry_cg, veil=True)
    build('japanese-cocktail', 'Japanese Cocktail', 'coupe',
          'Built from templates/glasses/coupe. Stirred cognac, orgeat, Angostura: clear warm amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B8722E', front=place('lemon-twist', 99, 46, 0, 0.85))
    build('morning-glory-fizz', 'Morning Glory Fizz', 'highball',
          'Built from templates/glasses/highball. Scotch, lemon, sugar, egg white and absinthe, dry-shaken then shaken, strained into a chilled glass without ice and topped with soda: pale cloudy straw with bubbles under a tall white egg-white head. Recipe has no garnish.',
          '#EAE0B8', y=36, froth=('#FBF8EC', 8), layers=bubbles(HB_BUBBLES))
    build('fish-house-punch', 'Fish House Punch', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken gold rum, cognac, peach brandy, lemon, sugar and water, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): hazy golden peach; garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#E2A24E', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), rim=place('lemon-wheel', 96, 50, 12, 0.95))


def batch18():
    """Ten more classics added 2026-12-09 (recipes posted through the admin API)."""
    coupe_bubbles = bubbles([(44, 46, 0.8), (84, 47, 0.9), (56, 54, 0.7), (72, 58, 0.8), (64, 48, 0.7)])
    build('bourbon-renewal', 'Bourbon Renewal', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken bourbon, lemon, crème de cassis, sugar, Angostura, strained over fresh ice: hazy blackcurrant ruby with thin shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#A8344A', froth=('#D9828E', 2), ice=cubes(OF_ICE), rim=place('lemon-wheel', 96, 50, 12, 0.95))
    build('monte-cassino', 'Monte Cassino', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, Bénédictine, yellow Chartreuse, lemon: hazy golden yellow with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#E2BE5A', froth=('#F3DE9E', 2.5), front=place('lemon-twist', 99, 46, 0, 0.85))
    build('la-louisiane', 'La Louisiane', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, sweet vermouth, Bénédictine, absinthe, Peychaud\'s: clear deep reddish amber, no froth; garnish: cherry dropped into the drink, resting at the bottom of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#8E3A20', in_glass=place('maraschino-cherry', 64, 58, 0, 0.85), veil=True)
    build('brandy-milk-punch', 'Brandy Milk Punch', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken brandy, whole milk, sugar, vanilla, strained over fresh ice: creamy off-white with a light milk froth over the cubes (templates/garnishes/ice-cube); garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#EFE4CC', ice=cubes(OF_ICE), froth=('#FAF4E6', 4), front=place('nutmeg-dust', 64, 68.5, 0, 0.9))
    build('eastside', 'Eastside', 'coupe',
          'Built from templates/glasses/coupe. Muddled cucumber and mint, gin, lime, sugar, shaken and double strained: hazy pale cucumber green with shaken froth; garnish: cucumber wheel slit onto the rim (templates/garnishes/cucumber-wheel), behind #glass-outline.',
          '#CFE3A4', froth=('#E8F1CF', 2.5), rim=place('cucumber-wheel', 104, 32, 12, 0.9))
    build('airmail', 'Airmail', 'coupe',
          'Built from templates/glasses/coupe. Shaken gold rum, lime, honey syrup, topped with Champagne: bubbly pale honey gold; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#EBCF84', layers=coupe_bubbles, rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('kingston-negroni', 'Kingston Negroni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred Jamaican rum, Campari, sweet vermouth, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear deep red; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#8E1E1E', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('orange-zest', 92, 56, -30))
    build('rosita', 'Rosita', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred reposado tequila, Campari, sweet and dry vermouth, Angostura, strained over fresh ice: clear rosy red, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B8323A', ice=cubes(OF_ICE), front=place('lemon-twist', 91, 64, 0, 0.85))
    build('lion-s-tail', "Lion's Tail", 'coupe',
          'Built from templates/glasses/coupe. Shaken bourbon, allspice dram, lime, sugar, Angostura: hazy deep amber with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B0682C', froth=('#DCA470', 2.5), front=place('lemon-twist', 99, 46, 0, 0.85))
    build('ranch-water', 'Ranch Water', 'highball',
          'Built from templates/glasses/highball. Tequila blanco and lime topped with sparkling mineral water over ice: near-clear with a faint lime tint and lots of bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E9F0D2', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers=bubbles(HB_BUBBLES + [(56, 58, 0.8), (74, 92, 0.9), (52, 40, 0.7)]))


def batch19():
    """Ten more classics added 2026-12-09 (recipes posted through the admin API)."""
    build('bloody-maria', 'Bloody Maria', 'highball',
          'Built from templates/glasses/highball. Tequila, tomato juice, lime, Worcestershire, Tabasco, celery salt and pepper shaken gently, strained over fresh ice: opaque tomato red with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#B8301F', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers='<g id="pepper-specks" fill="#2A1408" opacity="0.8"><circle cx="48" cy="44" r="0.6"/><circle cx="72" cy="52" r="0.5"/><circle cx="82" cy="66" r="0.6"/><circle cx="56" cy="78" r="0.5"/><circle cx="76" cy="92" r="0.5"/></g>')
    build('brave-bull', 'Brave Bull', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Tequila and coffee liqueur built over ice: clear dark coffee brown, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#3C1E10', ice=cubes(OF_ICE), front=place('lemon-twist', 91, 64, 0, 0.85))
    build('matador', 'Matador', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken tequila, pineapple juice, lime, strained over fresh ice: hazy pineapple yellow with a pineapple froth, overlapping cubes (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#EDD176', froth=('#F8E7B0', 3), ice=cubes(OF_ICE), rim=place('pineapple-wedge', 90, 52, 10, 0.75))
    build('greenpoint', 'Greenpoint', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, sweet vermouth, yellow Chartreuse, Angostura and orange bitters: clear warm amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B0702A', front=place('lemon-twist', 99, 46, 0, 0.85))
    build('industry-sour', 'Industry Sour', 'coupe',
          'Built from templates/glasses/coupe. Shaken Fernet-Branca, green Chartreuse, lime, sugar: murky olive brown with shaken froth. Recipe has no garnish.',
          '#5E5426', froth=('#A69A62', 2.5))
    defs, ice, mound = crushed_old_fashioned('bitter-mai-tai')
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 72, 52, 0, 0.85), 2) + '\n</g>'
    build('bitter-mai-tai', 'Bitter Mai Tai', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken Campari, Jamaican rum, orange curaçao, orgeat, lime, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy Campari orange-red; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#D4503A', y=57, defs=defs, ice=ice, above_rim=mint + '\n' + mound)
    build('fitzgerald', 'Fitzgerald', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken gin, lemon, sugar, Angostura, strained over fresh ice: hazy pale lemon with a faint pink cast and thin shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#E6D296', froth=('#F5EBCB', 2), ice=cubes(OF_ICE), rim=place('lemon-wedge', 94, 56, 22, 0.9))
    build('southside-royale', 'Southside Royale', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Gin, mint, lime and sugar shaken and double strained, topped with Champagne: bubbly pale mint gold; garnish: single mint leaf floating on the drink (templates/garnishes/mint-leaf).',
          '#E2E6AE', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('mint-leaf', 66, 16.5, -10, 0.7, sx=0.8))
    build('jalisco-flower', 'Jalisco Flower', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Reposado tequila, St-Germain and grapefruit juice shaken and strained, topped with Champagne: bubbly pale grapefruit blush; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#F0C2A4', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('grapefruit-zest', 80, 12, -40, 0.75))
    build('pink-gin', 'Pink Gin', 'coupe',
          'Built from templates/glasses/coupe. Stirred gin and Angostura: clear pale pink, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#EFC2BC', front=place('lemon-twist', 99, 46, 0, 0.85))


def batch20():
    """Ten more classics added 2026-12-09 (recipes posted through the admin API)."""
    lime_wheel_coupe = place('lime-wheel', 104, 32, 12, 0.9)
    twist_coupe = place('lemon-twist', 99, 46, 0, 0.85)
    build('toreador', 'Toreador', 'coupe',
          'Built from templates/glasses/coupe. Shaken tequila blanco, apricot brandy, lime: hazy apricot gold with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E6AE5E', froth=('#F5D6A0', 2.5), rim=lime_wheel_coupe)
    build('bensonhurst', 'Bensonhurst', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, dry vermouth, maraschino, Cynar: clear pale golden amber, no froth. Recipe has no garnish.',
          '#D4A458')
    build('cuban-manhattan', 'Cuban Manhattan', 'cocktail-glass',
          f'Built from {CG}. Stirred aged rum, sweet vermouth, Angostura: clear deep reddish brown, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#7C381C', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    build('brandy-daisy', 'Brandy Daisy', 'coupe',
          'Built from templates/glasses/coupe. Shaken brandy, orange curaçao, lemon, topped with a splash of soda: hazy golden amber with thin froth and a few bubbles; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#DFAA5C', froth=('#F2D49E', 2), front=twist_coupe,
          layers=bubbles([(46, 50, 0.8), (82, 50, 0.9), (60, 58, 0.7), (72, 54, 0.8)]))
    build('bajan-rum-punch', 'Bajan Rum Punch', 'highball',
          'Built from templates/glasses/highball. Lime, sugar, gold rum, water and Angostura shaken, strained over fresh ice: hazy warm amber, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: grated nutmeg on the surface (templates/garnishes/nutmeg-dust).',
          '#D89E50', ice=cubes(HB_ICE), front=place('nutmeg-dust', 64, 39.5, 0, 0.8))
    build('fifty-fifty-martini', 'Fifty-Fifty Martini', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, dry vermouth, orange bitters: near-clear pale straw, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#EEE4C0', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('honeysuckle', 'Honeysuckle', 'coupe',
          'Built from templates/glasses/coupe. Shaken white rum, lime, honey syrup: hazy pale honey with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E6D898', froth=('#F4ECC8', 2.5), rim=lime_wheel_coupe)
    build('honeymoon', 'Honeymoon', 'coupe',
          'Built from templates/glasses/coupe. Shaken calvados, Bénédictine, orange curaçao, lemon: hazy deep golden amber with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#D49A48', froth=('#EECB90', 2.5), front=twist_coupe)
    build('mamie-taylor', 'Mamie Taylor', 'highball',
          'Built from templates/glasses/highball. Scotch and lime topped with ginger beer over ice: cloudy ginger amber with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#D6AE5E', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('scofflaw', 'Scofflaw', 'coupe',
          'Built from templates/glasses/coupe. Shaken rye, dry vermouth, lemon, grenadine, orange bitters: hazy rosy amber with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#D67E64', froth=('#EFB6A2', 2.5), front=place('orange-zest', 103, 37, -35))


def batch21():
    """Ten more classics added 2026-12-09 (recipes posted through the admin API)."""
    twist_coupe = place('lemon-twist', 99, 46, 0, 0.85)
    orange_coupe = place('orange-zest', 103, 37, -35)
    build('twelve-mile-limit', 'Twelve Mile Limit', 'coupe',
          'Built from templates/glasses/coupe. Shaken white rum, rye, brandy, grenadine, lemon: hazy rosy amber with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#D6724E', froth=('#EEB09A', 2.5), front=twist_coupe)
    build('star-cocktail', 'Star Cocktail', 'coupe',
          'Built from templates/glasses/coupe. Stirred calvados, sweet vermouth, Angostura: clear deep reddish amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#8E3C22', front=orange_coupe)
    build('presbyterian', 'Presbyterian', 'highball',
          'Built from templates/glasses/highball. Scotch topped with ginger ale and soda over ice: pale ginger amber with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#E0C27C', ice=cubes(HB_ICE), layers=bubbles(HB_BUBBLES), front=place('lemon-twist', 82, 38, 0, 0.85))
    build('leap-year', 'Leap Year', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, Grand Marnier, sweet vermouth, lemon: hazy pale amber with thin shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#E4BC76', froth=('#F3DCAE', 2), front=place('lemon-twist', 95, 34, 0, 0.85))
    build('satan-s-whiskers', "Satan's Whiskers", 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, sweet and dry vermouth, orange juice, Grand Marnier, orange bitters: hazy orange amber with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#DE9856', froth=('#F1C896', 2.5), front=orange_coupe)
    build('journalist', 'Journalist', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, dry and sweet vermouth, triple sec, lemon, Angostura: hazy pale amber with thin shaken froth. Recipe has no garnish.',
          '#E0C286', froth=('#F1DFB4', 2))
    defs, ice, mound = crushed_old_fashioned('port-light')
    build('port-light', 'Port Light', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken bourbon, lemon, passion fruit syrup, grenadine, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy passion-fruit orange-red. Recipe has no garnish.',
          '#D6763E', y=57, defs=defs, ice=ice, above_rim=mound)
    build('boothby', 'Boothby', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, sweet vermouth, Angostura and orange bitters, topped with Champagne: reddish amber with a few bubbles; garnish: cherry dropped into the drink, resting at the bottom of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#9C4826', in_glass=place('maraschino-cherry', 64, 58, 0, 0.85), veil=True,
          layers=bubbles([(46, 48, 0.8), (82, 48, 0.9), (56, 56, 0.7), (74, 54, 0.8)]))
    build('royal-hawaiian', 'Royal Hawaiian', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, pineapple juice, lemon, orgeat: hazy pale pineapple cream with a pineapple froth. Recipe has no garnish.',
          '#ECD99A', froth=('#F8EDC6', 3))
    build('chrysanthemum', 'Chrysanthemum', 'coupe',
          'Built from templates/glasses/coupe. Stirred dry vermouth, Bénédictine, absinthe: clear pale gold, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E0C07A', front=orange_coupe)


def batch22():
    """Ten more drinks added 2026-12-09 (recipes posted through the admin API)."""
    build('income-tax', 'Income Tax', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, dry and sweet vermouth, orange juice, Angostura: hazy orange amber with thin shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E0A45E', froth=('#F2CC9A', 2), front=place('orange-zest', 99, 25, -38))
    build('periodista', 'Periodista', 'coupe',
          'Built from templates/glasses/coupe. Shaken aged rum, apricot brandy, triple sec, lime: hazy apricot amber with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#C8843C', froth=('#E8BE88', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('kentucky-buck', 'Kentucky Buck', 'highball',
          'Built from templates/glasses/highball. Muddled strawberry, bourbon, lemon, sugar, Angostura shaken, strained over fresh ice and topped with ginger beer: hazy strawberry-ginger amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#CE8654', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES))
    build('gin-buck', 'Gin Buck', 'highball',
          'Built from templates/glasses/highball. Gin and lemon topped with ginger ale over ice: pale ginger straw with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#ECE2B6', ice=cubes(HB_ICE), rim=place('lemon-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('lucien-gaudin', 'Lucien Gaudin', 'coupe',
          'Built from templates/glasses/coupe. Stirred gin, Campari, Cointreau, dry vermouth: clear coral red, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#D8574A', front=place('orange-zest', 103, 37, -35))
    build('rebujito', 'Rebujito', 'highball',
          'Built from templates/glasses/highball. Fino sherry topped with lemon-lime soda over ice: pale straw with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: mint sprig standing in the ice, its foot hidden by the rim (templates/garnishes/mint-sprig).',
          '#EEE8BE', ice=cubes(HB_ICE), layers=bubbles(HB_BUBBLES), rim=place('mint-sprig', 74, 30, 6, 0.62))
    build('kalimotxo', 'Kalimotxo', 'highball',
          'Built from templates/glasses/highball. Red wine topped with cola over ice: near-black wine-cola red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#4C1A1E', ice=cubes(HB_ICE), rim=place('lemon-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('tinto-de-verano', 'Tinto de Verano', 'wine-glass',
          'Built from templates/glasses/wine-glass. Red wine topped with lemon soda over ice: bright ruby red with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#8C1E2C', y=34, ice=cubes(WINE_ICE), rim=place('lemon-wedge', 86, 16, 20, 0.85),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (86, 38, 0.8)]))
    build('spaghett', 'Spaghett', 'pint-glass',
          'Built from templates/glasses/pint-glass. Lager with Aperol and lemon: hazy orange-amber with rising bubbles and a white head. Recipe has no garnish.',
          '#EE9E3E', y=26, froth=('#FBEEDC', 5),
          layers=bubbles([(54, 44, 0.9), (70, 52, 0.8), (60, 66, 0.9), (74, 78, 0.8), (58, 90, 0.8), (68, 102, 0.7), (64, 112, 0.7), (50, 58, 0.7)]))
    build('rattlesnake', 'Rattlesnake', 'coupe',
          'Built from templates/glasses/coupe. Rye, lemon, sugar, egg white and absinthe, dry-shaken then shaken: pale cloudy straw with a thick egg-white foam. Recipe has no garnish.',
          '#E2CC8C', y=40, froth=('#FBF5E4', 5))


def batch23():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    build('mezcal-mule', 'Mezcal Mule', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Muddled cucumber, mezcal, lime, passion fruit purée, agave, shaken and double strained over fresh ice, topped with ginger beer: hazy passion-fruit gold with thin froth and bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: cucumber wheel slit onto the rim (templates/garnishes/cucumber-wheel).',
          '#E6B24E', froth=('#F4D896', 2), ice=cubes(OF_ICE), rim=place('cucumber-wheel', 96, 50, 12, 0.95),
          layers=bubbles([(44, 70, 0.9), (84, 76, 0.8), (52, 92, 0.8), (76, 98, 0.7)]))
    build('improved-whiskey-cocktail', 'Improved Whiskey Cocktail', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred rye, maraschino, sugar, absinthe, Angostura, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear deep amber; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#A85E24', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('lemon-twist', 91, 64, 0, 0.85))
    build('irish-maid', 'Irish Maid', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Muddled cucumber, Irish whiskey, St-Germain, lemon, sugar, shaken and strained over fresh ice: hazy pale golden with a cucumber cast and thin froth, overlapping cubes (templates/garnishes/ice-cube); garnish: cucumber wheel slit onto the rim (templates/garnishes/cucumber-wheel).',
          '#DCCB86', froth=('#EEE6BC', 2), ice=cubes(OF_ICE), rim=place('cucumber-wheel', 96, 50, 12, 0.95))
    build('emerald', 'Emerald', 'coupe',
          'Built from templates/glasses/coupe. Stirred Irish whiskey, sweet vermouth, orange bitters: clear reddish amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#94461F', front=place('orange-zest', 103, 37, -35))
    build('metropolitan', 'Metropolitan', 'cocktail-glass',
          f'Built from {CG}. Stirred brandy, sweet vermouth, sugar, Angostura: clear deep reddish brown, no froth. Recipe has no garnish.',
          '#844020')
    build('saratoga', 'Saratoga', 'cocktail-glass',
          f'Built from {CG}. Stirred brandy, rye, sweet vermouth, Angostura: clear reddish amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#8E4620', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('harvard', 'Harvard', 'coupe',
          'Built from templates/glasses/coupe. Stirred cognac, sweet vermouth, sugar, Angostura, topped with a splash of soda: reddish amber with a few bubbles; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#8C3E20', front=place('orange-zest', 103, 37, -35),
          layers=bubbles([(46, 48, 0.8), (82, 48, 0.9), (58, 56, 0.7), (72, 54, 0.8)]))
    build('lime-rickey', 'Lime Rickey', 'highball',
          'Built from templates/glasses/highball. Lime and sugar topped with soda over ice (no alcohol): near-clear pale lime with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E8F0CC', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    defs, ice, mound = crushed_old_fashioned('test-pilot')
    build('test-pilot', 'Test Pilot', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken Jamaican and white rum, Cointreau, falernum, lime, Angostura, absinthe, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy golden amber. Recipe has no garnish.',
          '#D49A4C', y=57, defs=defs, ice=ice, above_rim=mound)
    build('daiquiri-mulata', 'Daiquiri Mulata', 'coupe',
          'Built from templates/glasses/coupe. Shaken aged rum, lime, dark crème de cacao, demerara syrup: hazy cocoa brown with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#8A5A32', froth=('#C49A72', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))


def batch24():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    orange_hb = place('orange-half-slice', 84, 31, 180, 0.95)
    defs, ice, mound = crushed_old_fashioned('absinthe-frappe')
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 72, 52, 0, 0.85), 2) + '\n</g>'
    build('absinthe-frappe', 'Absinthe Frappé', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Absinthe and sugar shaken, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, with a splash of soda: cloudy louched pale green; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#C6DAA6', y=57, defs=defs, ice=ice, above_rim=mint + '\n' + mound)
    build('milano-torino', 'Milano-Torino', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Campari and sweet vermouth built over ice: clear deep red, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled.',
          '#8E1E1E', ice=cubes(OF_ICE), in_glass=place('orange-half-slice', 47, 64, -10, 1.3), veil=True)
    build('st-germain-spritz', 'St-Germain Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. St-Germain topped with prosecco and soda over ice: bubbly pale elderflower gold, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#F0E4B2', y=34, ice=cubes(WINE_ICE), front=place('lemon-twist', 86, 22, 0, 0.85),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (86, 38, 0.8), (56, 58, 0.7)]))
    build('colorado-bulldog', 'Colorado Bulldog', 'highball',
          'Built from templates/glasses/highball. Vodka, coffee liqueur and cream topped with cola over ice: creamy cola-coffee brown with bubbles, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#9A6C4A', ice=cubes(HB_ICE), layers=bubbles(HB_BUBBLES))
    build('toasted-almond', 'Toasted Almond', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken amaretto, coffee liqueur, cream, strained over fresh ice: creamy tan with a pale froth over the cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#C29E7C', froth=('#E2CCB0', 3), ice=cubes(OF_ICE))
    build('bocce-ball', 'Bocce Ball', 'highball',
          'Built from templates/glasses/highball. Amaretto and orange juice topped with soda over ice: pale hazy orange with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F2B65E', ice=cubes(HB_ICE), rim=orange_hb, layers=bubbles(HB_BUBBLES))
    build('freddie-fudpucker', 'Freddie Fudpucker', 'highball',
          'Built from templates/glasses/highball. Tequila and orange juice over ice with Galliano floated on top: orange with a thin golden-yellow Galliano layer at the top, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F4A23A', ice=cubes(HB_ICE), rim=orange_hb,
          layers='<rect id="layer-galliano" x="0" y="38" width="128" height="5" fill="#F2D23E"/>\n<rect x="0" y="43" width="128" height="3" fill="#F2D23E" opacity="0.5"/>')
    build('madras', 'Madras', 'highball',
          'Built from templates/glasses/highball. Vodka and cranberry over ice, topped with orange juice: cranberry red blushing to orange at the top, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#C63C48', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers='<rect x="0" y="38" width="128" height="10" fill="#F08A48" opacity="0.6"/>')
    build('long-beach-iced-tea', 'Long Beach Iced Tea', 'highball',
          'Built from templates/glasses/highball. Vodka, gin, rum, tequila, triple sec, lemon and sugar shaken, strained over fresh ice and topped with cranberry: hazy cranberry rose, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#C9505A', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10))
    build('brandy-sour', 'Brandy Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken brandy, lemon, sugar, Angostura, strained over fresh ice: hazy golden amber with thin shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#D6A256', froth=('#F0D6A0', 2), ice=cubes(OF_ICE), rim=place('lemon-wedge', 94, 56, 22, 0.9))


def batch25():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    build('blue-margarita', 'Blue Margarita', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Shaken tequila blanco, blue curaçao, lime: bright hazy turquoise-blue with thin shaken froth; garnish: salt rim around the whole rim (templates/garnishes/salt-rim, two copies side by side) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#3AA6D0', froth=('#9ED4E8', 2), rim=place('lime-wheel', 106, 22, 12, 0.9),
          front=place('salt-rim', 40, 26) + '\n' + place('salt-rim', 88, 26))
    build('electric-lemonade', 'Electric Lemonade', 'highball',
          'Built from templates/glasses/highball. Vodka, blue curaçao and sweet & sour shaken, strained over fresh ice and topped with lemon-lime soda: bright electric blue with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#3FA8D8', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES))
    build('el-capitan', 'El Capitán', 'coupe',
          'Built from templates/glasses/coupe. Stirred pisco, sweet vermouth, Angostura: clear reddish amber, no froth; garnish: green olive on a pick leaning in the glass (templates/garnishes/olive-pick), submerged part veiled.',
          '#9C4A24', in_glass=place('olive-pick', 66, 48, 0, 0.9), veil=True)
    texture = ('<g id="frozen-texture" fill="#FFFFFF" opacity="0.7"><circle cx="52" cy="44" r="0.8"/><circle cx="72" cy="52" r="0.7"/>'
               '<circle cx="60" cy="66" r="0.8"/><circle cx="78" cy="78" r="0.7"/><circle cx="50" cy="88" r="0.8"/><circle cx="66" cy="98" r="0.7"/></g>')
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M41 28.5 C43 17 85 17 87 28.5 Z" fill="#F2EBDA" stroke="#D2C6AA" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="52" cy="24" r="0.7"/><circle cx="64" cy="20" r="0.7"/><circle cx="76" cy="24.5" r="0.6"/></g>\n'
            '</g>')
    build('batida-de-coco', 'Batida de Coco', 'highball',
          'Built from templates/glasses/highball. Blended cachaça, cream of coconut, sweetened condensed milk with ice: thick opaque coconut cream with ice-crystal specks, domed above the rim. Recipe has no garnish.',
          '#F2EBDA', y=29, layers=texture, above_rim=dome)
    build('buck-s-fizz', "Buck's Fizz", 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Orange juice topped with Champagne, no ice: bubbly pale orange. Recipe has no garnish.',
          '#F4BE5C', y=16, layers=bubbles(FLUTE_BUBBLES))
    build('poinsettia', 'Poinsettia', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Cranberry juice and triple sec topped with Champagne: bubbly cranberry pink, deeper at the bottom of the flute; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E06A7C', y=16, front=place('orange-zest', 80, 12, -40, 0.75),
          layers='<rect x="0" y="48" width="128" height="20" fill="#B8304A" opacity="0.5"/>\n' + bubbles(FLUTE_BUBBLES))
    build('washington-apple', 'Washington Apple', 'cocktail-glass',
          f'Built from {CG}. Shaken whisky, sour apple liqueur, cranberry: hazy cranberry-apple red with thin shaken froth. Recipe has no garnish.',
          '#C0444A', froth=('#E2969A', 2))
    build('conference', 'Conference', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred rye, bourbon, calvados, cognac, demerara syrup, Angostura, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear deep amber; garnish: orange zest draped over the rim (templates/garnishes/orange-zest) and a lemon twist hooked over the rim beside it (templates/garnishes/lemon-twist).',
          '#A65A22', ice=place('big-ice-cube', 67, 83.6, 0, 1.1),
          front=place('orange-zest', 82, 54, -20, 0.9) + '\n' + place('lemon-twist', 93, 64, 0, 0.85))
    defs, ice, mound = crushed_old_fashioned('ancient-mariner')
    build('ancient-mariner', 'Ancient Mariner', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken demerara and Jamaican rum, lime, grapefruit, sugar, allspice dram, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy deep amber. Recipe has no garnish.',
          '#B8743A', y=57, defs=defs, ice=ice, above_rim=mound)
    build('fancy-free', 'Fancy Free', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred bourbon, maraschino, Angostura and orange bitters, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear warm amber; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#B0682A', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('orange-zest', 92, 56, -30))


def batch26():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    twist_coupe = place('lemon-twist', 99, 46, 0, 0.85)
    orange_of = place('orange-half-slice', 94, 57, 180, 0.95)
    cherry_of = place('maraschino-cherry', 50, 76, -10, 0.85)
    build('vodka-collins', 'Vodka Collins', 'highball',
          'Built from templates/glasses/highball. Vodka, lemon and sugar stirred over ice and topped with soda: near-clear pale lemon with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#EEEDCC', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES))
    build('amaretto-stone-sour', 'Amaretto Stone Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken amaretto, orange juice, lemon, sugar, strained over fresh ice: hazy golden orange with shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice) and a cherry dropped in, resting on the ice (templates/garnishes/maraschino-cherry), veiled.',
          '#E8A84E', froth=('#F6D29A', 2.5), ice=cubes(OF_ICE), rim=orange_of, in_glass=cherry_of, veil=True)
    build('red-snapper', 'Red Snapper', 'highball',
          'Built from templates/glasses/highball. Gin, tomato juice, lemon, Worcestershire, Tabasco, celery salt and pepper shaken gently, strained over fresh ice: opaque tomato red with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#B42E1E', ice=cubes(HB_ICE), rim=place('lemon-wedge', 86, 32, 25),
          layers='<g id="pepper-specks" fill="#2A1408" opacity="0.8"><circle cx="48" cy="44" r="0.6"/><circle cx="72" cy="52" r="0.5"/><circle cx="82" cy="66" r="0.6"/><circle cx="56" cy="78" r="0.5"/><circle cx="76" cy="92" r="0.5"/></g>')
    build('perfect-manhattan', 'Perfect Manhattan', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, sweet and dry vermouth, Angostura: clear amber with a reddish cast, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#A4542A', front=twist_coupe)
    build('brandy-old-fashioned', 'Brandy Old Fashioned', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Sugar cube, Angostura and orange muddled in the glass, brandy over ice, topped with a splash of lemon-lime soda: warm amber with a few bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice) and a cherry dropped in, resting on the ice (templates/garnishes/maraschino-cherry), veiled.',
          '#C27C38', ice=cubes(OF_ICE), rim=orange_of, in_glass=cherry_of, veil=True,
          layers=bubbles([(44, 72, 0.9), (84, 78, 0.8), (56, 94, 0.8), (78, 98, 0.7)]))
    build('cynar-spritz', 'Cynar Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. Cynar topped with prosecco and soda over ice: bubbly deep amber-brown, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: orange slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled.',
          '#8A4A22', y=34, ice=cubes(WINE_ICE), in_glass=place('orange-half-slice', 76, 37, 12, 1.2), veil=True,
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1), (86, 38, 0.8)]))
    build('french-95', 'French 95', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Bourbon, lemon and sugar shaken and strained, topped with Champagne: bubbly pale honey amber; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E6BE72', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('orange-zest', 80, 12, -40, 0.75))
    build('gin-daisy', 'Gin Daisy', 'highball',
          'Built from templates/glasses/highball. Gin, lemon, grenadine and sugar shaken, strained over fresh ice and topped with soda: pale rosy pink with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F0B2AE', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95), layers=bubbles(HB_BUBBLES))
    build('whiskey-ginger', 'Whiskey Ginger', 'highball',
          'Built from templates/glasses/highball. Irish whiskey topped with ginger ale over ice: pale ginger amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#DDB86E', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('brainstorm', 'Brainstorm', 'coupe',
          'Built from templates/glasses/coupe. Stirred Irish whiskey, dry vermouth, Bénédictine: clear golden amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#C8902E', front=twist_coupe)


def batch27():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    twist_coupe = place('lemon-twist', 99, 46, 0, 0.85)
    build('golden-fizz', 'Golden Fizz', 'highball',
          'Built from templates/glasses/highball. Gin, lemon, sugar and egg yolk, dry-shaken then shaken, strained into a chilled glass without ice and topped with soda: golden yellow with bubbles under a pale golden head. Recipe has no garnish.',
          '#EBCB72', y=36, froth=('#F8E8BC', 6), layers=bubbles(HB_BUBBLES))
    build('b-and-b', 'B&amp;B', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Layered, no ice: golden Bénédictine below (#layer-benedictine), brandy floated on top (the top layer is #liquid itself). Recipe has no garnish.',
          '#A05A20', y=80,
          layers='<rect id="layer-benedictine" x="0" y="92" width="128" height="12" fill="#D49A2C"/>\n'
                 '<rect id="layer-boundary" x="0" y="91.4" width="128" height="1.2" fill="#7A4414" opacity="0.6"/>')
    build('kentucky-maid', 'Kentucky Maid', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Muddled cucumber and mint, bourbon, lime, sugar, shaken and double strained over fresh ice: hazy golden with a green cast and thin froth, overlapping cubes (templates/garnishes/ice-cube); garnish: cucumber wheel slit onto the rim (templates/garnishes/cucumber-wheel).',
          '#D6C27A', froth=('#EDE2B2', 2), ice=cubes(OF_ICE), rim=place('cucumber-wheel', 96, 50, 12, 0.95))
    build('slope', 'Slope', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, Punt e Mes, apricot brandy, Angostura: clear deep reddish brown, no froth; garnish: cherry dropped into the drink, resting in the point of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#7A3218', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9), veil=True)
    build('mexican-martini', 'Mexican Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Shaken reposado tequila, Cointreau, lime, orange juice, olive brine: hazy pale gold with thin shaken froth; garnish: green olives on a pick (templates/garnishes/olives-pick) leaning in the glass; submerged part veiled.',
          '#E2CC86', froth=('#F2E4B6', 2), in_glass=place('olives-pick', 60, 54, 0, 1.0), veil=True)
    build('treacle', 'Treacle', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Dark rum, sugar and Angostura stirred over ice, cloudy apple juice floated on top: dark molasses brown (#layer-dark-rum) under a hazy golden apple band (the top layer is #liquid itself), overlapping cubes (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#D8B266', ice=cubes(OF_ICE), front=place('lemon-twist', 91, 64, 0, 0.85),
          layers='<rect id="layer-dark-rum" x="0" y="75" width="128" height="29" fill="#5A2C14"/>\n'
                 '<rect id="layer-boundary" x="0" y="74.4" width="128" height="1.2" fill="#3A1C0E" opacity="0.5"/>')
    build('seventh-heaven', 'Seventh Heaven', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, maraschino, grapefruit: hazy pale blush with thin shaken froth; garnish: single mint leaf floating on the drink (templates/garnishes/mint-leaf).',
          '#F0DCC8', froth=('#F8EEE2', 2), in_glass=place('mint-leaf', 68, 32, -8, 0.9, sx=1.1))
    build('east-india-cocktail', 'East India Cocktail', 'coupe',
          'Built from templates/glasses/coupe. Stirred cognac, orange curaçao, pineapple syrup, maraschino, Angostura: clear warm amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B8702C', front=twist_coupe)
    build('monte-carlo', 'Monte Carlo', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, Bénédictine, Angostura: clear golden amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#BC7A2C', front=twist_coupe)
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#F4EACA" stroke="#D8CA98" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="74" cy="17" r="0.6"/></g>\n'
            '</g>')
    build('chi-chi', 'Chi Chi', 'hurricane',
          'Built from templates/glasses/hurricane. Blended vodka, pineapple juice, cream of coconut with ice: thick opaque creamy pale pineapple with ice-crystal specks, domed above the rim; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F4EACA', y=23, above_rim=dome, rim=place('pineapple-wedge', 81, 31, 15, 0.72),
          layers='<g id="frozen-texture" fill="#FFFFFF" opacity="0.8"><circle cx="56" cy="40" r="0.8"/><circle cx="70" cy="50" r="0.7"/><circle cx="62" cy="64" r="0.8"/><circle cx="52" cy="80" r="0.7"/><circle cx="76" cy="84" r="0.8"/><circle cx="64" cy="94" r="0.7"/></g>')


def batch28():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    build('maiden-s-prayer', "Maiden's Prayer", 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, Cointreau, lemon, orange juice: hazy pale orange-gold with shaken froth. Recipe has no garnish.',
          '#EED08A', froth=('#F8E8BE', 2.5))
    build('fallen-angel', 'Fallen Angel', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, lime, white crème de menthe, Angostura: hazy pale lime with a faint blush and thin shaken froth. Recipe has no garnish.',
          '#E6E6C2', froth=('#F2F2DC', 2))
    build('italian-margarita', 'Italian Margarita', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken tequila blanco, amaretto, triple sec, lime, strained over fresh ice: hazy golden amber with thin shaken froth, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E0B460', froth=('#F2D8A2', 2), ice=cubes(OF_ICE), rim=place('lime-wedge', 94, 56, 22, 0.9))
    build('campari-soda', 'Campari Soda', 'highball',
          'Built from templates/glasses/highball. Campari topped with soda over ice: bright translucent red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice).',
          '#D8343A', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95), layers=bubbles(HB_BUBBLES))
    build('suze-and-tonic', 'Suze &amp; Tonic', 'highball',
          'Built from templates/glasses/highball. Suze topped with tonic over ice: pale gentian yellow with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#F0E28A', ice=cubes(HB_ICE), rim=place('lemon-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('coronation', 'Coronation', 'coupe',
          'Built from templates/glasses/coupe. Stirred dry vermouth, fino sherry, maraschino, orange bitters: clear pale straw, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#EEE2B4', front=place('lemon-twist', 99, 46, 0, 0.85))
    build('shandygaff', 'Shandygaff', 'pint-glass',
          'Built from templates/glasses/pint-glass. Lager topped with ginger beer: hazy golden ginger with rising bubbles and a white head. Recipe has no garnish.',
          '#E2B656', y=26, froth=('#FBF4E0', 6),
          layers=bubbles([(54, 44, 0.9), (70, 52, 0.8), (60, 66, 0.9), (74, 78, 0.8), (58, 90, 0.8), (68, 102, 0.7), (64, 112, 0.7), (50, 58, 0.7)]))
    build('lemon-lime-and-bitters', 'Lemon Lime &amp; Bitters', 'highball',
          'Built from templates/glasses/highball. Lime and Angostura topped with lemon-lime soda over ice: pale blush pink with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#F2CCC0', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=bubbles(HB_BUBBLES))
    build('leite-de-onca', 'Leite de Onça', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken cachaça, condensed milk, whole milk, dark crème de cacao, strained over fresh ice: creamy milk-chocolate tan with a pale froth over the cubes (templates/garnishes/ice-cube); garnish: ground cinnamon dusted on the froth (templates/garnishes/cinnamon-dust).',
          '#D6BC9A', froth=('#EEE0CC', 3.5), ice=cubes(OF_ICE), front=place('cinnamon-dust', 64, 68, 0, 0.9))
    build('smoky-martini', 'Smoky Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Stirred gin, dry vermouth, a splash of peated Scotch: near-clear with a faint smoky straw tint, no froth; garnish: lemon twist hooked over the rim, hanging into the drink (templates/garnishes/lemon-twist).',
          '#EEE6C8', front=place('lemon-twist', 95, 36, 0, 0.85))


def batch29():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    pineapple_hc = place('pineapple-wedge', 81, 31, 15, 0.72)
    build('whiskey-daisy', 'Whiskey Daisy', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken bourbon, lemon, Cointreau, sugar, strained over fresh ice and topped with a splash of soda: hazy golden amber with thin froth and a few bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: orange slice (half wheel) slit onto the rim (templates/garnishes/orange-half-slice).',
          '#D6A254', froth=('#F0D49E', 2), ice=cubes(OF_ICE), rim=place('orange-half-slice', 94, 57, 180, 0.95),
          layers=bubbles([(44, 72, 0.9), (84, 78, 0.8), (56, 94, 0.8), (78, 98, 0.7)]))
    build('french-pearl', 'French Pearl', 'coupe',
          'Built from templates/glasses/coupe. Muddled mint, lime, sugar, gin and absinthe, shaken and double strained: cloudy pearly pale green with shaken froth; garnish: single mint leaf floating on the drink (templates/garnishes/mint-leaf).',
          '#DCE4C2', froth=('#EEF0DE', 2.5), in_glass=place('mint-leaf', 72, 42, -8, 0.9, sx=1.1))
    build('floridita', 'Floridita', 'cocktail-glass',
          f'Built from {CG}. Shaken white rum, lime, sweet vermouth, white crème de cacao, grenadine: hazy rosy coral with thin shaken froth. Recipe has no garnish.',
          '#E29E88', froth=('#F2C8B8', 2))
    build('swimming-pool', 'Swimming Pool', 'hurricane',
          'Built from templates/glasses/hurricane. Vodka, white rum, cream of coconut, cream and pineapple shaken, strained over fresh ice, blue curaçao floated on top: creamy pale pineapple with a bright blue curaçao layer at the top (#layer-blue-curacao), overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F2EAD0', y=30, ice=cubes(HURRICANE_ICE), rim=pineapple_hc,
          layers='<rect id="layer-blue-curacao" x="0" y="30" width="128" height="8" fill="#2E9AD0"/>\n<rect x="0" y="38" width="128" height="6" fill="#2E9AD0" opacity="0.45"/>')
    build('tequila-mockingbird', 'Tequila Mockingbird', 'coupe',
          'Built from templates/glasses/coupe. Shaken tequila blanco, green crème de menthe, lime: bright mint green with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#6CC47A', froth=('#B6E2B6', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('chocolate-martini', 'Chocolate Martini', 'martini-glass',
          'Built from templates/glasses/martini-glass. Shaken vodka, dark crème de cacao, cream: creamy cocoa brown with a pale froth; garnish: grated chocolate on the froth (templates/garnishes/grated-chocolate).',
          '#7A4E36', froth=('#B48C70', 3), front=place('grated-chocolate', 64, 32.5, 0, 1.3))
    build('nutty-irishman', 'Nutty Irishman', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Irish cream and Frangelico stirred over ice: creamy hazelnut tan, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#C8A27C', ice=cubes(OF_ICE))
    build('goombay-smash', 'Goombay Smash', 'hurricane',
          'Built from templates/glasses/hurricane. Shaken dark and coconut rum, apricot brandy, pineapple and orange juice, strained over fresh ice: hazy golden orange, overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#EEB04C', y=30, ice=cubes(HURRICANE_ICE), rim=pineapple_hc)
    build('tequila-sour', 'Tequila Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Tequila, lime, sugar, egg white, dry-shaken then shaken, strained over fresh ice: pale cloudy agave straw with a thick egg-white foam over the cubes (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#E4DCA2', ice=cubes(OF_ICE), froth=('#FBF7E6', 6), rim=place('lime-wheel', 96, 50, 12, 0.95))
    defs, ice, mound = crushed_old_fashioned('whiskey-cobbler')
    mint = '<g id="garnish-mint">\n' + indent(place('mint-sprig', 72, 52, 0, 0.85), 2) + '\n</g>'
    build('whiskey-cobbler', 'Whiskey Cobbler', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Muddled orange, sugar and bourbon shaken, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: warm orange-tinged amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#C8883A', y=57, defs=defs, ice=ice, above_rim=mint + '\n' + mound)


def batch30():
    """Ten more drinks added 2026-12-10 (recipes posted through the admin API)."""
    orange_coupe = place('orange-zest', 103, 37, -35)
    orange_cg = place('orange-zest', 99, 25, -38)
    build('shamrock', 'Shamrock', 'cocktail-glass',
          f'Built from {CG}. Shaken Irish whiskey, dry vermouth, green Chartreuse, green crème de menthe: hazy pale green-gold with thin shaken froth. Recipe has no garnish.',
          '#D6D69A', froth=('#EAEAC6', 2))
    defs, ice, mound = crushed_old_fashioned('gin-fix')
    build('gin-fix', 'Gin Fix', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken gin, lemon, sugar, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy pale lemon; garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#EEE6B4', y=57, defs=defs, ice=ice, above_rim=mound, rim=place('lemon-wheel', 96, 50, 12, 0.95))
    build('delmonico', 'Delmonico', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, cognac, dry and sweet vermouth, Angostura: clear warm amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#C8883C', front=orange_cg)
    build('ford-cocktail', 'Ford Cocktail', 'cocktail-glass',
          f'Built from {CG}. Stirred Old Tom gin, dry vermouth, Bénédictine, orange bitters: clear pale gold, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E8D49A', front=orange_cg)
    build('london-calling', 'London Calling', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, fino sherry, lemon, sugar, orange bitters: hazy pale straw with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#EAE0B0', froth=('#F6F0D4', 2.5), front=place('grapefruit-zest', 103, 37, -35))
    build('water-lily', 'Water Lily', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, triple sec, crème de violette, lemon: hazy lavender with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#B8A2D2', froth=('#DCD0EA', 2.5), front=orange_coupe)
    build('blue-moon', 'Blue Moon', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, crème de violette, lemon: hazy pale violet-blue with thin shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B4B4DC', froth=('#D8D8EE', 2), front=place('lemon-twist', 95, 34, 0, 0.85))
    build('royal-bermuda-yacht-club', 'Royal Bermuda Yacht Club', 'coupe',
          'Built from templates/glasses/coupe. Shaken aged rum, lime, falernum, Cointreau, demerara syrup: hazy golden amber with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#D8AC5C', froth=('#EED4A0', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('turf-club', 'Turf Club', 'coupe',
          'Built from templates/glasses/coupe. Stirred Old Tom gin, sweet vermouth, Angostura: clear reddish amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#9C4E26', front=orange_coupe)
    build('coconut-margarita', 'Coconut Margarita', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken tequila blanco, triple sec, lime, cream of coconut, strained over fresh ice: creamy opaque pale coconut with a light froth over the cubes (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#F0ECD8', froth=('#FAF8EE', 3), ice=cubes(OF_ICE), rim=place('lime-wheel', 96, 50, 12, 0.95))


def batch31():
    """Twenty drinks added 2026-12-11 (recipes posted through the admin API)."""
    orange_coupe = place('orange-zest', 103, 37, -35)
    cherry_coupe = place('maraschino-cherry', 64, 58, 0, 0.85)
    hb_bubbles = bubbles(HB_BUBBLES)
    # --- batch 16 recipes ---
    build('contessa', 'Contessa', 'coupe',
          'Built from templates/glasses/coupe. Stirred gin, Aperol, dry vermouth: clear bright orange-coral, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#EE7A46', front=place('lemon-twist', 99, 46, 0, 0.85))
    build('vieux-mot', 'Vieux Mot', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, St-Germain, lemon, sugar: hazy pale straw with shaken froth. Recipe has no garnish.',
          '#EEE6B8', froth=('#F8F4DE', 2.5))
    build('gin-blossom', 'Gin Blossom', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, blanc vermouth, apricot brandy, orange bitters: clear pale apricot gold, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#EECB8A', front=place('orange-zest', 99, 25, -38))
    build('picon-biere', 'Picon Bière', 'highball',
          'Built from templates/glasses/highball. Amer Picon topped with lager, no ice: deep amber-orange beer with rising bubbles and a white head; garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#D88A2E', y=34, froth=('#FBF3E0', 5), rim=place('orange-half-slice', 84, 31, 180, 0.95), layers=hb_bubbles)
    build('agua-de-valencia', 'Agua de Valencia', 'coupe',
          'Built from templates/glasses/coupe. Orange juice, vodka, gin and syrup topped with sparkling wine: hazy bright orange with fine bubbles and a thin foam; garnish: orange zest draped over the rim (templates/garnishes/orange-zest) standing in for the orange slice.',
          '#F4A43A', froth=('#FBDCA6', 2),
          layers=bubbles([(48, 50, 0.7), (80, 52, 0.7), (64, 56, 0.6), (56, 54, 0.6)]), front=orange_coupe)
    build('pineapple-daiquiri', 'Pineapple Daiquiri', 'coupe',
          'Built from templates/glasses/coupe. Shaken white rum, pineapple, lime, sugar: hazy pale pineapple yellow with a thick shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#F2DE8A', froth=('#FBF2CC', 3), rim=place('lime-wheel', 104, 32, 12, 0.9))
    defs, ice, mound = hb_crushed('strawberry-mojito')
    bits = '<g id="muddled-strawberry" fill="#C8202E" opacity="0.75"><circle cx="50" cy="96" r="1.6"/><circle cx="62" cy="100" r="1.4"/><circle cx="76" cy="94" r="1.6"/><circle cx="56" cy="88" r="1.2"/><circle cx="70" cy="102" r="1.3"/></g>'
    build('strawberry-mojito', 'Strawberry Mojito', 'highball',
          'Built from templates/glasses/highball. Muddled strawberries, mint, lime and syrup, rum, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with soda: rosy strawberry pink with muddled fruit and mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#E87A88', y=31, defs=defs, ice=ice,
          layers=bits + '\n' + '\n'.join(place('mint-leaf', x, y, a, 0.75) for x, y, a in [(54, 56, 30), (74, 70, -40), (60, 84, 20)]) + '\n' + bubbles([(48, 62, 0.9), (80, 86, 0.8)]),
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound)
    build('mezcal-paloma', 'Mezcal Paloma', 'highball',
          'Built from templates/glasses/highball. Mezcal and lime topped with grapefruit soda over ice: pale smoky pink-grapefruit with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: salt rim (templates/garnishes/salt-rim) and a grapefruit wedge slit onto the rim (templates/garnishes/grapefruit-wedge).',
          '#F4C8B4', ice=cubes(HB_ICE), rim=place('grapefruit-wedge', 86, 32, 25), front=place('salt-rim', 64, 28),
          layers=hb_bubbles)
    build('rum-collins', 'Rum Collins', 'highball',
          'Built from templates/glasses/highball. White rum, lime, sugar topped with soda over ice: near-clear pale lime with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#EEF0D0', ice=cubes(HB_ICE), rim=place('lime-wheel', 87, 26, 10), layers=hb_bubbles)
    build('cranberry-spritzer', 'Cranberry Spritzer', 'highball',
          'Built from templates/glasses/highball. Cranberry juice and lime topped with soda over ice (no alcohol): bright translucent cranberry red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#D8404E', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=hb_bubbles)
    # --- batch 17 recipes ---
    build('dirty-shirley', 'Dirty Shirley', 'highball',
          'Built from templates/glasses/highball. Vodka and lemon-lime soda over ice with grenadine sunk through it: translucent pink-red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: cherry on the rim (templates/garnishes/maraschino-cherry).',
          '#E8707E', ice=cubes(HB_ICE), layers=hb_bubbles,
          rim=place('maraschino-cherry', 84, 30, -12, 0.8))
    build('john-daly', 'John Daly', 'highball',
          'Built from templates/glasses/highball. Vodka, iced tea and lemonade over ice: hazy golden tea amber, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#D49A44', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10))
    build('caruso', 'Caruso', 'cocktail-glass',
          f'Built from {CG}. Stirred gin, dry vermouth, green crème de menthe: clear bright mint green, no froth. Recipe has no garnish.',
          '#5CBE6A')
    build('left-hand', 'Left Hand', 'coupe',
          'Built from templates/glasses/coupe. Stirred bourbon, sweet vermouth, Campari: clear deep garnet red, no froth; garnish: cherry in the glass (templates/garnishes/maraschino-cherry).',
          '#8E2420', in_glass=cherry_coupe)
    defs, ice, mound = crushed_old_fashioned('brandy-smash')
    build('brandy-smash', 'Brandy Smash', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Mint pressed with syrup, cognac, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear warm amber with muddled mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#C8843A', y=57, defs=defs, ice=ice,
          layers='\n'.join(place('mint-leaf', x, y, a, 0.7) for x, y, a in [(52, 76, 30), (76, 84, -40), (62, 92, 10)]),
          above_rim=place('mint-sprig', 70, 40, 6, 0.55) + '\n' + mound)
    build('marconi-wireless', 'Marconi Wireless', 'cocktail-glass',
          f'Built from {CG}. Stirred calvados, sweet vermouth, orange bitters: clear deep reddish amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#A85628', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('dubliner', 'Dubliner', 'coupe',
          'Built from templates/glasses/coupe. Stirred Irish whiskey, Grand Marnier, sweet vermouth, orange bitters: clear warm amber, no froth; garnish: cherry in the glass (templates/garnishes/maraschino-cherry).',
          '#C0742E', in_glass=cherry_coupe)
    build('halekulani', 'Halekulani', 'coupe',
          'Built from templates/glasses/coupe. Shaken bourbon, lemon, orange, pineapple, grenadine, demerara, Angostura: hazy golden apricot with shaken froth; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#E89A4A', froth=('#F6D2A4', 2.5), rim=place('pineapple-wedge', 102, 43, 15, 0.75))
    build('charro-negro', 'Charro Negro', 'highball',
          'Built from templates/glasses/highball. Tequila and lime topped with cola over ice: dark cola brown with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#4A2414', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=hb_bubbles)
    build('black-and-tan', 'Black and Tan', 'pint-glass',
          'Built from templates/glasses/pint-glass. Layered: pale lager below, stout floated on top with a tan head. Recipe has no garnish.',
          '#E8C060', y=26,
          layers='<rect id="layer-stout" x="0" y="26" width="128" height="40" fill="#2A1A12"/>\n'
                 '<rect id="layer-boundary" x="0" y="65.3" width="128" height="1.4" fill="#8A6A3A" opacity="0.7"/>\n'
                 '<rect id="layer-stout-head" x="0" y="26" width="128" height="5" fill="#D9BE94"/>\n'
                 + bubbles([(54, 80, 0.9), (70, 88, 0.8), (60, 98, 0.9), (68, 108, 0.7)]))


def batch32():
    """Ten more drinks added 2026-12-11 (recipes posted through the admin API)."""
    orange_coupe = place('orange-zest', 103, 37, -35)
    hb_bubbles = bubbles(HB_BUBBLES)
    defs, ice, mound = crushed_old_fashioned('georgia-mint-julep')
    build('georgia-mint-julep', 'Georgia Mint Julep', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Mint pressed with syrup, cognac and peach brandy, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear peachy amber with muddled mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#D8964A', y=57, defs=defs, ice=ice,
          layers='\n'.join(place('mint-leaf', x, y, a, 0.7) for x, y, a in [(50, 78, 20), (74, 86, -30), (62, 94, 40)]),
          above_rim=place('mint-sprig', 70, 40, 6, 0.55) + '\n' + mound)
    build('pearl-harbor', 'Pearl Harbor', 'cocktail-glass',
          f'Built from {CG}. Shaken vodka, Midori, pineapple: hazy yellow-green melon with thin shaken froth; garnish: cherry in the glass (templates/garnishes/maraschino-cherry).',
          '#B6D66A', froth=('#DCEBB4', 2), in_glass=place('maraschino-cherry', 64, 62, 0, 0.9))
    build('mind-eraser', 'Mind Eraser', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Layered over ice: dark coffee liqueur at the bottom, a clear vodka band, near-clear soda on top with bubbles, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#3A2012', y=62, ice=cubes(OF_ICE),
          layers='<rect id="layer-vodka" x="0" y="74" width="128" height="13" fill="#8A6A52"/>\n'
                 '<rect id="layer-soda-water" x="0" y="62" width="128" height="12" fill="#EEF2F2"/>\n'
                 '<rect x="0" y="73" width="128" height="2" fill="#B8A898" opacity="0.7"/>\n'
                 '<rect x="0" y="86" width="128" height="2" fill="#5A3A26" opacity="0.7"/>\n'
                 + bubbles([(48, 66, 0.7), (80, 68, 0.6), (64, 70, 0.6)]))
    defs, ice, mound = hb_crushed('dr-funk')
    build('dr-funk', 'Dr. Funk', 'highball',
          'Built from templates/glasses/highball. Shaken dark rum, lime, grenadine, syrup, absinthe, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with soda: hazy rosy amber with bubbles; garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#C86A48', y=31, defs=defs, ice=ice, layers=bubbles([(48, 62, 0.9), (80, 86, 0.8), (60, 100, 0.8)]),
          above_rim=mound, rim=place('lime-wedge', 86, 32, 25))
    build('barbary-coast', 'Barbary Coast', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, Scotch, white crème de cacao, cream: creamy pale caramel with a cream froth. Recipe has no garnish.',
          '#E2CCA6', froth=('#F4E8D2', 3))
    build('deauville', 'Deauville', 'coupe',
          'Built from templates/glasses/coupe. Shaken calvados, cognac, triple sec, lemon: hazy pale gold with shaken froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#E6BE74', froth=('#F4E0B4', 2.5), front=place('lemon-twist', 99, 46, 0, 0.85))
    build('ritz-cocktail', 'Ritz Cocktail', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Shaken cognac, Cointreau, maraschino, lemon, topped with Champagne: bubbly pale gold; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#EED48C', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('orange-zest', 80, 12, -40, 0.75))
    build('abbey', 'Abbey', 'coupe',
          'Built from templates/glasses/coupe. Shaken gin, Lillet Blanc, orange juice, Angostura: hazy orange-gold with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#EEB45A', froth=('#F8DCA8', 2.5), front=orange_coupe)
    build('dirty-mother', 'Dirty Mother', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Brandy and coffee liqueur over ice: clear deep coffee brown, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#4A2A18', ice=cubes(OF_ICE))
    defs, ice, mound = hb_crushed('ginger-rogers')
    build('ginger-rogers', 'Ginger Rogers', 'highball',
          'Built from templates/glasses/highball. Mint pressed with ginger syrup, gin and lime, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with ginger ale: pale ginger gold with bubbles and mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#EAD69A', y=31, defs=defs, ice=ice,
          layers='\n'.join(place('mint-leaf', x, y, a, 0.75) for x, y, a in [(54, 58, 30), (74, 72, -40), (60, 88, 20)]) + '\n' + bubbles([(48, 64, 0.9), (80, 86, 0.8)]),
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound)


def batch33():
    """Ten tiki drinks added 2026-12-11 (recipes posted through the admin API)."""
    defs, ice, mound = crushed_old_fashioned('mai-tai')
    build('mai-tai', 'Mai Tai', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (double rocks). Shaken Jamaican rum, rhum agricole, curaçao, orgeat, lime, syrup, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy golden amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and the spent lime shell, drawn as a lime wedge on the rim (templates/garnishes/lime-wedge).',
          '#D8A048', y=57, defs=defs, ice=ice, above_rim=place('mint-sprig', 62, 40, -6, 0.55) + '\n' + mound,
          rim=place('lime-wedge', 94, 56, 22, 0.9))
    defs, ice, mound = crushed('zombie', 46, 82, 28, 106, CO_MOUND, 44, 84, 10, 24, step=10)
    build('zombie', 'Zombie', 'collins',
          'Built from templates/glasses/collins. Shaken Jamaican, gold and demerara rum, lime, falernum, grapefruit, cinnamon syrup, grenadine, Angostura, absinthe, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy deep orange-amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#D0703A', y=24, defs=defs, ice=ice,
          above_rim='<g id="garnish-mint">\n' + indent(place('mint-sprig', 70, 24, 6, 0.53), 2) + '\n</g>\n' + mound)
    build('painkiller', 'Painkiller', 'hurricane',
          'Built from templates/glasses/hurricane. Shaken dark rum, pineapple, orange, cream of coconut, strained over ice: creamy opaque pale pineapple-orange, overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: grated nutmeg on the surface (templates/garnishes/nutmeg-dust) and an orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F0CC84', y=30, ice=cubes(HURRICANE_ICE), rim=place('orange-half-slice', 80, 25, 180, 0.9),
          front=place('nutmeg-dust', 62, 31, 0, 0.55))
    build('jungle-bird', 'Jungle Bird', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken dark rum, Campari, pineapple, lime, demerara, strained over fresh ice: hazy deep coral red with a light pineapple froth over the cubes (templates/garnishes/ice-cube); garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#C24E36', froth=('#E8A08A', 2.5), ice=cubes(OF_ICE), rim=place('pineapple-wedge', 94, 64, 15, 0.72))
    build('hurricane', 'Hurricane', 'hurricane',
          'Built from templates/glasses/hurricane. Shaken dark and white rum, passion fruit, orange, lime, grenadine, strained over fresh ice: bright red-orange, overlapping cubes resting in the bulb (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#E2582E', y=30, ice=cubes(HURRICANE_ICE), rim=place('orange-half-slice', 80, 25, 180, 0.9),
          front=place('maraschino-cherry', 70, 22, -12, 0.75))
    texture = ('<g id="frozen-texture" fill="#FFFFFF" opacity="0.7"><circle cx="52" cy="44" r="0.8"/><circle cx="72" cy="52" r="0.7"/>'
               '<circle cx="60" cy="66" r="0.8"/><circle cx="78" cy="78" r="0.7"/><circle cx="50" cy="88" r="0.8"/><circle cx="66" cy="98" r="0.7"/></g>')
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M41 28.5 C43 17 85 17 87 28.5 Z" fill="#F0D8A2" stroke="#D6B87A" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="52" cy="24" r="0.7"/><circle cx="64" cy="20" r="0.7"/><circle cx="76" cy="24.5" r="0.6"/></g>\n'
            '</g>')
    build('tradewinds', 'Tradewinds', 'highball',
          'Built from templates/glasses/highball. Blended gold rum, apricot brandy, lemon, cream of coconut with crushed ice: thick opaque apricot cream with ice-crystal specks, domed above the rim; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F0D8A2', y=29, layers=texture, above_rim=dome, rim=place('pineapple-wedge', 86, 30, 20, 0.75))
    chip = 'cobra-s-fang-ice-chip'
    defs = (f'<clipPath id="cobra-s-fang-mound-clip">\n  <path d="{TM_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    mound = (f'<path d="{TM_MOUND}" fill="#E8F2F7"/>\n'
             f'<path d="M44 26.5 C52 23 76 23 84 26.5" fill="none" stroke="#C83A3A" stroke-width="2" opacity="0.6"/>\n'
             f'<g clip-path="url(#cobra-s-fang-mound-clip)">\n{indent(chips(chip, 41, 87, 12, 28, 6, 4), 2)}\n</g>')
    build_opaque('cobra-s-fang', "Cobra's Fang", 'tiki-mug',
                 'Built from templates/glasses/tiki-mug (opaque: #liquid is the surface ellipse). Shaken demerara rum, lime, orange, Fassionola, falernum, Angostura, absinthe, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: deep Fassionola red at the surface; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
                 '#C83A3A', defs=defs, spear=place('mint-sprig', 58, 14, -6, 0.55), ice=mound,
                 rim=place('lime-wheel', 85, 23, 14, 0.85))
    build('sidewinder-s-fang', "Sidewinder's Fang", 'wine-glass',
          'Built from templates/glasses/wine-glass (large snifter-style glass). Shaken demerara and Jamaican rum, lime, orange, passion fruit syrup over ice, topped with soda: bright passion-fruit orange with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: orange half-slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled, and a mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#F0A034', y=34, ice=cubes(WINE_ICE),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1)]),
          in_glass=place('orange-half-slice', 76, 37, 12, 1.2), veil=True, above_rim=place('mint-sprig', 54, 30, -8, 0.55))
    build('pago-pago', 'Pago Pago', 'coupe',
          'Built from templates/glasses/coupe. Shaken gold rum, lime, pineapple, a little green Chartreuse and white crème de cacao: hazy pale green-gold with shaken froth; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#D8D488', froth=('#ECEABE', 2.5), rim=place('pineapple-wedge', 102, 43, 15, 0.75))
    defs, ice, mound = hb_crushed('nui-nui')
    build('nui-nui', 'Nui Nui', 'highball',
          'Built from templates/glasses/highball. Shaken aged rum, orange, lime, cinnamon and vanilla syrup, allspice dram, Angostura, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy spiced amber-orange; garnish: long orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#D8963E', y=31, defs=defs, ice=ice, above_rim=mound, front=place('orange-zest', 84, 24, -35, 0.95))


def batch34():
    """Ten classics added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    build('espresso-martini', 'Espresso Martini', 'cocktail-glass',
          f'Built from {CG}. Vodka, coffee liqueur, syrup and espresso shaken very hard, double strained: dark coffee brown under a thick tan crema; garnish: three coffee beans on the crema (templates/garnishes/coffee-bean).',
          '#3A1E10', froth=('#C8955C', 4),
          front=place('coffee-bean', 54, 33, 70, 0.75) + '\n' + place('coffee-bean', 64, 32.5, 100, 0.75) + '\n' + place('coffee-bean', 74, 33, 80, 0.75))
    build('french-75', 'French 75', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Shaken gin, lemon, sugar topped with Champagne: bubbly pale straw gold; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#F0E2A4', y=16, layers=bubbles(FLUTE_BUBBLES), front=place('lemon-twist', 80, 18, 0, 0.75))
    build('sidecar', 'Sidecar', 'cocktail-glass',
          f'Built from {CG}. Shaken cognac, triple sec, lemon: hazy golden amber with thin shaken froth; garnish: sugar rim around the whole rim (templates/garnishes/sugar-rim, stretched to the rim width).',
          '#DE9E48', froth=('#F0CC90', 2), front=place('sugar-rim', 64, 24, 0, 1, sx=80 / 48))
    build('sazerac', 'Sazerac', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Absinthe-rinsed glass, cognac stirred with sugar and Peychaud\'s, served neat without ice: a short pour of clear reddish amber; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#B8582A', y=80, front=place('lemon-twist', 91, 64, 0, 0.85))
    texture = ('<g id="frozen-texture" fill="#FFFFFF" opacity="0.7"><circle cx="56" cy="50" r="0.8"/><circle cx="70" cy="58" r="0.7"/><circle cx="62" cy="72" r="0.8"/>'
               '<circle cx="52" cy="84" r="0.7"/><circle cx="76" cy="86" r="0.8"/><circle cx="64" cy="94" r="0.7"/><circle cx="66" cy="40" r="0.6"/></g>')
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#F4ECD0" stroke="#DCCE9E" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="77" cy="19.5" r="0.6"/></g>\n'
            '</g>')
    build('pina-colada', 'Piña Colada', 'hurricane',
          'Built from templates/glasses/hurricane. Blended white rum, cream of coconut, pineapple with ice: thick opaque pale pineapple-coconut cream with ice-crystal specks, domed above the rim; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge) and a cherry on top of the dome (templates/garnishes/maraschino-cherry).',
          '#F4ECD0', y=23, layers=texture, above_rim=dome, rim=place('pineapple-wedge', 81, 31, 15, 0.72),
          front=place('maraschino-cherry', 62, 12, -10, 0.8))
    stick = place('celery-stalk', 54, 44, -8, 1.15)
    build('bloody-mary', 'Bloody Mary', 'highball',
          'Built from templates/glasses/highball. Vodka, tomato juice, lemon, Worcestershire, Tabasco, celery salt, pepper stirred and strained over fresh ice: opaque tomato red with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: celery stalk standing in the drink (templates/garnishes/celery-stalk; the part under the surface is veiled, the part above the rim is clipped) and a lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#B42A1E', ice=cubes(HB_ICE), in_glass=stick, veil=True,
          defs='<clipPath id="bloody-mary-above-rim">\n  <rect x="0" y="0" width="128" height="28"/>\n</clipPath>',
          layers='<g id="pepper-specks" fill="#2A1408" opacity="0.8"><circle cx="48" cy="44" r="0.6"/><circle cx="72" cy="52" r="0.5"/><circle cx="82" cy="66" r="0.6"/><circle cx="56" cy="78" r="0.5"/><circle cx="76" cy="92" r="0.5"/></g>',
          above_rim=f'<g id="celery-above-rim" clip-path="url(#bloody-mary-above-rim)">\n{indent(stick, 2)}\n</g>',
          rim=place('lemon-wedge', 86, 32, 25))
    build('cuba-libre', 'Cuba Libre', 'highball',
          'Built from templates/glasses/highball. White rum and lime topped with cola over ice: dark cola brown with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#4A2414', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=hb_bubbles)
    build('gimlet', 'Gimlet', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, lime, sugar: hazy pale lime with thin shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#DCE6A8', froth=('#EEF2D2', 2), rim=place('lime-wheel', 102, 22, 12, 0.9))
    build('gin-and-tonic', 'Gin &amp; Tonic', 'wine-glass',
          'Built from templates/glasses/wine-glass (Spanish copa). Gin topped with tonic over plenty of ice: near-clear with lively bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#EEF4EA', y=34, ice=cubes(WINE_ICE), rim=place('lime-wedge', 86, 16, 20, 0.85),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1), (86, 38, 0.8)]))
    build('tom-collins', 'Tom Collins', 'collins',
          'Built from templates/glasses/collins. Old Tom gin, lemon, sugar over ice topped with soda: pale cloudy lemon with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel) with a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#EEE4B0', ice=cubes(COL_ICE), rim=place('lemon-wheel', 81, 20, 10, 0.9),
          front=place('maraschino-cherry', 71, 22, -12, 0.75),
          layers=bubbles([(50, 46, 0.9), (78, 56, 0.8), (52, 82, 0.8), (76, 96, 0.9), (64, 104, 0.7), (60, 34, 0.8)]))


def batch35():
    """Ten classics added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    flute_bubbles = bubbles(FLUTE_BUBBLES)
    build('mimosa', 'Mimosa', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Orange juice topped with Champagne: bubbly bright orange; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#F4B04A', y=16, layers=flute_bubbles, front=place('orange-zest', 80, 12, -40, 0.75))
    build('kir-royale', 'Kir Royale', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Crème de cassis topped with Champagne: bubbly deep rosé-purple, darker at the bottom of the flute. Recipe has no garnish.',
          '#C8506A', y=18,
          layers='<rect x="0" y="48" width="128" height="20" fill="#7A1E3E" opacity="0.5"/>\n' + flute_bubbles)
    cube = ('<g id="sugar-cube" transform="translate(64 57) rotate(12)">\n'
            '  <rect x="-3.5" y="-3.5" width="7" height="7" rx="1" fill="#F6EEE0" stroke="#B88E5A" stroke-width="0.8"/>\n'
            '  <rect x="-3.5" y="-3.5" width="7" height="3" rx="1" fill="#C8783E" opacity="0.6"/>\n'
            '</g>')
    build('champagne-cocktail', 'Champagne Cocktail', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Bitters-soaked sugar cube and cognac topped with Champagne: bubbly golden amber with a stream of bubbles rising from the sugar cube at the bottom (drink-specific cube, veiled); garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E8C070', y=16, in_glass=cube, veil=True,
          layers=bubbles([(64, 50, 0.7), (63, 44, 0.8), (65, 38, 0.7), (64, 32, 0.8), (63, 26, 0.7), (65, 21, 0.7)]),
          front=place('orange-zest', 80, 12, -40, 0.75))
    build('white-russian', 'White Russian', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Vodka and coffee liqueur over ice with cream floated on top: dark coffee below a thick ivory cream layer with a soft swirl where they meet, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#3A2012', ice=cubes(OF_ICE),
          layers='<rect id="layer-cream" x="0" y="66" width="128" height="12" fill="#F2E8D6"/>\n'
                 '<path d="M30 78 C40 81 48 76 58 80 C68 84 76 77 86 81 C92 83 96 80 100 81 V84 H30 Z" fill="#B89878" opacity="0.8"/>')
    build('black-russian', 'Black Russian', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Vodka and coffee liqueur over ice: clear very dark coffee brown, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#2A160C', ice=cubes(OF_ICE))
    build('vieux-carre', 'Vieux Carré', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred rye, cognac, sweet vermouth, Bénédictine, Peychaud\'s and Angostura, over fresh ice: clear deep reddish amber, overlapping cubes (templates/garnishes/ice-cube); garnish: cherry in the glass (templates/garnishes/maraschino-cherry), veiled, and a lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#A8542A', ice=cubes(OF_ICE), in_glass=place('maraschino-cherry', 50, 76, -10, 0.85), veil=True,
          front=place('lemon-twist', 91, 64, 0, 0.85))
    build('vesper', 'Vesper', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, vodka, Lillet Blanc: clear very pale straw with a faint chill haze; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#F0EACA', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('corpse-reviver-2', 'Corpse Reviver #2', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, Cointreau, Lillet Blanc, lemon, a dash of absinthe: hazy pale lemon-straw with thin shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#EEE4B2', froth=('#F8F2D8', 2), front=place('orange-zest', 99, 25, -38))
    build('rob-roy', 'Rob Roy', 'cocktail-glass',
          f'Built from {CG}. Stirred Scotch, sweet vermouth, Angostura: clear deep reddish amber, no froth; garnish: cherry in the glass (templates/garnishes/maraschino-cherry).',
          '#9A4A22', in_glass=place('maraschino-cherry', 64, 62, 0, 0.9))
    build('pisco-sour', 'Pisco Sour', 'coupe',
          'Built from templates/glasses/coupe. Pisco, lemon, sugar and egg white, dry-shaken then shaken: hazy pale lemon under a thick white egg-white foam; garnish: Angostura bitters drops on the foam (templates/garnishes/bitters-drops).',
          '#EEE6B6', froth=('#FBF7EA', 6), front=place('bitters-drops', 64, 45, 0, 0.8))


def batch36():
    """Ten classics added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    build('paloma', 'Paloma', 'highball',
          'Built from templates/glasses/highball. Tequila, lime and a pinch of salt topped with grapefruit soda over ice: pale pink-grapefruit with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#F4D0C0', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25), layers=hb_bubbles)
    build('spritz', 'Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. Prosecco and Aperol topped with soda over ice: bright orange with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish: orange slice tucked into the glass (templates/garnishes/orange-half-slice), submerged part veiled.',
          '#F06A2A', y=34, ice=cubes(WINE_ICE), in_glass=place('orange-half-slice', 76, 37, 12, 1.2), veil=True,
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1), (86, 38, 0.8)]))
    build('white-lady', 'White Lady', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, triple sec, lemon: hazy pale ivory-lemon with thin shaken froth. Recipe has no garnish.',
          '#F2EED6', froth=('#FAF8EC', 2))
    build('grasshopper', 'Grasshopper', 'cocktail-glass',
          f'Built from {CG}. Shaken white crème de cacao, green crème de menthe, cream: creamy opaque pale mint green with a cream froth; garnish: mint leaf floating on the froth (templates/garnishes/mint-leaf).',
          '#A8DCA2', y=31, froth=('#D8F0D2', 3.5), front=place('mint-leaf', 64, 32, -8, 0.9, sx=1.1))
    build('amaretto-sour', 'Amaretto Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Amaretto, bourbon, lemon, sugar and egg white, dry-shaken then shaken, strained over fresh ice: hazy golden amber under a thick white foam over the cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#E0A048', y=60, ice=cubes(OF_ICE), froth=('#FBF4E2', 6), rim=place('lemon-wheel', 96, 50, 12, 0.95),
          front=place('maraschino-cherry', 86, 52, -12, 0.75))
    build('sex-on-the-beach', 'Sex on the Beach', 'highball',
          'Built from templates/glasses/highball. Vodka, peach schnapps, orange and cranberry juice over ice: orange at the top deepening to cranberry red at the bottom, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F08048', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95),
          layers='<rect x="0" y="80" width="128" height="28" fill="#C8303E" opacity="0.55"/>\n<rect x="0" y="66" width="128" height="14" fill="#C8303E" opacity="0.25"/>')
    build('kamikaze', 'Kamikaze', 'cocktail-glass',
          f'Built from {CG}. Shaken vodka, triple sec, lime: hazy pale lime with thin shaken froth; garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E2EAB8', froth=('#F0F4D8', 2), rim=place('lime-wedge', 100, 28, 18, 0.9))
    build('b-52', 'B-52', 'shot-glass',
          'Built from templates/glasses/shot-glass. Layered: dark coffee liqueur at the bottom, Irish cream in the middle, Grand Marnier floated on top. Recipe has no garnish.',
          '#3A1E10', y=78,
          layers='<rect id="layer-irish-cream-liqueur" x="0" y="87" width="128" height="10" fill="#D8BC98"/>\n'
                 '<rect id="layer-grand-marnier" x="0" y="78" width="128" height="9.5" fill="#D8862E"/>\n'
                 '<rect x="0" y="86.6" width="128" height="1" fill="#F0DCC0" opacity="0.8"/>\n'
                 '<rect x="0" y="96.5" width="128" height="1" fill="#6A4A30" opacity="0.8"/>')
    build('godfather', 'Godfather', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Scotch and amaretto over ice: clear warm amber, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#B8702E', ice=cubes(OF_ICE))
    build('hemingway-special', 'Hemingway Special', 'cocktail-glass',
          f'Built from {CG}. Shaken white rum, grapefruit, maraschino, lime: hazy pale pink-grapefruit with thin shaken froth. Recipe has no garnish.',
          '#F2DCCB', froth=('#FAF0E6', 2))


def batch37():
    """Ten classics added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    build('cosmopolitan', 'Cosmopolitan', 'cocktail-glass',
          f'Built from {CG}. Shaken citrus vodka, Cointreau, lime, cranberry: hazy bright pink with thin shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E8607A', froth=('#F4A8B6', 2), rim=place('lime-wheel', 102, 22, 12, 0.9))
    build('bee-s-knees', "Bee's Knees", 'cocktail-glass',
          f'Built from {CG}. Shaken gin, honey, lemon, orange: hazy honey gold with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#F0CE78', froth=('#F8E6B8', 2.5), front=place('orange-zest', 99, 25, -38))
    defs, ice, mound = crushed_old_fashioned('bramble')
    bleed = ('<path d="M30 57 H98 V64 C88 68 80 62 72 68 C64 74 56 64 48 70 C40 75 34 66 30 69 Z" fill="#6A1E4A" opacity="0.85"/>\n'
             '<path d="M44 69 C46 76 42 82 46 88 M70 70 C68 78 74 84 70 92" fill="none" stroke="#6A1E4A" stroke-width="2.4" stroke-linecap="round" opacity="0.6"/>')
    build('bramble', 'Bramble', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken gin, lemon, sugar over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, blackberry liqueur drizzled over the top: hazy pale lemon with a deep purple liqueur bleeding down from the top; garnish: blackberries on the ice (templates/garnishes/blackberry) and a lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#EEE2B0', y=57, defs=defs, ice=ice, layers=bleed,
          above_rim=mound + '\n' + place('blackberry', 58, 44, -15, 0.75) + '\n' + place('blackberry', 68, 43, 20, 0.75),
          rim=place('lemon-wheel', 96, 50, 12, 0.95))
    build('dark-n-stormy', "Dark 'n' Stormy", 'highball',
          'Built from templates/glasses/highball. Ginger beer over ice with dark rum floated on top: hazy ginger gold below a dark rum layer that clouds down into it, bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E6CE90', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25),
          layers='<rect id="layer-dark-rum" x="0" y="38" width="128" height="16" fill="#5A2A12"/>\n'
                 '<rect id="layer-boundary" x="0" y="54" width="128" height="8" fill="#5A2A12" opacity="0.35"/>\n' + hb_bubbles)
    defs, ice, mound = crushed_old_fashioned('mint-julep')
    build('mint-julep', 'Mint Julep', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (standing in for the julep cup). Mint pressed with sugar and water, bourbon, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear amber with muddled mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#C8883E', y=57, defs=defs, ice=ice,
          layers='\n'.join(place('mint-leaf', x, y, a, 0.7) for x, y, a in [(48, 80, 20), (72, 84, -30), (60, 94, 40)]),
          above_rim=place('mint-sprig', 70, 40, 6, 0.55) + '\n' + mound)
    build('long-island-iced-tea', 'Long Island Iced Tea', 'highball',
          'Built from templates/glasses/highball. Vodka, tequila, rum, gin, Cointreau, lemon, syrup over ice with a splash of cola: hazy iced-tea amber, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#B8783E', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10))
    build('tequila-sunrise', 'Tequila Sunrise', 'highball',
          'Built from templates/glasses/highball. Tequila and orange juice over ice, grenadine sunk to the bottom: bright orange fading into a deep red base, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#F6A43A', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95),
          front=place('maraschino-cherry', 72, 29, -12, 0.75),
          layers='<rect id="layer-grenadine" x="0" y="88" width="128" height="20" fill="#C81E3A"/>\n'
                 '<rect id="layer-grenadine-glow" x="0" y="70" width="128" height="18" fill="#E2502E" opacity="0.6"/>')
    ginger = ('<g id="candied-ginger" transform="translate(92 52) rotate(-12)">\n'
              '  <path d="M0 -10 V6" stroke="#A0703F" stroke-width="1.4" stroke-linecap="round"/>\n'
              '  <rect x="-5" y="-6" width="10" height="8" rx="2.5" fill="#E8C070" stroke="#B08A3A" stroke-width="1"/>\n'
              '  <g fill="#FFFFFF" opacity="0.9"><circle cx="-2" cy="-3" r="0.6"/><circle cx="2" cy="-1" r="0.6"/><circle cx="-1" cy="0.5" r="0.5"/><circle cx="3" cy="-4" r="0.5"/></g>\n'
              '</g>')
    build('penicillin', 'Penicillin', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Ginger muddled with honey, Scotch and lemon shaken, strained over fresh ice, Islay Scotch floated on top: hazy honey gold with a thin darker smoky layer at the top, overlapping cubes (templates/garnishes/ice-cube); garnish: candied ginger on a pick (drink-specific).',
          '#E2B05A', ice=cubes(OF_ICE), front=ginger,
          layers='<rect id="layer-islay-scotch" x="0" y="66" width="128" height="4" fill="#A8602A" opacity="0.9"/>')
    build('old-cuban', 'Old Cuban', 'cocktail-glass',
          f'Built from {CG}. Shaken aged rum, lime, sugar, mint, Angostura, double strained and topped with Champagne: pale gold with fine bubbles and a thin froth; garnish: mint leaf floating on top (templates/garnishes/mint-leaf).',
          '#E0D296', froth=('#F2EACC', 2), front=place('mint-leaf', 64, 33, -8, 0.9, sx=1.1),
          layers=bubbles([(56, 44, 0.7), (72, 46, 0.7), (64, 54, 0.6)]))
    build('monkey-gland', 'Monkey Gland', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, orange, a little absinthe and grenadine: hazy coral orange with shaken froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#F08A5A', froth=('#F8C4A4', 2.5), front=place('orange-zest', 99, 25, -38))


def batch38():
    """Ten classics added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    for slug, name, spirit, colour in (('caipirinha', 'Caipirinha', 'cachaça', '#EEF2D6'), ('caipiroska', 'Caipiroska', 'vodka', '#F2F6E2')):
        defs, ice, mound = crushed_old_fashioned(slug)
        build(slug, name, 'old-fashioned',
              f'Built from templates/glasses/old-fashioned. Lime wedges muddled with sugar, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, {spirit} stirred in: near-clear pale lime with the muddled lime wedges among the ice (templates/garnishes/lime-wedge). Recipe has no garnish.',
              colour, y=57, defs=defs, ice=ice, above_rim=mound,
              layers='\n'.join(place('lime-wedge', x, y, a, 0.7) for x, y, a in [(50, 92, 20), (74, 90, -30), (62, 78, 160)]))
    build('irish-coffee', 'Irish Coffee', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Hot coffee, Irish whiskey and sugar with lightly whipped cream floated on top: dark coffee below a thick ivory cream collar, steam rising. Recipe has no garnish.',
          '#3A1E10', y=30, above_rim=steam([52, 64], 20),
          layers='<rect id="layer-cream" x="0" y="30" width="128" height="11" fill="#F4EADA"/>\n'
                 '<rect id="layer-boundary" x="0" y="40.3" width="128" height="1.4" fill="#B89878" opacity="0.8"/>')
    build('screwdriver', 'Screwdriver', 'highball',
          'Built from templates/glasses/highball. Vodka and orange juice over ice: bright opaque orange, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F6A623', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95))
    build('greyhound', 'Greyhound', 'highball',
          'Built from templates/glasses/highball. Vodka and grapefruit juice over ice: hazy pale pink-grapefruit, overlapping cubes (templates/garnishes/ice-cube); garnish: grapefruit wedge slit onto the rim (templates/garnishes/grapefruit-wedge).',
          '#F4C0AE', ice=cubes(HB_ICE), rim=place('grapefruit-wedge', 86, 32, 25))
    build('sea-breeze', 'Sea Breeze', 'highball',
          'Built from templates/glasses/highball. Vodka, cranberry and grapefruit juice over ice: translucent cranberry red-pink, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#D84A5A', ice=cubes(HB_ICE), rim=place('lime-wedge', 86, 32, 25))
    build('french-martini', 'French Martini', 'cocktail-glass',
          f'Built from {CG}. Shaken vodka, raspberry liqueur, pineapple: hazy raspberry pink with a pineapple froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#C8506A', froth=('#EAA8B6', 3), front=place('lemon-twist', 95, 34, 0, 0.85))
    build('gold-rush', 'Gold Rush', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken bourbon, lemon, honey, strained over a large ice cube (templates/garnishes/big-ice-cube): hazy honey gold; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#E0AE52', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('lemon-twist', 91, 64, 0, 0.85))
    build('naked-and-famous', 'Naked and Famous', 'cocktail-glass',
          f'Built from {CG}. Shaken mezcal, yellow Chartreuse, Aperol, lime: hazy apricot orange with thin shaken froth. Recipe has no garnish.',
          '#F0A060', froth=('#F8CFA6', 2))
    build('aperol-sour', 'Aperol Sour', 'coupe',
          'Built from templates/glasses/coupe. Aperol, lemon, sugar and egg white, dry-shaken then shaken: hazy bright orange under a thick white foam; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#F08048', froth=('#FBEFE6', 5), front=place('orange-zest', 103, 37, -35))


def batch39():
    """Twenty drinks added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    cherry_cg = place('maraschino-cherry', 64, 62, 0, 0.9)
    specks = lambda pts: '<g id="frozen-texture" fill="#FFFFFF" opacity="0.7">' + ''.join(f'<circle cx="{x}" cy="{y}" r="0.8"/>' for x, y in pts) + '</g>'
    hurricane_dome = lambda fill, stroke: ('<g id="frozen-dome">\n'
        f'  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="{fill}" stroke="{stroke}" stroke-width="1" stroke-linejoin="round"/>\n'
        '  <g fill="#FFFFFF" opacity="0.7"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="77" cy="19.5" r="0.6"/></g>\n'
        '</g>')
    hurricane_specks = specks([(56, 50), (70, 58), (62, 72), (52, 84), (76, 86), (64, 94), (66, 40)])
    # --- batch 25 ---
    dome = ('<g id="frozen-dome">\n'
            '  <path d="M19 26.5 C26 15 102 15 109 26.5 Z" fill="#E2EAB4" stroke="#C4CE8E" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="#FFFFFF" opacity="0.8"><circle cx="40" cy="22" r="0.8"/><circle cx="64" cy="18" r="0.8"/><circle cx="88" cy="22" r="0.7"/></g>\n'
            '</g>')
    build('frozen-margarita', 'Frozen Margarita', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Blended tequila blanco, triple sec, lime, agave with crushed ice: thick opaque pale lime slush with ice-crystal specks, domed above the rim; garnish: salt rim around the whole rim (templates/garnishes/salt-rim, two copies side by side) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E2EAB4', y=27, layers=specks([(40, 32), (60, 36), (82, 33), (64, 46), (62, 58)]), above_rim=dome,
          rim=place('lime-wheel', 106, 22, 12, 0.9), front=place('salt-rim', 40, 26) + '\n' + place('salt-rim', 88, 26))
    build('frozen-strawberry-daiquiri', 'Frozen Strawberry Daiquiri', 'hurricane',
          'Built from templates/glasses/hurricane. Blended white rum, lime, sugar and strawberries with crushed ice: thick opaque strawberry red slush with ice-crystal specks, domed above the rim; garnish: strawberry slit onto the rim (templates/garnishes/strawberry-slice).',
          '#E0485A', y=23, layers=hurricane_specks, above_rim=hurricane_dome('#E0485A', '#B8304A'),
          rim=place('strawberry-slice', 82, 24, 18, 1.1))
    drizzle = ('<g id="chocolate-drizzle">\n'
               '  <path d="M48 19.5 C51 15 54 20 57 15.5 C60 12.5 63 18.5 66 14 C69 12 72 18 75 15 C77.5 13.5 79.5 17.5 80 20" fill="none" stroke="#3B1D0E" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>\n'
               '</g>')
    build('mudslide', 'Mudslide', 'hurricane',
          'Built from templates/glasses/hurricane. Blended vodka, coffee liqueur, Irish cream and vanilla ice cream: thick opaque milky mocha with ice-crystal specks, domed above the rim; garnish: chocolate syrup drizzled over the top (drink-specific, no template).',
          '#C8A07C', y=23, layers=hurricane_specks, above_rim=hurricane_dome('#C8A07C', '#A47E5C'), front=drizzle)
    build('blue-lagoon', 'Blue Lagoon', 'highball',
          'Built from templates/glasses/highball. Vodka and blue curaçao topped with lemonade over ice: bright translucent blue with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#2EA6D8', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=hb_bubbles)
    build('shirley-temple', 'Shirley Temple', 'highball',
          'Built from templates/glasses/highball. Ginger ale and lime over ice with grenadine sunk through it (no alcohol): translucent pink-red with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: cherry on the rim (templates/garnishes/maraschino-cherry).',
          '#EC8088', ice=cubes(HB_ICE), layers=hb_bubbles, rim=place('maraschino-cherry', 84, 30, -12, 0.8))
    defs, ice, mound = hb_crushed('virgin-mojito')
    leaves = '\n'.join(place('mint-leaf', x, y, a, 0.8) for x, y, a in [(52, 52, 30), (74, 64, -40), (56, 82, -20), (72, 96, 50), (62, 72, 10)])
    build('virgin-mojito', 'Virgin Mojito', 'highball',
          'Built from templates/glasses/highball. Mint pressed with syrup and lime, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, topped with soda (no alcohol): near-clear pale lime with bubbles and muddled mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and a lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E6F0CC', y=31, defs=defs, layers=leaves + '\n' + bubbles([(48, 60, 0.9), (80, 86, 0.8)]), ice=ice,
          above_rim=place('mint-sprig', 66, 24, -4, 0.55) + '\n' + mound, rim=place('lime-wedge', 86, 32, 25))
    build('salty-dog', 'Salty Dog', 'highball',
          'Built from templates/glasses/highball. Vodka and grapefruit juice over ice: hazy pale pink-grapefruit, overlapping cubes (templates/garnishes/ice-cube); garnish: salt rim (templates/garnishes/salt-rim).',
          '#F4C0AE', ice=cubes(HB_ICE), front=place('salt-rim', 64, 28))
    build('kir', 'Kir', 'wine-glass',
          'Built from templates/glasses/wine-glass. Crème de cassis topped with chilled dry white wine, no ice: clear rosy blush, a little deeper at the bottom of the bowl. Recipe has no garnish.',
          '#E08A98', layers='<rect x="0" y="70" width="128" height="20" fill="#A8304E" opacity="0.3"/>')
    build('stinger', 'Stinger', 'cocktail-glass',
          f'Built from {CG}. Stirred cognac and white crème de menthe: clear golden amber, no froth. Recipe has no garnish.',
          '#D8A860')
    build('southside', 'Southside', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, lemon, sugar and mint, double strained: hazy pale mint-lemon with thin shaken froth; garnish: mint leaf floating on top (templates/garnishes/mint-leaf).',
          '#E2ECBC', froth=('#F0F4D8', 2), front=place('mint-leaf', 64, 33, -8, 0.9, sx=1.1))
    # --- batch 26 ---
    build('barracuda', 'Barracuda', 'margarita-glass',
          'Built from templates/glasses/margarita-glass. Shaken gold rum, Galliano, pineapple, a dash of lime, topped with prosecco: hazy golden pineapple with fine bubbles and a thin froth. Recipe has no garnish.',
          '#F0CC6A', froth=('#F8E4AC', 2), layers=bubbles([(48, 34, 0.7), (78, 36, 0.7), (64, 42, 0.6), (60, 54, 0.6)]))
    build('paradise', 'Paradise', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, apricot brandy, orange juice: hazy apricot orange with shaken froth. Recipe has no garnish.',
          '#F2B04A', froth=('#F8D49A', 2.5))
    build('tuxedo', 'Tuxedo', 'cocktail-glass',
          f'Built from {CG}. Stirred Old Tom gin, dry vermouth, maraschino, absinthe, orange bitters: clear very pale straw; garnish: cherry in the glass (templates/garnishes/maraschino-cherry) and a lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#F0EACA', in_glass=cherry_cg, front=place('lemon-twist', 95, 34, 0, 0.85))
    peel = ('<g id="lemon-peel-spiral">\n'
            '  <path d="M84 30 C60 34 50 40 68 46 C86 52 56 58 54 64 C52 72 82 74 72 82 C62 90 50 92 60 100" fill="none" stroke="#F2CC2E" stroke-width="4.5" stroke-linecap="round"/>\n'
            '  <path d="M84 30 C60 34 50 40 68 46 C86 52 56 58 54 64 C52 72 82 74 72 82 C62 90 50 92 60 100" fill="none" stroke="#C89A10" stroke-width="1" stroke-linecap="round" opacity="0.6"/>\n'
            '</g>')
    build('horse-s-neck', "Horse's Neck", 'highball',
          'Built from templates/glasses/highball. Cognac and Angostura topped with ginger ale over ice: clear pale amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: a long lemon peel spiral hanging from the rim down through the glass (drink-specific, veiled under the surface) with its end hooked over the rim.',
          '#D8A458', ice=cubes(HB_ICE), in_glass=peel, veil=True, layers=hb_bubbles,
          front='<path d="M84 30 C88 26 92 24 94 20" fill="none" stroke="#F2CC2E" stroke-width="4.5" stroke-linecap="round"/>')
    build('golden-dream', 'Golden Dream', 'cocktail-glass',
          f'Built from {CG}. Shaken Galliano, triple sec, orange juice, cream: creamy pale golden yellow with a cream froth. Recipe has no garnish.',
          '#F2D488', y=31, froth=('#FAEECC', 3.5))
    build('french-connection', 'French Connection', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Cognac and amaretto over ice: clear warm amber, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#B8743A', ice=cubes(OF_ICE))
    build('fernandito', 'Fernandito', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Fernet-Branca topped with cola over ice: very dark brown with bubbles and a thin tan head, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#3A1E14', froth=('#B08A6A', 2), ice=cubes(OF_ICE),
          layers=bubbles([(40, 76, 0.9), (88, 84, 0.8), (50, 96, 0.8), (78, 100, 0.9)]))
    build('tipperary', 'Tipperary', 'cocktail-glass',
          f'Built from {CG}. Stirred Irish whiskey, sweet vermouth, green Chartreuse, Angostura: clear reddish amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#A8642A', front=place('orange-zest', 99, 25, -38))
    build('trinidad-sour', 'Trinidad Sour', 'cocktail-glass',
          f'Built from {CG}. Shaken Angostura, orgeat, lemon, rye: opaque deep brick red with a pinkish shaken froth. Recipe has no garnish.',
          '#8A2A1E', froth=('#C86A50', 2.5))
    build('yellow-bird', 'Yellow Bird', 'cocktail-glass',
          f'Built from {CG}. Shaken white rum, Galliano, triple sec, lime: hazy bright yellow with thin shaken froth. Recipe has no garnish.',
          '#F0D45A', froth=('#F8E8A8', 2))


def batch40():
    """Ten drinks added 2026-12-11 (recipes posted through the admin API; previously only in data/recipes/allrec.json)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    flute_bubbles = bubbles(FLUTE_BUBBLES)
    build('lemon-drop-martini', 'Lemon Drop Martini', 'cocktail-glass',
          f'Built from {CG}. Shaken citrus vodka, triple sec, lemon: hazy pale lemon yellow with thin shaken froth; garnish: sugar rim around the whole rim (templates/garnishes/sugar-rim, stretched to the rim width) and a lemon wheel slit onto the rim (templates/garnishes/lemon-wheel), behind #glass-outline.',
          '#F2E6A0', froth=('#F8F2CC', 2), rim=place('lemon-wheel', 102, 22, 12, 0.9), front=place('sugar-rim', 64, 24, 0, 1, sx=80 / 48))
    build('new-york-sour', 'New York Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken rye, sugar, lemon and egg white strained over fresh ice, red wine floated on top: hazy golden whiskey below a deep red wine band, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest).',
          '#E0B060', ice=cubes(OF_ICE), front=place('lemon-zest', 92, 56, -30),
          layers='<rect id="layer-dry-red-wine" x="0" y="66" width="128" height="9" fill="#7A1E2E"/>\n'
                 '<rect id="layer-boundary" x="0" y="74.3" width="128" height="1.6" fill="#A8483E" opacity="0.7"/>')
    build('tommy-s-margarita', "Tommy's Margarita", 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Shaken reposado tequila, lime, agave, strained over fresh ice: hazy pale gold-lime with a thin froth over the cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E4DA96', froth=('#F0ECC4', 2), ice=cubes(OF_ICE), rim=place('lime-wedge', 94, 56, 22, 0.9))
    build('suffering-bastard', 'Suffering Bastard', 'collins',
          'Built from templates/glasses/collins. Shaken brandy, gin, lime, Angostura over ice, topped with ginger beer: hazy ginger amber with bubbles, overlapping cubes resting on the base (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice) and a mint sprig standing in the glass (templates/garnishes/mint-sprig).',
          '#D8A050', ice=cubes(COL_ICE), rim=place('orange-half-slice', 80, 20, 180, 0.85),
          above_rim=place('mint-sprig', 58, 16, -6, 0.5),
          layers=bubbles([(50, 46, 0.9), (78, 56, 0.8), (52, 82, 0.8), (76, 96, 0.9), (64, 104, 0.7), (60, 34, 0.8)]))
    build('russian-spring-punch', 'Russian Spring Punch', 'highball',
          'Built from templates/glasses/highball. Shaken vodka, lemon, crème de cassis, sugar over ice, topped with Champagne: bubbly berry pink-red, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel) and berries on top (templates/garnishes/raspberry, templates/garnishes/blackberry).',
          '#C85070', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=hb_bubbles,
          front=place('raspberry', 58, 34, -10, 0.7) + '\n' + place('blackberry', 68, 33, 15, 0.65))
    build('rossini', 'Rossini', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. Strawberry purée topped with prosecco: bubbly opaque strawberry red-pink. Recipe has no garnish.',
          '#E05A6A', y=16, layers=flute_bubbles)
    build('bellini', 'Bellini', 'champagne-flute',
          'Built from templates/glasses/champagne-flute. White peach purée topped with prosecco: bubbly opaque pale peach. Recipe has no garnish.',
          '#F4C8A0', y=16, layers=flute_bubbles)
    build('michelada', 'Michelada', 'pint-glass',
          'Built from templates/glasses/pint-glass. Lime, Tabasco, Worcestershire and tomato juice over ice, topped with lager: hazy reddish amber beer with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: chili-salt rim (templates/garnishes/chili-salt-rim, stretched to the rim width) and a lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#C8703A', y=26, ice=cubes([[(56, 40, 10), (72, 42, -8)], [(52, 56, -6), (70, 58, 8)], [(58, 72, 5), (72, 74, -10)], [(56, 88, 8), (70, 90, -4)], [(62, 104, 6)]]),
          rim=place('lime-wedge', 86, 22, 25, 0.9), front=place('chili-salt-rim', 64, 20, 0, 1, sx=54 / 48),
          layers=bubbles([(54, 50, 0.8), (74, 66, 0.8), (60, 82, 0.8), (68, 98, 0.7)]))
    ice = ('<g clip-path="url(#canchanchara-surface-clip)">\n' + indent(
        '\n'.join([cube(54, 42.5, 14, 0.8), cube(72, 43, -10, 0.8)]), 2) + '\n</g>')
    build_opaque('canchanchara', 'Canchánchara', 'clay-cup',
                 'Built from templates/glasses/clay-cup (opaque: #liquid is the surface ellipse). Honey, lime, water and white rum stirred over cracked ice: pale hazy honey at the surface, ice cube tops poking above it (templates/garnishes/ice-cube, clipped to the cup opening); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
                 '#E8D49A',
                 defs='<clipPath id="canchanchara-surface-clip">\n  <path d="M44 0 H84 V37.4 H44 Z"/>\n</clipPath>',
                 ice=ice, rim=place('lime-wheel', 86, 34, 14, 0.85))
    build('hugo-spritz', 'Hugo Spritz', 'wine-glass',
          'Built from templates/glasses/wine-glass. Mint and elderflower syrup over ice, topped with prosecco and soda: pale green-gold with bubbles, overlapping cubes resting in the bowl (templates/garnishes/ice-cube); garnish (in the glass, with the ice): lime wheel (templates/garnishes/lime-wheel) and mint leaves (templates/garnishes/mint-leaf), submerged parts veiled.',
          '#EEF0C6', y=34, ice=cubes(WINE_ICE), veil=True,
          in_glass=place('lime-wheel', 76, 44, 12, 1.0) + '\n' + place('mint-leaf', 52, 46, -30, 0.8) + '\n' + place('mint-leaf', 62, 40, 20, 0.8),
          layers=bubbles([(46, 44, 1), (82, 46, 0.9), (64, 66, 0.8), (52, 58, 0.8), (77, 60, 1)]))


def batch41():
    """The last ten drinks from data/recipes/allrec.json, added 2026-12-11 (recipes posted through the admin API)."""
    basil = place('mint-sprig', 92, 50, 14, 0.55).replace('#3FA34D', '#3E9A3A').replace('#23692E', '#246B20').replace('#4E7F2A', '#4A7A24')
    build('gin-basil-smash', 'Gin Basil Smash', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Basil muddled with lemon, shaken with gin and sugar, double strained over fresh ice: hazy bright basil green, overlapping cubes (templates/garnishes/ice-cube); garnish: basil sprig on the rim (templates/garnishes/mint-sprig recoloured to basil green, drink-specific).',
          '#B4D46E', froth=('#D6E8A8', 2), ice=cubes(OF_ICE), front=basil)
    build('illegal', 'Illegal', 'cocktail-glass',
          f'Built from {CG}. Shaken mezcal, Jamaican rum, falernum, maraschino, lime, sugar: hazy pale straw-lime with thin shaken froth. Recipe has no garnish.',
          '#E8DCA0', froth=('#F4EED0', 2))
    build('paper-plane', 'Paper Plane', 'cocktail-glass',
          f'Built from {CG}. Shaken bourbon, Amaro Nonino, Aperol, lemon in equal parts: hazy amber-orange with thin shaken froth. Recipe has no garnish.',
          '#E2864A', froth=('#F2C09A', 2))
    build('planter-s-punch', "Planter's Punch", 'old-fashioned',
          'Built from templates/glasses/old-fashioned (tumbler). Jamaican rum, lime and sugar cane juice stirred over ice: hazy golden amber, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#D49A48', ice=cubes(OF_ICE), rim=place('orange-half-slice', 94, 57, 180, 0.95),
          front=place('maraschino-cherry', 86, 52, -12, 0.75))
    build('pornstar-martini', 'Pornstar Martini', 'coupe',
          'Built from templates/glasses/coupe. Shaken vanilla vodka, passion fruit liqueur, passion fruit purée, lime, vanilla syrup, double strained: hazy golden passion-fruit yellow with a pale froth and black seeds; garnish: half passion fruit floating on the drink, cut side up (templates/garnishes/passion-fruit-half). The prosecco shot on the side is not drawn.',
          '#F4BC40', froth=('#FAE0A0', 2.5), in_glass=place('passion-fruit-half', 72, 41, 6, 0.85),
          layers='<g id="passion-fruit-seeds" fill="#2A1A0E" opacity="0.8"><ellipse cx="46" cy="48" rx="0.8" ry="0.6"/><ellipse cx="60" cy="52" rx="0.8" ry="0.6"/><ellipse cx="84" cy="48" rx="0.8" ry="0.6"/></g>')
    build('porto-flip', 'Porto Flip', 'cocktail-glass',
          f'Built from {CG}. Shaken brandy, tawny port and egg yolk: creamy opaque dusty rose-brown with a thick froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#A85A48', y=31, froth=('#D8A898', 4), front=place('nutmeg-dust', 64, 33, 0, 1.0))
    head = ('<g id="fizz-head">\n'
            '  <path d="M40.8 28.5 C46 16 82 16 87.2 28.5 Z" fill="#FBF8EC" stroke="#DCD5BC" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="none" stroke="#DCD5BC" stroke-width="0.6"><circle cx="54" cy="24" r="0.9"/><circle cx="66" cy="21" r="0.8"/><circle cx="76" cy="24.5" r="0.9"/></g>\n'
            '</g>')
    build('ramos-fizz', 'Ramos Fizz', 'highball',
          'Built from templates/glasses/highball. Gin, lime, lemon, sugar, cream, egg white, orange flower water and vanilla, dry-shaken then shaken, no ice in the glass, topped with soda: opaque creamy ivory with a tall stiff white foam rising out of the glass. Recipe has no garnish.',
          '#F2EEDC', y=30, froth=('#FBF8EC', 14), above_rim=head,
          layers=bubbles([(52, 64, 0.8), (74, 76, 0.7), (60, 90, 0.8), (70, 102, 0.7)]))
    build('rusty-nail', 'Rusty Nail', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Scotch and Drambuie over ice: clear deep honey amber, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#C07A30', ice=cubes(OF_ICE), front=place('lemon-twist', 91, 64, 0, 0.85))
    chili = place('jalapeno-slice', 100, 27, 20, 1.25).replace('#3E7A22', '#C8281E').replace('#244E12', '#7E1410').replace('#B9D98C', '#F4B8A0').replace('#CFE3B0', '#F8D0BC').replace('#E9F2D6', '#FCE4D8')
    build('spicy-fifty', 'Spicy Fifty', 'cocktail-glass',
          f'Built from {CG}. Shaken vanilla vodka, elderflower, lime, honey, a little red chili, double strained: hazy pale gold with thin shaken froth and a few red chili flecks; garnish: red chili slice on the rim (templates/garnishes/jalapeno-slice recoloured red, drink-specific).',
          '#ECE2AE', froth=('#F6F0D4', 2), front=chili,
          layers='<g id="chili-flecks" fill="#C8281E" opacity="0.7"><circle cx="52" cy="40" r="0.6"/><circle cx="72" cy="46" r="0.5"/><circle cx="62" cy="54" r="0.5"/></g>')
    grapes = place('green-grape', 84, 54, 10, 0.95) + '\n' + place('green-grape', 90, 57, -20, 0.9)
    build('ve-n-to', 'VE.N.TO', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (small tumbler). Shaken grappa, lemon, honey, chamomile cordial and egg white, strained over ice: hazy pale chamomile gold with a thin white froth over the cubes (templates/garnishes/ice-cube); garnish: lemon zest draped over the rim (templates/garnishes/lemon-zest) and green grapes on the rim (templates/garnishes/green-grape).',
          '#F0E2A8', froth=('#FAF4DC', 3), ice=cubes(OF_ICE), front=place('lemon-zest', 92, 56, -30) + '\n' + grapes)


def batch42():
    """Ten drinks added 2026-12-11 (recipes posted through the admin API)."""
    build('agavoni', 'Agavoni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred tequila blanco, Campari, sweet vermouth, orange bitters, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear deep red; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#9A2420', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('grapefruit-zest', 92, 56, -30))
    head = ('<g id="fizz-head">\n'
            '  <path d="M42.6 36.5 C50 31 78 31 85.4 36.5 Z" fill="#F8EEE8" stroke="#D8C4BC" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="none" stroke="#D8C4BC" stroke-width="0.6"><circle cx="54" cy="34.5" r="0.9"/><circle cx="66" cy="33" r="0.8"/><circle cx="76" cy="34.6" r="0.9"/></g>\n'
            '</g>')
    build('chicago-fizz', 'Chicago Fizz', 'fizz-glass',
          'Built from templates/glasses/fizz-glass. Jamaican rum, tawny port, lemon, sugar and egg white dry-shaken then shaken, no ice in the glass, topped with soda: hazy dusty rose-mauve with fine bubbles and a tall blush-white fizz head rising just above the rim. Recipe has no garnish.',
          '#C68A84', y=38, froth=('#F8EEE8', 8), above_rim=head,
          layers=bubbles([(52, 60, 0.9), (74, 70, 0.8), (60, 84, 0.9), (70, 96, 0.8), (56, 102, 0.7), (78, 54, 0.8)]))
    build('creole', 'Creole', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, sweet vermouth, Bénédictine, Amer Picon: clear deep reddish amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#8E3A1E', front=place('lemon-twist', 99, 46, 0, 0.85))
    rasp = place('raspberry', 58, 34, -10, 0.7) + '\n' + place('raspberry', 68, 33, 15, 0.7)
    build('floradora', 'Floradora', 'highball',
          'Built from templates/glasses/highball. Gin, lime and raspberry syrup over ice, topped with ginger beer: translucent raspberry pink with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel) and raspberries on top (templates/garnishes/raspberry).',
          '#E2707C', ice=cubes(HB_ICE), rim=place('lime-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES), front=rasp)
    defs, ice, mound = crushed_old_fashioned('jet-pilot')
    build('jet-pilot', 'Jet Pilot', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (double rocks). Shaken Jamaican, gold and demerara rum, lime, grapefruit, falernum, cinnamon syrup, Angostura, absinthe, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy spiced amber; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#C8863C', y=57, defs=defs, ice=ice, above_rim=mound, rim=place('lime-wheel', 96, 50, 12, 0.95))
    build('kentucky-colonel', 'Kentucky Colonel', 'cocktail-glass',
          f'Built from {CG}. Stirred bourbon and Bénédictine: clear golden amber, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#C4823A', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('liberal', 'Liberal', 'cocktail-glass',
          f'Built from {CG}. Stirred rye, sweet vermouth, Amer Picon, orange bitters: clear deep reddish amber, no froth; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#963E1E', front=place('orange-zest', 99, 25, -38))
    build('mexican-coffee', 'Mexican Coffee', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Hot coffee, reposado tequila and coffee liqueur with lightly whipped cream floated on top: dark coffee below a thick ivory cream collar, steam rising. Recipe has no garnish.',
          '#3A1E10', y=30, above_rim=steam([52, 64], 20),
          layers='<rect id="layer-cream" x="0" y="30" width="128" height="11" fill="#F4EADA"/>\n'
                 '<rect id="layer-boundary" x="0" y="40.3" width="128" height="1.4" fill="#B89878" opacity="0.8"/>')
    chip = 'mr-bali-hai-ice-chip'
    defs = (f'<clipPath id="mr-bali-hai-mound-clip">\n  <path d="{TM_MOUND}"/>\n</clipPath>\n'
            f'<g id="{chip}">\n{indent(garnish("crushed-ice-chip"), 2)}\n</g>')
    mound = (f'<path d="{TM_MOUND}" fill="#E8F2F7"/>\n'
             f'<path d="M44 26.5 C52 23 76 23 84 26.5" fill="none" stroke="#B07A48" stroke-width="2" opacity="0.6"/>\n'
             f'<g clip-path="url(#mr-bali-hai-mound-clip)">\n{indent(chips(chip, 41, 87, 12, 28, 6, 5), 2)}\n</g>')
    build_opaque('mr-bali-hai', 'Mr. Bali Hai', 'tiki-mug',
                 'Built from templates/glasses/tiki-mug (opaque: #liquid is the surface ellipse). Shaken white and dark rum, coffee liqueur, pineapple, lemon, sugar, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy mocha-pineapple tan at the surface; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
                 '#B07A48', defs=defs, ice=mound, rim=place('pineapple-wedge', 85, 28, 15, 0.72))
    build('port-sangaree', 'Port Sangaree', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Tawny port, sugar and water stirred over ice: clear tawny garnet, overlapping cubes (templates/garnishes/ice-cube); garnish: grated nutmeg dusted on top (templates/garnishes/nutmeg-dust).',
          '#8A3A26', ice=cubes(OF_ICE), front=place('nutmeg-dust', 64, 67.5, 0, 0.9))


def batch43():
    """Ten drinks added 2026-12-11 (recipes posted through the admin API)."""
    defs, ice, mound = crushed_old_fashioned('tia-mia')
    build('tia-mia', 'Tia Mia', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (double rocks). Shaken mezcal, Jamaican rum, orange curaçao, orgeat, lime, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy pale golden amber; garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig) and a lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#DCAA5A', y=57, defs=defs, ice=ice, above_rim=place('mint-sprig', 62, 40, -6, 0.55) + '\n' + mound,
          rim=place('lime-wheel', 96, 50, 12, 0.95))
    defs, ice, mound = crushed_old_fashioned('eastern-sour')
    build('eastern-sour', 'Eastern Sour', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (double rocks). Shaken bourbon, orange and lemon juice, orgeat, sugar, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: hazy orange amber; garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#E49A48', y=57, defs=defs, ice=ice, above_rim=mound, rim=place('orange-half-slice', 94, 57, 180, 0.95))
    defs, ice, mound = crushed_old_fashioned('demerara-dry-float')
    build('demerara-dry-float', 'Demerara Dry Float', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (double rocks). Shaken demerara rum, lime, passion fruit syrup, sugar, maraschino, strained over crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, overproof demerara rum floated on top: hazy passion-fruit gold below a dark mahogany rum band; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel).',
          '#E2A644', y=57, defs=defs, ice=ice, above_rim=mound, rim=place('lime-wheel', 96, 50, 12, 0.95),
          layers='<rect id="layer-overproof-demerara-rum" x="0" y="57" width="128" height="15" fill="#7A3008"/>\n'
                 '<rect id="layer-boundary" x="0" y="71.3" width="128" height="1.6" fill="#A86A2A" opacity="0.7"/>')
    build('sherry-flip', 'Sherry Flip', 'coupe',
          'Built from templates/glasses/coupe. Oloroso sherry, sugar and a whole egg, dry-shaken then shaken: creamy opaque nutty tan with a thick froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#C8946A', y=40, froth=('#ECD8C0', 5), front=place('nutmeg-dust', 64, 42.5, 0, 1.15))
    head = ('<g id="fizz-head">\n'
            '  <path d="M42.6 36.5 C50 31 78 31 85.4 36.5 Z" fill="#FBF8EC" stroke="#DCD5BC" stroke-width="1" stroke-linejoin="round"/>\n'
            '  <g fill="none" stroke="#DCD5BC" stroke-width="0.6"><circle cx="54" cy="34.5" r="0.9"/><circle cx="66" cy="33" r="0.8"/><circle cx="76" cy="34.6" r="0.9"/></g>\n'
            '</g>')
    build('silver-fizz', 'Silver Fizz', 'fizz-glass',
          'Built from templates/glasses/fizz-glass. Gin, lemon, sugar and egg white dry-shaken then shaken, no ice in the glass, topped with soda: cloudy pale ivory-lemon with fine bubbles and a tall white fizz head rising just above the rim. Recipe has no garnish.',
          '#EEEBD0', y=38, froth=('#FBF8EC', 9), above_rim=head,
          layers=bubbles([(52, 60, 0.9), (74, 70, 0.8), (60, 84, 0.9), (70, 96, 0.8), (56, 102, 0.7), (78, 54, 0.8)]))
    build('sloe-gin-fizz', 'Sloe Gin Fizz', 'highball',
          'Built from templates/glasses/highball. Shaken sloe gin, lemon, sugar strained over ice, topped with soda: translucent plum pink with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wheel slit onto the rim (templates/garnishes/lemon-wheel).',
          '#C8426E', ice=cubes(HB_ICE), rim=place('lemon-wheel', 87, 26, 10), layers=bubbles(HB_BUBBLES))
    build('coffee-cocktail', 'Coffee Cocktail', 'cocktail-glass',
          f'Built from {CG}. Tawny port, cognac, sugar and a whole egg, dry-shaken then shaken (no coffee: named for its colour): creamy opaque coffee-with-milk brown with a thick froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#9C6448', y=31, froth=('#D2AC90', 4), front=place('nutmeg-dust', 64, 33, 0, 1.0))
    build('charlie-chaplin', 'Charlie Chaplin', 'coupe',
          'Built from templates/glasses/coupe. Shaken sloe gin, apricot brandy, lime in equal parts: hazy coral red with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#CC5A4A', froth=('#E8A090', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('trident', 'Trident', 'cocktail-glass',
          f'Built from {CG}. Stirred aquavit, Cynar, fino sherry, peach bitters: clear bittersweet amber-brown, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#946228', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('diki-diki', 'Diki-Diki', 'cocktail-glass',
          f'Built from {CG}. Shaken calvados, Swedish punsch, grapefruit: hazy pale apple gold with thin shaken froth. Recipe has no garnish.',
          '#E6C27A', froth=('#F4E2B4', 2))


def batch44():
    """Thirty drinks added 2026-12-11 (recipes posted through the admin API)."""
    hb_bubbles = bubbles(HB_BUBBLES)
    fizz_bubbles = bubbles([(52, 60, 0.9), (74, 70, 0.8), (60, 84, 0.9), (70, 96, 0.8), (56, 102, 0.7), (78, 54, 0.8)])
    fizz_head = ('<g id="fizz-head">\n'
                 '  <path d="M42.6 36.5 C50 31 78 31 85.4 36.5 Z" fill="#FBF8EC" stroke="#DCD5BC" stroke-width="1" stroke-linejoin="round"/>\n'
                 '  <g fill="none" stroke="#DCD5BC" stroke-width="0.6"><circle cx="54" cy="34.5" r="0.9"/><circle cx="66" cy="33" r="0.8"/><circle cx="76" cy="34.6" r="0.9"/></g>\n'
                 '</g>')
    pepper = '<g id="pepper-specks" fill="#2A1408" opacity="0.8"><circle cx="48" cy="44" r="0.6"/><circle cx="72" cy="52" r="0.5"/><circle cx="82" cy="66" r="0.6"/><circle cx="56" cy="78" r="0.5"/><circle cx="76" cy="92" r="0.5"/></g>'
    # --- tiki / tropical ---
    build('nuclear-daiquiri', 'Nuclear Daiquiri', 'coupe',
          'Built from templates/glasses/coupe. Shaken overproof Jamaican rum, green Chartreuse, lime, falernum: hazy pale chartreuse green with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#C8D884', froth=('#E2ECB8', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    lava = ('<g id="strawberry-lava" fill="#D8324A">\n'
            '  <path d="M40 104 C46 96 54 100 64 98 C74 96 82 100 88 104 V120 H40 Z"/>\n'
            '  <path d="M47 100 C42 86 46 72 52 60 C55 54 54 46 50 40 C56 46 58 56 56 64 C52 76 52 88 55 100 Z"/>\n'
            '  <path d="M80 100 C86 88 84 74 78 64 C75 58 76 50 80 44 C74 50 72 58 74 66 C78 78 78 90 74 100 Z"/>\n'
            '  <path d="M62 98 C60 90 64 84 66 78 C67 84 66 92 68 98 Z" opacity="0.8"/>\n'
            '</g>')
    build('lava-flow', 'Lava Flow', 'hurricane',
          'Built from templates/glasses/hurricane. Strawberry purée poured into the glass first, then blended white and coconut rum, banana, pineapple and cream of coconut poured over it: thick opaque coconut cream with red strawberry "lava" streaks rising up the sides, domed above the rim; garnish: pineapple wedge slit onto the rim (templates/garnishes/pineapple-wedge).',
          '#F6EEDA', y=23, layers=lava, above_rim=('<g id="frozen-dome">\n'
              '  <path d="M44.5 22.5 C46 11 82 11 83.5 22.5 Z" fill="#F6EEDA" stroke="#D8CCB0" stroke-width="1" stroke-linejoin="round"/>\n'
              '  <g fill="#FFFFFF" opacity="0.7"><circle cx="52" cy="19" r="0.7"/><circle cx="62" cy="14" r="0.7"/><circle cx="77" cy="19.5" r="0.6"/></g>\n'
              '</g>'), rim=place('pineapple-wedge', 81, 31, 15, 0.72))
    build('dead-bastard', 'Dead Bastard', 'highball',
          'Built from templates/glasses/highball. Shaken bourbon, brandy, gin, white rum, lime, Angostura over ice, topped with ginger beer: hazy ginger amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: mint sprig standing in the glass (templates/garnishes/mint-sprig).',
          '#D8A050', ice=cubes(HB_ICE), layers=hb_bubbles, above_rim=place('mint-sprig', 58, 22, -6, 0.5))
    build('undead-gentleman', 'Undead Gentleman', 'coupe',
          'Built from templates/glasses/coupe. Absinthe-rinsed; shaken Jamaican and demerara rum, lime, grapefruit, cinnamon syrup, falernum, Angostura: hazy spiced amber with shaken froth; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#D49448', froth=('#EAC28E', 2.5), front=place('grapefruit-zest', 103, 37, -35))
    defs, ice, mound = crushed_old_fashioned('caipirissima')
    build('caipirissima', 'Caipirissima', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Lime wedges muddled with sugar, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim, white rum stirred in: near-clear pale lime with the muddled lime wedges among the ice (templates/garnishes/lime-wedge). Recipe has no garnish.',
          '#EEF2D6', y=57, defs=defs, ice=ice, above_rim=mound,
          layers='\n'.join(place('lime-wedge', x, y, a, 0.7) for x, y, a in [(50, 92, 20), (74, 90, -30), (62, 78, 160)]))
    # --- classics ---
    stick = place('cinnamon-stick', 52, 26, -14, 1.0)
    build('hot-buttered-rum', 'Hot Buttered Rum', 'heatproof-mug',
          'Built from templates/glasses/heatproof-mug. Butter, demerara syrup and cinnamon with dark rum, topped with hot water: cloudy warm caramel amber with melted butter beads on the surface, steam rising; garnish: cinnamon stick standing in the drink (templates/garnishes/cinnamon-stick; the part under the surface is veiled, the part above the rim is clipped).',
          '#B8743A', y=30, in_glass=stick, veil=True,
          defs='<clipPath id="hot-buttered-rum-above-rim">\n  <rect x="0" y="0" width="128" height="24"/>\n</clipPath>',
          layers='<g id="butter-flecks" fill="#F6D870" opacity="0.85"><ellipse cx="60" cy="32" rx="3" ry="1"/><ellipse cx="72" cy="31.8" rx="2.2" ry="0.8"/><ellipse cx="82" cy="32.2" rx="1.6" ry="0.6"/></g>',
          above_rim=steam([62, 72], 18) + f'\n<g id="cinnamon-above-rim" clip-path="url(#hot-buttered-rum-above-rim)">\n{indent(stick, 2)}\n</g>')
    build('stone-fence', 'Stone Fence', 'highball',
          'Built from templates/glasses/highball. Rye and Angostura over ice, topped with dry cider: clear golden apple amber with bubbles, overlapping cubes (templates/garnishes/ice-cube). Recipe has no garnish.',
          '#E0AE52', ice=cubes(HB_ICE), layers=hb_bubbles)
    defs, ice, mound = crushed_old_fashioned('prescription-julep')
    build('prescription-julep', 'Prescription Julep', 'old-fashioned',
          'Built from templates/glasses/old-fashioned (standing in for the julep cup). Mint pressed with syrup, cognac and rye, crushed ice (templates/garnishes/crushed-ice-chip, multiplied) mounded above the rim: clear deep amber with muddled mint leaves (templates/garnishes/mint-leaf); garnish: mint sprig standing in the ice (templates/garnishes/mint-sprig).',
          '#B8743A', y=57, defs=defs, ice=ice,
          layers='\n'.join(place('mint-leaf', x, y, a, 0.7) for x, y, a in [(48, 80, 20), (72, 84, -30), (60, 94, 40)]),
          above_rim=place('mint-sprig', 70, 40, 6, 0.55) + '\n' + mound)
    build('horsefeather', 'Horsefeather', 'highball',
          'Built from templates/glasses/highball. Rye and Angostura over ice, topped with ginger beer: hazy ginger amber with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#D4A056', ice=cubes(HB_ICE), layers=hb_bubbles, rim=place('lemon-wedge', 86, 32, 25))
    build('whiskey-rickey', 'Whiskey Rickey', 'highball',
          'Built from templates/glasses/highball. Bourbon and lime over ice, topped with soda: clear pale golden with bubbles, overlapping cubes (templates/garnishes/ice-cube); garnish: lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#E8D49A', ice=cubes(HB_ICE), layers=hb_bubbles, rim=place('lime-wedge', 86, 32, 25))
    build('royal-fizz', 'Royal Fizz', 'fizz-glass',
          'Built from templates/glasses/fizz-glass. Gin, lemon, sugar and a whole egg dry-shaken then shaken, no ice in the glass, topped with soda: creamy pale yolk yellow with fine bubbles and a tall white fizz head rising just above the rim. Recipe has no garnish.',
          '#F2E0A6', y=38, froth=('#FBF8EC', 9), above_rim=fizz_head, layers=fizz_bubbles)
    build('brandy-flip', 'Brandy Flip', 'coupe',
          'Built from templates/glasses/coupe. Brandy, sugar and a whole egg, dry-shaken then shaken: creamy opaque golden custard with a thick froth; garnish: grated nutmeg on the froth (templates/garnishes/nutmeg-dust).',
          '#D8AE78', y=40, froth=('#F2E2C6', 5), front=place('nutmeg-dust', 64, 42.5, 0, 1.15))
    build('blackthorn', 'Blackthorn', 'cocktail-glass',
          f'Built from {CG}. Stirred sloe gin, sweet vermouth, orange bitters: clear deep plum red, no froth; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#7A1E34', front=place('lemon-twist', 95, 34, 0, 0.85))
    build('princeton', 'Princeton', 'coupe',
          'Built from templates/glasses/coupe. Stirred Old Tom gin and orange bitters, tawny port floated on top: clear pale straw below a ruby port band; garnish: lemon twist hooked over the rim (templates/garnishes/lemon-twist).',
          '#F0E6C2', front=place('lemon-twist', 99, 46, 0, 0.85),
          layers='<rect id="layer-tawny-port" x="0" y="42" width="128" height="6" fill="#8A2E2A"/>\n'
                 '<rect id="layer-boundary" x="0" y="47.4" width="128" height="1.4" fill="#B86A5A" opacity="0.7"/>')
    build('doctor', 'Doctor', 'coupe',
          'Built from templates/glasses/coupe. Shaken Swedish punsch and lime: hazy golden yellow with shaken froth; garnish: lime wheel slit onto the rim (templates/garnishes/lime-wheel), behind #glass-outline.',
          '#E6C66E', froth=('#F4E2AC', 2.5), rim=place('lime-wheel', 104, 32, 12, 0.9))
    build('hoop-la', 'Hoop-La', 'coupe',
          'Built from templates/glasses/coupe. Shaken brandy, Cointreau, Lillet Blanc, lemon in equal parts: hazy pale gold with shaken froth. Recipe has no garnish.',
          '#EED68E', froth=('#F8EAC0', 2.5))
    # --- modern classics ---
    build('black-manhattan', 'Black Manhattan', 'coupe',
          'Built from templates/glasses/coupe. Stirred rye, Averna, Angostura and orange bitters: clear near-black mahogany, no froth; garnish: cherry dropped into the drink, resting at the bottom of the bowl (templates/garnishes/maraschino-cherry), veiled.',
          '#4A1E12', in_glass=place('maraschino-cherry', 64, 58, 0, 0.85), veil=True)
    build('breakfast-martini', 'Breakfast Martini', 'cocktail-glass',
          f'Built from {CG}. Shaken gin, Cointreau, lemon, orange marmalade, double strained: hazy marmalade orange-gold with thin shaken froth and a few peel flecks; garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#F2BE5A', froth=('#F8DEA4', 2), front=place('orange-zest', 99, 25, -38),
          layers='<g id="peel-flecks" fill="#D8701A" opacity="0.7"><rect x="52" y="40" width="2.4" height="0.8" rx="0.4"/><rect x="70" y="46" width="2" height="0.8" rx="0.4"/><rect x="61" y="54" width="2" height="0.8" rx="0.4"/></g>')
    cinnamon_rim = place('sugar-rim', 64, 24, 0, 1, sx=80 / 48).replace('#FFFDF6', '#E8C8A0').replace('#F3EBDB', '#C8925A').replace('#9C8460', '#8A5A2E')
    build('cable-car', 'Cable Car', 'cocktail-glass',
          f'Built from {CG}. Shaken spiced rum, orange curaçao, lemon, sugar: hazy spiced orange amber with thin shaken froth; garnish: cinnamon-sugar rim around the whole rim (templates/garnishes/sugar-rim recoloured cinnamon, stretched to the rim width) and an orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#E0A050', froth=('#F0CC96', 2), front=cinnamon_rim + '\n' + place('orange-zest', 99, 25, -38))
    build('art-of-choke', 'Art of Choke', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Mint lightly pressed, stirred with Cynar, white rum, green Chartreuse, lime and demerara, strained over fresh ice: clear dark bittersweet brown, overlapping cubes (templates/garnishes/ice-cube); garnish: mint sprig on the rim (templates/garnishes/mint-sprig).',
          '#5A3418', ice=cubes(OF_ICE), front=place('mint-sprig', 92, 50, 14, 0.55))
    build('elder-fashion', 'Elder Fashion', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred gin, St-Germain, orange bitters, strained over one large cube resting on the base (templates/garnishes/big-ice-cube): clear very pale straw; garnish: grapefruit zest draped over the rim (templates/garnishes/grapefruit-zest).',
          '#F2EACA', ice=place('big-ice-cube', 67, 83.6, 0, 1.1), front=place('grapefruit-zest', 92, 56, -30))
    build('unusual-negroni', 'Unusual Negroni', 'old-fashioned',
          'Built from templates/glasses/old-fashioned. Stirred gin, Aperol, Lillet Blanc in equal parts, strained over fresh ice: clear bright orange, overlapping cubes (templates/garnishes/ice-cube); garnish: orange zest draped over the rim (templates/garnishes/orange-zest).',
          '#EE8A3A', ice=cubes(OF_ICE), front=place('orange-zest', 92, 56, -30))
    # --- savory ---
    celery_rim = place('salt-rim', 64, 28).replace('#FFFFFF', '#E6E4CC').replace('#E3EAEF', '#B8B48E').replace('#6F8796', '#7A7A52')
    stick = place('celery-stalk', 54, 44, -8, 1.15)
    build('caesar', 'Caesar', 'highball',
          'Built from templates/glasses/highball. Vodka, Clamato, Worcestershire, Tabasco over ice: opaque tomato-clam red-orange with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: celery-salt rim (templates/garnishes/salt-rim recoloured celery green-grey), a celery stalk standing in the drink (templates/garnishes/celery-stalk; the part under the surface is veiled, the part above the rim is clipped) and a lime wedge slit onto the rim (templates/garnishes/lime-wedge).',
          '#C8482E', ice=cubes(HB_ICE), in_glass=stick, veil=True,
          defs='<clipPath id="caesar-above-rim">\n  <rect x="0" y="0" width="128" height="28"/>\n</clipPath>', layers=pepper,
          above_rim=f'<g id="celery-above-rim" clip-path="url(#caesar-above-rim)">\n{indent(stick, 2)}\n</g>',
          rim=place('lime-wedge', 86, 32, 25), front=celery_rim)
    build('bloody-bull', 'Bloody Bull', 'highball',
          'Built from templates/glasses/highball. Vodka, tomato juice, beef bouillon, lemon, Worcestershire, Tabasco, celery salt, pepper stirred and strained over fresh ice: opaque brick red-brown with pepper specks, overlapping cubes (templates/garnishes/ice-cube); garnish: lemon wedge slit onto the rim (templates/garnishes/lemon-wedge).',
          '#A8401E', ice=cubes(HB_ICE), layers=pepper, rim=place('lemon-wedge', 86, 32, 25))
    # --- party / dessert / pub ---
    build('hairy-navel', 'Hairy Navel', 'highball',
          'Built from templates/glasses/highball. Vodka, peach schnapps and orange juice over ice: bright opaque peach orange, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice).',
          '#F4A43E', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95))
    build('alabama-slammer', 'Alabama Slammer', 'highball',
          'Built from templates/glasses/highball. Shaken amaretto, sloe gin, Southern Comfort, orange juice, strained over ice: hazy red-orange, overlapping cubes (templates/garnishes/ice-cube); garnish: orange half-slice slit onto the rim (templates/garnishes/orange-half-slice) and a cherry beside it (templates/garnishes/maraschino-cherry).',
          '#E2603A', ice=cubes(HB_ICE), rim=place('orange-half-slice', 84, 31, 180, 0.95), front=place('maraschino-cherry', 72, 29, -12, 0.75))
    build('slippery-nipple', 'Slippery Nipple', 'shot-glass',
          'Built from templates/glasses/shot-glass. Layered: clear sambuca at the bottom, Irish cream floated on top. Recipe has no garnish.',
          '#EEF2F2', y=80,
          layers='<rect id="layer-irish-cream-liqueur" x="0" y="80" width="128" height="11" fill="#D8BC98"/>\n'
                 '<rect id="layer-boundary" x="0" y="90.5" width="128" height="1" fill="#B89870" opacity="0.8"/>')
    build('pink-squirrel', 'Pink Squirrel', 'cocktail-glass',
          f'Built from {CG}. Shaken crème de noyaux, white crème de cacao, cream: creamy opaque pastel pink with a cream froth. Recipe has no garnish.',
          '#EEB0BE', y=31, froth=('#F8DCE2', 3.5))
    build('toblerone', 'Toblerone', 'cocktail-glass',
          f'Built from {CG}. Shaken Irish cream, Frangelico, coffee liqueur, honey, cream: creamy opaque milk-chocolate tan with a cream froth; garnish: grated chocolate on the froth (templates/garnishes/grated-chocolate).',
          '#C49A72', y=31, froth=('#E8D4BC', 3.5), front=place('grated-chocolate', 64, 33, 0, 1.25))
    build('snakebite', 'Snakebite', 'pint-glass',
          'Built from templates/glasses/pint-glass. Dry cider topped with lager: clear golden with rising bubbles and a white head. Recipe has no garnish.',
          '#E6C462', y=26, froth=('#FBF6E4', 6),
          layers=bubbles([(54, 44, 0.9), (70, 52, 0.8), (60, 66, 0.9), (74, 78, 0.8), (58, 90, 0.8), (68, 102, 0.7), (64, 112, 0.7), (50, 58, 0.7)]))


BATCHES = {'batch3': batch3, 'batch4': batch4, 'batch5': batch5, 'batch6': batch6, 'batch7': batch7, 'batch8': batch8, 'batch9': batch9, 'batch10': batch10, 'batch11': batch11, 'batch12': batch12, 'batch13': batch13, 'batch14': batch14, 'batch15': batch15, 'batch16': batch16, 'whiskey-sour': batch_whiskey_sour, 'singapore-sling': batch_singapore_sling, 'moscow-mule': batch_moscow_mule, 'batch17': batch17, 'batch18': batch18, 'batch19': batch19, 'batch20': batch20, 'batch21': batch21, 'batch22': batch22, 'batch23': batch23, 'batch24': batch24, 'batch25': batch25, 'batch26': batch26, 'batch27': batch27, 'batch28': batch28, 'batch29': batch29, 'batch30': batch30, 'batch31': batch31, 'batch32': batch32, 'batch33': batch33, 'batch34': batch34, 'batch35': batch35, 'batch36': batch36, 'batch37': batch37, 'batch38': batch38, 'batch39': batch39, 'batch40': batch40, 'batch41': batch41, 'batch42': batch42, 'batch43': batch43, 'batch44': batch44}

if __name__ == '__main__':
    make_templates()
    make_templates_batch4()
    make_templates_batch5()
    make_templates_batch6()
    make_templates_batch7()
    make_templates_batch8()
    make_templates_batch9()
    make_templates_batch10()
    make_templates_batch11()
    make_templates_batch12()
    make_templates_batch14()
    make_templates_batch15()
    make_templates_whiskey_sour()
    for fn in BATCHES.values():
        fn()
    print('ok')
