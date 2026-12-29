# ORG-RESEARCH — Real-World BIM & Construction Firm Org Structures
**Work order:** ORG-BRIEF.md · Research analyst deliverable · Every role cites a public source (job posting, standard, published plan, firm page).
**Method:** web_search + web_extract of live postings, standards guidance, and QA manuals, Nov 10 2026. No guessing — where two firms differ, both are shown.
**Purpose:** ground an AI-agent engineering company (50–60 specialist seats, crews of 5–9) in the org patterns real firms use.

---

## SECTION 1 — MAJOR EPC / GENERAL CONTRACTOR BIM & VDC STRUCTURES

### 1.1 BIM Manager — Bechtel (EPC megaprojects; Manufacturing & Technology BU)
**Source:** Bechtel careers posting, Req 299623 (Reston, VA; API facility project) — https://bechtel.jobs.hr.cloud.sap/job/Reston-BIM-Manager-VA-20190/1434055800/
**Duties:** Owns the BIM Execution Plan (BEP) — modeling standards, naming conventions, coordinate systems, model maturity requirements, information exchange protocols. Enforces BIM governance and model-quality standards across engineering disciplines, contractors, and suppliers. Leads multidisciplinary model coordination and clash detection: conflicts are assigned, tracked, resolved, and folded back into design revisions. Sets model-health metrics and reports clashes, data completeness, and outstanding actions to project leadership.
- **Inputs:** engineering/construction models from all disciplines, client digital-delivery requirements, project execution plan.
- **Outputs:** functional BEP; coordinated federated model; model-health reports; clash-resolution log; as-built-validated final model for turnover.
- **Reports to / checked by:** project leadership; interfaces with Engineering, Construction, Procurement, Project Controls, Commissioning ("primary interface between project functions and digital delivery teams" per posting).

### 1.2 BIM Coordinator — Bechtel (EPC megaprojects; Intel Fab 62)
**Source:** Bechtel careers posting, Req 296643 (Chandler, AZ) — https://bechtel.jobs.hr.cloud.sap/job/Chandler-BIM-Coordinator-AZ-85224/1420996700/
**Duties:** "Lead-level project role responsible for the day-to-day coordination, technical execution, and health of BIM processes within a discipline." Oversees BIM Specialists and model users; hands-on Revit troubleshooting; maintains families, templates, project content; runs the cloud collaboration environment (BIM 360/ACC): folder structures, access, publishing workflows, issue tracking. On large projects the role is staffed **per discipline**; on smaller projects it collapses into Engineering Automation or the coordinating discipline — headcount flexes with scope.
- **Inputs:** discipline models from BIM Specialists/modelers, BEP standards, client requirements.
- **Outputs:** coordinated discipline models; model status reports; clash-detection readiness; mentoring and standards enforcement; escalations to BIM Manager.
- **Reports to / checked by:** BIM Manager (escalates "resource, quality, compliance, or workflow concerns to the BIM Manager, discipline lead, or PIIM/Engineering Automation leadership" per posting); work checked by model review against BEP standards.

### 1.3 BIM Coordinator — Kiewit (Industrial & Water Engineering; federation-authority variant)
**Source:** Kiewit careers posting, Req 183048 — https://kiewitcareers.kiewit.com/job/Lenexa-BIM-Coordinator-KS/1448351600/
**Duties:** "Central technical authority for all model-related activities on assigned projects," coordinating civil/structural/mechanical/electrical/process models. Concretely: model aggregation + publishing, clash detection with issue tracking to resolution, coordination-meeting support (viewpoints, notes, action items), maintains clash/issue logs + RFI trackers + deliverable registers, performs model QA/QC checks (naming, coordinates, model health, required parameters), CDE folder/permission/transmittal management, packaging model-based deliverables to milestone requirements.
- **Inputs:** discipline models, project standards, coordination-meeting outputs.
- **Outputs:** federated coordination model; clash/issue log; deliverable register; QA/QC-checked packaged deliverables.
- **Reports to / checked by:** escalates noncompliance to "the BIM Coordination Lead/BIM Manager" (posting) — Kiewit adds an intermediate **BIM Coordination Lead** layer on big programs.
- **Note:** Bechtel's coordinator = discipline-level production lead; Kiewit's = project-level federation authority. Same title, two seats — both shown per work-order rule.

