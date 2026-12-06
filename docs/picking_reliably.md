# Picking reliably

Three habits that make a pick-and-place program miss less: plan with `loc.plan` instead of
a fixed-angle solver, locate each part once, and check the reach before the arm moves. The
last section checks the offset from the wrist to the part of the hand that closes, which
decides how far every grasp is off when it is wrong.

You keep your own detector. Everything here starts from the box it draws and the camera's
3-D points, the same two things you give `r.locate`
([Where a detected part is](guide.md#where-a-detected-part-is-rlocate)).

## 1. Locate once per pick, not once per frame

`r.locate(box, cloud)` takes about 2 ms on a full camera picture. Calling it for every part on every
frame runs in the same Python as your detector, so each frame waits for it and the picture lags
behind the table. Show the numbers next to a box if you like (they come from the box and the cloud
without `r.locate`), and call `r.locate` only for the part you have decided to pick, once its
verdict has held for a few frames:

```python
def locate_for_pick(r, box, cloud):
    """The one place r.locate is called: right before a pick."""
    loc = r.locate(box, cloud)
    if loc is None:                     # fewer than 5 depth points in the middle of the box
        print("too few depth points on that part: move it into the light or tighten the box")
    return loc
```

The position it gives stays right while the robot stands still. If the robot has swayed or you
waited a while, pass `q_now` to `loc.plan` (below) and it uses where the part is on the floor, not
where the pelvis was.

## 2. Plan the reach: `loc.plan`

A solver that fixes the hand's angle and solves only for position refuses spots the arm can
reach with the hand turned a little. `loc.plan` chooses the hand's angle for you, inside the arm's
limits. For a side grab with the left hand:

```python
from g1lab.reach import Unreachable

IN = 0.0254
loc = locate_for_pick(r, box, cloud)
q_now = r.state.joints().q
try:
    plan = loc.plan("left", approach="side", point="palm", q_now=q_now)   # moves nothing
except Unreachable as why:
    short = "" if why.short_m is None else f"{why.short_m / IN:.1f} in short: "
    print("skipping this part:", short, why)
else:
    with r.control() as c:
        c.hands.open("left")
        c.arms.move_to(left=plan.pre, duration=3.0)      # the palm 2 in back from the part
        c.arms.move_to(left=plan.grasp, duration=2.0)    # the palm's inner center on its near face
        c.hands.close("left", amount=0.6)
```

- `approach="side"` is a side grab; `"top"` comes down on the part. Leave `approach` out and `loc.plan`
  tries a top grab, then slanted ones, then the side.
- `point="palm"` puts the inside center of the palm on the part's near face, not its middle.
  `point="grasp"` puts the grasp center on the part's middle ([the difference](guide.md#can-the-hand-reach-it-locreach)).
- `plan.pre` and `plan.grasp` are seven arm angles each, ready for `c.arms.move_to`.
- The plan checks the arm's reach and joint stops only, not the table, a bin wall or the path the hand
  takes. Keep a margin from the table's edge, and look at the pre-grasp before you go in.

The example `examples/locate_grasp.py` is this with a pause at the pre-grasp.

## 3. Check the reach before you move

Both calls work on a located part and never move anything:

```python
reach = loc.reach("left", approach="side", point="palm")
if not reach:
    print(f"left hand cannot reach it: {reach.why}")
    other = loc.reach("right", approach="side", point="palm")
    print("right hand:", "yes" if other else f"no: {other.why}")
```

`reach.short_m` is how many meters the hand falls short, when the solver can say. If neither hand
reaches, the part is outside the zone below: slide it nearer, or stand the robot closer to the table.

## Where the hands reach

![Top view of where each hand reaches at table height, side grab and top grab](img/picking_reach_zones.svg)

Each square is 1 in. A square is coloured where `loc.plan(side, approach, point="palm")` found a
plan for a 2.5 in cube whose middle is 2 in below the pelvis, the waist held straight.

- **Side grab:** each hand reaches up to 12 in ahead of the pelvis (11 in straight ahead of it),
  from 7 in past the middle to 14 in out on its own side. Nothing at 13 in or more.
- **Top grab:** up to 13 in ahead (12 in straight ahead), from 7 in past the middle to 18 in out on
  its own side.
- The hands are mirror images. Between 7 in left and 7 in right either hand works; farther out
  only the hand on that side does.
- The zone narrows toward the front. Spots at the edge of the colour need the arm nearly straight: keep
  the parts a few inches inside it.

How to read it for your table: put the parts where the colours are, and put each bin so the hand's
path between the part and the bin stays inside the zone too (the drawing does not check the path).

## 4. If you keep your own solver: check the hand offset

Your program turns "the part is here" into "the wrist goes there" with a number: the vector from the
wrist (the `wrist_yaw` link) to the point of the hand that closes on the part. If that number is
1.9 in short, every grasp lands 1.9 in off, on every part. Measure it instead of guessing:

1. Hold a small marker in the hand where it grips: a tag, or a part of the size you pick.
2. With the arm in 3 or more different poses (move the arm about; if you compare in the pelvis frame,
   keep the hand at the one angle your program uses), draw a box around the marker and call
   `r.sight_hand`.
3. Compare with your number:

```python
import g1lab

looks = []
for box in boxes:                      # one per arm pose: the marker's box on the camera picture
    # (move the arm to the next pose first)
    looks.append(r.sight_hand(box, cloud, side="left"))
g1lab.save_sightings("left_hand.json", looks)

mine = (0.071, -0.061, -0.043)         # meters from the wrist: forward, left, up, as in your program
print(g1lab.hand_offset_check(looks, offset=mine, frame="pelvis"))
```

It prints something like this (this one is from made-up looks of a hand whose point is 1.9 in
farther forward than the offset given):

```
left hand, 6 sightings; offset from the wrist (forward, left, up):
  measured: (+4.65, -2.40, -1.68) in = (0.118, -0.061, -0.043) m, scatter 0.67, 1.11, 0.76 in
  yours:    (+2.80, -2.40, -1.69) in = (0.071, -0.061, -0.043) m
  the hand point is really 1.9 in more forward than your offset puts it.
  use: (0.118, -0.061, -0.043)
```

- The numbers come from where the camera saw the marker and the joints at that moment, so the
  marker's box and depth set the accuracy: `r.locate` reads parts on the table to within about 0.3 in,
  so expect about that.
  "careful" at the bottom means the looks disagree by over half an inch or there are fewer than 3.
- `frame="pelvis"` (default) is for a program that holds the hand at one angle and computes
  `wrist = part - offset`. `frame="wrist"` is the offset in the wrist link's own axes (x along the
  fingers), which does not depend on the arm's pose.
- A tag on the back of the palm is not at the grasp point: pass `marker_to_hand=(x, y, z)`, the way
  from the tag to the grasp point in the wrist link's axes, in meters.
- `result.wrist_for(part_xyz)` gives the wrist position that puts the measured hand point on a part.
- Looks saved in a file can be checked later with no robot:
  `python examples/hand_offset_check.py left_hand.json --offset 0.071 -0.061 -0.043`.
  `--record left_hand.json` takes the looks on the robot (it moves nothing).

`hand_offset_check` and `r.sight_hand` are not yet checked on the robot; the arithmetic is tested
against made-up sightings with a known offset.
