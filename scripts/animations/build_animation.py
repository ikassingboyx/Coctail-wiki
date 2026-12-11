"""Build a cocktail-making animation (SMIL SVG) from a recipe's steps.

  python3 scripts/animations/build_animation.py <cocktail-slug> [...]          build these
  python3 scripts/animations/build_animation.py --first 10                      first N recipes alphabetically
  python3 scripts/animations/build_animation.py whiskey-sour --bg "#FFF9F0"     bake a backdrop colour
  python3 scripts/animations/build_animation.py --actions gin-sour              print the parsed actions per step (check!)

Pipeline (rules: assets/animationsvg.md):
  1. read data/recipes/cocktails/<slug>.json and turn every step into actions   (parse_steps)
  2. play the actions on one timeline                                             (Scene.*)
       use_vessel / add_ice / ice_glass / pour / dash / dry_shake / shake / stir / strain / settle / garnish
  3. bar tools come from assets/svg/templates/bar-tools, ice from templates/garnishes/ice-cube, ingredients
     from assets/svg/ingredients, the served drink is the finished cocktail SVG (assets/svg/cocktails/<slug>)
  4. write assets/animations/<slug>/<slug>.svg

Everything is SMIL with one shared duration and repeatCount="indefinite", so the file is
self-contained (works in <img>) and loops seamlessly. Keyframes are kept in seconds per Track
and converted to keyTimes at the end. Stage colours are CSS custom properties (section 4 of the spec):
the backdrop is transparent by default.
"""
import json
import math
import os
import re
import sys
import unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'svg'))
from build_cocktails import _inner_group, garnish  # noqa: E402  (same template reader as the cocktail builder)

SVG = os.path.join(ROOT, 'assets', 'svg')
TOOLS = os.path.join(SVG, 'templates', 'bar-tools')
RECIPES = os.path.join(ROOT, 'data', 'recipes', 'cocktails')
OUT = os.path.join(ROOT, 'assets', 'animations')

# ----------------------------------------------------------------------------- stage
W, H = 320, 280
COUNTER = 206                      # top of the bar counter; everything stands on it
HOME = (200, COUNTER)              # working vessel bottom centre (world)
FINAL_AT = (10, COUNTER - 118)     # served cocktail SVG (128 canvas, glass base y=118) while straining
FINAL_HERO = (96, COUNTER - 118)   # served cocktail centred (final hold, and the whole time for built drinks)
BOTTLE_SCALE = 0.7
EASE, LINEAR = '0.42 0 0.58 1', '0 0 1 1'
FONT = 'Helvetica, Arial, sans-serif'

# Stage colours: CSS custom properties with defaults. Default backdrop and caption band are transparent.
THEME = {
    'bg': ('--cw-anim-bg', 'transparent'),          # backdrop behind the scene
    'band': ('--cw-anim-band', 'transparent'),      # caption band under the counter
    'counter': ('--cw-anim-counter', '#C8A27A'),     # bar counter strip
    'counter-edge': ('--cw-anim-counter-edge', '#A88358'),
    'text': ('--cw-anim-text', '#1F2933'),           # action label
    'step-text': ('--cw-anim-step-text', '#3E4C59'), # recipe step text
    'accent': ('--cw-anim-accent', '#9C7A4A'),       # "STEP n / N"
}

# Working vessels (bar-tool templates). Coordinates are local to the tool (origin = bottom centre).
VESSELS = {
    'shaker': dict(tool='shaker-glass', rim=-86, bottom=-7, lip=(-25, -86), ml_px=0.3, ice_px=8, spoon=(4, -10),
                   ice=[(-10, -16, 12), (9, -17, -8), (-1, -31, 20), (-11, -45, -6), (10, -45, 14)]),
    'saucepan': dict(tool='saucepan', rim=-46, bottom=-6, lip=(-43, -47), ml_px=0.06, ice_px=0, spoon=(10, -8), stand=20,
                     base='hob', ice=[]),
    'blender': dict(tool='blender-jar', rim=-86, bottom=-6, lip=(-31, -86), ml_px=0.22, ice_px=8, spoon=(6, -10), stand=26,
                    base='blender-base',
                    ice=[(-12, -15, 10), (5, -16, -12), (-3, -30, 18), (12, -30, -6), (-10, -44, 4)]),
    'mixing': dict(tool='mixing-glass', rim=-82, bottom=-8, lip=(-34, -80), ml_px=0.22, ice_px=8, spoon=(8, -12),
                   ice=[(-17, -17, 10), (1, -18, -12), (18, -17, 6), (-9, -32, 18), (10, -33, -6), (-20, -33, -15)]),
}
CAP_Y = VESSELS['shaker']['rim'] + 20 - 100       # tin origin when capping (rotate 180, 20 px overlap)
TIN_REST = (88, 0)

# Liquid colour for ingredients whose SVG shows no liquid (cartons, tins). Key = part of the slug.
POWDERS = {'sugar', 'salt', 'pepper', 'cinnamon', 'nutmeg', 'cocoa'}   # dry ingredients: grains, never a stream

# The packaging colour is not the drink (green can, pale lemon-lime soda): always use this colour.
COLOUR_OVERRIDES = {'lemon-lime': '#EEF2CF'}
COLOUR_HINTS = {'anise': '#7A4A2A', 'ginger': '#E8D18A', 'vanilla-ice-cream': '#FBF3DC', 'sugar': '#FFFFFF', 'cinnamon': '#9A5B2E', 'nutmeg': '#8A5A34', 'cocoa': '#5A3A22', 'cream': '#F6F1E4', 'milk': '#F7F4EC', 'coconut': '#F4EFE4', 'egg': '#EFEBC4', 'espresso': '#3B2416',
                'salt': '#F4F4F0', 'pepper': '#3A3530'}

# Solid ingredients (no ml): the ingredient SVG is held over the vessel and these garnish-template pieces drop in.
SPICES = {'clove', 'cloves', 'cinnamon', 'ginger', 'nutmeg', 'anise', 'allspice', 'cardamom', 'peppercorns', 'orange'}

SOLIDS = {'clove': 'clove', 'cinnamon': 'cinnamon-stick', 'orange': 'orange-zest', 'banana': 'banana-slice', 'mint': 'mint-leaf', 'strawberr': 'strawberry-slice', 'raspberr': 'raspberry',
          'blackberr': 'blackberry', 'cucumber': 'cucumber-wheel', 'grape': 'green-grape',
          'pineapple': 'pineapple-wedge', 'lemon': 'lemon-wheel', 'lime': 'lime-wedge', 'apple': 'red-apple-slice'}

STOPWORDS = {'juice', 'syrup', 'sweet', 'dry', 'red', 'white', 'fresh', 'liqueur', 'water', 'bitters', 'dark',
             'light', 'yellow', 'green', 'creme', 'blanc', 'aged', 'unsweetened', 'sour'}


def f(v):
    return '%g' % round(v, 2)


def slugify(name):
    """SVGSPEC section 1: accents stripped, every run of non-alphanumerics (incl. en dash) -> '-'."""
    s = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def rot(p, a):
    r = math.radians(a)
    return (p[0] * math.cos(r) - p[1] * math.sin(r), p[0] * math.sin(r) + p[1] * math.cos(r))


def pos_for(local, world, angle):
    """Group translate so that `local` (in a group rotated by `angle` about its origin) lands on `world`."""
    q = rot(local, angle)
    return (world[0] - q[0], world[1] - q[1])


# ----------------------------------------------------------------------------- timeline
class Track:
    """Keyframes of one animated value. Values: number, tuple of numbers, or colour string."""
    all = []

    def __init__(self, v):
        self.k = [[0.0, v, EASE]]
        self.init = v
        Track.all.append(self)

    @property
    def cur(self):
        return self.k[-1][1]

    def at(self, t, v, spline=EASE):
        last = self.k[-1][0]
        if t < last - 1e-6:
            raise ValueError(f'keyframe at {t:.2f}s before {last:.2f}s (overlapping moves on one track)')
        if t - last < 0.02:
            t = last + 0.02
        self.k.append([t, v, spline])

    def to(self, t0, t1, v, spline=EASE):
        """Hold the current value until t0, then move to v by t1."""
        if t0 - self.k[-1][0] >= 0.02:
            self.at(t0, self.cur)
        self.at(max(t1, t0 + 0.02), v, spline)

    def value_at(self, t):
        prev = self.k[0]
        for k in self.k:
            if k[0] >= t:
                if isinstance(k[1], str) or k[0] == prev[0]:
                    return prev[1] if k[0] > t else k[1]
                u = (t - prev[0]) / (k[0] - prev[0])
                if isinstance(k[1], tuple):
                    return tuple(a + (b - a) * u for a, b in zip(prev[1], k[1]))
                return prev[1] + (k[1] - prev[1]) * u
            prev = k
        return self.k[-1][1]

    @staticmethod
    def fmtv(v):
        if isinstance(v, tuple):
            return ' '.join(f(x) for x in v)
        return v if isinstance(v, str) else f(v)

    def smil(self, D, attr=None, ttype=None):
        if len(self.k) == 1:
            return ''
        vals = ';'.join(self.fmtv(k[1]) for k in self.k)
        kt = ';'.join('%.5f' % (k[0] / D) for k in self.k)
        ks = ';'.join(k[2] for k in self.k[1:])
        common = f'values="{vals}" keyTimes="{kt}" calcMode="spline" keySplines="{ks}" dur="{f(D)}s" repeatCount="indefinite"'
        if ttype:
            return f'<animateTransform attributeName="transform" type="{ttype}" {common}/>'
        return f'<animate attributeName="{attr}" {common}/>'


class Obj:
    """A movable piece: <g translate><g rotate> art </g></g> with optional opacity."""

    def __init__(self, art, pos=(0, 0), angle=0, opacity=1, pivot=None):
        self.art, self.pivot = art, pivot          # pivot: art-space point placed at `pos` and rotated about
        self.pos, self.rot, self.op = Track(tuple(pos)), Track(angle), Track(opacity)
        self.sc = Track((1, 1))                     # scale (sx, sy) about the origin, e.g. muddled pieces flatten

    def svg(self, D, poster):
        p, a, o = self.pos.value_at(poster), self.rot.value_at(poster), self.op.value_at(poster)
        art = self.art() if callable(self.art) else self.art
        if self.pivot:
            art = f'<g transform="translate({f(-self.pivot[0])} {f(-self.pivot[1])})">{art}</g>'
        if len(self.sc.k) > 1:
            art = (f'<g transform="scale({Track.fmtv(self.sc.value_at(poster))})">{self.sc.smil(D, ttype="scale")}'
                   f'{art}</g>')
        return (f'<g transform="translate({f(p[0])} {f(p[1])})" opacity="{f(o)}">{self.pos.smil(D, ttype="translate")}'
                f'{self.op.smil(D, "opacity")}<g transform="rotate({f(a)})">{self.rot.smil(D, ttype="rotate")}'
                f'{art}</g></g>')


# ----------------------------------------------------------------------------- markup helpers
def prefix_ids(markup, p):
    ids = set(re.findall(r'\bid="([^"]+)"', markup))
    for i in sorted(ids, key=len, reverse=True):
        markup = re.sub(r'(\bid="|url\(#|href="#)' + re.escape(i) + r'(["\)])', r'\g<1>' + p + i + r'\2', markup)
    return markup


def bar_tool(name, p):
    return prefix_ids(_inner_group(open(os.path.join(TOOLS, name + '.svg')).read(), name), p)


def svg_body(path):
    s = open(path).read()
    s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    s = re.sub(r'<title>.*?</title>', '', s, flags=re.S)
    return s[s.index('>', s.index('<svg')) + 1:s.rindex('</svg>')].strip()


def inject(markup, el_id, child):
    """Insert `child` (animate elements) as the first child of the element with id el_id."""
    m = re.search(r'<(\w+)([^>]*\bid="%s"[^>]*?)(/?)>' % re.escape(el_id), markup)
    if not m:
        raise KeyError(el_id)
    tag, attrs, selfclose = m.groups()
    rep = f'<{tag}{attrs}>{child}' + (f'</{tag}>' if selfclose else '')
    return markup[:m.start()] + rep + markup[m.end():]


def set_attr(markup, el_id, attr, value):
    m = re.search(r'<\w+[^>]*\bid="%s"[^>]*>' % re.escape(el_id), markup)
    tag = m.group(0)
    new = re.sub(r'\s%s="[^"]*"' % attr, f' {attr}="{value}"', tag) if f' {attr}="' in tag \
        else tag.replace(f'id="{el_id}"', f'id="{el_id}" {attr}="{value}"')
    return markup[:m.start()] + new + markup[m.end():]


def get_attr(markup, el_id, attr):
    m = re.search(r'<\w+[^>]*\bid="%s"[^>]*>' % re.escape(el_id), markup)
    if not m:
        return None
    a = re.search(r'\s%s="([^"]*)"' % attr, m.group(0))
    return a.group(1) if a else None


