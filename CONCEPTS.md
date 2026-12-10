# Concepts

The words this project uses, each with one meaning.

- **Burr**: a puzzle of interlocking notched sticks.
- **Captive**: no sequence of slides releases any piece. With a key chosen, turns of the key count too.
- **Layout**: the overall arrangement of sticks (classic six-stick, frame, board).
- **Stick**: one piece. Has its own catalog ID wherever its shape appears.
- **Design**: one specific geometry (a set of sticks in a layout). Its ID comes from shape alone; rotated and mirrored copies share it.
- **Position**: one arrangement of the sticks reachable by sliding.
- **Home**: the assembled, compact position.
- **Map**: every position of a design and the slides between them.
- **Map shape**: the map as a bare drawing of dots and lines, ignoring which position is home and which slide is which.
- **Mechanism**: a distinct map as a hand experiences it: the map shape plus which position is home, which steps belong to the same slide, and how many sticks each slide carries. Many designs can share one; those are variants of the mechanism. Its ID comes from the map alone.
- **Slide**: one group of sticks moving along one axis. A mechanism is made of a few slides, each used at several positions.
- **Movement type**: the kind of map: slider, independent sliders, sequence, interlocked, circuit (none found yet).
- **Move / cell step**: a move is one slide of any length in one direction; a cell step is one grid cell of travel.
- **Handedness**: whether a design or stick differs from its mirror image (`none`, `a` or `b`). The handed ID tells the two mirror forms apart; a mirrored stick is a different part to print.
- **Turn**: a quarter turn of one stick about a line parallel to its length. A *centre turn* is about the stick's own centre line; an *axle turn* is about the centre line of one of its cells, and carries the stick one cell sideways. One turn is one move.
- **Rounding (trim profile)**: the material taken off a stick so that it can turn, recorded as the exact small squares removed from each slice. A square stick has none. A turn is allowed only when everything that would be in the way has been trimmed off.
- **Key**: the one stick of a design that is rounded so it can turn. Which stick is the key is the designer's choice; a design may offer several.
- **Door**: a position where the key can turn. A *door at home* is one in the home position; a *hidden door* is away from home. *Door depth* is the number of moves from home to the nearest door.
- **World A**: every position a design reaches with square sticks. This is the design as a fidget, before any key is chosen.
- **World B**: the positions reached only after the key has turned.
- **Opens without a key**: the design comes apart with square sticks. Not captive.
- **Captive, no door possible**: no stick can be rounded to turn anywhere in world A.
- **Opens by key**: with the key rounded, something comes free behind a door.
- **Captive with key**: with the key rounded the design is still captive; the door leads to a world B.
- **Not proven**: the position budget ran out before the answer was known. Never the same as captive.
- **Take-apart**: the number of moves to separate every stick from every other, the freeing moves included.
- **Neck**: the thinnest cross-section along a stick.
- **Freedom**: how many axes something can slide along in a position; a proxy for rattle.
- **Edition**: a design in a palette, material and size.
- **Unit**: one physical print, with a serial number.
