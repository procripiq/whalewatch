"""Animated PROCRIPITQ logo: stick man runs in, jumps, grabs the Q tail
bar and swings to a stop — flash-game style.

The run is PROCEDURAL: feet follow a cycloid (flat stance + arced swing)
and knees come from 2-bone IK, so leg motion is smooth, not a pose
flipbook. The SMIL svg animates each limb joint with sampled rotations;
the frame renderer evaluates the same math per frame for MP4/GIF.
"""
import re, math

MASTER = "procripiq-logo.svg"
DUR = 4.9                    # loop seconds
FPS = 30

# ----- pull static art + figure out of the master -----
svg = open(MASTER).read()
m = re.search(r'<path fill-rule="evenodd" transform="translate\(([-\d.]+) ([-\d.]+)\) scale\(([\d.]+)\)" d="([^"]+)"/?>', svg, re.S)
FTX, FTY, FS, FIG_D = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
static_inner = svg.replace(m.group(0), "")
static_inner = static_inner[static_inner.find('>')+1:static_inner.rfind('</svg>')]

BAR_X = FTX + FS * 860.5
BAR_TOP = 150.0
GRIP = (BAR_X, 190.0)
GROUND = 390.0
BAR_RECT = f'<rect x="{BAR_X-7:.1f}" y="{BAR_TOP:.1f}" width="14" height="95" rx="7"/>'

# ---------------- timeline ----------------
RUN_T0, RUN_T1 = 0.10, 2.45
CRO_T1 = 2.58
LEAP_T1 = 3.00
X0 = -170.0
XJ = BAR_X - 90
GRAB = (BAR_X - 6, 318.0)

# ---------------- run geometry ----------------
A_STEP = 50.0          # foot swing amplitude (half stride)
LIFT   = 42.0          # swing lift height
L1, L2 = 34.0, 44.0    # thigh, shin — support leg stays near-straight at stance
LU, LF = 24.0, 21.0    # upper arm, forearm
HIP0, SH_DX, SH_DY = -54.0, 19.0, -44.0   # hip height + shoulder offset (lean)
RUN_V  = (XJ - X0) / (RUN_T1 - RUN_T0)
# cadence favouring smoothness: ~5-6 frames per step at 30fps. Feet
# slide slightly vs perfect ground sync — invisible at this size.
P_STEP = 4.0 * A_STEP / RUN_V   # stance speed == ground speed → no foot skating
W = 2 * math.pi / P_STEP     # angular speed of the leg cycle

def ik(hip, foot):
    """2-bone IK: knee bends toward +x (runner faces right)"""
    hx, hy = hip; fx, fy = foot
    dx, dy = fx - hx, fy - hy
    dist = max(min(math.hypot(dx, dy), L1 + L2 - 0.01), 0.01)
    ux, uy = dx / dist, dy / dist
    fx, fy = hx + ux * dist, hy + uy * dist
    a = (L1*L1 - L2*L2 + dist*dist) / (2 * dist)
    h = math.sqrt(max(L1*L1 - a*a, 0))
    k1 = (hx + ux*a - uy*h, hy + uy*a + ux*h)
    k2 = (hx + ux*a + uy*h, hy + uy*a - ux*h)
    return (k1 if k1[0] > k2[0] else k2), (fx, fy)

def foot(th, A=A_STEP, H=LIFT):
    """foot path rel. hip. Stance (first half): flat, moves back at
    constant speed = run speed so the foot stays planted. Swing: eased
    forward return with a lifted arc (heel kicks up early)."""
    p = (th / (2 * math.pi)) % 1.0
    if p < 0.5:
        return (A * (1 - 4 * p), 0.0)
    q = (p - 0.5) * 2
    e = q * q * (3 - 2 * q)
    return (-A + 2 * A * e, -H * math.sin(math.pi * q) ** 0.8)