### 1.4 VDC Engineer — Kiewit (design-engineering seat, not a coordination seat)
**Source:** Kiewit careers posting, Req 183056 (Lenexa, KS) — https://kiewitcareers.kiewit.com/job/Lenexa-VDC-Engineer-KS/1448578400/
**Duties:** A licensed-discipline engineer who ALSO models: creates/manages Revit + Navisworks electrical models, performs clash detection and resolves spatial conflicts, produces one-lines, panel schedules, power/lighting plans, raceway/conduit/cable-tray routing, equipment layouts, model-based quantity takeoffs, construction documents and coordination drawings from models; supports 4D/5D sequencing and cost integration; applies codes "with little supervision"; tracks scope changes and produces design changes to stay inside budget/schedule.
- **Inputs:** design criteria, codes/standards, engineer-of-record direction, 30/60/90% completion design progression gates (posting references FEED, D/B, EPC, 30/60/90%).
- **Outputs:** coordinated 3D models + discipline deliverables (drawings, one-lines, TQs) + quantity takeoffs.
- **Reports to / checked by:** project managers, architects, and engineers ("collaborate with … to coordinate design intent"); deliverables must comply with "company standards to produce quality deliverables" — discipline lead + company QA review.
- **Key structural fact:** at Kiewit the VDC Engineer sits in **Design Engineering** (department field on posting) while the BIM Coordinator sits in **Drafting & Design** — modeling-production and engineering are separate ladders that meet at clash coordination.

### 1.5 Field BIM Manager — Kiewit (construction-side mirror of the office BIM manager)
**Source:** Kiewit careers posting (Abilene, TX, Industrial) — https://kiewitcareers.kiewit.com/job/Abilene-Field-BIM-Manager-Industrial-TX-79601/1374355100/
**Duties (per posting):** on-site with superintendents, project engineers, and craft — "using models and data to solve real construction challenges." GC BIM orgs split into design-side (BIM Manager/VDC Engineer) and construction-side (Field BIM Manager) lanes.
- **Inputs:** federated model, latest approved coordination changes, field conditions.
- **Outputs:** constructability resolutions, field-verified model updates, look-ahead visuals for superintendents.
- **Reports to / checked by:** project/construction leadership on site.

