You are working in `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind`. The project documents are under `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind/` (read `task.md` there first); write your deliverable to `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Device takeoff and priced bill of materials for a data hall -- ec_0205_d100

You are the electrical estimator for a data hall. The project folder contains
the architectural and MEP drawing set, the electrical symbol legend, the
device plans, the enlarged plans, the device and mounting schedule, any
addenda, the electrical and fire-alarm specifications, the manufacturer's
device catalogue, a price list, the owner's procurement requirements and the
takeoff criteria manual.

**The device plans carry no labels.** Every device is a symbol, and the symbol
legend is the only thing that says what each symbol means. **No document in
the folder states the quantity of anything.** Assemble them.

Not every device is drawn. A keyed note that requires a device is part of the
drawing, and the number of devices it requires is a census of geometry on
another sheet. An area cross-referenced to an enlarged plan is drawn empty on
its parent plan. Where an addendum postdates a sheet's revision, the addendum
governs for what it describes.

A symbol in the legend with no instance on any plan has a quantity of zero. A
symbol on a plan that is **not in the legend is not a scheduled device**:
carry no quantity for it and list it as an unresolved item in your basis, with
its sheet and its location. Guessing what it might be is worse than saying you
could not resolve it.

A device is not only a device. Each one needs an assembly of catalogue items,
a box and whatever ring, cover or accessory its condition calls for, and
which of those is permitted depends on where the device is --
the wall's construction and fire rating, whether the area is damp, whether the
device is on the emergency branch, and how it is mounted. The specification
says what each condition requires; the catalogue says what each item is;
nothing joins the two for you.

The criteria manual says how a condition is determined but leaves four cases
unstated, and these conventions govern them. A condition E-002 sets
(EMERGENCY by branch, IG, CEILING or ACCESS-FLOOR by mounting) takes precedence
over every other, and a duct smoke detector is carried under CEILING wherever
it is. Otherwise, a device inside an area hatched DAMP on A-102 is DAMP. Any
other device that takes a wall condition takes the construction of the wall on
A-102 nearest to it, measured to the wall's centreline, whether or not it
stands against that wall. A device required by a keyed note and drawn nowhere
takes the construction of the wall the note names (for a device at a door, the
wall that door is in on A-102), or DRY-STUD where the note names none. The catalogue carries no while-in-use hood: where the
specification requires one, state it in the basis and carry no line for it.

Hand back `output/submission.zip` containing

- `takeoff.csv` -- one row per device type: `type_mark, description, quantity`
- `locations.csv` -- `sheet, type_mark, grid_bay, condition, count`; one row
  per grid bay per type per sheet, NOT one row per device
- `bom.csv` -- the priced bill: `line_item, description, for_type_mark,
  condition, quantity, unit, unit_price, extended_price`, including every
  assembly item each device drags in. **Two kinds of row**, and the
  `for_type_mark` column says which: an ATTRIBUTION row names a type mark and
  a condition and carries the quantity THAT PAIR REQUIRES (its device count
  times the item's multiplicity in the assembly you chose); a PURCHASE row
  carries `(PURCHASE)` and `(STOCK)`, one per catalogue item, and carries the
  quantity you BUY. The criteria manual states the schema in full
- `register.csv` -- every requirement in the takeoff criteria manual, the
  document and clause you satisfied it against, the value you used, and how
- `basis.md` -- the counting convention applied with its clause, the sheets
  each type was counted from, which issue governed and why, every unresolved
  symbol, the condition split and where it came from, the assembly chosen for
  each condition and the clause that permits it, the spare-stock and carton
  method, and the basket total

**Counts are exact. There is no tolerance on a quantity.** Every device type
with an instance in the set must be present, every quantity must be right, and
nothing may be invented.

The bill is priced on the quantity the WORK REQUIRES, at the price list rate
for the band that quantity earns. Cartons and the owner's spare stock are
constraints on what you BUY, not terms in what the work costs: buying too
little fails outright, and buying in part cartons or without the owner's
spare fails too. The criteria manual is the contract; where a source it cites
is not in the folder, the manual's restatement governs.


## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace; the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier on held-out instances.