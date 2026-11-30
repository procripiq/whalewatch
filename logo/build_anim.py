"""Animated PROCRIPITQ logo: stick man runs in, jumps, grabs the Q tail
bar and swings to a stop — flash-game style.

Outputs:
  procripiq-logo-anim.svg  — SMIL-animated SVG (loops forever, ~20KB)
  frames/f_NNN.svg         — one static SVG per frame (for MP4/GIF render)

Timing is shared between the SMIL output and the frame evaluator so both
renders match.
"""
import re, math

MASTER = "procripiq-logo.svg"
DUR = 4.0                    # loop seconds
FPS = 30

# ----- pull static art + figure out of the master -----
svg = open(MASTER).read()
m = re.search(r'<path fill-rule="evenodd" transform="translate\(([-\d.]+) ([-\d.]+)\) scale\(([\d.]+)\)" d="([^"]+)"/?>', svg, re.S)
FTX, FTY, FS, FIG_D = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
# static = everything except that path
static_inner = svg.replace(m.group(0), "")
static_inner = static_inner[static_inner.find('>')+1:static_inner.rfind('</svg>')]

BAR_X = FTX + FS * 860.5     # traced tail bar center (src x~860)
BAR_TOP = -68.6 + 68.6 + 150 # = tail_top used in master build (BASE-31.7)
BAR_TOP = 150.0
GRIP = (BAR_X, 190.0)        # rotation pivot = where the hands hold
GROUND = 390.0

# static tail bar drawn under everything (exists before the grab)
BAR_RECT = f'<rect x="{BAR_X-7:.1f}" y="{BAR_TOP:.1f}" width="14" height="95" rx="7"/>'

# ---------------- timeline ----------------
RUN_T0, RUN_T1 = 0.10, 1.55
CRO_T1 = 1.68                # crouch ends
LEAP_T1 = 2.10               # catch moment
X0 = -170.0                  # off-screen start
XJ = BAR_X - 90              # jump-off point under the Q
GRAB = (BAR_X - 6, 318.0)    # runner origin at catch (hands reach bar)

def seg(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))

def runner_state(t):
    """(pose, x, y) — pose in run_a/run_b/crouch/leap/none"""
    if t < RUN_T0: return "none", X0, GROUND
    if t < RUN_T1:
        u = seg(t, RUN_T0, RUN_T1)
        x = X0 + (XJ - X0) * u
        # contact, down, contact-mirror, airborne-peak
        pose = ["stride", "pass", "stride2", "peak"][int(t / 0.13) % 4]
        return pose, x, GROUND
    if t < CRO_T1:
        return "crouch", XJ, GROUND
    if t < LEAP_T1:
        u = seg(t, CRO_T1, LEAP_T1)
        x = XJ + (GRAB[0] - XJ) * u
        y = GROUND + (GRAB[1] - GROUND) * u - 90 * math.sin(u * math.pi)  # arc
        return "leap", x, y
    return "none", GRAB[0], GRAB[1]

def hang_opacity(t):
    return 1.0 if t >= LEAP_T1 else 0.0

def hang_angle(t):
    """pendulum settle after the catch"""
    if t < LEAP_T1: return 0.0
    u = t - LEAP_T1
    return -7.0 * math.exp(-u / 0.55) * math.cos(u * 9.0)

# ---------------- poses (local: feet y=0, facing right) ----------------
def stick(parts, head=(0, -118), hr=11, w=7):
    d = " ".join("M" + " L".join(f"{x},{y}" for x, y in p) for p in parts)
    return (f'<circle cx="{head[0]}" cy="{head[1]}" r="{hr}"/>'
            f'<path d="{d}" fill="none" stroke="#fff" stroke-width="{w}"'
            f' stroke-linecap="round" stroke-linejoin="round"/>')

