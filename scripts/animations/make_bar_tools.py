"""Write the reusable bar-tool templates to assets/svg/templates/bar-tools/<tool>.svg.

Same convention as the garnish templates (assets/SVGSPEC.md section 6): every file is a valid
128 x 128 preview SVG; the reusable part is the inner <g id="<tool>"> drawn around a documented
origin. Animations copy that group (ids are re-prefixed by the animation builder).

Vessels expose three hooks the animation builder fills in:
  <clipPath id="<tool>-clip">      inner shape of the vessel (liquid is clipped to it)
  <g id="<tool>-contents"/>         empty slot drawn between the bowl fill and the glass front
  <path id="<tool>-frost" .../>     (metal tins only) frost overlay, opacity 0 until chilled

Usage: python3 scripts/animations/make_bar_tools.py
Rules: assets/animationsvg.md section 3.
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.path.join(ROOT, 'assets', 'svg', 'templates', 'bar-tools')

GLASS_FILL, GLASS_LINE = '#EEF7FB', '#6E98AE'
STEEL, STEEL_DARK, STEEL_BAND, STEEL_LINE = '#D3DCE4', '#AEBBC6', '#BCC7D1', '#6B7B8C'

TOOLS = {}


def tool(name, title, note, cx, cy, sc):
    def deco(fn):
        TOOLS[name] = (title, note, cx, cy, sc, fn)
        return fn
    return deco


# --------------------------------------------------------------------------- vessels
@tool('shaker-glass', 'Shaker Glass',
      'Boston-shaker mixing glass, 86 tall, rim half-width 25, inner bottom y=-7. Origin = bottom centre. '
      'Rim-left (pour lip) = (-25 -86). Ingredients are built in it; the shaker tin caps it.', 64, 116, 1.2)
def shaker_glass():
    outer = 'M-25 -86 H25 L19.6 -3 C19.4 -1 18.3 0 16.5 0 H-16.5 C-18.3 0 -19.4 -1 -19.6 -3 Z'
    inner = 'M-25 -86 H25 L19.86 -7 H-19.86 Z'
    return f'''<clipPath id="shaker-glass-clip"><path d="{inner}"/></clipPath>
<path id="shaker-glass-bowl" d="{outer}" fill="{GLASS_FILL}"/>
<g id="shaker-glass-contents"></g>
<path id="shaker-glass-highlight" d="M-20 -80 H-16 L-13.5 -11 H-16.5 Z" fill="#FFFFFF" opacity="0.6"/>
<path id="shaker-glass-outline" d="{outer}" fill="none" stroke="{GLASS_LINE}" stroke-width="3" stroke-linejoin="round"/>
<path d="M-19.6 -7 H19.6" stroke="{GLASS_LINE}" stroke-width="2" opacity="0.6"/>
<path d="M-24.4 -80 H24.4" stroke="{GLASS_LINE}" stroke-width="1.5" opacity="0.5"/>'''


@tool('shaker-tin', 'Shaker Tin',
      'Boston-shaker tin, 100 tall, mouth half-width 29, base half-width 22. Origin = bottom centre, mouth up. '
      'To cap a shaker-glass: rotate(180) with origin at glass rim - 80 (20 px overlap). #shaker-tin-frost fades in when chilled.',
      64, 118, 1.05)
def shaker_tin():
    body = 'M-29 -100 H29 L22.4 -3 C22.2 -1 21 0 19 0 H-19 C-21 0 -22.2 -1 -22.4 -3 Z'
    return f'''<path id="shaker-tin-body" d="{body}" fill="{STEEL}"/>
<path d="M14 -97 H25 L19.5 -3 H11 Z" fill="{STEEL_DARK}" opacity="0.7"/>
<path d="M-29 -100 H29 L28.5 -92 H-28.5 Z" fill="{STEEL_BAND}"/>
<path d="M-22.2 -8 H22.2" stroke="{STEEL_LINE}" stroke-width="1.5" opacity="0.6"/>
<path d="M-21 -86 H-16 L-14.5 -12 H-18.5 Z" fill="#FFFFFF" opacity="0.7"/>
<path d="M-8 -86 H-6 L-5.5 -12 H-7.5 Z" fill="#FFFFFF" opacity="0.45"/>
<g id="shaker-tin-frost" opacity="0">
  <path d="{body}" fill="#FFFFFF" opacity="0.45"/>
  <g fill="#FFFFFF"><circle cx="-12" cy="-70" r="1.4"/><circle cx="4" cy="-60" r="1.1"/><circle cx="-4" cy="-40" r="1.5"/><circle cx="10" cy="-28" r="1.2"/><circle cx="-14" cy="-22" r="1"/><circle cx="14" cy="-78" r="1.2"/><circle cx="0" cy="-84" r="0.9"/></g>
</g>
<path id="shaker-tin-outline" d="{body}" fill="none" stroke="{STEEL_LINE}" stroke-width="3" stroke-linejoin="round"/>'''


@tool('cobbler-shaker', 'Cobbler Shaker',
      'Three-piece cobbler shaker, 104 tall. Origin = bottom centre. Parts: #cobbler-shaker-body (tin, mouth y=-66), '
      '#cobbler-shaker-top (built-in strainer, spout up), #cobbler-shaker-cap. Remove cap/top by moving those sub-groups.',
      64, 118, 1.05)
def cobbler_shaker():
    body = 'M-27 -66 H27 L22.4 -3 C22.2 -1 21 0 19 0 H-19 C-21 0 -22.2 -1 -22.4 -3 Z'
    return f'''<g id="cobbler-shaker-body">
  <path d="{body}" fill="{STEEL}"/>
  <path d="M12 -64 H24 L19.5 -3 H10 Z" fill="{STEEL_DARK}" opacity="0.7"/>
  <path d="M-19 -58 H-14 L-13 -10 H-17 Z" fill="#FFFFFF" opacity="0.7"/>
  <g id="cobbler-shaker-frost" opacity="0"><path d="{body}" fill="#FFFFFF" opacity="0.45"/></g>
  <path d="{body}" fill="none" stroke="{STEEL_LINE}" stroke-width="3" stroke-linejoin="round"/>
</g>
<g id="cobbler-shaker-top">
  <path d="M-28 -64 H28 V-70 C28 -80 12 -84 11 -92 H-11 C-12 -84 -28 -80 -28 -70 Z" fill="{STEEL_BAND}" stroke="{STEEL_LINE}" stroke-width="3" stroke-linejoin="round"/>
  <path d="M-28 -70 H28" stroke="{STEEL_LINE}" stroke-width="1.5" opacity="0.6"/>
  <path d="M-20 -75 C-16 -79 -12 -81 -9 -86" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" opacity="0.7"/>
</g>
<g id="cobbler-shaker-cap">
  <path d="M-12 -91 H12 V-100 C12 -103 10 -104 8 -104 H-8 C-10 -104 -12 -103 -12 -100 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="3" stroke-linejoin="round"/>
  <path d="M-8 -100 V-95" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" opacity="0.7"/>
</g>'''


@tool('mixing-glass', 'Mixing Glass',
      'Cut-crystal mixing glass for stirred drinks, 78 tall, half-width 30, spout points left (pour lip = (-34 -78)), '
      'inner bottom y=-8. Origin = bottom centre.', 64, 112, 1.25)
def mixing_glass():
    outer = 'M-30 -76 C-33 -78 -35 -80 -36 -82 H30 V-4 C30 -1.5 28.5 0 26 0 H-26 C-28.5 0 -30 -1.5 -30 -4 Z'
    inner = 'M-30 -78 H30 V-8 H-30 Z'
    cuts = ' '.join(f'M{x} -8 L{x + 7.5} -30 L{x + 15} -8' for x in (-30, -15, 0, 15))
    return f'''<clipPath id="mixing-glass-clip"><path d="{inner}"/></clipPath>
<path id="mixing-glass-bowl" d="{outer}" fill="{GLASS_FILL}"/>
<g id="mixing-glass-contents"></g>
<path d="{cuts}" fill="none" stroke="{GLASS_LINE}" stroke-width="1.2" opacity="0.55"/>
<path d="M-30 -30 H30" stroke="{GLASS_LINE}" stroke-width="1.2" opacity="0.55"/>
<path id="mixing-glass-highlight" d="M-25 -70 H-21 V-36 H-25 Z" fill="#FFFFFF" opacity="0.6"/>
<path id="mixing-glass-outline" d="{outer}" fill="none" stroke="{GLASS_LINE}" stroke-width="3" stroke-linejoin="round"/>
<path d="M-30 -8 H30" stroke="{GLASS_LINE}" stroke-width="2" opacity="0.6"/>'''


# --------------------------------------------------------------------------- utensils
@tool('bar-spoon', 'Bar Spoon',
      'Long twisted bar spoon, 120 long, vertical. Origin = centre of the bowl (bottom end); teardrop weight at y=-118. '
      'Stir by moving it in a small ellipse inside the glass (see animationsvg.md, stir).', 64, 122, 0.95)
def bar_spoon():
    twists = ' '.join(f'M-1.6 {y} L1.6 {y - 3}' for y in range(-14, -106, -5))
    return f'''<path d="M0 -6 V-112" stroke="{STEEL_LINE}" stroke-width="4" stroke-linecap="round"/>
<path d="M0 -6 V-112" stroke="{STEEL}" stroke-width="2" stroke-linecap="round"/>
<path d="{twists}" stroke="{STEEL_LINE}" stroke-width="1" stroke-linecap="round"/>
<ellipse cx="0" cy="0" rx="5" ry="7" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2"/>
<ellipse cx="-1.5" cy="-1.5" rx="1.4" ry="3" fill="#FFFFFF" opacity="0.7"/>
<path d="M0 -112 C-4 -115 -4 -121 0 -124 C4 -121 4 -115 0 -112 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2" stroke-linejoin="round"/>'''


@tool('jigger', 'Jigger',
      'Double jigger (large cup up, small cup down), 52 tall. Origin = bottom centre. Pour lip of the top cup = (-15 -52).',
      64, 100, 1.4)
def jigger():
    return f'''<path d="M-13 0 H13 L4 -24 H-4 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2.5" stroke-linejoin="round"/>
<path d="M-4 -28 H4 L15 -52 H-15 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2.5" stroke-linejoin="round"/>
<rect x="-6" y="-28" width="12" height="4" rx="1.5" fill="{STEEL_BAND}" stroke="{STEEL_LINE}" stroke-width="2"/>
<path d="M-10 -48 L-4 -32 M-9 -4 L-4 -20" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" opacity="0.7"/>
<path d="M-15 -52 H15 M-13 0 H13" stroke="{STEEL_LINE}" stroke-width="1.2" opacity="0.6"/>'''


@tool('hawthorne-strainer', 'Hawthorne Strainer',
      'Hawthorne strainer seen from the side: perforated plate (half-width 30), spring coil underneath, handle to the right. '
      'Origin = centre of the plate; set it on a rim at (rim x, rim y).', 44, 64, 1.2)
def hawthorne():
    coil = ''.join(f'<ellipse cx="{x}" cy="3.5" rx="3" ry="3.5"/>' for x in range(-22, 24, 5))
    return f'''<g fill="none" stroke="{STEEL_LINE}" stroke-width="1.4">{coil}</g>
<path d="M28 -1 L60 6 C62 6.5 63 8 62 9.5 L58 10 L27 3 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2" stroke-linejoin="round"/>
<rect x="-31" y="-4" width="62" height="5" rx="2.5" fill="{STEEL_BAND}" stroke="{STEEL_LINE}" stroke-width="2"/>
<path d="M-24 -1.5 H24" stroke="#FFFFFF" stroke-width="1.2" stroke-dasharray="2 3" opacity="0.8"/>
<path d="M-12 -4 V-9 H-6 V-4 M6 -4 V-9 H12 V-4" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="1.8" stroke-linejoin="round"/>'''


@tool('fine-strainer', 'Fine Strainer',
      'Conical fine-mesh strainer for double straining, rim half-width 16, tip at y=22, handle to the right. '
      'Origin = centre of the rim; hold it just above the serving glass rim.', 40, 52, 1.5)
def fine_strainer():
    mesh = 'M-16 0 C-14 12 -5 22 0 22 C5 22 14 12 16 0 Z'
    hatch = ' '.join(f'M{x} 0 L{x / 3:.2f} 20' for x in range(-12, 13, 4))
    return f'''<path d="{mesh}" fill="#E3E9EE" opacity="0.85"/>
<path d="{hatch} M-14 7 H14 M-10 14 H10" stroke="{STEEL_LINE}" stroke-width="0.7" opacity="0.7"/>
<path d="{mesh}" fill="none" stroke="{STEEL_LINE}" stroke-width="2" stroke-linejoin="round"/>
<path d="M16 0 L48 -6 C50 -6.4 51 -5 50 -3.5 L18 3 Z" fill="{STEEL}" stroke="{STEEL_LINE}" stroke-width="2" stroke-linejoin="round"/>
<ellipse cx="0" cy="0" rx="16" ry="2.5" fill="{STEEL_BAND}" stroke="{STEEL_LINE}" stroke-width="2"/>'''


@tool('muddler', 'Muddler',
      'Wooden muddler, 92 tall, vertical. Origin = centre of the flat muddling end (bottom). Press down/up 2-3 times.',
      64, 112, 1.0)
def muddler():
    return '''<path d="M-7 0 H7 V-6 C7 -9 5 -10 5 -14 V-84 C5 -88 3 -92 0 -92 C-3 -92 -5 -88 -5 -84 V-14 C-5 -10 -7 -9 -7 -6 Z" fill="#C08A52" stroke="#7A5230" stroke-width="2.5" stroke-linejoin="round"/>
<path d="M-2.5 -18 V-82" stroke="#E2B98A" stroke-width="2" stroke-linecap="round"/>
<path d="M-7 -4 H7" stroke="#7A5230" stroke-width="1.5" opacity="0.7"/>'''


@tool('blender-jar', 'Blender Jar',
      'Blender jar (vessel), 86 tall, rim half-width 28, inner bottom y=-6, spout left (pour lip = (-31 -86)), '
      'handle right. Origin = bottom centre of the jar; it stands on blender-base (base top y=-26). Hooks: -clip, -contents.',
      64, 100, 1.0)
def blender_jar():
    outer = 'M-28 -84 C-30 -85 -31 -86 -32 -88 H28 L20 -3 C19.8 -1 18.5 0 16.5 0 H-16.5 C-18.5 0 -19.8 -1 -20 -3 Z'
    inner = 'M-28 -86 H28 L20.5 -6 H-20.5 Z'
    ticks = ' '.join(f'M{-24 + i * 0.95:.1f} {-70 + i * 14} h6' for i in range(5))
    return f'''<path d="M24 -76 C40 -76 40 -70 38 -46 C36 -24 34 -20 21 -18" fill="none" stroke="{GLASS_LINE}" stroke-width="7" stroke-linecap="round"/>
<path d="M24 -76 C40 -76 40 -70 38 -46 C36 -24 34 -20 21 -18" fill="none" stroke="{GLASS_FILL}" stroke-width="2.5" stroke-linecap="round"/>
<clipPath id="blender-jar-clip"><path d="{inner}"/></clipPath>
<path id="blender-jar-bowl" d="{outer}" fill="{GLASS_FILL}"/>
<g id="blender-jar-contents"></g>
<path id="blender-jar-highlight" d="M-22 -78 H-18 L-13 -12 H-16 Z" fill="#FFFFFF" opacity="0.6"/>
<path d="{ticks}" stroke="{GLASS_LINE}" stroke-width="1.5" stroke-linecap="round" opacity="0.7"/>
<path id="blender-jar-outline" d="{outer}" fill="none" stroke="{GLASS_LINE}" stroke-width="3" stroke-linejoin="round"/>
<path d="M-20 -6 H20" stroke="{GLASS_LINE}" stroke-width="2" opacity="0.6"/>
<path d="M-8 -9 L8 -12 M-8 -12 L8 -9" stroke="{STEEL_LINE}" stroke-width="2" stroke-linecap="round"/>'''


@tool('blender-lid', 'Blender Lid',
      'Blender lid with centre cap, 64 wide. Origin = bottom centre of the lid; put it on blender-jar at (0 -88).',
      64, 70, 1.4)
def blender_lid():
    return '''<path d="M-32 0 H32 V-5 C32 -7 31 -8 29 -8 H-29 C-31 -8 -32 -7 -32 -5 Z" fill="#3A4A5A" stroke="#1F2933" stroke-width="2.5" stroke-linejoin="round"/>
<rect x="-9" y="-14" width="18" height="7" rx="2" fill="#52606D" stroke="#1F2933" stroke-width="2"/>
<path d="M-26 -5 H-10" stroke="#FFFFFF" stroke-width="1.5" stroke-linecap="round" opacity="0.4"/>'''


@tool('blender-base', 'Blender Base',
      'Blender motor base, 26 tall (top y=-26 is where blender-jar stands), with a dial and two buttons. Origin = bottom centre.',
      64, 90, 1.6)
def blender_base():
    return '''<path d="M-28 0 H28 L24 -24 C23.7 -25.3 22.8 -26 21.5 -26 H-21.5 C-22.8 -26 -23.7 -25.3 -24 -24 Z" fill="#3A4A5A" stroke="#1F2933" stroke-width="2.5" stroke-linejoin="round"/>
<rect x="-20" y="-30" width="40" height="5" rx="1.5" fill="#52606D" stroke="#1F2933" stroke-width="2"/>
<circle cx="0" cy="-12" r="5.5" fill="#C9D3DC" stroke="#1F2933" stroke-width="1.8"/>
<path d="M0 -12 L0 -16" stroke="#1F2933" stroke-width="1.8" stroke-linecap="round"/>
<circle cx="-14" cy="-12" r="2.4" fill="#7BC47F" stroke="#1F2933" stroke-width="1.2"/>
<circle cx="14" cy="-12" r="2.4" fill="#E26D5A" stroke="#1F2933" stroke-width="1.2"/>
<path d="M-24 -3 H24" stroke="#1F2933" stroke-width="1.2" opacity="0.5"/>'''


@tool('saucepan', 'Saucepan',
      'Heat-resistant glass saucepan (vessel) for warm drinks, 46 tall, half-width 40, inner bottom y=-6, small pour lip left '
      '(-43 -47), metal handle right. Origin = bottom centre; it stands on hob (hob top y=-20). Hooks: -clip, -contents.',
      52, 96, 1.0)
def saucepan():
    outer = 'M-40 -46 C-42 -46.5 -44 -48 -45 -50 H40 V-6 C40 -2 37 0 33 0 H-33 C-37 0 -40 -2 -40 -6 Z'
    inner = 'M-40 -46 H40 V-6 H-40 Z'
    return f'''<path d="M40 -38 L88 -42" stroke="#1F2933" stroke-width="7" stroke-linecap="round"/>
<path d="M40 -38 L88 -42" stroke="#3A4A5A" stroke-width="4" stroke-linecap="round"/>
<clipPath id="saucepan-clip"><path d="{inner}"/></clipPath>
<path id="saucepan-bowl" d="{outer}" fill="{GLASS_FILL}"/>
<g id="saucepan-contents"></g>
<path id="saucepan-highlight" d="M-34 -40 H-30 V-12 H-34 Z" fill="#FFFFFF" opacity="0.6"/>
<path id="saucepan-outline" d="{outer}" fill="none" stroke="{GLASS_LINE}" stroke-width="3" stroke-linejoin="round"/>
<path d="M-40 -46 H40" stroke="{GLASS_LINE}" stroke-width="2.5"/>
<path d="M-38 -6 H38" stroke="{GLASS_LINE}" stroke-width="2" opacity="0.6"/>'''


@tool('hob', 'Hob',
      'Single gas hob, 20 tall: dark body (top y=-12) with a burner ring and #hob-flame (opacity 0 until heating) in the gap '
      'up to y=-20, where a saucepan stands. Origin = bottom centre.', 64, 96, 1.2)
def hob():
    flames = ''.join(f'<path d="M{x} -12 C{x - 3} -15 {x - 1} -19 {x} -21 C{x + 1} -19 {x + 3} -15 {x} -12 Z"/>' for x in range(-24, 25, 8))
    cores = ''.join(f'<path d="M{x} -12 C{x - 1.5} -14 {x - 0.5} -16 {x} -17 C{x + 0.5} -16 {x + 1.5} -14 {x} -12 Z"/>' for x in range(-24, 25, 8))
    return f'''<rect x="-46" y="-12" width="92" height="12" rx="3" fill="#3A4A5A" stroke="#1F2933" stroke-width="2.5"/>
<circle cx="-32" cy="-6" r="3" fill="#C9D3DC" stroke="#1F2933" stroke-width="1.5"/>
<path d="M-32 -6 L-32 -8.5" stroke="#1F2933" stroke-width="1.4" stroke-linecap="round"/>
<g id="hob-flame" opacity="0"><g fill="#4A90E2" opacity="0.9">{flames}</g><g fill="#F5A623">{cores}</g></g>
<path d="M-28 -12 H28" stroke="#1F2933" stroke-width="3" stroke-linecap="round"/>'''


def write(name):
    title, note, cx, cy, sc, fn = TOOLS[name]
    body = '\n'.join('      ' + l for l in fn().splitlines())
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128" role="img" aria-label="{title}">
  <title>{title}</title>
  <!-- BAR TOOL TEMPLATE: {note}
       Copy the inner <g id="{name}"> into an animation and place it with transform="translate(x y) [rotate(a)] [scale(s)]".
       See assets/animationsvg.md section 3. -->
  <g transform="translate({cx} {cy}) scale({sc})">
    <g id="{name}">
{body}
    </g>
  </g>
</svg>
'''
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + '.svg'), 'w') as f:
        f.write(svg)


if __name__ == '__main__':
    for n in TOOLS:
        write(n)
    print('wrote', len(TOOLS), 'bar tools to', os.path.relpath(OUT, ROOT))
