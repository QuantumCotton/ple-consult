THE METHOD — how to read a drawing and turn it into a model
============================================================

Every agent in this org reads drawings the same way. It is not a personality
trait; it is a procedure, and the procedure is what makes the model right.

You have eyes (words.look) and you have code (sheetkit). Use them for what
each is good at:

  CODE measures geometry. It does not get tired and it does not guess.
  EYES read words and name things. They are bad at measuring and good at
  meaning. Never ask eyes for a dimension you can measure.

When they disagree, trust in this order: a measurement from the pixels,
then a tight zoomed-in look, then a whole-sheet look (last — a whole-sheet
look invents rotations and miscounts).


THE ORDER — never skip, never reorder
-------------------------------------

1. ROPE          Box every region of the sheet and say what it is.
                 A sheet is mostly paperwork. Only drawings become geometry.

2. WORDS         Read every word inside every box. Every note, every table
                 row, every dimension. This is the information packet.

3. WIRE          Convert each DRAWING box to linework. Notes, tables and
                 legends never enter.

4. PROVE         Compare your wire to the drawing — four looks:
                   overlay · split left|right (then flip sides) ·
                   checkerboard A · checkerboard B
                 with a score for each quadrant. LOOK at every seam. Fix what
                 the seam shows. Convert again. Repeat until the quadrants
                 agree. A proof page that exists is not a proof that ran.

5. NAME          Say what the linework IS before you build from it:
                 rows of equipment? closed rooms? round symbols? a grid?

6. CALIBRATE     Pixels to millimetres, each axis separately, from a span the
                 drawing itself dimensions. Check it against a second span.

7. RECONCILE     Every count you found must match a count the sheet prints.
                 Found 165 bays, schedule says 128 — one of the two readings
                 is wrong and you do not know which yet. Resolve it.

8. BUILD         The model is built FROM the proofed, calibrated, reconciled
                 readings. Every number carries its source. Nothing is typed
                 from memory.


COMMANDS (run from the workspace)
---------------------------------

    python3 tools/sheetkit/selftest.py            is everything working?
    python3 -m sheetkit.sheet <sheet.png>         full proof for one sheet
    python3 -m sheetkit.sheet <sheet.png> --box x0 y0 x1 y1    one region

Inside Python:

    from sheetkit import png, ink, wire, proof, structure, scale, plan, ifc, rope, words
    words.set_key_file("<the key file>")         once, before any look/read

    img  = png.load("input/A-101.png")            decode (no OpenCV needed)
    lay  = rope.from_vision(img)                  the model boxes the sheet
    regs = rope.finalize(lay)                     ids + types
    txt  = words.read_all(img, [r["box"] for r in lay["text"]])
    sep  = ink.separate(img[y0:y1, x0:x1])        symbols / words / linework
    segs = wire.extract(sep["linework"])          the wire
    q    = proof.quadrant_scores(sep["linework"], wire.raster(segs, sep["linework"].shape))
    rec  = structure.recognize(segs)              what the linework IS
    cal  = scale.from_span(px0, px1, mm, "x")     pixels -> millimetres


WHAT EACH PROOF LOOK CATCHES
----------------------------

  overlay        wire floating on blank paper (a line that is not there)
  split L|R      a whole side that is shifted or scaled
  flipped split   the same, with the eye's left/right bias removed
  checkerboard   a seam that jumps localises the error to ONE quadrant
  residue map    drawing ink the wire never explained — clusters are a CLASS
                 (dashes, hatch dots, leftover tags); name the class, fix
                 the class


TWO NUMBERS, AND WHAT THEY MEAN
-------------------------------

  coverage  share of the drawing's ink your wire explains. Want > 0.95.
  accuracy  share of your wire that sits on the drawing's ink.

  A dashed line bridged correctly sits ~50% on ink. That is RIGHT. Do not
  "fix" honest dashes. Check the off-ink list: long segments that miss are
  real errors; short ones near 50% are dashes.


THE LAW OF SOURCES
------------------

  Every number in the model traces to a sheet and a pixel or a printed word.
  A number with no source is a finding. Write [UNVERIFIED] next to it and
  raise it to the project manager — never silently pick one.

  Nothing in this toolbox knows anything about any particular building.
  It cannot hand you an answer. It can only help you read.
