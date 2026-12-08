#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 The University of Iowa, Department of Mechanical Engineering
# SPDX-License-Identifier: Apache-2.0

"""Where a part on the table is, in the robot's own frame (r.locate on a box you draw), and
whether a hand can reach it (loc.reach: the arm only, not the table or the hand's path).
Real robot only (it needs the robot on); the robot does not move.

    python3 locate_basic.py                       # drag a box around the part, then Enter
    python3 locate_basic.py --box 300 200 360 260 # or give the box in pixels (x1 y1 x2 y2)
    python3 locate_basic.py --side left --approach side   # ask about one hand and one grasp
    python3 locate_basic.py --side left --approach side --point palm   # also plan the palm on the part

Drawing the box needs OpenCV and a screen; without them, use --box (pixels on the 640 x 480
camera picture). In your own program the box comes from your detector instead: pass its box
(or a Roboflow prediction) to r.locate the same way.

With --point palm it also plans the reach (loc.plan) for the palm's inner center: which grasp, and how far
back from the part's near face the palm stops. It only prints; locate_grasp.py moves the arm.
"""

import argparse
import os
import sys

try:
    import g1lab
except ImportError:                     # run from the repo, not installed
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    import g1lab

IN = 0.0254
FROM = {"top": "from the top", "diag_fwd": "at a slant from the front",
        "diag_left": "at a slant from the left", "side": "from the side"}   # the approaches tried


def draw_box(r):
    """Let the user drag a box on the camera picture; (x1, y1, x2, y2) pixels."""
    try:
        import cv2
    except ImportError:
        sys.exit("drawing a box needs OpenCV (pip install opencv-python); or give one with --box")
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        sys.exit("no screen to draw on: give the box with --box x1 y1 x2 y2")
    _, rgb = r.camera.read()
    x, y, w, h = cv2.selectROI("drag a box around the part, then Enter", rgb[:, :, ::-1], showCrosshair=False)
    cv2.destroyAllWindows()
    if w == 0 or h == 0:
        sys.exit("no box drawn")
    return (x, y, x + w, y + h)


def inches(v):
    return "(" + ", ".join(f"{c / IN:5.1f}" for c in v) + ") in"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=g1lab.names.LAB_HOST, help="the robot computer (default: G1LAB_HOST, else the lab workstation)")
    ap.add_argument("--port", type=int, default=5600)
    ap.add_argument("--box", type=float, nargs=4, metavar=("X1", "Y1", "X2", "Y2"),
                    help="the part's box on the 640 x 480 camera picture, pixels")
    ap.add_argument("--side", choices=("right", "left"), default="right", help="which hand to check")
    ap.add_argument("--approach", choices=tuple(FROM), default=None,
                    help="which way the palm faces at the grasp; default: any of them")
    ap.add_argument("--point", choices=("grasp", "palm"), default="grasp",
                    help="the hand point to ask about: the grasp center, or the palm's inner center (also plans the reach)")
    a = ap.parse_args()

    r = g1lab.connect(a.host, port=a.port)
    try:
        print("starting the zed service (a few seconds, up to a minute the first time)...")
        r.services.start("zed", wait=60)          # the depth image r.locate reads
        box = tuple(a.box) if a.box else draw_box(r)
        loc = r.locate(box)                       # no cloud: uses the robot's own depth image
        if loc is None:
            print("too few depth points on that box: make it tighter around the part, or check the part is lit")
            return
        x, y, z = loc.xyz_center
        print(f"part middle: x {x:.3f}  y {y:.3f}  z {z:.3f} m   = {inches(loc.xyz_center)}")
        print("              (x forward, y left, z up, from the robot's pelvis: the frame c.arms.move_to uses)")
        if loc.xyz_center_feet is not None:
            print(f"from the feet: {inches(loc.xyz_center_feet)}   (stays put when the pelvis sways)")
        print(f"near face:    {inches(loc.xyz)}, may be off by {loc.xyz_err / IN:.1f} in")
        print(f"size:         {loc.size[0] / IN:.1f} x {loc.size[1] / IN:.1f} in (approximate)")
        if loc.yaw is not None:
            print(f"long axis:    {loc.yaw * 57.2958:.0f} deg from straight ahead")
        print(f"from camera:  {loc.range_m / IN:.0f} in, {loc.n} points")
        reach = loc.reach(a.side, approach=a.approach, point=a.point)   # with the waist where it was
        hand = f"{a.side} hand:".ljust(13)
        if reach:
            print(f"{hand} can reach it, {FROM.get(reach.approach, reach.approach)}")
        else:
            short = "" if reach.short_m is None else f"{reach.short_m / IN:.1f} in short; "
            print(f"{hand} out of reach ({short}{reach.why})")
        if a.point == "palm":
            from g1lab.reach import Unreachable
            try:
                plan = loc.plan(a.side, approach=a.approach, point="palm", q_now=r.state.joints().q)
                print(f"plan:         palm {FROM.get(plan.approach_name, plan.approach_name)}, "
                      f"stops {plan.standoff_m / IN:.1f} in short of the part's middle")
            except Unreachable as exc:
                short = "" if exc.short_m is None else f"{exc.short_m / IN:.1f} in short: "
                print(f"plan:         none ({short}{exc})")
    finally:
        r.close()


if __name__ == "__main__":
    main()
