# WAKE-UP PIN v5 — THE $400,000 DIGITAL TWIN (Nov 13, 2026 — REVAMP CHARTERED)
> Fresh session: read this ENTIRE file first, announce "fresh session," then follow the RESUME PROTOCOL at the bottom. Skills to load immediately: ple-400k-exam, image-to-plan, drawing-recreation-proofs, drawing-to-wire, flash-vision.

## THE DIGITAL TWIN v2.0 (Ontology Rev I — chartered by Chris, Nov 13 evening)
The project is now the **$400,000 Digital Twin** — v2.0, the new first version. **READ `handoff/DIGITAL-TWIN-CHARTER.md` FIRST.** The org above the work:
- **THE PROJECT MANAGER** (JEFFE — named by Chris) — decomposes ANY plan set into TRADE DOCUMENTS · owns the conversion-to-100 (§2 engine + s01-master scoreboard) · verifies final assembly before submit.
- **SLIM / FOUNDATION** — consumes ALL wire + text + docs, lays the base, builds the 3D model, overlay-verifies accuracy.
- **TRADES** — one at a time, structure-first order (rebar → framing → MEP → finishes); each gets a trade doc from the PM, adds their layer, overlay-verifies their addition.
- **CRYSTAL** — independent clash + accuracy gate; sees all docs + all Q&A; regression-diffs between trades (nothing moves, only grows); NO trade proceeds past Crystal without a pass. Gates machine-fast, judgment on escalation.
- **THE FORGE** — character-creator/resourcer: forges trade characters from Jeffe's docs + stages them in his order.
- **FINAL GATE** — synthetic 3D model with toggleable per-trade layers → full re-overlay (2D + 3D vertical/horizontal) → clearance-aware clash pass → PM verifies → model loads → submit.
The v1 engine (below, STEP 01) is PRESERVED UNTOUCHED — the revamp changed the org, never the method. AEG's 56 seats remain the bench trades and checkers draw from.

## SOURCE OF TRUTH = GITHUB (Nov 12, Chris's continuity law)
PRIVATE repo: https://github.com/QuantumCotton/exam400k (account QuantumCotton; deploy key `atlas-exam400k` = read-write).
- Rig = primary: work in the tree → `git add -A` → commit → push after every work session.
- Atlas: PULL FIRST on every wake-up (`cd /root/exam400k && git pull`); commits + pushes as acting Captain when rig is down or holds the fresher tree.
- Secrets NEVER enter git: `.env` (HF_TOKEN) + `run.env` (model key) are gitignored ON PURPOSE — local files only on each box.
- The OFFICIAL challenge (what Chris calls "the actual GitHub repo"): competition = https://ple-bench.com (entry = a GitHub commit carrying harness + artifacts over the 29 dev tasks). Dev tasks = gated HF dataset `google/physical-engineerings-last-exam` (huggingface.co/datasets/google/physical-engineerings-last-exam). Our `ple/` dir IS the official kit. Download: `ple/download_dev.py` (rig) / `avsc/download_dev_atlas.py` (Atlas, resume-safe, HF_TOKEN from exam400k/.env). **STATUS: 29/29 tasks DOWNLOADED on Atlas (33,411 files, 655MB) — the whole practice set is local.**

## THE PROJECT
This works Google's PLE: Physical-Engineering's Last Exam, $400K Kaggle. 85 professional engineering tasks (29 public dev / 56 hidden), 6h each, graded 0-1 in isolated containers. We compete by building the HARNESS (a company of agents), not the engineering. Record to beat: 0.551. Our banked scores: 0.522 on engineers-estimate-check (stock harness + free flash, one shot) and 0.0 on data-hall-mep-routing (the control: a lone stock agent drowned reading drawing PNGs for 6h — the argument FOR the company). Scoring: s = 0.4·constraints + 0.6·quality; a broken constraint caps the item at 0.4 — discipline beats brilliance. The bet (Chris, on record): not a bigger brain, MORE BRAINS. Model economics (Chris, Nov 13): pass on the cheap model = intelligence lives in the structure; the sponsored upgrade becomes pure headroom.

TWO PRODUCT LINES (forked Nov 12, both alive): 1. BENCHMARK FORK — the exam system, priority. 2. HOUSING FORK — sellable configurator + trade pipeline + field export.