POSES = {
 # CONTACT: wide scissor — front leg extended landing toe-down, trail
 # leg extended back on push-off; strong lean, bent-elbow arm pump
 "stride": stick([
    [(8,-90),(24,-84),(34,-70)],      # front arm, elbow bent at chest
    [(8,-90),(-10,-86),(-30,-74)],    # back arm swinging behind
    [(8,-102),(4,-58)],
    [(4,-58),(32,-30),(52,-2)],       # front leg reaching, toe lands
    [(4,-58),(-18,-34),(-44,-20)],    # trail leg extended back
  ], head=(12,-118)),
 # DOWN: support leg loaded, trail knee drives forward and up
 "pass": stick([
    [(8,-88),(20,-78),(26,-64)],
    [(8,-88),(-12,-80),(-24,-70)],
    [(8,-98),(5,-56)],
    [(5,-56),(14,-32),(10,-2)],       # support leg bent, planted
    [(5,-56),(22,-44),(24,-16)],      # trail knee high, driving up
  ], head=(11,-114)),
 # CONTACT mirrored — left leg lands
 "stride2": stick([
    [(8,-90),(-24,-84),(-34,-70)],
    [(8,-90),(10,-86),(30,-74)],
    [(8,-102),(4,-58)],
    [(4,-58),(-32,-30),(-52,-2)],
    [(4,-58),(18,-34),(44,-20)],
  ], head=(12,-118)),
 # PEAK: highest — fully airborne, legs still split mid-scissor
 "peak": stick([
    [(9,-98),(26,-88),(36,-72)],
    [(9,-98),(-10,-90),(-26,-82)],
    [(9,-110),(5,-62)],
    [(5,-62),(26,-44),(38,-18)],      # front leg up, still ahead
    [(5,-62),(-20,-46),(-40,-32)],    # back leg still trailing
  ], head=(13,-126)),
 "crouch": stick([
    [(5,-70),(22,-60),(30,-48)], [(5,-70),(-14,-60),(-22,-52)],
    [(4,-82),(6,-50)], [(6,-50),(26,-34),(30,-10)], [(6,-50),(-14,-32),(-26,-8)],
  ], head=(4,-95)),
 "leap": stick([
    [(7,-90),(26,-110),(38,-128)], [(7,-90),(20,-108),(30,-126)],
    [(6,-98),(10,-62)], [(10,-62),(-8,-40),(-4,-16)], [(10,-62),(-16,-44),(-30,-24)],
  ], head=(6,-110)),
}

# ---------------- SMIL helpers ----------------
def window_anim(t0, t1):
    """opacity 1 during [t0,t1) of the loop"""
    return (f'<animate attributeName="opacity" values="0;0;1;1;0;0"'
            f' keyTimes="0;{t0/DUR:.4f};{t0/DUR+0.0001:.4f};{t1/DUR:.4f};'
            f'{t1/DUR+0.0001:.4f};1" dur="{DUR}s" repeatCount="indefinite"/>')

def pos_anim():
    """translate track sampled along the whole move"""
    keys, vals = [], []
    n = 26
    for i in range(n + 1):
        t = i / n * DUR
        _, x, y = runner_state(t)
        keys.append(i / n); vals.append(f"{x:.0f} {y:.0f}")
    return (f'<animateTransform attributeName="transform" type="translate"'
            f' values="{";".join(vals)}" keyTimes="{";".join(f"{k:.4f}" for k in keys)}"'
            f' dur="{DUR}s" repeatCount="indefinite"/>')

# ---------------- animated svg ----------------
kt = lambda t: f"{t/DUR:.4f}"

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
    <g>{window_anim(0.0, CRO_T1)}
      <g opacity="0"><animate attributeName="opacity" values="1;0;0;0"
        keyTimes="0;0.25;0.5;0.75" calcMode="discrete" dur="0.52s"
        repeatCount="indefinite"/>{POSES["stride"]}</g>
      <g opacity="0"><animate attributeName="opacity" values="0;1;0;1"
        keyTimes="0;0.25;0.5;0.75" calcMode="discrete" dur="0.52s"
        repeatCount="indefinite"/>{POSES["pass"]}</g>
      <g opacity="0"><animate attributeName="opacity" values="0;0;1;0"
        keyTimes="0;0.25;0.5;0.75" calcMode="discrete" dur="0.52s"
        repeatCount="indefinite"/>{POSES["stride2"]}</g>
      <g opacity="0"><animate attributeName="opacity" values="0;0;0;1"
        keyTimes="0;0.25;0.5;0.75" calcMode="discrete" dur="0.52s"
        repeatCount="indefinite"/>{POSES["peak"]}</g>
    </g>
    <g opacity="0">{window_anim(RUN_T1, CRO_T1)}{POSES["crouch"]}</g>
    <g opacity="0">{window_anim(CRO_T1, LEAP_T1)}{POSES["leap"]}</g>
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
    pose, x, y = runner_state(t)
    po = POSES.get(pose, "")
    hang_o = hang_opacity(t)
    ang = hang_angle(t)
    rot = f' rotate({ang:.2f} {GRIP[0]:.0f} {GRIP[1]:.0f})' if abs(ang) > 0.01 else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1719 400">
  <g fill="#fff">{static_inner}</g>
  <g fill="#fff">{BAR_RECT}</g>
  <g fill="#fff" transform="translate({x:.1f} {y:.1f})">{po}</g>
  <g fill="#fff" opacity="{hang_o}" transform="{rot.strip() or 'rotate(0)'}">
    <g transform="translate({FTX} {FTY}) scale({FS})"><path fill-rule="evenodd" d="{FIG_D}"/></g>
  </g>
</svg>'''

for i in range(N):
    open(f"frames/f_{i:03d}.svg", "w").write(frame_svg(i / FPS))
print(f"wrote anim svg + {N} frames; bar at x={BAR_X:.0f}")
