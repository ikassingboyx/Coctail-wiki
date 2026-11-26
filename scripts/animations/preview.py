"""Render PNG previews with headless Chrome.

  python3 scripts/animations/preview.py sheet <out.png> <a.svg> [b.svg ...]   static contact sheet (templates)
  python3 scripts/animations/preview.py frames <anim.svg> <out_dir> [t1 t2 ...] freeze an SMIL animation at times (s)
                                                                               and write frames + contact sheet

Frames are frozen with svg.pauseAnimations() + svg.setCurrentTime(t), so every frame is deterministic.
"""
import os
import subprocess
import sys
import tempfile

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'


def shoot(html, png, w, h):
    with tempfile.NamedTemporaryFile('w', suffix='.html', delete=False) as f:
        f.write(html)
        path = f.name
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=2',
                    f'--window-size={w},{h}', f'--screenshot={png}', 'file://' + path],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.unlink(path)


def strip_xml(svg):
    return svg.split('?>', 1)[1] if svg.startswith('<?xml') else svg


def sheet(out, files):
    cells = ''.join(f'<figure><div>{strip_xml(open(p).read())}</div><figcaption>{os.path.basename(p)}</figcaption></figure>'
                    for p in files)
    cols = 5
    rows = (len(files) + cols - 1) // cols
    html = f'''<html><body style="margin:0;background:#fff;font:11px Helvetica">
<style>figure{{display:inline-block;margin:6px;text-align:center}} div{{border:1px solid #eee}} svg{{width:128px;height:128px;display:block}}</style>
{cells}</body></html>'''
    shoot(html, out, cols * 146, rows * 170 + 10)


def frames(svg_path, out_dir, times):
    svg = strip_xml(open(svg_path).read())
    os.makedirs(out_dir, exist_ok=True)
    cells = []
    for t in times:
        cells.append(f'<figure><div class="f" data-t="{t}">{svg}</div><figcaption>t = {t}s</figcaption></figure>')
    # one page, every copy frozen at its own time (ids repeat, but every copy is identical geometry)
    html = f'''<html><body style="margin:0;background:#fff;font:12px Helvetica">
<style>figure{{display:inline-block;margin:4px;text-align:center}} svg{{width:320px;height:280px;display:block;border:1px solid #eee}}</style>
{''.join(cells)}
<script>
document.querySelectorAll('.f').forEach(d => {{ const s = d.querySelector('svg'); s.pauseAnimations(); s.setCurrentTime(parseFloat(d.dataset.t)); }});
</script></body></html>'''
    cols = 4
    rows = (len(times) + cols - 1) // cols
    out = os.path.join(out_dir, 'sheet.png')
    shoot(html, out, cols * 332, rows * 306)
    return out


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'sheet':
        sheet(sys.argv[2], sys.argv[3:])
    elif mode == 'frames':
        ts = [float(x) for x in sys.argv[4:]] or [0.5, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33]
        print(frames(sys.argv[2], sys.argv[3], ts))