## ✦ STEP 01 — IMAGE TO PLAN: COMPLETE (Nov 13, Chris declared)
**A drawing PNG now converts — end to end, by code — into a verified, measured plan where every dimension is a table lookup.** Proven on the enemy's own A-101 (Meridian Data Center, Data Hall 1, MDC-2026-014): rows A/B/D regenerate at 0.0px boundary error, schematic-only quadrants 97.7/99.9/98.5/99.0, 128 cabinets reconcile six-for-six against the schedule's arithmetic, calibration 76.06/76.4 mm/px isotropic.
- **FULL RECORD (read it once per wake-up): `handoff/PHASE-1-IMAGE-TO-PLAN.md`** — the arc, receipts, protocol, lessons.
- The recipe = skills `image-to-plan` + `drawing-recreation-proofs`: locate (vision once) → crop schematic-only → text-erase then extract → schedule reconcile (identity=SPECIFIED) → calibrate+snap → regenerate FROM wire (SVG/DXF/JSON/3D) → split-compare → dual checkerboard → proof page. Doctrine: schematic FIRST, measurements SECOND, model THIRD.
- **THE EXEMPLAR (Chris: "the only one done correctly" — the PM's method): tour http://69.87.191.13:8899/exam400k-v2-tour2.html** — step zero done right: vision locates the schematic ONCE → crop with white margin → the crop is the ONLY canvas → text never enters → split-compare → redo → dual checkerboard → machine-scored quadrants decide done.
- Six-sheet receipts: **A-601 100 · A-602 100 · A-301 99.7 · M/E/F 68-95 (curves uncaptured, registered honestly — conversion lane finishing these).**
- Live proofs: tour http://69.87.191.13:8899/exam400k-v2-tour2.html · hub (7 sheets) http://69.87.191.13:8899/exam400k-v2-hub.html · scoreboard http://69.87.191.13:8899/s01-master.html · 3D http://69.87.191.13:8899/exam400k-v2-3d.html · ontology Rev H https://contractor-clone.netlify.app (STEP 01 banner at top).
- The pivot that made it work (Chris's correction, on record): CONVERSION, not redraw — the recreation falls out of the conversion.

## THE COMPANY (layer 1, DONE — the bench under Org v2.0)
AEG: Apex Engineering Group, 56 seats in 4 tiers (A standards incl. A7 code-researcher-first, B production squads, C THE WALL K1-K10 independent checkers, D delivery). Board: https://aeg-company.netlify.app · org/seats.json = source of truth · Postgres `aeg` + Neo4j live on Atlas (ssh root@69.87.191.13, sudo -u postgres psql -d tournament). Production and checking stay structurally independent, always.

## THE TRADE CLONE (layer 2, PROVEN)
Slim's Test House: 2,238 structural members, https://slims-house.netlify.app. Trades: electrical 571 records / plumbing 169 / hvac built — all in house-ext/ with FORMAT.md ({layer,c,s} inches; data frame 0..984×0..456 wins over prose). Federation merge into PlanDeck = Gate 5, pending. Order Desk: https://aeg-order-desk.netlify.app.

## WHERE WE ARE RIGHT NOW (Nov 13, night PT)
1. **STEP 01 conversion: 3 sheets at strength (A-601 100, A-602 100, A-301 99.7); M/E/F 68-95, curves being finished in the Atlas DM lane** (session `20261112_232050_6f516004` — the conversion shop under Org v2.0).
2. **Slim is building the base in the Atlas Bravo lane** (kickoff msg 1162, pinned; consumes ALL wire + ALL text, never converts; layer-stack page + 3D base + source tags).
3. **Org v2.0 build queue**: Jeffe commission (PM, named) → Crystal commission → trade-doc templates → trade agents per Path B. Charter: `handoff/DIGITAL-TWIN-CHARTER.md`.
4. Then: single-task self-bench (`--tasks data-hall-mep-routing`) vs the 0.0 control → offset-twin generalization run → family spread.
5. Six harness builds still pending (intake parser, vision pipe, emitters, crew compression, self-check, learning loop) — the exam-container machinery, distinct from STEP 01 which proved the vision/geometry core.

## OPS LAWS (hard receipts)
- flash_vision.py (~/.hermes/scripts/) = the vision lane (glm-5.3-flash multimodal, /coding/paas/v4, keys from gateway .env, ZAI2 first). Brief it as a WORKER: exact question, exact output shape, [illegible] markers, never invent dimensions.
- 429 = flip key/lane, never wait, never restructure (1308=5h window, resets Beijing time). MAX-OUTPUT 131072 always.
- Background jobs get reaped ~5min — long jobs run detached via launcher scripts + setsid. pkill -f matches your own wrapper — kill by PID.
- Chris's cadence: step by step, discussion first, execution on his go, NO swarms unless asked, deliverables phone-first/dark/unique, honest receipts > flattery.
- Fair play: dev-set iteration = designed use; lessons GENERAL only; no verbatim answers, no task detection.
- Model law: glm-5.3 = Captain DMs/Cipher/USA/Eden/ordered runs (2 lanes); glm-5.3-flash = everything else incl. ALL vision (5 lanes).

## RESUME PROTOCOL (execute exactly)
1. Announce fresh session. Load skills: ple-400k-exam, image-to-plan, drawing-recreation-proofs, drawing-to-wire, flash-vision.
2. `git pull` FIRST. Read `handoff/DIGITAL-TWIN-CHARTER.md` + handoff/PHASE-1-IMAGE-TO-PLAN.md.
3. One-glance status to Chris: Digital Twin v2.0 chartered · sheets at strength (A-601/A-602/A-301) · M/E/F finishing · Slim's base state in Bravo · org build queue (PM name his pick).
4. ASK CHRIS FOR DIRECTION before building anything new. His gavels land the same way: read fully, evaluate, merged plan, his word.
5. When he gavels the next build: PM commission → Crystal commission → trade docs → trade agents, per the charter's §3/§4.

## LINKS QUICK LIST
contractor-clone.netlify.app (ontology Rev H, plan of record) · aeg-company.netlify.app · ple-drawings.netlify.app (study sheets) · slims-house.netlify.app · aeg-order-desk.netlify.app · plandeck-field-viewer.netlify.app · exam-400k.netlify.app · :8899 proofs (PIN redacted): exam400k-v2-tour2 / -hub / -proof / -wire / -3d / -a101 / s01-master.
Workspace: /home/prometheus/exam400k/ (rig) · /root/exam400k/ (Atlas). Lanes: Atlas DM (session 20261112_232050_6f516004 = conversion shop) + Atlas Bravo 🟢 (Slim, base build, kickoff 1162).