def joints(th):
    """whole skeleton at run phase th → dict of named points (local coords)"""
    bob = 4.0 * math.cos(2 * th)                    # high at contact, low at passing
    hip = (2.0, HIP0 + bob)
    sh  = (hip[0] + SH_DX, hip[1] + SH_DY)
    head = (sh[0] + 5, sh[1] - 16)
    out = {"hip": hip, "sh": sh, "head": head}
    for name, off in (("R", 0.0), ("L", math.pi)):
        f = foot(th + off)
        knee, ft = ik(hip, (hip[0] + f[0], f[1]))   # foot y is ground-relative
        out["knee" + name], out["foot" + name] = knee, ft
        # arm swings opposite its same-side leg → use the other leg's
        # phase. Whip feel: forearm lags the upper arm; elbow opens on
        # the backswing, snaps shut as the fist comes up to the chin
        th_a = th + (math.pi if name == "R" else 0.0)
        a_u = math.radians(6 + 55 * math.cos(th_a))
        lag = th_a - 0.55
        bend = math.radians(95 + 28 * math.cos(lag) + 8 * math.sin(lag))
        a_f = a_u + bend
        ex = sh[0] + LU * math.sin(a_u); ey = sh[1] + LU * math.cos(a_u)
        hx = ex + LF * math.sin(a_f);   hy = ey + LF * math.cos(a_f)
        out["elb" + name], out["hand" + name] = (ex, ey), (hx, hy)
    return out

def pose_d(J):
    segs = [
        [J["hip"], J["sh"]],
        [J["sh"], J["elbL"], J["handL"]], [J["sh"], J["elbR"], J["handR"]],
        [J["hip"], J["kneeL"], J["footL"]], [J["hip"], J["kneeR"], J["footR"]],
    ]
    return " ".join("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in p) for p in segs)

def fists(J, r=3.5):
    return "".join(f'<circle cx="{J["hand"+n][0]:.1f}" cy="{J["hand"+n][1]:.1f}" r="{r}"/>'
                   for n in "LR")

def figure_svg(th, w=8):
    J = joints(th)
    hx, hy = J["head"]
    return (f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="11"/>{fists(J)}'
            f'<path d="{pose_d(J)}" fill="none" stroke="#fff" stroke-width="{w}"'
            f' stroke-linecap="round" stroke-linejoin="round"/>')

# ---------------- runner state ----------------
def seg(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))

def runner_state(t):
    """(mode, x, y, theta) — mode: run/crouch/leap/none"""
    if t < RUN_T0: return "none", X0, GROUND, 0.0
    if t < RUN_T1:
        u = seg(t, RUN_T0, RUN_T1)
        return "run", X0 + (XJ - X0) * u, GROUND, W * (t - RUN_T0)
    if t < CRO_T1:
        return "crouch", XJ, GROUND, 0.0
    if t < LEAP_T1:
        u = seg(t, CRO_T1, LEAP_T1)
        x = XJ + (GRAB[0] - XJ) * u
        y = GROUND + (GRAB[1] - GROUND) * u - 90 * math.sin(u * math.pi)
        return "leap", x, y, 0.0
    return "none", GRAB[0], GRAB[1], 0.0

def hang_angle(t):
    if t < LEAP_T1: return 0.0
    u = t - LEAP_T1
    return -7.0 * math.exp(-u / 0.55) * math.cos(u * 9.0)

# static pre-jump poses (jump was approved — keep those poses)
def stick(parts, head=(0, -118), hr=11, w=8):
    d = " ".join("M" + " L".join(f"{x},{y}" for x, y in p) for p in parts)
    return (f'<circle cx="{head[0]}" cy="{head[1]}" r="{hr}"/>'
            f'<path d="{d}" fill="none" stroke="#fff" stroke-width="{w}"'
            f' stroke-linecap="round" stroke-linejoin="round"/>')

CROUCH = stick([
    [(5,-70),(22,-60),(30,-48)], [(5,-70),(-14,-60),(-22,-52)],
    [(4,-82),(6,-50)], [(6,-50),(26,-34),(30,-10)], [(6,-50),(-14,-32),(-26,-8)],
], head=(4,-95))
LEAP = stick([
    [(7,-90),(26,-110),(38,-128)], [(7,-90),(20,-108),(30,-126)],
    [(6,-98),(10,-62)], [(10,-62),(-8,-40),(-4,-16)], [(10,-62),(-16,-44),(-30,-24)],
], head=(6,-110))