def raw_inner(text, gid):
    """Exact inner text of <g id="gid"> ... </g> (balanced), or None."""
    m = re.search(r'<g id="%s"[^>]*>' % re.escape(gid), text)
    if not m or m.group(0).endswith('/>'):                         # missing or self-closing <g id="…"/>
        return None
    depth, i = 1, m.end()
    for t in re.finditer(r'<g\b[^>]*?(/?)>|</g>', text[i:]):
        if t.group(0) == '</g>':
            depth -= 1
        elif not t.group(1):
            depth += 1
        if depth == 0:
            return text[i:i + t.start()]
    raise ValueError('unbalanced group ' + gid)


def split_top(markup):
    """Top-level elements of a markup fragment."""
    out, depth, start = [], 0, None
    for m in re.finditer(r'<(/?)(\w+)[^>]*?(/?)>', markup):
        closing, selfc = m.group(1), m.group(3)
        if depth == 0 and not closing:
            start = m.start()
        if closing:
            depth -= 1
        elif not selfc:
            depth += 1
        if depth == 0 and start is not None:
            out.append(markup[start:m.end()].strip())
            start = None
    return out


def path_points(d):
    pts, cur = [], (0, 0)
    for cmd, args in re.findall(r'([MLHVCZ])([^MLHVCZ]*)', d):
        n = [float(x) for x in re.findall(r'-?\d*\.?\d+', args)]
        if cmd in 'ML':
            for i in range(0, len(n), 2):
                cur = (n[i], n[i + 1]); pts.append(cur)
        elif cmd == 'H':
            for x in n:
                cur = (x, cur[1]); pts.append(cur)
        elif cmd == 'V':
            for y in n:
                cur = (cur[0], y); pts.append(cur)
        elif cmd == 'C':
            for i in range(0, len(n), 6):
                cur = (n[i + 4], n[i + 5]); pts.append(cur)
    return pts


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def wrap(text, n):
    lines, cur = [], ''
    for w in text.split():
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + ' ' + w).strip()
    return lines + [cur]


def mix(parts):
    tot = sum(v for _, v in parts) or 1
    rgb = [sum(int(c[1 + 2 * i:3 + 2 * i], 16) * v for c, v in parts) / tot for i in range(3)]
    return '#%02X%02X%02X' % tuple(round(x) for x in rgb)


def lighten(c, k):
    return mix([(c, 1 - k), ('#FFFFFF', k)])


# ----------------------------------------------------------------------------- ingredients
ALIASES = json.load(open(os.path.join(ROOT, 'data', 'ingredients', 'aliases.json'), encoding='utf-8'))


class Ingredient:
    """An existing ingredient SVG, plus what the animation needs to pour it.
    The recipe name goes through data/ingredients/aliases.json first ("Fresh Lime Juice" -> Lime Juice),
    the same as scripts/pipeline/check_new.py, so slug, SVG and colour rules use the canonical ingredient."""

    def __init__(self, name, amount):
        self.name, self.amount, self.slug = name, amount, slugify(ALIASES.get(name, name))
        path = os.path.join(SVG, 'ingredients', self.slug, self.slug + '.svg')
        if not os.path.exists(path):
            raise FileNotFoundError(f'{path} missing - draw the ingredient SVG first (add-cocktail skill)')
        self.src = open(path).read()
        self.body = svg_body(path)
        m = re.search(r'clip-path="url\(#[^)]+\)">\s*<\w+[^>]*?fill="(#[0-9A-Fa-f]{6})"', self.src)
        hint = next((c for k, c in COLOUR_HINTS.items() if k in self.slug), None)
        self.colour = m.group(1) if m else hint or '#E8D9B0'
        self.colour = next((c for k, c in COLOUR_OVERRIDES.items() if k in self.slug), self.colour)
        if hint and ('pinch' in amount.lower() or any(w in POWDERS for w in self.slug.split('-'))) and 'syrup' not in self.slug:
            self.colour = hint
        a = amount.lower()
        dash = re.search(r'(\d+)\s*(dash|drop)', a)
        ml = re.findall(r'(\d+(?:\.\d+)?)\s*(?:ml|g)\b', a)        # "60 g" of honey: about 60 ml
        self.dashes = int(dash.group(1)) if dash else \
            (2 if re.search(r'\b(few|some|couple)\b.*\bdrops\b', a) else 1 if re.search(r'\b(dash(es)?|drops?|pinch)\b|\bto taste\b', a) else 0)   # "To taste": one dash
        self.pinch = 'pinch' in a                                  # salt, pepper: grains instead of a drop
        if not ml and not self.pinch and any(w in POWDERS for w in self.slug.split('-')) and 'syrup' not in self.slug:
            spoons = re.search(r'(\d+)\s*(bar )?spoon', a)        # "2 bar spoons" of sugar: one grain flick per spoon
            self.pinch, self.dashes = True, int(spoons.group(1)) if spoons else 1
        if ml:
            self.ml = float(ml[-1])
        elif self.dashes:
            self.ml = float(self.dashes)
        elif 'splash' in a:
            self.ml = 20.0
        elif 'shot' in a:
            self.ml = 30.0
        elif re.search(r'tbsp|tablespoon', a):
            n = re.search(r'(\d+)', a)
            self.ml = 15.0 * (int(n.group(1)) if n else 1)
        elif re.search(r'tsp|teaspoon', a):
            n = re.search(r'(\d+)', a)
            self.ml = 5.0 * (int(n.group(1)) if n else 1)
        elif 'bar spoon' in a or 'barspoon' in a:
            self.ml = 5.0
        elif 'top' in a:
            self.ml = 60.0
        else:
            self.ml = 15.0
        self.spirit = bool(ml) and not re.search(
            r'juice|syrup|soda|water|tonic|cola|beer|lemonade|milk|cream|egg|puree|nectar|tea|coffee|espresso|sauce|'
            r'bouillon|bitters|grenadine|cordial|wine|champagne|prosecco|vermouth|sherry|port', self.slug)
        words = self.slug.split('-')                               # whole-word match: "grapefruit" is not a grape
        self.solid = None if ml or re.search(r'top|splash|dash|pinch|shot|tbsp|tsp|spoon', a) else \
            next((piece for k, piece in SOLIDS.items() if any(w.startswith(k) and (k != 'grape' or w in ('grape', 'grapes'))
                                                               and (k != 'lime' or words == ['lime'])   # not Lime Juice
                                                               for w in words)), None)
        if not self.solid and not ml and re.search(r'\bscoops?\b', a):
            self.solid = 'scoop'                                   # ice cream: round scoops in the ingredient colour
        elif not self.solid and not ml and (re.search(r'slices?|pieces?|strips?|sprigs?|leaves|sticks?|wedges?|wheels?|chopped', a)
                                            or (re.fullmatch(r'\d+', a.strip()) and 'egg' not in self.slug)):   # "2" star anise; an egg pours
            self.solid = 'blob'                                    # no garnish template (ginger slices): flat pieces
        self.spice = bool(self.solid or self.pinch) and any(w in SPICES for w in words)
        self.fizzy = bool(re.search(r'soda|tonic|ginger beer|cola|champagne|prosecco|sparkling|lemonade', self.name.lower()))
        self.words = [w for w in re.findall(r'[a-z]+', slugify(name).replace('-', ' ')) if len(w) >= 3 and w not in STOPWORDS]
        self.mouth = self._mouth()

    def mentioned_at(self, s):
        """Position of the first mention in a (lowercased) step text, or -1."""
        return self.mention(s)[0]

    def mention(self, s):
        """(position or -1, full name mentioned?, words that matched)."""
        fm = re.search(r'(?<![a-z])%s(?![a-z])' % re.escape(self.name.lower()), s)   # "gin" is not in "ginger"
        full = fm is not None
        hits = [fm.start()] if full else []
        matched = set()
        plain = slugify(s).replace('-', ' ')
        for w in self.words:
            m = re.search(r'\b%s\b' % w, plain)
            if m:
                hits.append(m.start())
                matched.add(w)
            else:                                                  # "berries" -> blackberries (step word is a word ending)
                for m2 in re.finditer(r'\b([a-z]{5,})\b', plain):
                    if w.endswith(m2.group(1)) and m2.group(1) not in STOPWORDS:
                        hits.append(m2.start())
                        matched.add(w)
                        break
        return (min(hits) if hits else -1), full, matched

    def _mouth(self):
        """Pour point in the ingredient's 128 canvas: spout tip, jug lip, bowl rim or bottle closure (left side)."""
        s = self.src
        if 'Measurement ticks' in s:                                   # measuring-cup template: spout tip
            return (20, 26)
        m = re.search(r'Pour spout.*?<path d="M[\d.]+ [\d.]+ L([\d.]+) ([\d.]+)"', s, re.S)
        if m:                                                          # syrup-bottle template: pourer tip
            return (float(m.group(1)), float(m.group(2)))
        clip = re.search(r'<clipPath[^>]*>\s*<path d="([^"]+)"', s)
        if not clip:                                                   # opaque container (carton, tin): top-left of the topmost part
            tops = [(float(y), float(x)) for x, y in re.findall(r'<rect x="([\d.]+)" y="([\d.]+)"', s)]
            tops += [(float(y), float(x)) for x, y in re.findall(r'<path d="M([\d.]+) ([\d.]+)', s)]
            if not tops:                                           # nothing to measure (e.g. cucumber): top centre
                return (64, 20)
            y, x = min(tops)
            return (x, y)
        pts = path_points(clip.group(1))
        top = min(p[1] for p in pts)
        xs = [p[0] for p in pts if abs(p[1] - top) < 0.5]
        left, right = min(xs), max(xs)
        if right - left > 40:                                          # wide open vessel (bowl, jug, jar)
            return (left, top)
        cands = [top]                                                  # bottle: top of cap / cork / wax over the neck
        for x, y, w in re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)"', s):
            if float(x) <= right + 6 and float(x) + float(w) >= left - 6 and float(y) < top:
                cands.append(float(y))
        for x, y in re.findall(r'<path d="M([\d.]+) ([\d.]+)', s):
            if left - 6 <= float(x) <= right + 6 and float(y) < top:
                cands.append(float(y))
        return (left, min(cands))


# ----------------------------------------------------------------------------- recipe -> actions
def mask_longer(s, ing, ings):
    """Blank out longer ingredient names that contain ing's name ("overproof demerara rum" is not Demerara Rum)."""
    for g in ings:
        gl = g.name.lower()
        if g is not ing and len(gl) > len(ing.name.lower()) and ing.name.lower() in gl:
            s = re.sub(r'(?<![a-z])%s(?![a-z])' % re.escape(gl), lambda m: ' ' * len(m.group(0)), s)
    return s


