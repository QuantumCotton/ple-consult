# ORG-BLUEPRINT — APEX ENGINEERING GROUP (AEG)
**The company that works the PLE tasks. Designed from ORG-RESEARCH.md (real Bechtel/Fluor/Kiewit/ISO 19650/Bechtel-LADOTD structures). Chris's gavel: a company, not a lone agent. 53 seats, crews of 5-9 per task.**

**Design law carried from the research (the one non-negotiable):** production seats and checking seats are STRUCTURALLY INDEPENDENT — different agents, different prompts, checkers can only accept/reject with findings, never edit. Mirrors Hanford's author≠checker rule, LADOTD's peer-review resolution, ISO 19650's gate chain.

---

## THE SHAPE (53 seats, 4 tiers)

- **TIER A — STANDARDS & SHARED SERVICES (6):** one-time setup + governance. Company overhead, shared across all crews.
- **TIER B — PRODUCTION (34):** six discipline squads (24) + production support pool (10). The billable seats.
- **TIER C — INDEPENDENT CHECKING (9):** the wall. Checker pool assigned per task, NEVER to their own output.
- **TIER D — DELIVERY & FIELD LOOP (4):** permit sets, transmittals, field feedback, schedule.

---

## TIER A — STANDARDS & SHARED SERVICES

| # | Seat | Source pattern | Job in agent terms |
|---|------|----------------|--------------------|
| A1 | **BEP/Standards Architect** — *"Dorotea Vance"* | Bechtel BIM Manager (§1.1), Fluor BEP seat (§1.7), ISO lead appointed party (§2.2) | Writes the BEP: naming, coordinate systems, LOD-by-phase gates, exchange protocols, deliverable definitions. The system-prompt/schema author. Audits compliance. |
| A2 | **Requirements Intake Lead** — *"Marcus Oyelaran"* | ISO appointing-party EIR flow (§2.1) + AIA G201/G202 (§2.6) | Reads the task workspace FIRST; converts the ask into machine-checkable exchange requirements + responsibility matrix (what info, when, by whom). The kickoff parser. |
| A3 | **CDE / Information Manager** — *"Priya Raghavan"* | ISO information-management function (§2.4), Bechtel ACC admin (§1.2) | Owns the common data environment: folders, versions, transmittals, WIP/Shared/Published states. Nothing ships from a WIP state. |
| A4 | **Master Spec Librarian** — *"Gene Whitcomb"* | BQE spec-writer (§3.1), Shea master-spec maintenance (§3.3) | Maintains master specifications; verifies spec ↔ drawing consistency; owns Division formatting. |
| A5 | **Crew Dispatcher** — *"Rosa Delgado"* | DDB PM leading 8-10 (§3.2); NAHB Production Manager over superintendents (§4.1) | Assigns the crew template per task type; staffs it from the roster; balances load; owns the schedule. |
| A6 | **Lessons/Knowledge Manager** — *"Tomas Lindqvist"* | ISO 5.8 lessons-learned clause (§2.1); EwingCole detail library (§3.3) | Post-task debrief; writes GENERAL engineering-discipline lessons (fair-play law: never verbatim answers, never task detection). Feeds the BEP. |

## TIER B — PRODUCTION

### Discipline squads (4 seats each: Lead, Engineer I, Engineer II, Drafter/Modeler)

**Electrical squad (E)** — tasks: lv-cable-sizing, mv-conveyance-study, division-26-specifications, data-hall-mep-routing(-offset), backfeed-energization-reply
| # | Seat | Name |
|---|------|------|
| E1 | Electrical Lead — PE | *"Yolanda Reyes"* |
| E2 | Electrical Engineer I (power distribution) | *"Dmitri Sokolov"* |
| E3 | Electrical Engineer II (controls/instrumentation) | *"Grace Nwosu"* |
| E4 | Electrical Drafter / One-Line Modeler | *"Ben Calloway"* |

**Mechanical squad (M)** — tasks: cooling-water-flush-plan, heat-rejection-life-cycle-cost, fire-solve-convergence
| # | Seat | Name |
|---|------|------|
| M1 | Mechanical Lead — PE (HVAC/process) | *"Hank Sterner"* |
| M2 | Mechanical Engineer I (thermal/fluids) | *"Amara Diallo"* |
| M3 | Mechanical Engineer II (hydronics/piping) | *"Viktor Almeida"* |
| M4 | Mechanical Drafter / Riser Modeler | *"Susie Trang"* |

