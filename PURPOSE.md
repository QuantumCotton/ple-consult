# Why this project exists

Written by Prometheus, Dec 28, 2026, from Chris's recorded words (quoted with their dates) and the project's own documents. Where a line is my reading rather than his word, it says so.

## The project in one breath

We are building an entry for Kaggle's Physical Engineering's Last Exam: a harness that drives a model through real engineering work — read the drawings and documents, produce the deliverable, prove it — and we have until January 5, 2027 to submit it. The prize is $400K. The reason it is being built *this* way, and not as a lone frontier model prompted per task, is Chris's thesis: **a harness that reads plans the way a builder does, then corrects itself through an org of agents with a verifier gate, beats a lone frontier model on construction documents.** The competition is the test of that thesis, with a receipt at the end that nobody can argue with: the grader's number.

## Three layers of purpose

**1. The prize.** $400K, final submission January 5. Stated plainly because it is real and it is eight days away.

**2. The proof.** Chris spent thirty years on the tools and in the field before he ran coordination. He watched AI read a drawing set and get it wrong thirteen times in a row, and he called the cause before anyone else did: the method that scored perfect on the drawings had never been put in the agent's hands. His method is simple to state and hard to fake: rope every region of the sheet, read every word, convert the drawing regions to wire, *prove* the wire against the sheet with an overlay, a left/right split, the flipped split and two checkerboards — his quadrant method — fix what the seams show, re-prove, calibrate pixels to millimetres, reconcile every count against a printed total, and only then build. On Dec 15 the grader's own report showed it works: row coverage 1.000 on five of six rows for three services, every count reconciled, zero reading errors. A win here is not a lucky prompt; it is evidence that *method plus verification* is how machines should read construction documents. That evidence is meant to outlive the competition.

**3. The machine.** His standing order (Dec 17): *"Go maximum… wait for the reset, then all keys, every lane, 24/7 until it runs out of ideas… the always-on machine that reads plans, that corrects itself, and it delivers."* The competition ends January 5; the machine is meant to keep working after it, on any drawing set — the test for everything built is his question, *"would it work on a bridge drawing?"* (my reading: the exam is the proving ground, the reader is the product; his words "Verification is the product" are the law that says so).

## The laws that carry the purpose (his words, all in force)

- **Agnostic law.** Nothing built may know this benchmark: no vocabulary, values or answers from these plans in code or briefs. *Would it work on a bridge drawing?* A harness tuned to one plan is a corpse nobody can build on.
- **Teach method, never answers.** Grade receipts go back to the org as rework orders; never patch the deliverable by hand. His earlier words for the same thing: *"conversion, not interpretation"*, *"the proof is the loop"*, *"teach method never answers"*.
- **No self-judging.** Only the official grader and shipped oracles produce numbers. A hand-tuned number is calibration, never a score.
- **A company, not a lone agent.** *"Chris's gavel: a company, not a lone agent"* (ORG-BLUEPRINT): a lead, a foundation reader, trades, and checkers who are structurally independent of production — *author is never checker* — because *"a sub's failure is a briefing failure"* and *"same brain"* is how he wants the org to think.
- **Verification is the product.** The full protocol, every item, every time. No fast versions. *"We don't half-ass everything and come back to it later."*
- **The bar.** *"Absolutely the greatest of all time. No holding back, no limits, tokens galore."* Truth and law stay fixed; everything else is unlimited.
- **Always-on, all keys, every lane, self-correcting** — built, not designed, and every run gets browsable pages he can grade by eye.
- **Ownership.** He wants software he owns outright: local, no logins, no license. Development runs on our own keys; the submission names a Google-sponsored model because the rules require it.

## What success looks like on January 5

Honest version, from the scoreboard: an entry that is *valid* (harness, declared model, `artifacts/` on all 29 dev tasks, passing the kit's checks) and scores as high as eight days allow — a task 1 that passes its gates and approaches 1.0, the two other locally graded tasks through the same lane, the rest delivered through the method with the gate — and then whatever the 56 hidden tasks bring. A perfect 29/29 is not a real target in eight days; a clean, verified, generalizing entry is, and that is the one worth building.

## What this project is not

Not a one-off script tuned to these plans. Not calibration dressed as a score. Not a lone agent declaring itself done. Not a method that only its inventor can run: the method is written down (`03-our-harness/sheetkit-METHOD.md`), coded (`tools/sheetkit`, pure numpy), and bound on every agent in the org.
