"""Rebuild the PROCRIPITQ logo as a master SVG.

- wordmark: Montserrat Thin outlines, horizontally condensed to
  match the original's narrow letterforms; I's get slab caps
- Q: O ring + a vertical tail bar the climber hangs from
- bars glyph ı|| in cream
- climber figure: contour-traced from the original JPEG, translated
  so its arm tip meets the Q tail
"""
import numpy as np
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform
from fontTools.pens.boundsPen import BoundsPen
from PIL import Image

SRC_IMG = "../procripiq-logo-orig.jpg"
CAP   = 132.0
BASE  = 182.0
COND  = 0.85          # horizontal condense — original is mildly condensed
TRACK = 0.17 * CAP    # visual gap between letters

font = instantiateVariableFont(TTFont("Montserrat.ttf"), {"wght": 700})
gs = font.getGlyphSet()
scale = CAP / font["OS/2"].sCapHeight
cmap = font.getBestCmap()

def glyph(ch):
    """(path_d at baseline-0/xoff-0, ink_left, ink_w, condensed advance)"""
    gn = cmap[ord(ch)]
    pen = SVGPathPen(gs)
    bpen = BoundsPen(gs)
    t = Transform(scale * COND, 0, 0, -scale, 0, 0)
    gs[gn].draw(TransformPen(pen, t))
    gs[gn].draw(TransformPen(bpen, t))
    ink_w = (bpen.bounds[2] - bpen.bounds[0]) if bpen.bounds else 0
    ink_l = bpen.bounds[0] if bpen.bounds else 0
    return pen.getCommands(), ink_l, ink_w, gs[gn].width * scale * COND

# ---------------- letters ----------------
word = "PROCRIPIT"           # Q added custom
x = 150.0
pieces = []                  # (d, fill='w')
slabs = []
centers = []                 # for reference
for ch in word:
    d, ink_l, ink_w, adv = glyph(ch)
    cx = x - ink_l           # shift so ink starts at x
    pieces.append((d, cx, 0.0))
    if ch == "I":
        w = max(ink_w, 1)
        sw = min(ink_w * 2.1, CAP * 0.42)
        sh = CAP * 0.065
        sx = cx + ink_l + ink_w/2 - sw/2
        slabs.append((sx, BASE - CAP, sw, sh))
        slabs.append((sx, BASE - sh,  sw, sh))
    x += adv + TRACK

q_x = x                      # custom Q starts here
# ---------------- climber trace ----------------
img = Image.open(SRC_IMG).convert("L")
bw = np.array(img) > 140
FX0, FY0, FX1, FY1 = 780, 145, 965, 400
fig = bw[FY0:FY1, FX0:FX1].copy()
# letter ink lives y<205 in source; up there keep only the tail-bar
# + grip + arm column (source x 845-885). Body below 205 stays whole.
mask = np.ones_like(fig, dtype=bool)
mask[205 - FY0:, :] = False
mask[:, 845 - FX0:885 - FX0] = False
fig = fig & ~mask

def trace_loops(m):
    edges = {}
    R, C = m.shape
    for r in range(R):
        for c in range(C):
            if not m[r, c]: continue
            if r == 0   or not m[r-1, c]: edges.setdefault((c,   r),   []).append((c+1, r))
            if r == R-1 or not m[r+1, c]: edges.setdefault((c+1, r+1), []).append((c,   r+1))
            if c == 0   or not m[r, c-1]: edges.setdefault((c,   r+1), []).append((c,   r))
            if c == C-1 or not m[r, c+1]: edges.setdefault((c+1, r),   []).append((c+1, r+1))
    loops = []
    while edges:
        start = next(iter(edges)); loop = [start]; pt = start
        while True:
            nxts = edges.get(pt)
            if not nxts: break
            nxt = nxts.pop()
            if not nxts: del edges[pt]
            loop.append(nxt); pt = nxt
            if pt == start: break
        if len(loop) > 20: loops.append(loop)
    return loops

def smooth(pts, n=2):
    for _ in range(n):
        pts = [pts[0]] + [(pts[i-1][0]*.25 + pts[i][0]*.5 + pts[i+1][0]*.25,
                           pts[i-1][1]*.25 + pts[i][1]*.5 + pts[i+1][1]*.25)
                          for i in range(1, len(pts)-1)] + [pts[-1]]
    return pts

def subsample(pts, step=3):
    keep = [pts[0]]; acc = 0.0
    for p in pts[1:]:
        acc += ((p[0]-keep[-1][0])**2 + (p[1]-keep[-1][1])**2) ** .5
        if acc >= step: keep.append(p); acc = 0.0
    keep.append(pts[-1]); return keep

def signed_area(pts):
    return sum(pts[i][0]*pts[(i+1)%len(pts)][1] - pts[(i+1)%len(pts)][0]*pts[i][1]
               for i in range(len(pts))) / 2

def pip(pt, poly):
    x, y = pt; inside = False; n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i+1) % n]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1) + x1:
            inside = not inside
    return inside

loops_all = trace_loops(fig)
loops_all = sorted(loops_all, key=lambda L: -abs(signed_area(L)))
big = loops_all[0]
# keep the body + the 2 next-biggest parts (head, grip) + true holes
loops_keep = loops_all[:3]
for L in loops_all[3:]:
    cx = sum(p[0] for p in L)/len(L); cy = sum(p[1] for p in L)/len(L)
    if pip((cx, cy), big):
        loops_keep.append(L)

fig_paths, top_pt = [], None
for loop in loops_keep:
    pts = smooth(subsample([(x0+FX0, y0+FY0) for x0, y0 in loop]))
    fig_paths.append(pts)
    c = min(pts, key=lambda p: p[1])       # arm tip = highest point
    if top_pt is None or c[1] < top_pt[1]: top_pt = c

# Q ring: reuse O outline
qd, o_inkl, o_inkw, o_adv = glyph("O")
q_cx = q_x - o_inkl
o_cx = q_cx + o_inkl + o_inkw/2          # ring center x
pieces.append((qd, q_cx, 0.0))
# tail bar top (traced) seats inside the ring's lower interior
tail_top = BASE - CAP*0.24

# figure: scale up so the climber reads near letter-height, anchor
# the traced tail-bar top inside the ring bottom, centred on ring
FS = 1.28
ftx = o_cx - FS * top_pt[0]
fty = tail_top - FS * top_pt[1]
fig_d = ""
for pts in fig_paths:
    fig_d += "M" + " L".join(f"{x0:.1f} {y0:.1f}" for x0, y0 in pts) + " Z"
fig_tx = f' transform="translate({ftx:.1f} {fty:.1f}) scale({FS})"'

# ---------------- svg ----------------
VW = int(o_cx + 380)   # viewbox: room for dangling figure
paths = "".join(f'    <path transform="translate({cx:.1f} {BASE:.1f})" d="{d}"/>\n' for d, cx, _ in pieces)
slab_p = "".join(f'    <rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}"/>\n'
                 for sx, sy, sw, sh in slabs)
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {VW} 400">
  <g fill="#e8dcc9">
    <rect x="62"  y="122" width="13" height="60"  rx="2"/>
    <rect x="98"  y="62"  width="13" height="120" rx="2"/>
    <rect x="134" y="96"  width="13" height="86"  rx="2"/>
  </g>
  <g fill="#ffffff">
{paths}{slab_p}    <path fill-rule="evenodd"{fig_tx} d="{fig_d}"/>
  </g>
</svg>'''
open("procripiq-logo.svg", "w").write(svg)
print(f"viewBox {VW}x400, figure tip {top_pt}")