# ---------------- SMIL construction ----------------
kt = lambda t: f"{t/DUR:.4f}"
CYC = P_STEP            # one full leg cycle (2 steps)
NS = 24                 # rotation samples per cycle

def rot_anim(angles, cyc=CYC):
    """animateTransform rotate with sampled angles (deg) over one cycle"""
    vals = ";".join(f"{a:.1f}" for a in angles + angles[:1])
    keys = ";".join(f"{i/NS:.4f}" for i in range(NS + 1))
    return (f'<animateTransform attributeName="transform" type="rotate"'
            f' values="{vals}" keyTimes="{keys}" dur="{cyc:.4f}s"'
            f' repeatCount="indefinite"/>')

def bob_anim(cyc=CYC):
    vals = ";".join(f"0 {4.0*math.cos(4*math.pi*i/NS):.1f}" for i in range(NS))
    keys = ";".join(f"{i/NS:.4f}" for i in range(NS))
    return (f'<animateTransform attributeName="transform" type="translate"'
            f' values="{vals};0 {4.0*math.cos(0):.1f}" keyTimes="{keys};1.0" dur="{cyc:.4f}s"'
            f' repeatCount="indefinite" additive="sum"/>')

def limb(attach, j1n, j2n, ln, phase, is_arm):
    """one limb: segment ln rotated at `attach` + child segment at j1.
    angles sampled over one leg cycle; is_arm pairs arm to opposite leg."""
    angs1, angs2 = [], []
    for i in range(NS):
        th = W * (i / NS) * CYC
        J = joints(th)
        a = J[attach]
        j1 = J[j1n + phase]; j2 = J[j2n + phase]
        a1 = math.degrees(math.atan2(j1[0]-a[0], j1[1]-a[1]))
        a2 = math.degrees(math.atan2(j2[0]-j1[0], j2[1]-j1[1])) - a1
        # unwrap a2 to avoid ±180 flips
        while a2 > 90: a2 -= 360
        while a2 < -270: a2 += 360
        angs1.append(a1); angs2.append(a2)
    inner = (f'<line x1="0" y1="0" x2="0" y2="{ln}"/>'
             f'<g transform="translate(0 {ln})"><g>'
             f'{rot_anim(angs2)}'
             f'<line x1="0" y1="0" x2="0" y2="{L2 if not is_arm else LF}"/></g></g>')
    return f'<g>{rot_anim(angs1)}{inner}</g>'

def run_figure_smil():
    """runner built from animated limb joints — smooth leg motion"""
    J0 = joints(0)
    hip = J0["hip"]; sh = J0["sh"]; head = J0["head"]
    body_at_hip = (hip[0], hip[1])
    return f'''<g transform="translate({hip[0]:.1f} {hip[1]:.1f})">
      {bob_anim()}
      <g transform="translate({-hip[0]:.1f} {-hip[1]:.1f})">
        <line x1="{hip[0]:.1f}" y1="{hip[1]:.1f}" x2="{sh[0]:.1f}" y2="{sh[1]:.1f}" stroke-width="8" stroke="#fff" stroke-linecap="round"/>
        <circle cx="{head[0]:.1f}" cy="{head[1]:.1f}" r="11" fill="#fff"/>
        <g transform="translate({sh[0]:.1f} {sh[1]:.1f})" stroke="#fff" stroke-width="8" stroke-linecap="round">
          {limb("sh", "elb", "hand", LU, "L", True)}
          {limb("sh", "elb", "hand", LU, "R", True)}
        </g>
        <g transform="translate({hip[0]:.1f} {hip[1]:.1f})" stroke="#fff" stroke-width="8" stroke-linecap="round">
          {limb("hip", "knee", "foot", L1, "L", False)}
          {limb("hip", "knee", "foot", L1, "R", False)}
        </g>
      </g>
    </g>'''