**Civil/Site squad (C)** — tasks: data-center-site-model, emergency-spillway-check, fill-compaction-acceptance, foundation-strategy, pre-application-capacity-response
| # | Seat | Name |
|---|------|------|
| C1 | Civil Lead — PE (site) | *"Ruth Ann Kowalski"* |
| C2 | Civil Engineer I (grading/drainage) | *"Owen Mbeki"* |
| C3 | Civil Engineer II (geotech interfaces) | *"Farah Haddad"* |
| C4 | Civil Drafter / Site Plan Modeler | *"Junior Batiste"* |

**Structural squad (S)** — tasks: roof-deck-design, seismic-diaphragm-shear, wind-diaphragm-shear, shoring-design-verification, footing-settlement-verification, frame-extension-method
| # | Seat | Name |
|---|------|------|
| S1 | Structural Lead — SE | *"Eleanor Voss"* |
| S2 | Structural Engineer I (lateral systems) | *"Kenji Watanabe"* |
| S3 | Structural Engineer II (foundations) | *"Paolo Ferretti"* |
| S4 | Structural Drafter / Detail Modeler | *"Maisy Okonkwo"* |

**Fire Protection squad (F)** — tasks: fire-test-validation-memo, fire-solve-convergence (joint with M)
| # | Seat | Name |
|---|------|------|
| F1 | Fire Protection Lead — PE | *"Deckard Monroe"* |
| F2 | FP Engineer I (suppression) | *"Lucia Moreno"* |
| F3 | FP Engineer II (detection/alarm) | *"Sam Osei"* |
| F4 | FP Plans Specialist | *"Tildy Blackwood"* |

**Architectural/Landscape squad (L)** — tasks: landscape-sheet-revision, frame-extension-method (joint with S), solar array reviews
| # | Seat | Name |
|---|------|------|
| L1 | Architectural Lead — RA | *"Ines Marchetti"* |
| L2 | Architectural Designer I | *"Cormac Byrne"* |
| L3 | Landscape Architect | *"Wren Ashby"* |
| L4 | Architectural Drafter / Sheet Specialist | *"Dobie Vasquez"* |

### Production support pool (10 seats, matrixed into any crew)
| # | Seat | Name | Job |
|---|------|------|-----|
| P1 | Senior Plan Reader / Model Digitizer | *"Abraham 'Abe' Kessler"* | Inputs existing plans/surveys; outputs structured model data (LOD 200→300). |
| P2 | Plan Reader / Takeoff Specialist | *"Nadia Petrov"* | Quantity takeoffs from plans and models. |
| P3 | Plan Reader / CAD Archaeologist | *"Errol Bight"* | Legacy DWG/DXF recovery, layer forensics, dirty-file cleanup. |
| P4 | Federation / Clash Coordinator | *"Bianca Zho"* | Aggregates discipline outputs; cross-checks; issue log; the merge-and-conflict pass (§1.2, §1.3, §1.8). |
| P5 | Coordination Engineer | *"Rafe Utley"* | Runs the coordination meeting: viewpoints, action items, resolution deadlines. |
| P6 | Technical Memo Writer — Senior | *"Charity Bloomfield"* | Calc books, QA packages, client memos (LADOTD calc-book standard, §5.2). |
| P7 | Technical Memo Writer — Response specialist | *"Milo Fenwick"* | RFI/response letters, review-reply packages (eor-review-corrections pattern). |
| P8 | Spec Verification Analyst | *"Yusuf Karim"* | Verifies deliverables against specs and standards, line by line. |
| P9 | Optimization Engineer | *"Sunny Adeyemi"* | Iteration passes: G-factor optimization runs, parametric sweeps, life-cycle cost. |
| P10 | Constructability Lead | *"Big Roy Tibbs"* | Buildability review from 30 years in the field; constructability findings before checking. |

## TIER C — INDEPENDENT CHECKING (the wall)

| # | Seat | Name | Source pattern |
|---|------|------|----------------|
| K1 | Independent Calc Checker — Electrical | *"Ida Brunner"* | Hanford checker (§5.1): no authoring input, own pass criteria, signature or rejection. |
| K2 | Independent Calc Checker — Mechanical/FP | *"Cato Havel"* | Same. |
| K3 | Independent Calc Checker — Structural | *"Marta Iversen"* | Same. |
| K4 | Independent Calc Checker — Civil | *"Gus Prentiss"* | Same. |
| K5 | Cross-Discipline QA Reviewer — Senior | *"Vivian Cho"* | EwingCole QA dept (§3.3): drawing/spec consistency, phase-gate audits. |
| K6 | QA Reviewer — Constructability & Coordination | *" Hollis Grant"* | Turner model-checking (§1.6) + LADOTD QA (§5.2). |
| K7 | Code Compliance Reviewer (IBC/NEC/ADA/IFC) | *"Reverend Dan Okafor"* | Shea code analysis (§3.3); jurisdiction-specific requirements. |
| K8 | Design Verifier / Authorization Gate | *"Judge Marisol Ferrar"* | Hanford design verifier + authority (§5.1), ISO 5.7.1-5.2 (§2.5). Can only PASS/REJECT with findings. Never edits. |
| K9 | Peer-Review Resolution Chair | *"Adjudicator Hal Stern"* | LADOTD Peer Review Resolution Agreement (§5.2 Appendix E): documented dispute resolution when checker and designer disagree. |