def parse_steps(recipe):
    """Each step -> (text, [(action, arg), ...]). Rules: assets/animationsvg.md section 5."""
    ings = [Ingredient(i['name'], i['amount']) for i in recipe['ingredients']]
    steps = []
    vessel = None
    has_ice = False
    added = set()                                                  # ingredients already in, for "remaining ingredients"
    for n, text in enumerate(recipe['steps'], 1):
        s = text.lower()
        acts = []
        secs = re.search(r'(\d+(?:\s*[–-]\s*\d+)?)\s*(sec|min)', s)
        secs = secs.group(1).replace(' ', '') + (' min' if secs.group(2) == 'min' else ' s') if secs else None
        sm = re.split(r'\b(until|till)\b', s)[0]                    # "stir until the honey dissolves": not an addition
        info = {id(i): i.mention(mask_longer(sm, i, ings)) for i in ings}
        fulls = [i for i in ings if info[id(i)][1]]
        # "grapefruit soda" names Grapefruit Soda: drop Grapefruit Juice, whose only matched word sits in that full name
        hits = sorted([(info[id(i)][0], k, i) for k, i in enumerate(ings) if info[id(i)][0] >= 0
                       and (info[id(i)][1] or not any(all(w in g.name.lower() for w in info[id(i)][2]) for g in fulls))])
        # "lemon" names both Lemon Juice and Lemon-Lime Soda: keep the one the word covers more of (fewer name words)
        part = [h for h in hits if not info[id(h[2])][1]]
        hits = [h for h in hits if info[id(h[2])][1] or not any(
            g[2] is not h[2] and info[id(g[2])][2] >= info[id(h[2])][2] and info[id(g[2])][2] >= set(g[2].words)
            and not info[id(h[2])][2] >= set(h[2].words) for g in part)]   # ("sherry" keeps both sherries)
        plain = slugify(sm).replace('-', ' ')
        if re.search(r'\bspirits?\b|spirit\(s\)', s):           # category words: "the spirit(s)", "any juice or syrup"
            hits += [(s.find('spirit'), k, i) for k, i in enumerate(ings) if i.spirit and all(i is not h[2] for h in hits)]
        for cat in ('juice', 'syrup'):
            if re.search(r'\bany %s\b|\b%ss\b' % (cat, cat), s):
                hits += [(s.find(cat), k, i) for k, i in enumerate(ings)   # "all juices" includes a nectar
                         if (cat in i.slug.split('-') or (cat == 'juice' and 'nectar' in i.slug))
                         and all(i is not h[2] for h in hits)]
        fc = re.search(r'\b(fruits?|citrus)\b', s)                  # "… syrup and fruit", "the citrus wheels"
        if fc:
            citrus = fc.group(1) == 'citrus'
            hits += [(fc.start(), k, i) for k, i in enumerate(ings) if i.solid and all(i is not h[2] for h in hits)
                     and (not citrus or re.search(r'orange|lemon|lime|grapefruit', i.slug))]
        for gw in ('syrup', 'juice', 'bitters', 'liqueur', 'vermouth', 'wine'):   # "with syrup" -> the only syrup
            m = re.search(r'\b%s\b' % gw, plain)
            owners = [(k, i) for k, i in enumerate(ings) if gw in i.slug.split('-')]
            if m and len(owners) == 1 and all(i is not owners[0][1] for _, _, i in hits):
                hits.append((m.start(), owners[0][0], owners[0][1]))
        m = re.search(r'\bwhiske?y\b', plain)                      # "add the whiskey" -> the only bourbon / rye / scotch
        owners = [(k, i) for k, i in enumerate(ings) if re.search(r'whiske?y|bourbon|\brye\b|scotch', i.slug.replace('-', ' '))]
        if m and len(owners) == 1 and all(i is not owners[0][1] for _, _, i in hits):
            hits.append((m.start(), owners[0][0], owners[0][1]))
        hits.sort(key=lambda h: (h[0], h[1]))
        mentioned = [i for _, _, i in hits]
        if re.search(r'\b(all|both) (the )?ingredients\b', s):
            mentioned = ings
        if re.search(r'\beverything\b', s):
            mentioned = ings
        ex = re.search(r'\b(except|but not|without the)\b', s)
        if ex and re.search(r'\b(everything|all)\b', s):            # "Shake everything except sherry with ice."
            after = s[ex.end():]
            mentioned = [i for i in ings if i.mentioned_at(mask_longer(after, i, ings)) < 0 and not any(   # "except bitters"
                re.search(r'\b%s\b' % gw, after) and gw in i.slug.split('-')
                for gw in ('bitters', 'juice', 'syrup', 'soda', 'wine', 'liqueur', 'vermouth'))]
        if re.search(r'\b(remaining|other|rest of the) ingredients\b|\bthe rest\b', s):   # "Add the rest and ice"
            mentioned = [i for i in ings if id(i) not in added]
        adding = re.search(r'\b(add|pour|combine|put)\b|\btop (up |slowly )?with\b|\btop up\b', s)
        with_ice = re.search(r'\b(with|filled with|over) (a (cup|scoop|handful) of )?(cracked |crushed )?ice\b', s) \
            and 'without ice' not in s
        v = 'shaker' if 'shaker' in s else 'mixing' if 'mixing glass' in s else 'blender' if 'blender' in s else \
            'saucepan' if re.search(r'\b(pot|saucepan|pan)\b', s) else None   # "Combine all ingredients in a pot." 
        over_ice = bool(re.search(r'over (fresh |crushed |cracked )?ice', s))
        default_vessel = {'shake': 'shaker', 'stir': 'mixing', 'blend': 'blender'}.get(recipe.get('preparationMethod'), 'served')

        def pours():
            for ing in mentioned:
                added.add(id(ing))
                acts.append(('add_solid' if ing.solid else 'dash' if ing.dashes else 'pour', ing))

        if re.search(r'\brim\b', s) and not re.search(r'\bgarnish', s):
            acts.append(('rim', None))                             # "Rim a highball with salt ..." (then the rest of the step)

        if re.search(r'\b(garnish|dust|sprinkle|grate)\b', s):
            pre = s[:re.search(r'\b(garnish|dust|sprinkle|grate)\b', s).start()]
            if re.search(r'\b(add|pour|drizzle|top|float)\b', pre):   # "Drizzle in grenadine and garnish with a cherry."
                for ing in [i for i in mentioned if i.mentioned_at(pre) >= 0 and id(i) not in added]:
                    added.add(id(ing))
                    acts.append(('add_solid' if ing.solid else 'dash' if ing.dashes else 'pour', ing))
            if 'strain' in s and s.find('strain') < re.search(r'\b(garnish|dust|sprinkle|grate)\b', s).start():
                acts.append(('strain', {'double': re.search(r'double(?!\s+(?:old|rocks))', s) is not None, 'over_ice': over_ice, 'strainer': True}))
                vessel = 'served'                                  # "Strain into the glass and garnish with lime."
                acts.append(('use_vessel', 'served'))
            if 'settle' in s:
                acts.append(('settle', None))
            acts.append(('garnish', recipe.get('garnish', '')))
        elif re.search(r'dry[- ]?shake', s):
            if v and adding:                                       # "Add all ingredients to a shaker and dry-shake …"
                vessel = v
                acts.append(('use_vessel', v))
                pours()
            acts.append(('dry_shake', secs))
        elif 'strain' in s:
            acts.append(('strain', {'double': re.search(r'double(?!\s+(?:old|rocks))', s) is not None, 'over_ice': over_ice, 'strainer': True}))
            vessel = 'served'                                      # later "top with soda" goes into the glass
            acts.append(('use_vessel', 'served'))
            if re.search(r'\btop (up )?with (more )?(crushed |cracked )?ice\b', s):   # "Pour unstrained … top with crushed ice"
                acts.append(('top_ice', None))
            elif re.search(r'\btop (up )?with\b', s) and mentioned:   # "Strain … and top with soda."
                pours()
        elif re.search(r'\bpour (it|them|this|the mix(ture)?) (over|into|on)\b', s):   # "Pour it over the Campari"
            acts.append(('strain', {'double': False, 'over_ice': over_ice, 'strainer': False}))
            vessel = 'served'
            acts.append(('use_vessel', 'served'))
            if re.search(r'\bstir', s):
                acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
        elif re.search(r'\bswizzle', s):
            if re.search(r'\bfill\b.*\bice\b', s) and vessel == 'served' \
                    and not any(a == 'ice_glass' for _, al in steps for a, _ in al):   # "Fill with crushed ice and swizzle."
                acts.append(('ice_glass', None))
            acts.append(('swizzle', None))
        elif re.search(r'\btop (up )?with (more )?(crushed |cracked )?ice\b', s):
            acts.append(('top_ice', None))
            if re.search(r'\b(float|layer|dash)\b', s):              # "… float the bitters on top" / "dash bitters on top"
                for ing in mentioned:
                    added.add(id(ing))
                    acts.append(('dash' if ing.dashes else 'layer', ing))
        elif re.search(r'\b(chill|refrigerate|fridge)\b', s) and not mentioned:
            acts.append(('chill', None))
        elif re.search(r'\b(blend|whip)\b', s):
            if vessel is None or (vessel == 'served' and mentioned):   # "Whip orange juice (e.g. in a blender)"
                vessel = 'blender'
                acts.append(('use_vessel', 'blender'))
                if with_ice:
                    acts.append(('add_ice', None))
                pours()
            acts.append(('blend', secs))
        elif re.search(r'\b(discard|tip out|dump|rinse)\b', s):  # "Warm the mug with hot water and discard."
            vessel = vessel or 'served'
            acts.append(('use_vessel', 'served'))
            acts.append(('rinse', mentioned[0] if mentioned else None))
        elif re.search(r'\b(warm|heat|simmer)\b', s) and (mentioned or vessel == 'saucepan') \
                and not re.search(r'\b(mug|glass|cup)\b', s):           # "Heat gently for 15–20 minutes" (pot already filled)
            if re.search(r'\bspices?\b', s):                       # "Warm beer with honey and spices"
                mentioned = mentioned + [i for i in ings if i.spice and i not in mentioned]
            if vessel != 'saucepan':
                vessel = 'saucepan'
                acts.append(('use_vessel', 'saucepan'))
            pours()
            acts.append(('heat', None))
        elif re.search(r'\b(steep|infuse|let (it )?sit)\b', s):
            acts.append(('steep', secs))
        elif re.search(r'\b(express|flame)\b', s):              # "Flame an orange zest over the top."
            acts.append(('express', 'orange' if 'orange' in s else 'lemon' if 'lemon' in s else 'grapefruit'))
        elif re.search(r'\b(layer|float)\b', s) and mentioned:
            st = re.search(r'\bstir', s)
            if st and st.start() < re.search(r'\b(layer|float)\b', s).start():   # "Stir, then float Galliano on top."
                acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
            for ing in mentioned:
                acts.append(('layer', ing))
        elif re.search(r'\b(pour|ladle) (it |them |everything )?into\b', s) and not mentioned:
            acts.append(('strain', {'double': False, 'over_ice': over_ice, 'strainer': False}))
            vessel = 'served'
            acts.append(('use_vessel', 'served'))
        elif re.search(r'\bmuddle|\b(lightly |gently )?press\b', s):
            if vessel is None or (v and v != vessel):              # "Muddle … in a mixing glass." after a glass rinse
                vessel = v or default_vessel
                acts.append(('use_vessel', vessel))
            pours()
            acts.append(('muddle', None))
        elif re.search(r'\bshake\b', s) and not (v and adding):
            if vessel is None:                                     # "Shake both ingredients hard with ice."
                if not mentioned and not added:                    # "Shake with ice." (first step): everything goes in
                    mentioned = ings
                vessel = 'shaker'
                acts.append(('use_vessel', 'shaker'))
                if with_ice:
                    acts.append(('add_ice', None))
                    has_ice = True
                pours()
            elif adding and mentioned:                             # "Add bourbon and ice, shake."
                pours()
            if not has_ice or 'add ice' in s or re.search(r'\band ice\b', s):
                acts.append(('add_ice', None))
                has_ice = True
            acts.append(('shake', secs))
        elif v and (adding or re.search(r'\bstir\b', s)):         # "Stir all ingredients with ice in a mixing glass."
            vessel = v
            acts.append(('use_vessel', v))
            if with_ice:
                acts.append(('add_ice', None))
                has_ice = True
            pours()
            if re.search(r'\bstir\b', s):
                acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
        elif re.search(r'\bfill\b', s) and mentioned and 'ice' not in s and not v:   # "Half-fill a flute with Champagne."
            vessel = 'served'
            acts.append(('use_vessel', 'served'))
            pours()
        elif re.search(r'\bfill\b', s) and 'ice' in s and not v and not (adding and mentioned and
                                                                         adding.start() < s.find('fill')):
            # "Fill with ice and top with soda" (ice first); "Add … and fill with crushed ice" goes to the adding rule
            vessel = 'served'
            acts.append(('use_vessel', 'served'))
            acts.append(('ice_glass', None))
            if adding and mentioned:                               # "Fill with ice and top with soda."
                pours()
            if re.search(r'\bstir', s):
                acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
        elif acts and acts[-1][0] == 'rim':
            pass
        elif adding and mentioned:
            if vessel is None:
                vessel = 'served'
                acts.append(('use_vessel', 'served'))
            if vessel == 'served' and (re.search(r'\badd ice\b|\band ice\b', s) or with_ice) \
                    and not any(a == 'ice_glass' for _, al in steps for a, _ in al):   # "Add ice, top with soda and stir."
                acts.append(('ice_glass', None))
            pours()
            if re.search(r'\bfill (it |the glass )?with (crushed |cracked )?ice\b', s):   # "Add … and fill with crushed ice."
                acts.append(('ice_glass', None))
            if re.search(r'\bgarnishes\b', s) and vessel == 'served':   # "Add Pimm's and the fruit garnishes."
                acts.append(('garnish', recipe.get('garnish', '')))
            if re.search(r'\bstir', s):
                acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
        elif re.search(r'\bstir', s):
            if vessel is None and mentioned:                       # "Stir all ingredients with ice." (no vessel named)
                vessel = 'mixing' if with_ice else 'served'
                acts.append(('use_vessel', vessel))
                if with_ice:
                    acts.append(('add_ice', None))
                pours()
            acts.append(('stir', {'secs': secs, 'gently': 'gentl' in s}))
        elif re.search(r'\broll\b', s):
            raise NotImplementedError(f'step {n} ("{text}") needs an action not implemented yet - '
                                      'see assets/animationsvg.md section 6, "Planned actions"')
        else:
            raise ValueError(f'step {n} ("{text}") matched no action rule - see assets/animationsvg.md section 5')
        steps.append((text, acts))
    return steps, ings