def window_anim(t0, t1):
    return (f'<animate attributeName="opacity" values="0;0;1;1;0;0"'
            f' keyTimes="0;{t0/DUR:.4f};{t0/DUR+0.0001:.4f};{t1/DUR:.4f};'
            f'{t1/DUR+0.0001:.4f};1" dur="{DUR}s" repeatCount="indefinite"/>')

def pos_anim():
    keys, vals = [], []
    n = 26
    for i in range(n + 1):
        t = i / n * DUR
        _, x, y, _ = runner_state(t)
        keys.append(i / n); vals.append(f"{x:.0f} {y:.0f}")
    return (f'<animateTransform attributeName="transform" type="translate"'
            f' values="{";".join(vals)}" keyTimes="{";".join(f"{k:.4f}" for k in keys)}"'
            f' dur="{DUR}s" repeatCount="indefinite"/>')

hang = f'''<g opacity="0">
    <animate attributeName="opacity" values="0;0;1;1"
     keyTimes="0;{kt(LEAP_T1)};{kt(LEAP_T1+0.0004)};1"
     dur="{DUR}s" repeatCount="indefinite"/>
    <animateTransform attributeName="transform" type="rotate"
     values="0 {GRIP[0]:.0f} {GRIP[1]:.0f};0 {GRIP[0]:.0f} {GRIP[1]:.0f};
             -7 {GRIP[0]:.0f} {GRIP[1]:.0f};4 {GRIP[0]:.0f} {GRIP[1]:.0f};
             -2 {GRIP[0]:.0f} {GRIP[1]:.0f};0 {GRIP[0]:.0f} {GRIP[1]:.0f};
             0 {GRIP[0]:.0f} {GRIP[1]:.0f}"
     keyTimes="0;{kt(LEAP_T1)};{kt(LEAP_T1+0.30)};{kt(LEAP_T1+0.55)};
              {kt(LEAP_T1+0.80)};{kt(LEAP_T1+1.05)};1"
     dur="{DUR}s" repeatCount="indefinite"/>
    <g transform="translate({FTX} {FTY}) scale({FS})"><path fill-rule="evenodd" d="{FIG_D}"/></g>
  </g>'''

runner = f'''<g>
    {window_anim(RUN_T0, LEAP_T1)}
    {pos_anim()}
    <g>{window_anim(0.0, CRO_T1)}{run_figure_smil()}</g>
    <g opacity="0">{window_anim(RUN_T1, CRO_T1)}{CROUCH}</g>
    <g opacity="0">{window_anim(CRO_T1, LEAP_T1)}{LEAP}</g>
  </g>'''

anim = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1719 400">
  <g fill="#fff">{static_inner}</g>
  <g fill="#fff">{BAR_RECT}</g>
  <g fill="#fff">{runner}</g>
  <g fill="#fff">{hang}</g>
</svg>'''
open("procripiq-logo-anim.svg", "w").write(anim)

# ---------------- frames ----------------
import os
os.makedirs("frames", exist_ok=True)
N = int(DUR * FPS)
def frame_svg(t):
    mode, x, y, th = runner_state(t)
    if mode == "run":   fig = figure_svg(th)
    elif mode == "crouch": fig = CROUCH
    elif mode == "leap":   fig = LEAP
    else: fig = ""
    ang = hang_angle(t)
    rot = f'rotate({ang:.2f} {GRIP[0]:.0f} {GRIP[1]:.0f})'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1719 400">
  <g fill="#fff">{static_inner}</g>
  <g fill="#fff">{BAR_RECT}</g>
  <g fill="#fff" transform="translate({x:.1f} {y:.1f})">{fig}</g>
  <g fill="#fff" opacity="{1.0 if t >= LEAP_T1 else 0.0}" transform="{rot}">
    <g transform="translate({FTX} {FTY}) scale({FS})"><path fill-rule="evenodd" d="{FIG_D}"/></g>
  </g>
</svg>'''

for i in range(N):
    open(f"frames/f_{i:03d}.svg", "w").write(frame_svg(i / FPS))
print(f"wrote anim svg + {N} frames; step period {P_STEP*1000:.0f}ms, run speed {RUN_V:.0f}px/s")
