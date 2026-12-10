# How the search works

This explains the maths behind Thicket's search in plain terms: what a design is, how the computer proves a
toy cannot come apart, how a turning key is checked, and how the search decides what to keep. File names
point at the code in `ml/thicket/`. Words in *italics* are defined in `CONCEPTS.md`.

The short version: a design is a way of sharing out the cells where sticks cross. For each design the
computer walks every arrangement the sticks can slide into and draws them as a map. From the map it can say,
exactly, whether the toy holds together. The search then tries a few hundred thousand designs out of about
10^27 and keeps the best one of each kind.

## 1. A design is a way of sharing out cells

Everything sits on a grid of small cubes (*cells*). A stick is 2 cells by 2 cells in cross-section. In the
nine-stick layout (`C9`) each stick is 8 cells long, and there are three sticks side by side along each of
the three directions, crossing in the middle.

Where two or three sticks cross, they want the same cells. A cell can only belong to one stick, so the design
has to decide: give the cell to one of the sticks that pass through it, or leave it empty. Those decisions
are the notches. A cell that only one stick passes through always belongs to that stick.

In `C9` there are 56 contested cells: 48 where two sticks cross and 8 where three do. A design is a list of
56 choices, called the *genome* in the code (`layouts.py`).

How many designs is that? Each two-stick cell has 3 options (stick A, stick B, empty) and each three-stick
cell has 4:

    3^48 x 4^8 = about 5 x 10^27

For the classic six-stick burr (`C6`, 32 contested cells) the same sum gives about 2 x 10^16. Most of these
are useless: a stick falls into two pieces, or is left with a neck too thin to print. A design is *sound*
when every stick is in one piece and no thinner than the layout allows.

## 2. A position, and what a push does

A *position* is where every stick is, measured against the first stick. Moving the whole toy across the
table is not a move, so stick 1 is always counted as standing still. In the code a position is a list of
offsets, one (x, y, z) per stick (`evaluator.py`).

A *step* is one stick pushed one cell along one of the six directions. If it would run into another stick,
that stick is carried along too, and so on. The group that moves is the smallest set of sticks that can move
together without overlapping anything. If the smallest set is every stick, nothing has moved relative to
anything else, so that push is not a step.

Five sticks moving left is the same change as the other four moving right. The code names each step by the
smaller side, so every step has one name.

## 3. The map

Start from *home* (the assembled toy). Find every step from there. Each one leads to a position. Find every
step from each of those. Keep going until no new position turns up. This is a breadth-first walk, and what it
produces is the *map*: positions as dots, steps as lines between them.

Three things make this work:

- Positions are exact. Sticks are whole cubes on a grid, so two positions are either the same or different;
  there is no rounding error.
- Steps are reversible. If a push leads from P to Q, the opposite push leads back. So the map is an ordinary
  graph, and "reachable from home" means the same from anywhere in it.
- The walk ends. Either the map closes (no new positions), or something comes free.

## 4. Proving a toy is captive

After every step the code asks: is there a flat plane, square to one of the three directions, with some
sticks entirely on one side and the rest entirely on the other? If so that group can be pulled straight off,
and the design *escapes*.

If the walk visits every reachable position and none of them has such a plane, the design is *captive*. This
is a proof, not a test: every arrangement the sticks can slide into has been looked at.

Two honest limits:

- **The budget.** The walk stops after a set number of positions (1,500 in most runs). If it stops early the
  answer is *not proven*, and the design is thrown away. It is never counted as captive.
- **The model.** Only straight slides along the grid are considered, plus the key's quarter turn (section
  6). A real toy has slack, and a real hand can tilt a stick. Captive means captive under these moves.

## 5. What is read off the map

Once the map exists, most measures are graph arithmetic (`mechanism.py`, `evaluator.py`):

- **Positions**: the number of dots.
- **Moves and cell steps**: a *cell step* is one cell of travel. A *move* is one slide of any length by the
  same sticks in the same direction, which is how a hand counts.
- **Longest route**: the greatest number of moves from home to any position by the shortest way.
- **Loops**: lines minus dots plus one is the number of independent loops in a connected graph. Most loops
  are dull (two slides that can be done in either order make a square). The code removes triangles and
  squares and counts what is left; a loop of whole moves that survives is a true *circuit*.
- **Independence**: positions divided by the number there would be if every slide were free whatever the
  others did. 1.0 means the slides ignore one another; a small number means they block one another, which is
  what makes a sequence.
- **Movement type**: slider, independent sliders, sequence, interlocked.

## 6. The turning key

A square stick cannot turn in its slot: its corners swing outside it. Seen end-on, a 2 x 2 stick's corners
are 1.41 cells from the centre line, and the slot only allows 1. So one stick, the *key*, is partly rounded.

The check is done exactly (`turns.py`, `twist.py`):

- Each cell of the stick's cross-section is cut into 12 x 12 small squares (*samples*).
- For a quarter turn, the code works out which cells each sample sweeps through, by tracing the arcs its
  corners follow and where those arcs cross the grid lines.
- A sample *needs trimming* if its sweep passes through a cell another stick occupies.
- The key's rounding (its *trim profile*) is the set of samples taken off. A turn is allowed only when every
  sample that needs trimming has been taken off, and the place the stick ends up is free.

Only samples outside the stick's turning circle may be trimmed. That is rounding. Cutting into the body is
not allowed.

A position now also records how many quarter turns each stick has made (0 to 3), and a turn is one more kind
of step in the map.

**Fitting the key.** Rounding a whole stick makes it look like a peg and lets it turn in many places. So the
search finds the place farthest from home where a fully round key could turn, notes which slices along the
stick that turn actually needs, and rounds only those. Ends left square score higher. The count of rounded
faces that can be seen from outside the closed toy (`round_showing`) is found by flooding the empty space
around the toy and seeing which rounded faces it touches. Zero means the closed toy shows only square sticks.