# ----------------------------------------------------------------------------- scene
class Scene:
    def __init__(self, recipe, theme=None):
        Track.all = []
        self.r, self.slug = recipe, recipe['slug']
        self.P = self.slug + '-'
        self.theme = dict(THEME)
        for k, v in (theme or {}).items():
            self.theme[k] = (self.theme[k][0], v)
        self.steps, self.ings = parse_steps(recipe)
        kinds = [a for _, acts in self.steps for a, _ in acts]
        vessels = [arg for _, acts in self.steps for a, arg in acts if a == 'use_vessel']
        self.mix_kind = next((v for v in vessels if v != 'served'), None)
        self.built = not self.mix_kind                      # built in the serving glass
        self.vessel = None
        self.t = 0.6
        self.n = 0
        self.objs, self.captions = [], []
        self.master = Track(0)
        self.master.to(0, 0.5, 1)
        self.prepare_served(hide_ice='ice_glass' in kinds, settles='settle' in kinds, top_ice='top_ice' in kinds)
        self.strained = self.garnished = self.layered_once = False
        if self.built:
            self.served.pos.to(0.1, 0.9, FINAL_HERO)
        if self.mix_kind:
            self.prepare_mix(VESSELS[self.mix_kind])

    # ---------------------------------------------------------------- working vessel (shaker glass / mixing glass)
    def prepare_mix(self, V):
        self.V = V
        self.mixed, self.vol, self.ice_px = [], 0.0, 0.0
        self.g_pos, self.g_rot = Track((W + 80, HOME[1] - V.get('stand', 0))), Track(0)   # slides in when first used
        self.flame = Track(0)                                      # hob flame (saucepan only)
        self.base = Obj(lambda: self._base_art(), pos=(W + 80, HOME[1])) if V.get('base') else None
        self.lid = Obj(bar_tool('blender-lid', self.P + 'bl-'), pos=(0, V['rim'] - 120), opacity=0) \
            if V['tool'] == 'blender-jar' else None
        self.pieces = []
        self.liq_y, self.liq_fill = Track(V['bottom']), Track('#FFFFFF')
        self.liq_rot = Track((0,) + V['lip'])                           # counter-rotation about the pour lip
        self.foam_y, self.foam_h, self.foam_op = Track(V['bottom']), Track(0), Track(0)
        self.cubes = []
        self.capped = False
        self.tin = self.frost = None
        if V['tool'] == 'shaker-glass':
            self.tin = Obj(lambda: self._tin_art(), pos=TIN_REST)
            self.frost = Track(0)
        self.hawthorne = Obj(f'<g transform="scale(0.8)">{bar_tool("hawthorne-strainer", self.P + "hs-")}</g>',
                             pos=(0, V['rim'] - 60), opacity=0)
        self.fine = Obj(bar_tool('fine-strainer', self.P + 'fs-'), pos=(78, 30), opacity=0)
        self.spoon_mix = Obj(bar_tool('bar-spoon', self.P + 'bs-'), pos=(V['spoon'][0], -260), opacity=0)
        self.muddler_mix = Obj(bar_tool('muddler', self.P + 'md-'), pos=(-4, -260), opacity=0)

    @property
    def home(self):
        return (HOME[0], HOME[1] - self.V.get('stand', 0))

    def _base_art(self):
        art = bar_tool(self.V['base'], self.P + 'base-')
        if self.V['base'] == 'hob':
            art = inject(art, self.P + 'base-hob-flame', self.flame.smil(self.D, 'opacity'))
        return art

    def level(self):
        return self.V['bottom'] - self.vol * self.V['ml_px'] - self.ice_px

    def set_level(self, t0, t1, y, spline=EASE):
        self.liq_y.to(t0, t1, y, spline)
        self.foam_y.to(t0, t1, y - self.foam_h.cur, spline)

    def _tin_art(self):
        art = bar_tool('shaker-tin', self.P + 'tin-')
        return inject(art, self.P + 'tin-shaker-tin-frost', self.frost.smil(self.D, 'opacity'))

    # ---------------------------------------------------------------- served glass (the finished cocktail SVG)
    def prepare_served(self, hide_ice, settles, top_ice=False):
        P = self.P + 'final-'
        s = prefix_ids(svg_body(os.path.join(SVG, 'cocktails', self.slug, self.slug + '.svg')), P)
        # opaque vessels (clay cup, copper mug, tiki): #liquid is only the surface ellipse at the rim (SVGSPEC 7.1)
        self.s_opaque = re.search(r'<ellipse id="%sliquid"' % re.escape(P), s) is not None
        if self.s_opaque:
            cy = float(get_attr(s, P + 'liquid', 'cy'))
            y0, h0 = cy, 0.0
            self.s_rim = cy
        else:
            y0, h0 = float(get_attr(s, P + 'liquid', 'y')), float(get_attr(s, P + 'liquid', 'height'))
            clip = re.search(r'<clipPath[^>]*>\s*<path d="([^"]+)"', s)
            pts = path_points(clip.group(1))
            self.s_rim = min(p[1] for p in pts)
        # inner half-width a little above the bottom (narrow for a flute's tip), so dropped solids land inside
        if self.s_opaque:
            self.s_half_bottom = 12.0
        else:
            yb = max(p[1] for p in pts)
            near = [p[0] for p in pts if p[1] >= yb - 10]
            self.s_half_bottom = (max(near) - min(near)) / 2 if near else 12.0
        self.s_top, self.s_liq_bottom = y0, y0 + h0
        self.s_liq_y0 = y0                                         # #liquid's own top (a top layer drawn by #liquid)
        self.s_bottom = y0 if self.s_opaque else min(y0 + h0, max(p[1] for p in pts))   # opaque: streams end at the rim surface
        self.final_colour = get_attr(s, P + 'liquid', 'fill')
        self.s_foam_full = float(get_attr(s, P + 'foam', 'height') or 0)
        self.s_settles = settles
        vy = get_attr(s, P + 'liquid-veil', 'y')
        self.s_veil = (float(vy) - y0, float(get_attr(s, P + 'liquid-veil', 'height')) + float(vy)) if vy else None
        self.s_liq_y = Track(self.s_bottom)
        self.s_fill = Track(self.final_colour)
        self.s_foam_h = Track(0)
        self.s_surface_op = Track(0)
        self.s_bubbles = Track(0)
        self.s_bubbles_full = float(get_attr(s, P + 'bubbles', 'opacity') or 1)
        self.s_vol, self.s_mixed = 0.0, []
        self.s_fades = {}                                          # id -> (Track opacity, full opacity), fade in when filled
        self.s_late = set()                                        # fades that wait for the end (sunk / settled layers)
        self.s_frost = Track(0) if f'id="{P}glass-frost"' in s else None
        if f'id="{P}steam"' in s:                                  # hot drinks: steam appears with the first hot fill
            self.s_fades['steam'] = (Track(0), float(get_attr(s, P + 'steam', 'opacity') or 1))   # swizzled "until the glass frosts"
        self.s_frost_full = float(get_attr(s, P + 'glass-frost', 'opacity') or 1) if self.s_frost else 1
        for fid in ('frozen-dome', 'frozen-texture'):
            if f'id="{P}{fid}"' in s:
                self.s_fades[fid] = (Track(0), float(get_attr(s, P + fid, 'opacity') or 1))
        for fid in re.findall(r'<g id="%s([a-z0-9-]+-(?:drops|specks|flecks|seeds))"' % re.escape(P), s):
            self.s_fades[fid] = (Track(0), float(get_attr(s, P + fid, 'opacity') or 1))   # Tabasco drops, pepper
            self.s_late.add(fid)                                   # specks…: shown once the drink is done
        # id-less shapes drawn after #liquid inside the liquid clip (a darker liqueur base, a sunk tint): they are
        # part of the drink, so name them "liquid-tint-N" and fade them in with the first fill instead of leaving them static
        clipg = re.search(r'<g clip-path="url\(#[^"]+\)">(.*?)\n  </g>', s, re.S)
        if clipg and f'id="{P}liquid"' in clipg.group(1):
            body = clipg.group(1)
            head, tail = body.split(f'id="{P}liquid"', 1)
            n = [0]

            def name(m):
                n[0] += 1
                return f'\n    <{m.group(1)} id="{P}liquid-tint-{n[0]}"'
            tail = re.sub(r'\n    <(rect|path|ellipse|polygon|g)(?=[\s>])(?![^>]*\bid=)', name, tail)   # + muddled leaves
            if n[0]:
                s = s.replace(body, head + f'id="{P}liquid"' + tail, 1)
                for k in range(1, n[0] + 1):
                    tid = f'liquid-tint-{k}'
                    self.s_fades[tid] = (Track(0), float(get_attr(s, P + tid, 'opacity') or 1))
                    ty = get_attr(s, P + tid, 'y')                 # a band in the upper half (bitters floated on top)
                    if ty and float(ty) < (self.s_top + self.s_bottom) / 2:       # shows at the end, a base tint
                        self.s_late.add(tid)                       # (Kir's liqueur) with the first fill
        self.s_layers = {}                                         # layer rect id -> (y, h, Track y, Track h)
        for lid in re.findall(r'id="%s(layer-[a-z0-9-]+)"' % re.escape(P), s):
            if lid == 'layer-boundary':
                continue
            ly, lh = float(get_attr(s, P + lid, 'y')), float(get_attr(s, P + lid, 'height'))
            self.s_layers[lid] = (ly, lh, Track(ly + lh), Track(0))
        self.s_boundary = Track(0) if f'id="{P}layer-boundary"' in s else None
        layered = {id(arg) for _, acts in self.steps for a, arg in acts if a == 'layer'}
        self.s_total = sum(i.ml for i in self.ings if not i.dashes and not i.solid and id(i) not in layered) or 1
        if self.s_layers and layered:
            self.s_top = max(ly + lh for ly, lh, _, _ in self.s_layers.values())
        elif self.s_layers:                                        # no "layer" step (cassis sinking in El Diablo):
            for lid in list(self.s_layers) + (['layer-boundary'] if self.s_boundary else []):   # full-height bands: they
                self.s_fades[lid] = (Track(0), float(get_attr(s, P + lid, 'opacity') or 1))   # appear once the drink is done
                self.s_late.add(lid)
            self.s_layers, self.s_boundary = {}, None
        self.served = Obj(lambda: self._served_art(), pos=(-150, FINAL_AT[1]))
        self.spoon_served = Obj(bar_tool('bar-spoon', self.P + 'bss-'), pos=(70, -160), opacity=0)
        self.muddler_served = Obj(bar_tool('muddler', self.P + 'mds-'), pos=(62, -160), opacity=0)
        self.s_extra = []                                          # solids dropped straight into the served glass
        # pieces that drop in on their own: garnish groups, and the ice when the step says "fill the glass with ice"
        self.s_pieces = {}
        self.s_garnish, self.s_ice = [], []
        # id-less top-level groups after the liquid clip (a mint sprig, an olive pick drawn without a garnish id) are
        # garnish too: wrap each one in <g id="garnish-extra-N"> so it drops in with the garnish instead of being static
        clipg = re.search(r'\n  <g clip-path="url\(#[^"]+\)">.*?\n  </g>', s, re.S)
        if clipg:
            k = [0]

            def wrap(m):                                           # a nested group is indented deeper, so the first
                k[0] += 1                                          # "\n  </g>" closes this top-level group
                return f'\n  <g id="{P}garnish-extra-{k[0]}">{m.group(0)}\n  </g>'
            s = s[:clipg.end()] + re.sub(r'\n  <g(?=[\s>])(?![^>]*\bid=)[^>]*>.*?\n  </g>', wrap,
                                         s[clipg.end():], flags=re.S)
        # every top-level group whose id starts with "garnish" (garnish, -back, -rim, -front, -in-glass, -mint, ...), in file order
        gids = [g for g in re.findall(r'<g id="%s(garnish[a-z0-9-]*)"' % re.escape(P), s)]
        gtext = set(re.findall(r'[a-z]+', (self.r.get('garnish') or '').lower()))
        for g in re.findall(r'<g id="%s([a-z0-9-]+)"' % re.escape(P), s):   # groups named after the garnish ("cucumber-ribbon")
            if g not in gids and not re.match(r'(glass|ice|bubbles|liquid|frozen|layer|garnish)', g) \
                    and (set(g.split('-')) <= gtext or g.split('-')[0] in gtext):   # "cinnamon-above-rim"
                gids.append(g)
        self.s_top_ice = []
        self.s_static = {}
        extra = (['ice'] if hide_ice else []) + (['ice-mound'] if f'id="{P}ice-mound"' in s and (hide_ice or top_ice) else [])
        for gid in gids + extra:
            inner = raw_inner(s, P + gid)
            if not inner or not inner.strip():
                continue
            parts = split_top(inner)
            keep = [p for p in parts if 'glass-frost' in p]          # the frost is part of the glass, not a garnish piece
            self.s_static[gid] = ''.join(keep)
            objs = [Obj(p, pos=(0, -26 if not gid.startswith('ice') else -70), opacity=0) for p in parts if p not in keep]
            if gid == 'ice-mound' and top_ice:
                self.s_top_ice.extend(objs)                        # "Top with more crushed ice"
            else:
                (self.s_ice if gid.startswith('ice') else self.s_garnish).extend(objs)
            self.s_pieces[gid] = objs
            s = s.replace(inner, '<!--PIECES-%s-->' % gid, 1)
        self.served_src = s
        sigs = []                                                  # rim crust pieces, recognised by their template colour
        for rimt in ('salt-rim', 'sugar-rim', 'chili-salt-rim'):
            tp = os.path.join(SVG, 'templates', 'garnishes', rimt + '.svg')
            if os.path.exists(tp):
                m = re.search(r'fill="(#[0-9A-Fa-f]{6})"', _inner_group(open(tp).read(), rimt))
                if m:
                    sigs.append(m.group(1).upper())
        self.s_rim_pieces = [o for o in self.s_garnish if any(sg in o.art.upper() for sg in sigs)]

    def served_world(self, y):
        return self.served.pos.cur[1] + y

    def served_level(self, vol):
        return self.s_bottom - (self.s_bottom - self.s_top) * min(vol / self.s_total, 1)

    def fill_served(self, t0, t1, y, foam_k=None):
        self.s_liq_y.to(t0, t1, y)
        for fid, (tr, full) in self.s_fades.items():               # frozen dome, tints… appear with the first fill
            if tr.cur == 0 and fid not in self.s_late:
                if fid in ('frozen-dome', 'frozen-texture') and y > (self.s_top + self.s_bottom) / 2:
                    continue                                       # Lava Flow: purée first, the slush dome comes later
                tr.to(t0 + (t1 - t0) * 0.5, t1, full)
        self.s_surface_op.to(t0, min(t0 + 0.2, t1), 1)
        if foam_k is not None:
            self.s_foam_h.to(t0, t1, self.s_foam_full * foam_k)

    def _served_art(self):
        s, P, D, T = self.served_src, self.P + 'final-', self.D, self.poster
        ly = self.s_liq_y

        def h_track(bottom):                     # height = bottom - y, as its own track mirroring liquid y
            tr = Track.__new__(Track)
            tr.k = [[k[0], bottom - k[1], k[2]] for k in ly.k]
            return tr

        def off_track(off):
            tr = Track.__new__(Track)
            tr.k = [[k[0], k[1] + off, k[2]] for k in ly.k]
            return tr

        liquid_anims = [('fill', self.s_fill), ('opacity', self.s_surface_op)] if self.s_opaque \
            else [('y', ly), ('height', h_track(self.s_liq_bottom)), ('fill', self.s_fill)]
        anims = {'liquid': liquid_anims,
                 'liquid-surface': [('y', ly), ('opacity', self.s_surface_op)],
                 'foam': [('y', ly), ('height', self.s_foam_h)],
                 'bubbles': [('opacity', self.s_bubbles)]}
        if self.s_veil:
            anims['liquid-veil'] = [('y', off_track(self.s_veil[0])), ('height', h_track(self.s_veil[1] - self.s_veil[0])),
                                    ('fill', self.s_fill)]
        for el, lst in anims.items():
            if f'id="{P}{el}"' not in s:
                continue
            for attr, tr in lst:
                if attr == 'opacity':
                    continue                     # keep the original opacity as the static (poster) value
                v = tr.value_at(T)
                s = set_attr(s, P + el, attr, v if isinstance(v, str) else f(v))
            s = inject(s, P + el, ''.join(tr.smil(D, attr) for attr, tr in lst))
        for fid, (tr, full) in self.s_fades.items():
            s = inject(s, P + fid, tr.smil(D, 'opacity'))
            s = set_attr(s, P + fid, 'opacity', f(tr.value_at(T)))
        for lid, (ly, lh, ty, th) in self.s_layers.items():
            s = set_attr(s, P + lid, 'y', f(ty.value_at(T)))
            s = set_attr(s, P + lid, 'height', f(th.value_at(T)))
            s = inject(s, P + lid, ty.smil(D, 'y') + th.smil(D, 'height'))
        if self.s_boundary:
            s = inject(s, P + 'layer-boundary', self.s_boundary.smil(D, 'opacity'))
        for gid, objs in self.s_pieces.items():
            s = s.replace('<!--PIECES-%s-->' % gid, self.s_static.get(gid, '') + ''.join(o.svg(D, T) for o in objs))
        if self.s_frost:
            s = inject(s, P + 'glass-frost', self.s_frost.smil(D, 'opacity'))
            s = set_attr(s, P + 'glass-frost', 'opacity', f(self.s_frost.value_at(T)))
        spoon = ''.join(o.svg(D, T) for o in self.s_extra) + self.spoon_served.svg(D, T) + self.muddler_served.svg(D, T)
        m = re.search(r'<path id="%sglass-outline"' % P, s)
        if not m and self.s_opaque:                                # opaque cup: tools sit behind the body, show above the rim
            m = re.search(r'<g id="%sglass-back"' % P, s)
        s = s[:m.start()] + spoon + s[m.start():] if m else s + spoon
        return s

    # ---------------------------------------------------------------- shared helpers
    def caption(self, kind, lines, t0, t1):
        self.captions.append([kind, lines, t0, t1])                # tracks are made in make_captions()

    def make_captions(self):
        """One action label at a time: each ends (fades out) before the next one starts."""
        acts = sorted([c for c in self.captions if c[0] == 'action'], key=lambda c: c[2])
        for a, b in zip(acts, acts[1:]):
            a[3] = min(a[3], b[2])
        out = []
        for kind, lines, t0, t1 in self.captions:
            fade = min(0.25, (t1 - t0) / 3)
            tr = Track(0)
            tr.to(t0, t0 + fade, 1)
            tr.to(t1 - fade, t1, 0)
            out.append((kind, lines, tr))
        self.captions = out

    def _bottle(self, ing):
        self.n += 1
        art = f'<g transform="scale({BOTTLE_SCALE})">{prefix_ids(ing.body, f"{self.P}{ing.slug}-{self.n}-")}</g>'
        mouth = (ing.mouth[0] * BOTTLE_SCALE, ing.mouth[1] * BOTTLE_SCALE)
        stand_y = COUNTER - (120 - ing.mouth[1]) * BOTTLE_SCALE
        start = (W + 70, stand_y)
        b = Obj(art, pos=start, pivot=mouth)
        self.objs.append(b)
        return b, start

    def _stream(self, x, y, colour, width):
        st = {'y1': Track(y), 'y2': Track(y), 'op': Track(0), 'x': x, 'c': colour, 'w': width}
        self.objs.append(st)
        return st

    def pour_point(self):
        if self.vessel == 'served':
            sp = self.served.pos.cur
            return (sp[0] + 70, sp[1] + self.s_rim - 24)
        return (self.home[0] + 6, self.home[1] + self.V['rim'] - 24)

    # ---------------------------------------------------------------- actions
    def use_vessel(self, kind):
        self.vessel = kind
        if kind == 'served' and self.served.pos.cur[0] < 0:        # glass used first (Garibaldi: ice + Campari)
            t = self.t
            self.served.pos.to(t, t + 0.9, FINAL_HERO if self.built else FINAL_AT)
            self.t = t + 0.95
        if kind != 'served' and self.g_pos.cur != self.home:
            t = self.t
            self.g_pos.to(t, t + 0.8, self.home)
            if self.base:
                self.base.pos.to(t, t + 0.8, HOME)
            self.t = t + 0.85

    def pour(self, ing, label):
        t0 = self.t
        b, start = self._bottle(ing)
        P = self.pour_point()
        angle = -95 if ing.mouth[1] > 50 else -105              # open bowls tilt less than bottles
        b.pos.to(t0, t0 + 0.9, P)
        b.rot.to(t0 + 0.15, t0 + 0.9, angle)
        ts = t0 + 0.85
        d = 0.5 + min(ing.ml, 120) / 40
        st = self._stream(P[0], P[1], ing.colour, 6 if 'egg' in ing.slug else 3.5)
        st['op'].to(ts, ts + 0.05, 1)
        if self.vessel == 'served':
            y0 = self.served_level(self.s_vol)
            self.s_vol += ing.ml
            self.s_mixed.append((ing.colour, ing.ml))
            y1 = self.served_level(self.s_vol)
            w0, w1 = self.served_world(y0), self.served_world(y1)
            if len(self.s_mixed) == 1:
                self.s_fill.to(ts, ts + 0.1, ing.colour)
            self.fill_served(ts + 0.15, ts + 0.15 + d, y1)
            self.s_fill.to(ts + 0.15, ts + 0.15 + d, mix(self.s_mixed))
            if ing.fizzy:
                self.s_bubbles.to(ts + 0.3, ts + 0.15 + d, self.s_bubbles_full)
        else:
            y0 = self.level()
            self.vol += ing.ml
            self.mixed.append((ing.colour, ing.ml))
            y1 = self.level()
            w0, w1 = self.home[1] + y0, self.home[1] + y1
            if self.liq_fill.cur == '#FFFFFF':                       # first pour: take the colour at once
                self.liq_fill.to(ts, ts + 0.1, ing.colour)
            self.set_level(ts + 0.15, ts + 0.15 + d, y1)
            self.liq_fill.to(ts + 0.15, ts + 0.15 + d, mix(self.mixed))
        st['y2'].to(ts, ts + 0.15, w0)
        st['y2'].to(ts + 0.15, ts + 0.15 + d, w1)
        te = ts + 0.15 + d
        st['y1'].to(te, te + 0.15, w1)
        st['op'].to(te + 0.12, te + 0.18, 0)
        b.rot.to(te, te + 0.6, 0)
        b.pos.to(te + 0.1, te + 0.9, start)
        self.caption('action', [label], t0, te + 0.6)
        self.t = te + 0.45

    def dash(self, ing, label, target=None, land_y=None):
        """Dashes / drops: the bottle flicks once per dash and a drop falls."""
        t0 = self.t
        b, start = self._bottle(ing)
        P = target or self.pour_point()
        if land_y is None:
            land_y = self.served_world(self.served_level(self.s_vol)) if self.vessel == 'served' \
                else self.home[1] + self.level()
        b.pos.to(t0, t0 + 0.8, P)
        b.rot.to(t0 + 0.1, t0 + 0.8, -110)
        t = t0 + 0.85
        for _ in range(max(ing.dashes, 1)):
            b.rot.to(t, t + 0.12, -135)
            b.rot.to(t + 0.12, t + 0.3, -110)
            mark = ''.join(f'<circle cx="{dx}" cy="{dy}" r="0.9" fill="{ing.colour}" stroke="#52606D" stroke-width="0.3"/>'
                           for dx, dy in ((-2, 0), (1, -2), (2, 1.5), (-0.5, 3))) if ing.pinch \
                else f'<ellipse rx="2" ry="2.8" fill="{ing.colour}"/>'
            drop = Obj(mark, pos=P, opacity=0)
            drop.op.to(t + 0.1, t + 0.12, 1)
            drop.pos.to(t + 0.12, t + 0.42, (P[0] - 1, land_y), '0.5 0 1 1')
            drop.op.to(t + 0.42, t + 0.46, 0)
            self.objs.append(drop)
            t += 0.4
        if target is None and self.vessel != 'served':
            self.mixed.append((ing.colour, ing.ml))
            self.liq_fill.to(t, t + 0.3, mix(self.mixed))
        b.rot.to(t, t + 0.5, 0)
        b.pos.to(t + 0.05, t + 0.8, start)
        if label:
            self.caption('action', [label], t0, t + 0.5)
        self.t = t + 0.4

    def cap_tin(self):
        if self.capped or not self.tin:
            return
        self.capped = True
        t = self.t
        self.tin.pos.to(t, t + 0.5, (45, -200))
        self.tin.pos.to(t + 0.5, t + 0.95, (0, CAP_Y))
        self.tin.rot.to(t, t + 0.95, 180)
        self.t = t + 1.0

    def uncap_tin(self, away=False):
        if not self.tin:
            return
        t = self.t
        if self.capped:
            self.capped = False
            self.tin.pos.to(t, t + 0.45, (45, -200))
            self.tin.rot.to(t, t + 0.95, 120 if away else 0)
            if not away:
                self.tin.pos.to(t + 0.45, t + 0.95, TIN_REST)
                self.t = t + 0.9
                return
            t += 0.45
        if away:                                                    # set aside off stage (the group will move)
            self.tin.op.to(t - 0.15, t + 0.15, 0)
            self.tin.pos.to(t, t + 0.35, (160, -240))
            self.t = t + 0.35

    def shake(self, secs, dry, label):
        t0 = self.t
        self.cap_tin()
        t = self.t
        base = -55
        centre = (148, 112)
        axis = rot((0, -1), base)
        ac = (0, CAP_Y / 2)
        self.g_pos.to(t, t + 0.55, pos_for(ac, centre, base))
        self.g_rot.to(t, t + 0.55, base)
        t += 0.6
        for i in range(12):
            s = 1 if i % 2 == 0 else -1
            a = base + 7 * s
            c = (centre[0] + axis[0] * 8 * s, centre[1] + axis[1] * 8 * s)
            self.g_pos.to(t, t + 0.16, pos_for(ac, c, a))
            self.g_rot.to(t, t + 0.16, a)
            t += 0.16
        if dry:
            self.foam_op.to(t0 + 1.5, t - 0.3, 1)
            self.foam_h.to(t0 + 1.5, t - 0.3, 7)
            self.foam_y.to(t0 + 1.5, t - 0.3, self.level() - 7)
            self.liq_fill.to(t0 + 1.5, t - 0.3, lighten(mix(self.mixed), 0.25))
        else:
            self.frost.to(t0 + 1.5, t, 1)
            self.liq_fill.to(t0 + 1.5, t - 0.3, self.final_colour)
        self.g_pos.to(t, t + 0.55, self.home)
        self.g_rot.to(t, t + 0.55, 0)
        self.t = t + 0.6
        self.caption('action', [label], t0, self.t + 0.2)

    def add_ice(self, label):
        self.uncap_tin()                                           # ice goes into the open glass only
        t0 = self.t
        spots = self.V['ice']
        for i, (x, y, a) in enumerate(spots):
            c = Obj(f'<g transform="scale(1.1)">{garnish("ice-cube")}</g>', pos=(x * 0.4, -260), angle=a - 40, opacity=0)
            tt = t0 + i * 0.14
            c.op.to(tt, tt + 0.05, 1)
            c.pos.to(tt, tt + 0.5, (x, y), '0.5 0 1 1')
            c.rot.to(tt, tt + 0.5, a)
            self.cubes.append(c)
        self.ice_px = self.V['ice_px']
        te = t0 + len(spots) * 0.14 + 0.5
        if self.vol:
            self.set_level(t0 + 0.3, te, self.level())
        self.caption('action', [label], t0, te + 0.3)
        self.t = te + 0.2

    def ice_glass(self, label):
        """'Fill the glass with ice': the served cocktail's own #ice pieces drop in."""
        t0 = max(self.t, 1.0)
        t = t0
        for o in self.s_ice:
            o.op.to(t, t + 0.05, 1)
            o.pos.to(t, t + 0.45, (0, 0), '0.5 0 1 1')
            t += 0.12
        self.caption('action', [label], t0, t + 0.6)
        self.t = t + 0.45

    def stir(self, opts, label):
        """Bar spoon in the vessel, circling. Mixing glass: also chills (colour -> served colour)."""
        t0 = self.t
        if self.vessel == 'served':
            sp, bx, by = self.spoon_served, 70, self.s_bottom - 4
        else:
            sp, (bx, by) = self.spoon_mix, self.V['spoon']
        sp.op.to(t0, t0 + 0.15, 1)
        sp.pos.to(t0, t0 + 0.55, (bx, by))
        t = t0 + 0.6
        turns = 4 if opts.get('gently') else 7
        r = 5 if self.vessel == 'served' else 9
        for _ in range(turns):
            for dx, dy, a in ((-r, 1, -4), (0, 2, 0), (r, 1, 4), (0, 0, 0)):
                sp.pos.to(t, t + 0.1, (bx + dx, by + dy), LINEAR)
                sp.rot.to(t, t + 0.1, a, LINEAR)
                t += 0.1
        if self.vessel == 'served':
            self.s_fill.to(t0 + 0.6, t, self.final_colour)
        else:
            self.liq_fill.to(t0 + 0.6, t, self.final_colour)
        sp.pos.to(t, t + 0.5, (bx, -260 if self.vessel != 'served' else -160))
        sp.op.to(t + 0.35, t + 0.5, 0)
        self.caption('action', [label], t0, t + 0.5)
        self.t = t + 0.5

    def strain(self, opts, label):
        t0 = self.t
        V = self.V
        self.uncap_tin(away=True)
        t = max(self.t, t0)
        self.served.pos.to(t0, t0 + 0.9, FINAL_AT)
        if opts.get('strainer', True):
            self.hawthorne.op.to(t, t + 0.2, 1)
            self.hawthorne.pos.to(t, t + 0.45, (0, V['rim']))
        t += 0.5
        rim_w = FINAL_AT[1] + self.s_rim
        # no fine strainer -> lower lip and flatter tilt, so the vessel and strainer handle stay inside the frame
        lip = (FINAL_AT[0] + 76, rim_w - (42 if opts['double'] else 22))
        if opts['double']:
            self.fine.op.to(t - 0.3, t, 1)
            self.fine.pos.to(t - 0.3, t + 0.2, (FINAL_AT[0] + 68, rim_w - 28))
        angle = -100 if opts['double'] else -88
        self.g_pos.to(t, t + 0.8, pos_for(V['lip'], lip, angle))
        self.g_rot.to(t, t + 0.8, angle)
        self.liq_rot.to(t, t + 0.8, (-angle,) + V['lip'])
        self.set_level(t, t + 0.8, V['lip'][1] - 4)
        ts = t + 0.7
        d = 2.0
        prior = self.s_vol                                         # whatever was already in the glass (Garibaldi's Campari)
        self.s_vol = min(prior + self.vol, self.s_total) if self.vol else self.s_total
        if prior and self.s_mixed:
            self.s_mixed = [(mix(self.s_mixed), prior), (self.final_colour, self.vol)]
        y_empty = self.served_world(self.s_bottom)
        y_full = self.served_world(self.served_level(self.s_vol))
        if opts['double']:
            s1 = self._stream(lip[0] - 4, lip[1], self.final_colour, 4)
            s1['y2'].to(ts, ts + 0.15, rim_w - 18)
            s2 = self._stream(FINAL_AT[0] + 68, rim_w - 6, self.final_colour, 3)
        else:
            s1 = None
            s2 = self._stream(lip[0] - 4, lip[1], self.final_colour, 4)
        if s1:
            s1['op'].to(ts, ts + 0.05, 1)
        s2['op'].to(ts + 0.15, ts + 0.2, 1)
        s2['y2'].to(ts + 0.15, ts + 0.3, y_empty)
        s2['y2'].to(ts + 0.3, ts + 0.3 + d, y_full)
        self.fill_served(ts + 0.3, ts + 0.3 + d, self.served_level(self.s_vol), 0.6 if self.s_settles else 1)
        self.s_mixed = [(self.final_colour, self.s_vol)]          # a later top-up mixes into the strained drink
        self.strained = True
        self.set_level(ts + 0.15, ts + 0.3 + d, V['lip'][1] + 30)
        te = ts + 0.3 + d
        for s in (s1, s2):
            if s:
                s['y1'].to(te, te + 0.2, s['y2'].cur)
                s['op'].to(te + 0.15, te + 0.22, 0)
        self.liq_rot.to(te, te + 0.7, (0,) + V['lip'])
        self.set_level(te, te + 0.7, V['bottom'])
        self.g_pos.to(te, te + 0.7, self.home)
        self.g_rot.to(te, te + 0.7, 0)
        if opts.get('strainer', True):
            self.hawthorne.op.to(te + 0.7, te + 0.9, 0)
        if opts['double']:
            self.fine.pos.to(te + 0.1, te + 0.6, (FINAL_AT[0] + 68, 30))
            self.fine.op.to(te + 0.3, te + 0.6, 0)
        self.g_pos.to(te + 0.9, te + 1.6, (W + 120, self.home[1]))
        if self.base:
            self.base.pos.to(te + 0.9, te + 1.6, (W + 120, HOME[1]))
        self.caption('action', [label], t0, te + 0.5)
        self.t = te + 1.0

    def rim(self, label):
        """'Rim the glass with salt/sugar': the rim crust pieces of the served glass appear around the rim."""
        t0 = max(self.t, 1.0)
        if self.served.pos.cur[0] < 0:                             # strained drink: bring the glass in to prepare it
            self.served.pos.to(self.t, self.t + 0.9, FINAL_HERO if self.built else FINAL_AT)
            t0 = self.t + 0.9
        for o in self.s_rim_pieces:
            o.op.to(t0, t0 + 0.5, 1)
            o.pos.to(t0, t0 + 0.5, (0, 0))
        self.s_garnish = [o for o in self.s_garnish if o not in self.s_rim_pieces]
        self.caption('action', [label], t0, t0 + 1.1)
        self.t = t0 + 0.9

    def add_solid(self, ing, label):
        """Solid ingredient (banana, berries, mint): its SVG is held over the vessel and pieces drop in."""
        served = self.vessel == 'served'
        t0 = self.t
        sc = 0.55
        self.n += 1
        art = f'<g transform="scale({sc})">{prefix_ids(ing.body, f"{self.P}{ing.slug}-{self.n}-")}</g>'
        spread = 12.0                                              # pieces land between cx - spread and cx + spread
        if served:
            sp = self.served.pos.cur
            hold = (sp[0] + 74, sp[1] + self.s_rim - 30)
            rim, bottom, cx, dest = self.s_rim, self.s_bottom, 64, self.s_extra
            spread = max(0.0, min(spread, self.s_half_bottom - 6))
        else:
            hold = (self.home[0] + 10, self.home[1] + self.V['rim'] - 30)
            rim, bottom, cx, dest = self.V['rim'], self.V['bottom'], 0, self.pieces
        num = re.search(r'\d+', ing.amount)
        count = max(1, min(int(num.group(0)) if num else 3, 4))   # "1 sugar cube" drops one piece
        o = Obj(art, pos=(W + 60, hold[1]), pivot=(64 * sc, 64 * sc))
        self.objs.append(o)
        o.pos.to(t0, t0 + 0.8, hold)
        t = t0 + 0.85
        for i in range(count):
            o.rot.to(t, t + 0.12, -12)
            o.rot.to(t + 0.12, t + 0.24, 0)
            dark = mix([(ing.colour, 0.65), ('#000000', 0.35)])
            piece = (f'<circle r="7" fill="{ing.colour}" stroke="{dark}" stroke-width="1.5"/>' if ing.solid == 'scoop' else
                     f'<ellipse rx="6" ry="3.5" fill="{ing.colour}" stroke="{dark}" stroke-width="1.2"/>' if ing.solid == 'blob'
                     else f'<g transform="scale(0.9)">{garnish(ing.solid)}</g>')
            pc = Obj(piece, pos=(cx + 10 - i * 6, rim - 20), opacity=0,
                     angle=-30 + i * 25)
            pc.op.to(t + 0.1, t + 0.15, 1)
            px = cx if count == 1 else cx - spread + (i % 4) * (2 * spread / 3)
            pc.pos.to(t + 0.1, t + 0.55, (px, bottom - 6 - (i % 2) * 6), '0.5 0 1 1')
            pc.rot.to(t + 0.1, t + 0.55, -10 + i * 30)
            dest.append(pc)
            t += 0.3
        o.pos.to(t + 0.2, t + 0.9, (W + 60, hold[1]))
        self.caption('action', [label], t0, t + 0.6)
        self.t = t + 0.5

    def muddle(self, label):
        """The muddler goes into the vessel and presses 3 times; the solid pieces at the bottom flatten."""
        t0 = self.t
        if self.vessel == 'served':
            md, x, bottom, pieces = self.muddler_served, 62, self.s_bottom - 2, self.s_extra
        else:
            md, x, bottom, pieces = self.muddler_mix, -4, self.V['bottom'] - 2, self.pieces
        md.op.to(t0, t0 + 0.15, 1)
        md.pos.to(t0, t0 + 0.6, (x, bottom - 12))
        t = t0 + 0.65
        for i in range(3):
            md.pos.to(t, t + 0.18, (x, bottom), '0.5 0 1 1')
            md.rot.to(t, t + 0.18, -4 if i % 2 else 4)
            for pc in pieces:
                k = 1 - 0.13 * (i + 1)
                pc.sc.to(t + 0.1, t + 0.2, (1 + (1 - k) * 0.5, k))
            md.pos.to(t + 0.18, t + 0.4, (x, bottom - 12))
            md.rot.to(t + 0.18, t + 0.4, 0)
            t += 0.42
        md.pos.to(t, t + 0.55, (x, -260 if self.vessel != 'served' else -160))
        md.op.to(t + 0.35, t + 0.55, 0)
        self.caption('action', [label], t0, t + 0.5)
        self.t = t + 0.5

    def blend(self, secs, label):
        """Lid on, the jar buzzes on its base, everything turns into one smooth frozen colour, lid off."""
        t0 = self.t
        V = self.V
        self.lid.op.to(t0, t0 + 0.15, 1)
        self.lid.pos.to(t0, t0 + 0.5, (0, V['rim'] - 2))
        t = t0 + 0.6
        hx, hy = self.home
        for i in range(30):
            dx = 1.6 if i % 2 == 0 else -1.6
            self.g_pos.to(t, t + 0.05, (hx + dx, hy + (0.6 if i % 3 == 0 else 0)), LINEAR)
            t += 0.05
        self.g_pos.to(t, t + 0.05, self.home)
        # part of the drink already waits in the glass (Garibaldi): whip only lightens the jar's own mix
        self.liq_fill.to(t0 + 0.6, t, lighten(mix(self.mixed), 0.2) if self.s_vol else self.final_colour)
        for c in self.cubes + self.pieces:
            c.op.to(t0 + 0.8, t - 0.3, 0)
        self.lid.pos.to(t + 0.2, t + 0.7, (0, V['rim'] - 120))
        self.lid.op.to(t + 0.45, t + 0.7, 0)
        self.caption('action', [label], t0, t + 0.6)
        self.t = t + 0.6

    def layer_keys(self, ing):
        return [k for k in self.s_layers if any(w in k for w in ing.words + [ing.slug])]

    def layer(self, ing, label, spoon=True):
        """Float a layer over the back of a bar spoon held just above the drink (spoon=False: a plain pour that
        fills its own #layer-* rect, e.g. the raspberry syrup at the bottom of a Mad Dog)."""
        keys = self.layer_keys(ing)
        if not keys and not self.s_layers:
            raise ValueError(f'no #layer-* rect for {ing.name} in the cocktail SVG')
        if not keys:                                               # the top layer is #liquid itself (vodka over
            return self._layer_top(ing, label)                     # raspberry in Mad Dog): raise the surface
        owned = [k for k in self.s_layers if any(any(w in k for w in i.words + [i.slug]) for i in self.ings)]
        if not self.layered_once:                                  # "layer-blend" etc. belong to no ingredient
            keys += [k for k in self.s_layers if k not in owned]
            self.layered_once = True
        ly = min(self.s_layers[k][0] for k in keys)
        lh = max(self.s_layers[k][0] + self.s_layers[k][1] for k in keys) - ly
        t0 = self.t
        sp = self.spoon_served
        bowl = (70, ly + lh - 3)
        if spoon:
            sp.op.to(t0, t0 + 0.15, 1)
            sp.pos.to(t0, t0 + 0.6, bowl)
            sp.rot.to(t0, t0 + 0.6, -25)
        b, start = self._bottle(ing)
        P = self.pour_point()
        b.pos.to(t0 + 0.3, t0 + 1.2, P)
        b.rot.to(t0 + 0.45, t0 + 1.2, -105)
        ts = t0 + 1.15
        d = 1.2 + ing.ml / 25
        st = self._stream(P[0], P[1], ing.colour, 2.5)
        st['op'].to(ts, ts + 0.05, 1)
        st['y2'].to(ts, ts + 0.15, self.served_world(bowl[1] - 2 if spoon else ly + lh))
        for k in keys:                                             # every rect of this layer grows up from the layer bottom
            ky, kh, ty, th = self.s_layers[k]
            ty.to(ts, ts + 0.02, ly + lh)
            ty.to(ts + 0.2, ts + 0.2 + d, ky)
            th.to(ts + 0.2, ts + 0.2 + d, kh)
        if self.s_boundary:
            self.s_boundary.to(ts + 0.2 + d * 0.6, ts + 0.2 + d, 0.6)
        te = ts + 0.2 + d
        st['y1'].to(te, te + 0.15, st['y2'].cur)
        st['op'].to(te + 0.1, te + 0.18, 0)
        b.rot.to(te, te + 0.6, 0)
        b.pos.to(te + 0.1, te + 0.9, start)
        if spoon:
            sp.pos.to(te + 0.2, te + 0.8, (70, -160))
            sp.rot.to(te + 0.2, te + 0.8, 0)
            sp.op.to(te + 0.6, te + 0.8, 0)
        self.caption('action', [label], t0, te + 0.7)
        self.t = te + 0.6

    def _layer_top(self, ing, label):
        t0 = self.t
        sp = self.spoon_served
        bowl = (70, self.s_liq_y.cur - 3)
        sp.op.to(t0, t0 + 0.15, 1)
        sp.pos.to(t0, t0 + 0.6, bowl)
        sp.rot.to(t0, t0 + 0.6, -25)
        b, start = self._bottle(ing)
        P = self.pour_point()
        b.pos.to(t0 + 0.3, t0 + 1.2, P)
        b.rot.to(t0 + 0.45, t0 + 1.2, -105)
        ts = t0 + 1.15
        d = 1.2 + ing.ml / 25
        st = self._stream(P[0], P[1], ing.colour, 2.5)
        st['op'].to(ts, ts + 0.05, 1)
        st['y2'].to(ts, ts + 0.15, self.served_world(bowl[1] - 2))
        self.s_fill.to(ts, ts + 0.1, self.final_colour)
        self.s_surface_op.to(ts, ts + 0.2, 1)
        self.s_liq_y.to(ts + 0.2, ts + 0.2 + d, self.s_liq_y0)
        sp.pos.to(ts + 0.2, ts + 0.2 + d, (70, self.s_liq_y0 - 3))
        te = ts + 0.2 + d
        st['y1'].to(te, te + 0.15, st['y2'].cur)
        st['op'].to(te + 0.1, te + 0.18, 0)
        b.rot.to(te, te + 0.6, 0)
        b.pos.to(te + 0.1, te + 0.9, start)
        sp.pos.to(te + 0.2, te + 0.8, (70, -160))
        sp.rot.to(te + 0.2, te + 0.8, 0)
        sp.op.to(te + 0.6, te + 0.8, 0)
        self.caption('action', [label], t0, te + 0.7)
        self.t = te + 0.6

    def swizzle(self, label):
        """Bar spoon / swizzle stick spun fast in the crushed ice, moving up and down; the glass frosts."""
        t0 = self.t
        sp = self.spoon_served
        bx, by = 64, self.s_bottom - 6
        sp.op.to(t0, t0 + 0.15, 1)
        sp.pos.to(t0, t0 + 0.55, (bx, by))
        t = t0 + 0.6
        for i in range(24):
            sp.rot.to(t, t + 0.08, 22 if i % 2 else -22, LINEAR)
            if i % 6 == 0:
                sp.pos.to(t, t + 0.24, (bx, by - (14 if (i // 6) % 2 == 0 else 0)))
            t += 0.08
        sp.rot.to(t, t + 0.1, 0)
        if self.s_frost:
            self.s_frost.to(t0 + 0.8, t, self.s_frost_full)
        self.s_fill.to(t0 + 0.6, t, self.final_colour)
        sp.pos.to(t + 0.1, t + 0.6, (bx, -160))
        sp.op.to(t + 0.4, t + 0.6, 0)
        self.caption('action', [label], t0, t + 0.6)
        self.t = t + 0.6

    def top_ice(self, label):
        """'Top with more crushed ice': the mound above the rim drops on."""
        t = self.t
        for o in self.s_top_ice:
            o.op.to(t, t + 0.05, 1)
            o.pos.to(t, t + 0.45, (0, 0), '0.5 0 1 1')
            t += 0.08
        self.caption('action', [label], self.t, t + 0.6)
        self.t = t + 0.45

    def chill(self, label):
        """'Chill in the fridge': a short pause with a snowflake over the vessel."""
        t0 = self.t
        x, y = (self.home[0], self.home[1] + self.V['rim'] - 30) if self.mix_kind else \
            (self.served.pos.cur[0] + 64, self.served.pos.cur[1] + self.s_rim - 30)
        arms = ''.join(f'<path d="M0 0 L0 -12 M0 -8 L-3 -11 M0 -8 L3 -11" transform="rotate({a})"/>' for a in range(0, 360, 60))
        flake = Obj(f'<g fill="none" stroke="#7FB3D5" stroke-width="2" stroke-linecap="round">{arms}</g>', pos=(x, y), opacity=0)
        flake.op.to(t0, t0 + 0.3, 1)
        flake.rot.to(t0, t0 + 1.4, 60)
        flake.op.to(t0 + 1.1, t0 + 1.4, 0)
        self.objs.append(flake)
        self.caption('action', [label], t0, t0 + 1.5)
        self.t = t0 + 1.5

    def heat(self, label):
        """Warm on the hob: flames light and flicker, steam rises from the pan, the liquid takes the drink colour."""
        t0 = self.t
        hx, hy = self.home
        self.flame.to(t0, t0 + 0.3, 1)
        t = t0 + 0.3
        for i in range(10):
            self.flame.to(t, t + 0.12, 0.7 if i % 2 == 0 else 1, LINEAR)
            t += 0.12
        self.liq_fill.to(t0 + 0.3, t, self.final_colour)
        self._steam_puffs(hx, hy + self.V['rim'] - 4, t0 + 0.6, t + 2.2)
        self.steam_until = t + 2.2
        self.caption('action', [label], t0, t + 0.3)
        self.t = t + 0.3

    def _steam_puffs(self, x, y, t0, t1):
        """Three wavy wisps rising from (x, y) between t0 and t1."""
        for k, dx in enumerate((-16, 2, 18)):
            w = Obj('<path d="M0 0 C-5 -6 5 -12 0 -18 C-5 -24 5 -30 0 -36" fill="none" stroke="#B8C4CE" '
                    'stroke-width="2.4" stroke-linecap="round"/>', pos=(x + dx, y), opacity=0)
            t = t0 + k * 0.25
            while t + 0.9 < t1:
                w.op.to(t, t + 0.25, 0.8)
                w.pos.to(t, t + 0.9, (x + dx, y - 14), LINEAR)
                w.op.to(t + 0.6, t + 0.9, 0)
                w.pos.to(t + 0.9, t + 0.92, (x + dx, y))
                t += 0.95
            self.objs.append(w)

    def steep(self, secs, label):
        """Steep / infuse: a pause; the flame stays low and the pan keeps steaming."""
        t0 = self.t
        if self.mix_kind and self.flame.cur:
            self.flame.to(t0, t0 + 0.3, 0.6)
            if getattr(self, 'steam_until', 0) < t0 + 1.6:
                self._steam_puffs(self.home[0], self.home[1] + self.V['rim'] - 4, t0, t0 + 1.8)
        self.caption('action', [label + (f' · {secs}' if secs else '')], t0, t0 + 1.8)
        self.t = t0 + 1.8
        if self.mix_kind and self.flame.cur:
            self.flame.to(self.t, self.t + 0.3, 0)

    def rinse(self, ing, label):
        """'Warm the mug with hot water and discard': pour some in, swirl, tip it out to the left, set it back."""
        sp0 = self.served.pos.cur
        if ing:
            t0 = self.t
            b, start = self._bottle(ing)
            P = self.pour_point()
            b.pos.to(t0, t0 + 0.9, P)
            b.rot.to(t0 + 0.15, t0 + 0.9, -95 if ing.mouth[1] > 50 else -105)
            ts = t0 + 0.85
            y1 = self.served_level(self.s_total * 0.35)
            st = self._stream(P[0], P[1], ing.colour, 3.5)
            st['op'].to(ts, ts + 0.05, 1)
            st['y2'].to(ts, ts + 0.15, self.served_world(self.s_bottom))
            st['y2'].to(ts + 0.15, ts + 0.95, self.served_world(y1))
            self.s_liq_y.to(ts + 0.15, ts + 0.95, y1)
            self.s_surface_op.to(ts + 0.15, ts + 0.3, 1)
            if self.s_fill.cur != ing.colour:
                self.s_fill.to(ts, ts + 0.1, ing.colour)
            for fid, (tr, full) in self.s_fades.items():
                if tr.cur == 0 and fid not in self.s_late:
                    tr.to(ts + 0.5, ts + 0.95, full)
            te = ts + 0.95
            st['y1'].to(te, te + 0.15, self.served_world(y1))
            st['op'].to(te + 0.1, te + 0.18, 0)
            b.rot.to(te, te + 0.6, 0)
            b.pos.to(te + 0.1, te + 0.9, start)
            self.t = te + 0.4
        t = max(self.t, self.served.pos.k[-1][0], self.served.rot.k[-1][0])   # no pour first: wait until the glass is in
        for i in range(6):                                         # swirl
            self.served.pos.to(t, t + 0.1, (sp0[0] + (3 if i % 2 == 0 else -3), sp0[1]))
            t += 0.1
        self.served.pos.to(t, t + 0.1, sp0)
        t += 0.15
        bc = (46, 118)                                             # tip out over the left edge of the base, then back
        rim_left = (40, self.s_rim + 2)
        for a, tt in ((-35, 0.45), (0, 0.5)):
            q = rot(bc, a)
            self.served.rot.to(t, t + tt, a)
            self.served.pos.to(t, t + tt, (sp0[0] + bc[0] - q[0], sp0[1] + bc[1] - q[1]))
            if a:
                rl = rot((rim_left[0] - bc[0], rim_left[1] - bc[1]), a)
                lip = (sp0[0] + bc[0] + rl[0] - 2, sp0[1] + bc[1] + rl[1] + 2)
                out = self._stream(lip[0], lip[1], ing.colour if ing else '#DDEFF6', 3)
                out['op'].to(t + 0.3, t + 0.35, 1)
                out['y2'].to(t + 0.3, t + 0.6, COUNTER - 2)
                out['y1'].to(t + 0.7, t + 0.85, COUNTER - 2)
                out['op'].to(t + 0.85, t + 0.9, 0)
                self.s_liq_y.to(t + 0.2, t + 0.8, self.s_bottom)
                self.s_surface_op.to(t + 0.6, t + 0.8, 0)
                t += 0.45
            else:
                t += 0.5
        self.caption('action', [label], self.t if not ing else t0, t + 0.2)
        self.t = t + 0.2

    def express(self, citrus, label):
        """Express a citrus zest over the drink: the peel is squeezed above the glass and a fine mist falls."""
        t0 = self.t
        sp = self.served.pos.cur
        name = f'{citrus}-zest'
        x, y = sp[0] + 70, sp[1] + self.s_rim - 22
        try:
            art = garnish(name)
        except (FileNotFoundError, KeyError):
            art = garnish('lemon-zest')
        z = Obj(f'<g transform="scale(1.3)">{art}</g>', pos=(x + 40, y - 20), opacity=0)
        z.op.to(t0, t0 + 0.2, 1)
        z.pos.to(t0, t0 + 0.5, (x, y))
        z.rot.to(t0 + 0.5, t0 + 0.7, 25)
        colour = {'orange': '#F5A623', 'lemon': '#F2D64B', 'grapefruit': '#F28B82'}.get(citrus, '#F2D64B')
        for k in range(7):
            d = Obj(f'<circle r="1" fill="{colour}"/>', pos=(x, y + 4), opacity=0)
            d.op.to(t0 + 0.55, t0 + 0.6, 0.9)
            d.pos.to(t0 + 0.55, t0 + 1.1, (x - 14 + k * 4.5, y + 18 + (k % 3) * 3), '0.2 0 0.6 1')
            d.op.to(t0 + 1.0, t0 + 1.2, 0)
            self.objs.append(d)
        z.rot.to(t0 + 0.75, t0 + 0.95, 0)
        z.op.to(t0 + 1.0, t0 + 1.25, 0)
        z.pos.to(t0 + 1.0, t0 + 1.25, (x + 40, y - 20))
        self.objs.append(z)
        self.caption('action', [label], t0, t0 + 1.4)
        self.t = t0 + 1.4

    def settle(self, label):
        t = self.t
        self.s_foam_h.to(t, t + 1.0, self.s_foam_full)
        self.caption('action', [label], t, t + 1.1)
        self.t = t + 1.1

    def garnish(self, text, label):
        if self.mix_kind and not self.strained and self.vol:       # "Shake before serving…": pour it out first
            self.strain({'double': False, 'over_ice': False, 'strainer': False}, 'Pour into the glass')
        if self.garnished:                                         # a second garnish step: nothing left to add
            return
        self.garnished = True
        t0 = self.t
        pos = self.served.pos.cur
        for ing in self.ings:                                      # bitters drops etc. come from the real bottle
            if ing.name.lower() in (text or '').lower() and not ing.solid:
                self.dash(ing, None, target=(pos[0] + 74, pos[1] + self.s_top - 30), land_y=pos[1] + self.s_top + 2)
        t = self.t
        for g in self.s_garnish:
            g.op.to(t, t + 0.2, 1)
            g.pos.to(t, t + 0.5, (0, 0), '0.5 0 1 1')
            t += 0.35
        self.caption('action', [label], t0, t + 0.4)
        self.t = t + 0.4

    # ---------------------------------------------------------------- run + render
    def run(self):
        for n, (text, acts) in enumerate(self.steps, 1):
            t_step = self.t
            for kind, arg in acts:
                if kind == 'use_vessel':
                    self.use_vessel(arg)
                elif kind == 'pour' and self.vessel == 'served' and self.s_layers and self.layer_keys(arg) \
                        and any(a == 'layer' for _, al in self.steps for a, _ in al):
                    self.layer(arg, f'{arg.name} · {arg.amount}', spoon=False)   # base of a layered shot
                elif kind == 'pour':
                    self.pour(arg, f'{arg.name} · {arg.amount}')
                elif kind == 'dash':
                    self.dash(arg, f'{arg.name} · {arg.amount}')
                elif kind == 'dry_shake':
                    self.shake(arg, True, f'Dry shake{" · " + arg if arg else ""} (no ice)')
                elif kind == 'add_ice':
                    self.add_ice('Add ice')
                elif kind == 'ice_glass':
                    self.ice_glass('Fill the glass with ice')
                elif kind == 'shake':
                    self.shake(arg, False, f'Shake with ice{" · " + arg if arg else ""}')
                elif kind == 'stir':
                    self.stir(arg, ('Stir gently' if arg['gently'] else 'Stir')
                              + (f' · {arg["secs"]}' if arg['secs'] else ''))
                elif kind == 'strain':
                    self.strain(arg, ('Double strain' if arg['double'] else 'Strain' if arg['strainer'] else 'Pour into the glass')
                                + (' over fresh ice' if arg['over_ice'] else ''))
                elif kind == 'rim':
                    self.rim('Rim the glass')
                elif kind == 'add_solid':
                    self.add_solid(arg, f'{arg.name} · {arg.amount}')
                elif kind == 'heat':
                    self.heat('Warm over low heat')
                elif kind == 'steep':
                    self.steep(arg, 'Steep')
                elif kind == 'rinse':
                    hot = arg is None or arg.name in ('Hot Water', 'Water')
                    self.rinse(arg, 'Warm the glass, then discard' if hot else f'Rinse the glass with {arg.name}')
                elif kind == 'express':
                    self.express(arg, f'Express the {arg} zest')
                elif kind == 'swizzle':
                    self.swizzle('Swizzle')
                elif kind == 'top_ice':
                    self.top_ice('Top with crushed ice')
                elif kind == 'chill':
                    self.chill('Chill')
                elif kind == 'muddle':
                    self.muddle('Muddle')
                elif kind == 'blend':
                    self.blend(arg, f'Blend{" · " + arg if arg else " until smooth"}')
                elif kind == 'layer':
                    self.layer(arg, f'Layer {arg.name} · {arg.amount}')
                elif kind == 'settle':
                    self.settle('Let the foam settle')
                elif kind == 'garnish':
                    self.garnish(arg, 'Garnish')
            self.caption('step', [f'STEP {n} / {len(self.steps)}'] + wrap(text, 56), t_step, self.t + 0.3)
            self.t += 0.35
        if not self.garnished and self.s_garnish:                  # no garnish step (Oaxaca: "Flame an orange zest"):
            self.garnish('', 'Garnish')                            # the garnish still drops in, so the end = cocktail SVG
            self.t += 0.35
        t = self.t                                                 # always end on the cocktail SVG's own colour
        self.s_fill.to(t, t + 0.4, self.final_colour)
        for fid in self.s_late:                                    # the settled layering shows with the final colour
            tr, full = self.s_fades[fid]
            if tr.cur == 0:
                tr.to(t, t + 0.6, full)
        t = self.t
        self.served.pos.to(t, t + 0.9, FINAL_HERO)
        self.caption('action', [self.r['name']], t + 0.6, t + 4.0)
        self.poster = t + 2.5
        self.make_captions()
        t_end = t + 4.2
        self.master.to(t_end - 0.5, t_end, 0)
        self.D = t_end + 0.2
        for tr in Track.all:                                       # reset invisibly, then loop
            if tr is not self.master and len(tr.k) > 1:
                tr.to(t_end + 0.02, t_end + 0.08, tr.init)
        for tr in Track.all:
            if len(tr.k) > 1 and tr.k[-1][0] < self.D - 1e-6:
                tr.at(self.D, tr.cur)
        return self.render()

    def css(self, key, prop):
        var, default = self.theme[key]
        return f'style="{prop}:var({var}, {default})"'

    def render(self):
        D, T, P = self.D, self.poster, self.P
        shaker = ''
        if self.mix_kind:
            V = self.V
            tool = V['tool']
            glass = bar_tool(tool, P + 'mx-')
            liquid = (f'<g clip-path="url(#{P}mx-{tool}-clip)">'
                      f'<g transform="rotate({Track.fmtv(self.liq_rot.value_at(T))})">{self.liq_rot.smil(D, ttype="rotate")}'
                      f'<rect x="-200" y="{f(self.liq_y.value_at(T))}" width="400" height="400" fill="{self.liq_fill.value_at(T)}">'
                      f'{self.liq_y.smil(D, "y")}{self.liq_fill.smil(D, "fill")}</rect>'
                      f'<rect x="-200" y="{f(self.foam_y.value_at(T))}" width="400" height="{f(self.foam_h.value_at(T))}" '
                      f'fill="#FBF7EA" opacity="{f(self.foam_op.value_at(T))}">{self.foam_y.smil(D, "y")}'
                      f'{self.foam_h.smil(D, "height")}{self.foam_op.smil(D, "opacity")}</rect></g></g>'
                      + ''.join(c.svg(D, T) for c in self.cubes + self.pieces) + self.spoon_mix.svg(D, T)
                      + self.muddler_mix.svg(D, T))
            glass = glass.replace(f'<g id="{P}mx-{tool}-contents"></g>', f'<g id="{P}mx-{tool}-contents">{liquid}</g>')
            gp, ga = self.g_pos.value_at(T), self.g_rot.value_at(T)
            shaker = (self.base.svg(D, T) if self.base else '') + (f'<g id="{P}vessel" transform="translate({f(gp[0])} {f(gp[1])})">{self.g_pos.smil(D, ttype="translate")}'
                      f'<g transform="rotate({f(ga)})">{self.g_rot.smil(D, ttype="rotate")}'
                      f'{glass}{self.hawthorne.svg(D, T)}{self.tin.svg(D, T) if self.tin else ""}'
                      f'{self.lid.svg(D, T) if self.lid else ""}</g></g>'
                      f'{self.fine.svg(D, T)}')
        front = []
        for o in self.objs:
            if isinstance(o, dict):
                front.append(f'<line x1="{f(o["x"])}" x2="{f(o["x"])}" y1="{f(o["y1"].value_at(T))}" y2="{f(o["y2"].value_at(T))}" '
                             f'stroke="{o["c"]}" stroke-width="{f(o["w"])}" stroke-linecap="round" opacity="{f(o["op"].value_at(T))}">'
                             f'{o["y1"].smil(D, "y1")}{o["y2"].smil(D, "y2")}{o["op"].smil(D, "opacity")}</line>')
            else:
                front.append(o.svg(D, T))
        caps = []
        for kind, lines, tr in self.captions:
            op = f'opacity="{f(tr.value_at(T))}"'
            if kind == 'action':
                caps.append(f'<g {op}>{tr.smil(D, "opacity")}<text x="16" y="28" font-family="{FONT}" font-weight="700" '
                            f'font-size="13" {self.css("text", "fill")}>{esc(lines[0])}</text></g>')
            else:
                body = ''.join(f'<text x="16" y="{243 + 13 * i}" font-family="{FONT}" font-size="10.5" '
                               f'{self.css("step-text", "fill")}>{esc(l)}</text>' for i, l in enumerate(lines[1:]))
                caps.append(f'<g {op}>{tr.smil(D, "opacity")}<text x="16" y="228" font-family="{FONT}" font-weight="700" '
                            f'font-size="8" letter-spacing="1.2" {self.css("accent", "fill")}>{lines[0]}</text>{body}</g>')
        name = esc(self.r['name'])
        tools = (['shaker-glass', 'shaker-tin'] if self.mix_kind == 'shaker' else ['mixing-glass'] if self.mix_kind else []) \
            + (['hawthorne-strainer', 'fine-strainer'] if self.mix_kind else []) + ['bar-spoon']
        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="How to make a {name}">
  <title>How to make a {name}</title>
  <desc>{esc(' '.join(self.r['steps']))}</desc>
  <!-- Built by scripts/animations/build_animation.py from data/recipes/cocktails/{self.slug}.json (rules: assets/animationsvg.md).
       Bar tools: templates/bar-tools ({', '.join(tools)}); ice: templates/garnishes/ice-cube;
       ingredients: assets/svg/ingredients/*; served drink: assets/svg/cocktails/{self.slug}. Loop: {f(D)} s, SMIL only.
       Stage colours are CSS custom properties, see assets/animationsvg.md section 4; backdrop and caption band are transparent by default. -->
  <rect id="{P}backdrop" width="{W}" height="{H}" rx="14" {self.css("bg", "fill")}/>
  <rect id="{P}band" y="{COUNTER + 8}" width="{W}" height="{H - COUNTER - 8}" {self.css("band", "fill")}/>
  <rect id="{P}counter" y="{COUNTER}" width="{W}" height="8" {self.css("counter", "fill")}/>
  <rect id="{P}counter-edge" y="{COUNTER}" width="{W}" height="2" {self.css("counter-edge", "fill")}/>
  <g opacity="1">{self.master.smil(D, "opacity")}
  {self.served.svg(D, T)}
  {shaker}
  {''.join(front)}
  {''.join(caps)}
  </g>
</svg>
'''


def build(slug, theme=None):
    recipe = json.load(open(os.path.join(RECIPES, slug + '.json')))
    svg = Scene(recipe, theme).run()
    out = os.path.join(OUT, slug)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, slug + '.svg')
    open(path, 'w').write(svg)
    return path


if __name__ == '__main__':
    args, theme = sys.argv[1:], {}
    for key in list(THEME):
        flag = '--' + key
        if flag in args:
            i = args.index(flag)
            theme[key] = args[i + 1]
            del args[i:i + 2]
    show_actions = '--actions' in args                             # print what each step was parsed into, build nothing
    if show_actions:
        args.remove('--actions')
    if args[:1] == ['--first']:
        n = int(args[1])
        args = sorted(x[:-5] for x in os.listdir(RECIPES) if x.endswith('.json'))[:n]
    if show_actions:
        for slug in args:
            steps, _ = parse_steps(json.load(open(os.path.join(RECIPES, slug + '.json'))))
            print(slug)
            for text, acts in steps:
                print('  ', text, '\n      ->', ', '.join(a + (f'({getattr(x, "name", "")})' if getattr(x, 'name', '') else '')
                                                    for a, x in acts))
        sys.exit(0)
    failed = []
    for s in args or ['whiskey-sour']:
        try:
            print(build(s, theme))
        except (NotImplementedError, ValueError, FileNotFoundError) as e:
            failed.append(s)
            print(f'SKIP {s}: {e}')
    sys.exit(1 if failed else 0)