### 1.6 Turner Construction — VDC department (GC with centralized VDC ops)
**Sources:** Turner VDC service page — https://www.turnerconstruction.com/services/virtual-design-and-construction-bim · Turner VDC org chart — https://theorg.com/org/turner-construction/teams/vdc-operations · VDC Project Manager posting — https://careers.outforundergrad.org/companies/turner-construction-company/jobs/98607712-vdc-project-manager
**Duties:** Turner runs VDC as a named corporate service line with a **VDC Operations** department (org chart shows a VDC Assistant Engineer → VDC Engineer → VDC Manager ladder). The VDC Project Manager "oversees daily management of Building Information Modeling (BIM) processes aligned with construction project schedule for projects of various sizes" — VDC staff are matrixed to projects but report up a dedicated technology chain, an internal professional-services firm serving project teams. The service page enumerates the standard product line: 3D virtual trade coordination, **model checking & analysis** ("check for compliance with local building codes, ADA, safety criteria"), 4D scheduling, production tracking, 5D cost estimating, 3D printing, 6D operations handover/digital twin, AR/VR.
- **Inputs:** project schedules, trade-partner models, budget/schedule targets.
- **Outputs:** per-project BIM process management; coordination workflows; constructability and code-compliance checks.
- **Reports to / checked by:** VDC Manager per office/business unit (e.g., Chicago VDC Manager leads the local VDC team — https://www.chicagobuildexpo.com/speakers/insoo-kim), dual-tracked with project executives.

### 1.7 Fluor — EPCV digital-delivery model
**Source:** Autodesk University 2020, "Journey to the Center of BIM: Fluor's EPCV Digital Transformation" — https://www.autodesk.com/autodesk-university/es/class/Journey-Center-BIM-Fluors-EPCV-Digital-Transformation-2020
**Duties:** Fluor formalizes EPCV (Engineering, Procurement, Construction **and Virtual** construction) — VDC treated as a fourth delivery function, not a service desk. Practitioner profiles corroborate the role split under one VDC umbrella: BEP ownership ("spearheading the BIM Execution Plans and mastering the Common Data Environment's configuration" — https://www.linkedin.com/in/harikanthch) and trade coordination ("leading multidisciplinary BIM coordination (MEP/FP/Structural/Architectural), facilitating trade partner model integration" — https://www.linkedin.com/in/lyndsey-mckeever-7695347a).
- **Key structural fact:** Fluor separates **BEP author** (standards), **CDE administrator** (environment), and **trade coordinator** (meeting runner) — three distinct seats.

### 1.8 Jacobs — BIM/VDC Coordinator (clash-centric project seat)
**Source:** Jacobs posting, "BIM/VDC Coordinator – Clash Detection & Design Coordination," Austin TX — https://talents.vaia.com/companies/jacobs/austin/bim-vdc-coordinator-clash-detection-design-coordination-115853294/ (also "Senior BIM Specialist | Digital Delivery" — https://www.olive.jobs/job/pst_4f2362050ce766e8)
**Duties:** "Lead model-based coordination for complex semiconductor facility design projects… managing clash detection and driving resolution through collaboration across multi-disciplinary teams," with "a strong emphasis on BIM standards" (Revit, Navisworks Manage). Jacobs' digital-delivery variant shows the same function titled as a **specialist** seat on data-center work.
- **Inputs:** multi-disciplinary design models, BIM standards.
- **Outputs:** coordinated models, clash resolutions, coordination documentation.
- **Reports to / checked by:** design/project leadership within the multi-disciplinary team.

---

## SECTION 2 — ISO 19650 INFORMATION-MANAGEMENT ROLES + AIA E203 CONTRACT ROLES

### 2.1 Appointing Party (client-side information owner)
**Source:** UK BIM Alliance/BSI/CDBB, "Information management according to BS EN ISO 19650 — Guidance Part 2: Processes for Project Delivery," Cambridge CDBB — https://www.cdbb.cam.ac.uk/files/bim_report_july30_printversion_single.pdf
**Duties:** Defines and issues the project's information requirements (clauses 5.2.1 exchange information requirements, 5.2.2 assemble reference information and shared resources, 5.2.4 compile invitation-to-tender information). "As appointing party and throughout the project you will review each delivery team's information model against your information requirements and accept or reject as appropriate" (guidance, p.9). At end: archive the project information model and compile lessons learnt (5.8.1–5.8.2).
- **Inputs:** business/client needs, project scope. **Outputs:** exchange information requirements (EIRs), tender information, accept/reject decisions on information models, archive.
- **Checked by:** the client's own governance; the standard is built around the client's right of acceptance.

### 2.2 Lead Appointed Party (prime delivery organization)
**Source:** same CDBB Guidance Part 2 (Lead Appointed Party chapter) — https://www.cdbb.cam.ac.uk/files/bim_report_july30_printversion_single.pdf
**Duties (clauses per guidance):** 5.3.1 "Nominate individuals to undertake the information management function"; establish the delivery team's (pre-appointment) BIM Execution Plan (5.3.2); establish team capability/capacity (5.3.4), mobilization plan (5.3.5), risk register (5.3.6); compile tender response (5.3.7); confirm/finalize the BEP (5.4.1–5.4.2); establish lead appointed party's exchange information requirements (5.4.3); **establish the Master Information Delivery Plan (MIDP)** (5.4.5).
- **Inputs:** appointing party's EIRs and appointments. **Outputs:** delivery-team BEP, MIDP, risk register, mobilization plan.
- **Reports to / checked by:** appointing party (contractual appointment); cascades requirements down to appointed parties.

### 2.3 Appointed Party / Task Team (discipline or supplier teams) + Task Team Manager
**Source:** same CDBB Guidance Part 2 (Appointed Party/Task Team chapter) + CIC Information Protocol Template — https://www.ukbimframework.org/wp-content/uploads/2021/11/Information-Protocol-Template-to-support-BS-EN-ISO-19650-2.pdf
**Duties:** "The BIM execution plan will have contained a high level responsibility matrix and this now needs to be separately refined, developed and sufficiently detailed to identify what information is to be produced, when and by whom (i.e. which task team)" (guidance). Each task team produces a **Task Information Delivery Plan (TIDP)**: protocol template §4.12 — "each Task Team under their authority and control have established or will establish, a Task Information Delivery Plan." Clause 5.4.2: establish the delivery team's detailed responsibility matrix.
- **Inputs:** MIDP, team BEP, EIRs. **Outputs:** TIDP, responsibility matrix, task-team information deliverables.
- **Reports to / checked by:** lead appointed party; task-team manager is accountable for the TIDP's "who produces what, when."

### 2.4 Information Manager (the information-management function)
**Source:** ISO 19650 Guidance A: "The information management function and resources," Univ. of Nottingham repository — https://nottingham-repository.worktribe.com/preview/21366121/ISO_19650_Guidance_A_The_information_management_function_and_resources_Edition%204.pdf (clause 5.1.1: "the appointing party's (client's) project wide assignment of the information management function, with clause 5.3.1 covering the" lead appointed party's equivalent); role definitions also in NHSScotland ISO 19650 Navigator — https://www.nss.nhs.scot/media/2243/guidance-iso-19650-navigator-v01.pdf
**Duties:** a **function**, not a single job: nominated individuals (clause 5.3.1) who run the CDE, manage information flows, and operate the review/authorization gates between parties on behalf of the appointing party.
- **Inputs:** EIRs, BEPs, information models. **Outputs:** CDE state, acceptance/authorization records.
- **Checked by:** appointing party / lead appointed party contractually.

### 2.5 The ISO 19650 gate chain (who checks what, in order)
**Source:** CDBB Guidance Part 2, Information Management Process Summary (clauses 5.6–5.7) — https://www.cdbb.cam.ac.uk/files/bim_report_july30_printversion_single.pdf
**The chain:** 5.6.2 generate information → 5.6.3 check → 5.6.4 review and approve for sharing → 5.6.5 information model review (against information requirements) → 5.7.1 submit information model for lead appointed party authorization → 5.7.2 review and authorize → publish in CDE. The standard hard-codes **at least four distinct checkpoints** between "author finished" and "info is shared/published," with explicit unsuccessful-check/unsuccessful-review failure loops back to the author.

### 2.6 AIA E203 / G201 / G202 (US contract-side roles and protocol)
**Source:** AIA, "Summary: E203–2013, Building Information Modeling and Digital Data Exhibit" — https://help.aiacontracts.com/hc/en-us/articles/1500010381521-Summary-E203-2013-Building-Information-Modeling-and-Digital-Data-Exhibit · filled example (New London, CT) — https://www.newlondonct.gov/filestorage/7495/7518/7577/7579/E203-2013_-_BIM_Form_Exhibit_E_New_London_Architect_Contract.pdf
**Duties/structure:** E203 attaches to owner-architect (B101) or owner-contractor (A101) agreements and "establish[es] the parties' expectations for the use of digital data and building information modeling," then requires project participants to meet and set detailed protocols "as soon as practical," memorialized in **G201–2013 Project Digital Data Protocol Form** (data formats, transmission) and **G202–2013 Project BIM Protocol Form** (model elements, Level of Development per phase, and Model Element Author assignments). Protocols can be updated collaboratively "without the need to formally amend the Parties' agreements."
- **Key structural fact:** the US contract family assigns every model element a **named Model Element Author** and a target **LOD by project phase** — responsibility and maturity level are contractual fields, not conventions.

### 2.7 LOD 100–500 (the maturity ladder every role plans against)
**Source:** BIMForum LOD Specification 2024 Part I (built on AIA E201/G202 definitions) — https://bimforum.org/wp-content/uploads/2024/11/LOD-Spec-2024-Part-I-official-English.pdf · 2013 original — https://bimforum.org/wp-content/uploads/2022/06/BIMForum_LOD_2013_reprint.pdf · resource page — https://bimforum.org/resource/lod-level-of-development-lod-specification/
**Definitions (AIA Contract Documents definitions as published in the spec):**
- **LOD 100** — element represented by a symbol or generic representation; not measurable; related info derived from other elements (2024 Part I, Fundamental LOD Definitions; 2013 reprint §4.1).
- **LOD 200** — verbatim 2024: "The Model Element is generically and graphically represented within the Model with approximate quantity, size, shape, location, and orientation."
- **LOD 300** — element as a specific object, accurate in quantity, size, shape, location, orientation (spec element tables, e.g., C1010 fixed partitions: "Composite model element at overall thickness, measurable individual layers, locations, heights").
- **LOD 350** — LOD 300 plus interfaces/connections to other systems (2024 Part I includes "Member connections such as base plates and gusset plates, anchor rods" under 350 Inclusions).
- **LOD 400** — verbatim 2024: "The Model Element is graphically represented within the Model with detail sufficient for fabrication, assembly, and installation" (400 Inclusions: welds, coping, bolts, "all assembly elements").
- **LOD 500** — field-verified representation as actually built (2022 Supplement notes a refined, more succinct LOD 500 definition — https://bimforum.org/wp-content/uploads/2023/01/Supplement-to-LOD-Spec-2021-2022-12-29.pdf).
**Purpose per BIMForum:** "define what their models can be relied on for" — a reliance/assurance ladder that contracts and BEPs reference by name.

---

## SECTION 3 — MID-SIZE ARCHITECT FIRMS (50–200 STAFF): ROLES, RATIOS, QC CHAINS

### 3.1 The standard role stack
**Source:** BQE, "The Number of Roles Architectural Firms Need Today" (15-role taxonomy) — https://www.bqe.com/blog/the-number-of-roles-architectural-firms-need-today
**Roles + duties (per source):**
- **Senior/Mid/Junior Partner (principal tier):** ownership, firm direction, major-client approval.
- **Senior Manager:** "in charge of at least one department… report[s] directly to a senior partner or CEO."
- **Project Architect:** "liaisons with clients to address design and technical issues, while working with the project manager to ride herd on the technical aspects and design elements of a project."
- **Project Manager:** "coordinating the efforts of the firm to make the final construction documents for the client's approval."
- **Designer (I/II/III tiers):** Designer I (3–5 yrs) "works according to parameters set by more experienced members"; Designer II (6–8 yrs) runs daily design; Designer III (8–10 yrs) "in charge of major aspects of your projects."
- **Technical Designer:** specializes in "every small aspect of making a building" — details, assemblies.
- **Specification Writer:** "examines drawing, writes specifications, and then edits them… conversant in all the job requirements as well as the equipment, testing, and certifying that must be listed."
- **Rendering Technician:** dedicated graphics/visualization production.
- **Construction Administrator:** site visits, "reviewing submittals before signing them off."
- **Architecture Intern:** unlicensed graduate, production support.
- **Business Development / Marketing:** non-production seats.
- **Inputs/outputs:** production seats consume design intent + codes and produce drawings, specs, renderings; checking seats (below) consume those and produce review records.

### 3.2 Project Manager – Architect (mid-size design-build firm structure)
**Source:** Design Draw Build (Oakland, CA) PM–Architect posting — https://www.designdrawbuild.com/careers/project-manager-architect
**Duties:** manages complete projects (document control, client interaction, CA); "lead the design team of 8-10 designers, junior architects, and job captains"; "managing oversight of in-house standards and quality control processes to improve level of project documentation"; code/feasibility reviews; permit facilitation.
- **Inputs:** client brief, codes, firm standards. **Outputs:** full-phase deliverables (SD→CA), QC'd documents.
- **Reports to / checked by:** "reports directly to the Principal in the Architecture studio" — the Principal is the final check in a boutique; in-house standards + QC processes are the named intermediate gate.
- **Crew-size receipt:** **8–10 staff per PM** — matches the 5–9 crew design.

### 3.3 Independent QA department (dedicated checking seat, off the project payroll)
**Sources:** EwingCole Quality Assurance Architect posting — https://builtin.com/job/quality-assurance-architect/9954899 · Shea QA/QC Architect posting — https://sheadesign.com/careers/qa-qc-architect/
**Duties (EwingCole):** member of "the QA Department, a group of dedicated, technically focused professionals" — "Quality review production drawings and specifications… to verify design compliance with project, client, and industry standards, including constructability and cross-discipline coordination"; "Participate in Quality Audits on select projects following Design Development phase"; maintains the firm's standard detail library and master specifications; monitors projects, supports submittal/RFI/substitution reviews.
**Duties (Shea):** "review and redlining of construction documents, shop drawings, change orders"; "initial reviews of conceptual plans for code and accessibility compliance"; "code analysis (municipal, state, IBC and ADA)"; assembles Project Manuals; maintains Master Specifications; a 25+ year-experience seat.
- **Inputs:** drawings, specs, submittals from project teams. **Outputs:** redlines, QA audit records, updated master specs/details.
- **Reports to / checked by:** firm leadership (QA department reports up independently of project managers) — structural independence from production is the entire point of the seat.
- **Checked by whom:** this seat itself is checked by firm principals + liability/ licensure exposure (registered architect signature).

### 3.4 Staffing ratios & economics
**Source:** Stealth Agents research compilation of BLS OEWS, AIA 2025 Compensation & Firm Survey, NCARB 2025 — https://stealthagents.com/research/architecture-firm-staffing-costs-2026 · AIA 2025 Compensation & Benefits quick summary (817 firms) — https://www.aia.org/sites/default/files/2025-09/2025%20AIA%20Compensation%20&%20Benefits%20Report-Quick%20summary.pdf
**Receipts:** architect (SOC 17-1011) median $93,310 (BLS May 2024); designer/drafter (17-3011) median $60,470; personnel costs run 45–55% of net revenue at $1–5M firms; CAD/BIM production outsourced at $18–32K/seat vs $58–75K in-house (50–65% savings); 72% of firms report hiring difficulty (AIA 2025).
**Read:** the ratio pattern is a pyramid — principals/PMs (senior, expensive) over project architects over designers/drafters (production). Firms already outsource the mechanical production tier because it is the most substitutable — the exact tier AI agents replace.

---

## SECTION 4 — RESIDENTIAL PRODUCTION BUILDERS

### 4.1 Superintendent (field production seat)
**Source:** NAHB, Basic Construction Management sample job description (Appendix 1) — https://www.nahb.org/-/media/NAHB/other/builder-books/basic-construction-management/MT-SampleJobDesc.pdf
**Duties:** "The superintendent oversees construction of individual homes to ensure high-quality work that is produced under budget, on schedule, and to the home owners' satisfaction… through effective management of trade contractors, material suppliers, inspectors"; "conduct detailed inspections of each construction phase before authorizing any work for payment, using quality checklists."
- **Inputs:** released permit set, option selections, construction schedule, trade contracts. **Outputs:** built homes, phase-inspection sign-offs, payment authorizations.
- **Reports to / checked by:** **Production Manager** (per the sample JD header) — superintendent is field execution, production manager is division-level throughput.
- **Corroboration:** Drees Homes Construction Superintendent posting — https://www.monster.com/job-openings/construction-superintendent-columbus-oh--cef86a0d-4567-414e-ac37-d00ece5b5812 · Procore role overview — https://www.procore.com/library/construction-superintendent

### 4.2 Permit Coordinator (plan-release + jurisdiction seat)
**Source:** D.R. Horton (largest US homebuilder) Permit Coordinator posting — https://aces.umb.edu/jobs/d-r-horton-inc-permit-coordinator/
**Duties:** "coordinate all documents required for submitting and obtaining utility and building permits, water taps and impact fees"; "Execute timely preparation and submission of plot plans, lot inspections, and building permits through various municipalities based on construction deadlines"; "Monitor the complete building plan approval process"; "Distribute construction documents to the Purchasing, Marketing and Construction departments"; "Document and process all plan revisions and coordinate time-frame requirements to consultants"; record into JDE/ERP.
- **Inputs:** master plan set, lot-specific plot plans, revision orders, municipal requirements. **Outputs:** submitted permit sets, permit approvals, distributed construction documents, revision logs.
- **Reports to / checked by:** division leadership ("division contact for permit issues"); deadline-checked against construction schedule.
- **Structural receipts:** M/I Homes runs 60 separate permit-coordinator job slots (https://www.ziprecruiter.com/co/m-i-homes/Jobs/Permit-Coordinator) — this seat exists per division across the industry; Lennar's Sr Permit Coordinator "assist[s] in managing all permit/plan activity in the division" (https://www.indeed.com/q-lennar-coordinator-jobs.html).

### 4.3 Drafting / Architectural Designer (in-house plan production)
**Source:** Lennar Homes CAD Drafter posting — https://talents.vaia.com/companies/lennar-homes/cad-drafter-122527669/ (excerpt via listing: "The CAD Drafter is responsible for the production, maintenance, and coordination of resi[dential plans]" — live page 404s on fetch; title/duty line from the indexed listing). Corroborating: Eagle Homes (Richmond-based semi-custom homebuilder) "Architectural Designer to lead the…" (https://www.indeed.com/q-architectural-cad-l-richmond,-va-jobs.html).
**Duties (typical per listings):** produce and maintain master residential plan sets in CAD/Revit; coordinate options/elevations revisions; feed plot-plan and permit-set variants.
- **Inputs:** product-line standards, municipal corrections, sales/options changes. **Outputs:** master plans, option sheets, permit/plot variants.
- **Reports to / checked by:** drafting/product-development manager (division or corporate product dev); plans checked by permit reviewers and code officials downstream.

### 4.4 Division structure (how the seats arrange)
**Sources:** D.R. Horton posting (distribution of construction documents to "Purchasing, Marketing and Construction departments"; fees reported to "Division Accounting Department") — https://aces.umb.edu/jobs/d-r-horton-inc-permit-coordinator/ · First Time Quality, "Construction Quality Plans: Preparing Your Organization Chart" — https://www.firsttimequality.com/Blog/bid/47262/Construction-Quality-Plans-Preparing-Your-Organization-Chart · project org-chart patterns — https://projectmanagementformula.com/construction-project-org-chart/
**Structure:** division president → department heads (Construction/Production, Purchasing, Sales/Marketing, Accounting, Permit/Entitlements) → PMs/production managers → superintendents (field). Drafting/product-development typically sits above division level or as a division department feeding ALL trades the same master plans — one plan set drives thousands of lots, which is why plan revisions are processed and version-controlled as a formal workflow ("Document and process all plan revisions and coordinate time-frame requirements to consultants," D.R. Horton). QC org charts are project-specific per First Time Quality.

---

## SECTION 5 — CHECKING / QA CULTURE IN ENGINEERING FIRMS

### 5.1 Originator → Checker → Design Verifier → Design Authority (nuclear-grade calc chain)
**Source:** Hanford Tank Operations Contractor Engineering Calculations Manual, TFC-ENG-DESIGN-C-10 Rev B-17 (July 2020) — https://www.hanford.gov/tocpmm/files.cfm/TFC-ENG-DESIGN-C-10_REV_B-17.pdf
**Roles (§3.0):** **Manager** — "Assigns qualified personnel to each role"; "Ensures calculations are complete, accurate, and technically sound"; approves calc scope. **Originator** — prepares the calculation. **Checker** — independent technical check (the manual requires the checker be "sufficiently independent, knowledgeable" in the subject; checker sign-off recorded on the calc cover sheet). **Design Verifier** — third-party verification duty. **Design Authority** — final technical acceptance.
**Scope law:** applies to ALL engineering, design, process, and nuclear-safety calculations **including single-use spreadsheets** — even ad-hoc one-off computation must pass the same chain. Subcontractor/vendor calcs enter through a formal acceptance procedure (§4.6).
- **Inputs:** design requirements, inputs/transient assumptions, software. **Outputs:** checked+verified+approved calculation records with signature matrix.
- **Structural fact:** four independent human checkpoints between "engineer has an answer" and "answer is usable," and the AUTHOR may never be their own checker.

### 5.2 DOT design QC/QA (the public-works checking standard)
**Source:** Louisiana DOTD Bridge Design & Evaluation Manual, Ch.3 Policy for QC/QA (per FHWA/AASHTO NTSB-response guidance, Aug 2011) — https://dotd.la.gov/media/pnob4con/03-ch-3-qc_qa.pdf
**Definitions (verbatim):** **QC** — "Procedures of checking the accuracy and consistency of the calculations and the drawings, detecting and correcting design omissions and errors before the design plans are finalized, and verifying the specifications for the load-carrying members are adequate." **QA** — "Procedures of reviewing the work to ensure the quality control procedures are in place and effective" — QC checks the product; QA checks the checking.
**Process:** Step 1 select a qualified design team — "A supervisor or team leader must be licensed by the State of Louisiana as a professional engineer and must have substantial experience in the design of similar structures"; team members assigned to design AND QC/QA "must be identified by the supervisor"; on large projects multiple people per role but "each individual should be assigned a specific and definable portion." The **design checker** is "the engineer responsible for performing a full technical review of the design calculations, drawings, special provisions including Non-Standard" items.
**Paper trail:** Appendix A Design Criteria Checklist, Appendix B Final Calculation Book Checklist, Appendix C QA Information Package, Appendix D QC/QA Certification, Appendix E **Peer Review Resolution Agreement** (documented dispute resolution when checker and designer disagree), Appendix K Consultant Submittal Review Checklist.
- **Reports to / checked by:** Bridge Task Manager on the owner side reviews consultant QC/QA plans and grades them (Appendix G rating matrix) — even the checking process gets audited.

### 5.3 Independent/peer review mandates (second-tier checks)
**Sources:** Minnesota DOT Quality Management Process manual (Independent Technical Reviews) — https://www.dot.state.mn.us/design/qmp/documents/QMP-manual.pdf · NRC QAP-002 Review of Documents, Reports, and Papers — https://www.nrc.gov/docs/ML1110/ML111010317.pdf · Con Edison QA/QC plan (Project Engineer "responsible for the review and certification of all submittals before transmittal") — https://www.coned.com/-/media/files/coned/documents/mgp/2010-2019/qa-qc-plan.pdf
**Duties:** MnDOT: "Independent Technical Reviews (ITRs) are an opportunity to obtain inp[ut]…" — reviews by staff NOT on the project, with Central Office Pre-Letting coordinating QA verification on deliverables before letting. NRC QAP-002: formal QA review verifying "the requirements… and applicable procedures are met" for any issued technical document. Con Edison: no submittal leaves without a named engineer's review + certification.
- **Structural fact:** every public/regulator-facing delivery chain adds an INDEPENDENT review tier above the producer's own QC — organizational separation is the requirement, not just thoroughness.

### 5.4 Architecture-side QA mirror
**Source:** EwingCole + Shea postings (§3.3 above) — dedicated QA departments with named QA Architects, phase-gate audits (post-DD), redline review of CDs/shop drawings/change orders.
- Corroborated by Turner's model-checking service line ("check for compliance with local building codes, ADA, safety criteria" — https://www.turnerconstruction.com/services/virtual-design-and-construction-bim) and ISO 19650's 5.6.3–5.7.2 gate chain (§2.5).
- **The pattern, all sectors, all sources:** deliverables are worthless until a **structurally independent checker** signs them, and the checker's independence is enforced by ORG CHART (separate department at EwingCole, separate role at Hanford, separate engineer at LADOTD, separate gate in ISO 19650).

---

## SYNTHESIS — THE 15 SEATS THAT MATTER

Mapping the real structures onto an AI-agent engineering-deliverable company (agents doing: plan reading, calculations, CAD/DXF generation, spec verification, optimization iterations, technical memo writing, independent checking). Crew model 5–9 per project matches the observed human crews (DDB PM + 8–10; Bechtel coordinator + discipline specialists; Jacobs coordinator + multi-disc team).

**TIER A — STANDARDS & PIPELINE (one-time setup, then governance)**
1. **BEP/Standards Architect** ← Bechtel BIM Manager (§1.1), Fluor BEP seat (§1.7), ISO lead appointed party (§2.2). Writes the "BEP": naming, coordinates, LOD-by-phase targets, information exchange protocols, deliverable definitions. In agent terms: the fleet's system-prompt and schema author. Runs ONCE per project type, then audits.
2. **Requirements Intake / Appointing-Party seat** ← ISO appointing party EIR flow (§2.1) + AIA G201/G202 protocol forms (§2.6). Converts client ask into machine-checkable exchange requirements + a responsibility matrix ("what info, when, by whom" — ISO 5.4.2). This is the kickoff-parser agent.
3. **CDE / Information Manager** ← ISO information-management function (§2.4), Bechtel ACC administration (§1.2), Fluor CDE admin (§1.7). Owns the common data environment: folders, versions, transmittals, publish cadence, status (WIP/Shared/Published). Pure agent work.

**TIER B — PRODUCTION CREW (5–9 seats per active project)**
4. **Plan Reader / Model Digitizer** ← drafter/technical-designer tier (§3.1, §4.3) — inputs existing plans/survey, outputs structured model data (LOD 200–300 equivalents).
5–8. **Discipline Design Agents (×2–4)** ← Kiewit VDC Engineer (§1.4), designer I/II/III ladder (§3.1). Each owns one discipline: calculations + drawings + takeoffs, iterating to optimization under codes ("apply codes with little supervision"). LOD 300→350 progression = their maturity gates.
9. **Federation / Clash Coordinator** ← Bechtel + Kiewit + Jacobs BIM Coordinators (§1.2, §1.3, §1.8). Aggregates discipline outputs, runs clash/cross-check, maintains the issue log, runs the coordination "meeting" (in agent terms: the merge-and-conflict-resolution pass). Runs the LOD 350 interface checks.
10. **Spec Writer** ← BQE spec-writer role (§3.1), Shea master-spec maintenance (§3.3). Writes/verifies specifications against drawings; the spec-verification agent's mirror seat.
11. **Technical Memo / Reporting seat** ← the deliverable-register duty (Kiewit §1.3) + ISO 5.6.4 review records. Produces the calc books, QA packages, transmittals that every checking culture above demands (LADOTD calculation book, Appendix B).

**TIER C — INDEPENDENT CHECKING (structurally separated from Tier B)**
12. **Independent Calc Checker** ← Hanford checker role (§5.1), LADOTD design checker (§5.2). Reviews calculations without authoring input — must be a DIFFERENT agent instance than the one that computed, with its own pass criteria, per the independence rule every source repeats.
13. **QA/QC Reviewer (cross-discipline + code)** ← EwingCole QA department (§3.3), LADOTD QA definition (§5.2), Turner model-checking (§1.6). Full-document review: drawing/spec consistency, constructability, code/accessibility. Phase-gate audits (post-DD equivalents = LOD 300 gate).
14. **Design Verifier / Authorization seat** ← Hanford design verifier + design authority (§5.1), ISO 19650 5.7.1–5.7.2 authorization (§2.5), Con Edison certification (§5.3). Final acceptance and issue of the deliverable; signs the transmittal. In agent terms: the release-gate agent that can only say yes/no, never edit.

**TIER D — DELIVERY & FIELD LOOP**
15. **Permit/Set Assembly + Construction-Feedback seat** ← D.R. Horton permit coordinator (§4.2), Kiewit Field BIM Manager (§1.5), construction administrator (§3.1). Assembles jurisdiction-specific permit sets from the master deliverable, tracks approval status, ingests field/RFI feedback into revisions. The LOF/LOD 500 as-built loop closes here.

**Crew math at 50–60 seats:** ~6 Tier-A fleet seats (shared services) + ~7 active project crews × 5–7 production seats (Tier B) + ~4–6 floating Tier-C checkers (checker pool assigned across projects, never to their own output) + 2–3 Tier-D delivery seats. That reproduces the real industry shape: one standards layer, many small discipline crews, a hard wall between production and checking.

**THE ONE NON-NEGOTIABLE, FROM EVERY SOURCE:** production seats and checking seats must be structurally independent — different agents, different prompts, the checker prohibited from editing (only accept/reject with findings), mirroring ISO 19650's unsuccessful-check/unsuccessful-review loops, Hanford's author≠checker rule, and LADOTD's peer-review resolution agreement for disputes.

---

## FIVE-LINE SUMMARY — THE STRUCTURAL INSIGHT

1. Every real firm, all sectors, runs the same skeleton: a standards/BEP owner above, small discipline crews in the middle (5–10 per project — matches our crew size), and an INDEPENDENT checking tier below that no producer can self-pass.
2. The LOD 100–500 ladder is the industry's deliverable-maturity contract — AI crews should treat LOD levels as machine-checkable gate criteria, not prose.
3. The highest-leverage seat is not production — it's the Coordinator (federation + clash + logs): one seat that turns N discipline outputs into one deliverable; automatable almost end-to-end.
4. Checking culture is procedural, not heroic: named roles (originator/checker/verifier/authority), written checklists (LADOTD appendices), and dispute-resolution records — a spec an agent QA pool can implement directly.
5. The drafting/production tier is already the industry's outsourced commodity ($18–32K vs $58–75K per seat) — that's the tier AI replaces first; the defensible AI value is the standards layer and the independent-check layer.

*All sources fetched and verified live Nov 10 2026. One source (Lennar CAD Drafter) partially verified via indexed listing excerpt — live URL 404s; flagged inline. Kiewit Lenexa BIM Manager posting closed at fetch; role covered via Kiewit's Field BIM Manager + coordinator postings.*