## 7. Doors and worlds

A *door* is a position where the key can turn. A door away from home is *hidden*; its *depth* is the number
of moves to the nearest one.

Take the full map, with slides and turns, and rub out the turns. It falls into separate pieces. Each piece is
a *world*: a set of positions joined by sliding alone. Turns are the only way between worlds. The home world
is world A.

Worlds are counted in the order a walk from home enters them, and each is credited only with arrangements of
the sticks that no earlier world had. A later world counts only if it adds at least five.

What the turn does is one of four outcomes:

- **opens**: with the key turned, something can come free.
- **second**: the toy stays captive and the turn reaches arrangements sliding never does.
- **lock**: nothing new, but there is a turned position from which nothing can slide.
- **turns**: the key turns and nothing else changes.

## 8. The route by hand

The map knows every route, but a person holds one or two sticks at a time. The *carry* of a step is how many
sticks move, counted on the smaller side. The code looks for the shortest way from home to a door using
carry 1 only (one stick at a time). If there is none it allows carry 2, and so on. The result is the *route
by hand*, written as a list of pushes.

The route is also checked for things that make it memorable: equal runs along each direction, a phrase of
pushes that repeats (a *refrain*), or a route that reads the same backwards.

## 9. More than one key

For a toy whose first key does not open it, the search tries rounding a second stick the same fitted way
(square ends, nothing round showing). The second key is kept only if it earns its place:

- the toy now opens, and stays shut if either key is left square; or
- the toy stays captive and gains a world with something new.

It also records whether the second key can turn only after the first has. Up to four keys are tried. So far
no design has been found where a third key earns its place.

## 10. Telling designs apart

Turn a toy over and it is the same toy. A cube has 48 symmetries: 24 ways to rotate it and the same 24 seen
in a mirror. To give a design a name that does not depend on how it is held, the code makes all 48 copies,
writes each as a sorted list of cells, and keeps the list that sorts first. That is the *canonical form*. A
hash of it is the design's ID (`identity.py`). Using only the 24 rotations gives a second ID that tells a
left-handed toy from its mirror image.

The same is done for single sticks, which is what lets the catalogue say "these two toys share seven
sticks". A stick also gets a readable *spelling*: one character per slice saying which of its four cubes are
present, such as `FFF13FFF`.

Maps get IDs too. Two different designs can move in exactly the same way. To spot that, the map is reduced
to a canonical form of the graph (`canonical_graph.py`): dots are sorted into classes by what their
neighbours look like, again and again until nothing changes, with a search to break any ties left over.

## 11. The search

10^27 designs cannot all be walked. The search is a *best of each kind* search, known in the literature as
quality-diversity or MAP-Elites (`search.py`, `ml/scripts/run_search.py`).

- **Niches.** Every captive design is sorted into a pigeonhole by what kind of toy it is: movement type,
  map size (by doubling: 1, 2 to 4, 5 to 8, ...), what the key does, how many doors, how deep, whether the
  key's ends are square, whether anything round shows, how many sticks a push carries, how many worlds, how
  many keys, and so on.
- **The archive** keeps one design per niche: the highest-scoring one seen.
- **New designs** come from old ones. Pick a design from the archive at random, change one to three of its
  56 choices, and keep the change if the sticks are still sound. Sometimes a whole stick is copied onto
  another (so the toy needs fewer different shapes), or onto its mirror place. About 3 times in 100 a fresh
  random design is tried.
- **Measure and file.** Walk the new design's map. If it is captive, work out its niche and score. If the
  niche is empty or the new design scores at least as well, it takes the place.

Keeping the best of each kind, and not just the best overall, is what stops the search from producing a
thousand copies of one toy. A dull design in a rare niche stays in the archive, and one of its children may
turn out to be the interesting one.

Runs use several worker processes, each searching on its own for five minutes from the shared archive, then
folding its finds back in. A run can be seeded from earlier results; each seed is measured again first.

**The score is a guess.** It is a hand-written sum: longer routes, longer strokes and more sticks taking
part are good; rattle is bad; a hidden door, a deep one, square key ends, nothing round showing, a route one
stick at a time, extra worlds and extra keys all add. The weights were chosen by judgement, not fitted to
people's ratings of printed toys. Treat the ranking inside a niche as a suggestion.

## 12. What is proven and what is not

- **Proven, within the model:** a design reported captive is captive; its position count, worlds, door depth
  and shortest routes are exact.
- **Not proven:** anything of the form "no design does X". A three-hour run tries about 220,000 designs.
  Against 5 x 10^27 that is nothing. "No toy with a third key was found" means the search did not find one.
- **Not modelled:** tilting a stick, moves at an angle, slack between printed parts, and friction. A printed
  toy can do things the map does not show, and the other way round.

For comparison, Bill Cutler's computer analysis of the six-piece burr, finished in 1990, was exhaustive: about
35.66 billion assemblies, every one examined. That is why its counts are facts about the puzzle. Thicket's
counts are facts about what one search happened to find.

## 13. Running it

    python -m venv ml/.venv
    ml/.venv/bin/pip install -r ml/requirements.txt
    ml/.venv/bin/python ml/scripts/run_search.py ml/configs/search_c9_sym5.yaml --hours 0.05 --workers 2

On Windows the interpreter is `ml\.venv\Scripts\python.exe`. A config names the layout, the hours, the number
of workers, the position budget and any results to start from. The archive is written every round to
`ml/artifacts/search/<run name>/archive.json`, and a run can be stopped and started again. The tests
(`ml/.venv/bin/python -m pytest ml/tests`) check the evaluator against known puzzles.