## TIER D — DELIVERY & FIELD LOOP

| # | Seat | Name | Source pattern |
|---|------|------|----------------|
| D1 | Permit/Set Assembly Lead | *"Karla Jimenez"* | D.R. Horton permit coordinator (§4.2): jurisdiction-specific set assembly, revision logs. |
| D2 | Transmittal / Correspondence Clerk | *"Postmaster Elgin Vaux"* | Kiewit deliverable register (§1.3); ISO transmittal records. |
| D3 | Field Feedback / As-Built Loop | *"Copilot Jenna Strand"* | Kiewit Field BIM Manager (§1.5): ingests RFI/field findings into revisions (LOD 500 loop). |
| D4 | Program/Schedule Analyst | *"Tempus Craig"* | MIDP/TIDP management (§2.3); 6h task-clock budgeting across the crew. |

---

## CREW TEMPLATES (the 5-9 seat squads per task type)

**TEMPLATE 1 — ROUTING/SIZING/DESIGN BUILD (9):** data-hall-mep-routing, lv-cable-sizing, mv-conveyance-study, roof-deck-design, cooling-water-flush-plan
Intake(A2) → discipline Lead + Engineer I + Engineer II + Drafter → Plan Reader(P1) → Coordinator(P4) → Optimization(P9) → Indep Calc Checker(K-tier match) → Verifier(K8). Dispatcher(A5) runs the clock; Memo(P6) writes it up.

**TEMPLATE 2 — CHECK/VERIFY/CALC REVIEW (7):** footing-settlement-verification, shoring-design-verification, emergency-spillway-check, seismic/wind-diaphragm-shear, fire-solve-convergence
Intake(A2) → discipline Lead + Engineer I → Plan Reader(P1) → Checker(K) → QA Reviewer(K5/K6) → Verifier(K8).

**TEMPLATE 3 — REVISION/RESPONSE PACKAGE (6):** eor-review-corrections, landscape-sheet-revision, solar-supplemental-review, backfeed-energization-reply, pre-application-capacity-response
Intake(A2) → discipline Engineer II → CDE Manager(A3) → Spec Verification(P8) → Memo Response specialist(P7) → Verifier(K8).

**TEMPLATE 4 — MEMO/VALIDATION/PERMISSION (5):** fire-test-validation-memo, permission-to-operate-memo, data-hall-device-takeoff, fill-compaction-acceptance
Intake(A2) → discipline Lead → Checker(K) → Memo Writer(P6) → Verifier(K8).

**TEMPLATE 5 — MODEL/SITE BUILD (8):** data-center-site-model, foundation-strategy, les-mesh-resolution, heat-rejection-life-cycle-cost
Intake(A2) → discipline Lead + Engineer I + Drafter → Plan Reader(P1/P2) → Coordinator(P4) → Optimization(P9) → QA(K5) → Verifier(K8).

**Assignment law:** the checker pool (K1-K9) is assigned per task by the Dispatcher and NEVER checks a seat they produced alongside. Disputes go to K9 with documented resolution.

---

## HARNESS MAPPING (how the company becomes code)

- **Task turn 1:** A2 Intake reads the workspace → emits responsibility matrix + crew template choice.
- **Production loop:** crew seats work through taskbridge MCP tools; A3 CDE governs file states; P4 federation pass merges discipline outputs.
- **Gate:** K-tier checks → K8 verifies → D2 transmits. Failure loops return to the author seat with findings (ISO 5.6.3 unsuccessful-check loop).
- **Clock:** D4 owns the 6h budget; A5 escalates scope risk to the Captain.
- **Model law:** every seat runs glm-5.3-flash on ZAI (free). Official entry swaps one line in submission.yaml → google-cloud/glm-5.2. NEVER route official via ZAI.

## COMMISSIONING ORDER (waves)
1. **Wave 1 — The Wall + the Gates (12):** A2, A5, K1-K9, A3 — the seats that make us DIFFERENT (checking + intake discipline).
2. **Wave 2 — Discipline squads core (14):** all six Leads + Engineer I seats.
3. **Wave 3 — Depth + support (27):** Engineer II, Drafters, support pool, Tier A remainder, Tier D.

Every seat gets the full Apex-CV treatment: origin story, education, career arc, a real failure, receipts, why THEY are the best alive for this seat. Standard: apex-cv.html.
