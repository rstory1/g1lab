#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 The University of Iowa, Department of Mechanical Engineering
# SPDX-License-Identifier: Apache-2.0

"""Find a part from a box, plan a palm reach to it, and reach: pre-grasp, then in, close the hand, let go.
THIS MOVES THE ARM. Try it in the simulator first (--xyz, below), then on the robot with the gantry
and your spotter ready. Not yet checked on the robot.

    python3 locate_grasp.py --dry-run                  # drag a box, print the plan, move nothing
    python3 locate_grasp.py --box 300 200 360 260      # robot: locate the part in that box and reach
    python3 locate_grasp.py --xyz 12 4 -2              # the lab simulator (it has no depth camera): the
                                                       # part's middle in inches from the pelvis (forward, left, up)

The default is the left hand with a side grab (--side, --approach change them). It stops and waits for
Enter at two places so you can look: at the pre-grasp (the palm should line up with the part, about
2 in back from its near face for a side grab, 4 in for the others) and with the part in the hand. Ctrl-C at any point sends the arms home.
It refuses to start when the part is out of the hand's reach. The reach is checked on the arm only, not
the table or the hand's path: keep clear of the table edge.
"""

import argparse
import os
import sys
import time

try:
    import g1lab
except ImportError:                     # run from the repo, not installed
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    import g1lab
from g1lab.reach import Unreachable
from locate_basic import FROM, IN, draw_box, inches


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=g1lab.names.LAB_HOST, help="the robot computer (default: G1LAB_HOST, else the lab workstation)")
    ap.add_argument("--port", type=int, default=5600)
    ap.add_argument("--box", type=float, nargs=4, metavar=("X1", "Y1", "X2", "Y2"),
                    help="the part's box on the 640 x 480 camera picture, pixels; without it, drag one")
    ap.add_argument("--xyz", type=float, nargs=3, metavar=("X", "Y", "Z"),
                    help="skip the camera: the part's middle in inches from the pelvis (forward, left, up)")
    ap.add_argument("--side", choices=("left", "right"), default="left", help="which hand")
    ap.add_argument("--approach", choices=tuple(FROM), default="side", help="which way the palm faces")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and move nothing")
    a = ap.parse_args()

    r = g1lab.connect(a.host, port=a.port)
    try:
        if a.xyz:                       # given in the pelvis frame: used as is
            mid = tuple(v * IN for v in a.xyz)
            waist = tuple(float(v) for v in r.state.joints().q[12:15])
            loc = g1lab.Located(xyz=mid, xyz_center=mid, xyz_err=0.0, size=(0.04, 0.04), yaw=None,
                                range_m=0.0, n=0, xyz_cam=mid, waist=waist)
        else:
            print("starting the zed service (a few seconds, up to a minute the first time)...")
            r.services.start("zed", wait=60)
            box = tuple(a.box) if a.box else draw_box(r)
            loc = r.locate(box)
            if loc is None:
                sys.exit("too few depth points on that box: make it tighter around the part, or check it is lit")
        q_now = r.state.joints().q
        print(f"part middle: {inches(loc.xyz_center)} from the pelvis (forward, left, up)")
        try:
            plan = loc.plan(a.side, approach=a.approach, point="palm", q_now=q_now)
        except Unreachable as exc:
            short = "" if exc.short_m is None else f"{exc.short_m / IN:.1f} in short: "
            sys.exit(f"not starting, the {a.side} hand cannot reach it ({short}{exc}). "
                     "Move the part closer (the palm reaches about 12 in ahead at table height) or try another --approach")
        print(f"plan: {a.side} palm {FROM.get(plan.approach_name, plan.approach_name)}; "
              f"it stops {plan.standoff_m / IN:.1f} in short of the part's middle, at its near face")
        print("pre-grasp:", plan.pre.round(2))
        print("grasp:    ", plan.grasp.round(2))
        if a.dry_run:
            print("dry run: nothing moved")
            return

        with r.control() as c:
            try:
                c.hands.open(a.side)
                c.arms.move_to(**{a.side: plan.pre}, duration=3.0)
                back = 2 if plan.approach_name == "side" else 4
                input(f"At the pre-grasp. Check the palm lines up with the part, about {back} in back from it. "
                      "Enter to reach in, Ctrl-C to stop and go home: ")
                c.arms.move_to(**{a.side: plan.grasp}, duration=2.0)
                c.hands.close(a.side, amount=0.6)          # gently: a part of this size, not a fist
                time.sleep(1.0)
                input("Closed on the part. Enter to let go: ")
                c.hands.open(a.side)
                time.sleep(1.0)
                c.arms.move_to(**{a.side: plan.pre}, duration=2.0)
            finally:
                c.hands.open(a.side)
                c.arms.home()
        print("done: arms home")
    finally:
        r.close()


if __name__ == "__main__":
    main()
