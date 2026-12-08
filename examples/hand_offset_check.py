#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 The University of Iowa, Department of Mechanical Engineering
# SPDX-License-Identifier: Apache-2.0

"""Check the offset your pick program uses from the wrist to the point of the hand that closes on the
part. Two steps; neither moves the robot.

    python3 hand_offset_check.py --record left_hand.json --side left
        Robot on. Hold a small marker (a tag, or a part) in the hand where it grips. Put the arm in a pose
        (with your own program), drag a box around the marker, Enter; repeat in 3 or more different poses
        (turn the hand and move it about), then type q. The looks are saved to the file.

    python3 hand_offset_check.py left_hand.json --offset 0.071 -0.061 -0.043
        No robot needed. Compares the file's looks with your offset (meters, from the wrist to the hand
        point, forward / left / up) and prints what to use instead.
        --frame wrist: your offset is in the wrist link's own axes (x along the fingers), not the pelvis's.
        --marker-to-hand X Y Z: the marker is not on the grasp point; the way from it to the grasp point,
        in the wrist link's axes, meters.

Hold the hand at the one angle your program uses when you compare in the pelvis frame (move the arm about,
do not turn the hand), or the numbers scatter; the wrist-frame answer does not care.
"""

import argparse
import os
import sys

try:
    import g1lab
except ImportError:                     # run from the repo, not installed
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    import g1lab
from locate_basic import draw_box


def record(a):
    r = g1lab.connect(a.host, port=a.port)
    looks = []
    try:
        print("starting the zed service (a few seconds, up to a minute the first time)...")
        r.services.start("zed", wait=60)
        while True:
            if input(f"{len(looks)} looks so far. Arm in a new pose, marker in view. Enter to look, q to finish: "
                     ).strip().lower() == "q":
                break
            try:
                looks.append(r.sight_hand(draw_box(r), side=a.side))
            except g1lab.NoData as exc:
                print(exc)
    finally:
        r.close()
    if looks:
        g1lab.save_sightings(a.file, looks)
        print(f"saved {len(looks)} looks to {a.file}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", nargs="?", help="the looks to check (the file --record wrote)")
    ap.add_argument("--record", metavar="FILE", help="take looks on the robot and save them to FILE")
    ap.add_argument("--side", choices=("left", "right"), default="left", help="which hand --record looks at")
    ap.add_argument("--offset", type=float, nargs=3, metavar=("X", "Y", "Z"), help="your offset, meters")
    ap.add_argument("--frame", choices=("pelvis", "wrist"), default="pelvis", help="the axes of your offset")
    ap.add_argument("--marker-to-hand", type=float, nargs=3, metavar=("X", "Y", "Z"), default=(0.0, 0.0, 0.0))
    ap.add_argument("--host", default=g1lab.names.LAB_HOST, help="the robot computer (default: G1LAB_HOST, else the lab workstation)")
    ap.add_argument("--port", type=int, default=5600)
    a = ap.parse_args()
    if a.record:
        a.file = a.record
        return record(a)
    if not a.file:
        ap.error("give the file of looks to check, or --record FILE")
    print(g1lab.hand_offset_check(a.file, offset=a.offset, frame=a.frame, marker_to_hand=a.marker_to_hand))


if __name__ == "__main__":
    main()
