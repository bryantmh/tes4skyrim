# Which TES3 journal pages have an authored reader (2026-12-02)

**Question:** can the authored data say when a converted journal objective is
DONE, and who a quest marker should point at? Morrowind has no objectives;
our objective lines are curated imperatives
(`tes5_import/generated/objective_short_text*.json`), and the runtime
completes each one when the next page arrives
([objectives-must-be-displayed](../commentary/morrowind_runtime.md#objectives-must-be-displayed)).
That falsely ticked "Find a copy of 'Progress of Truth'" in `A1_10_MehraMilo`.

**Method** (one-off script, `temp/journal_readers/census.py` + `fallback.py`):
exports merged in load order. A **reader** of page `i` of journal `Q` is a gate
that is false at Q's previous page index and true at `i`: an INFO's journal
conditions (rule type `4`, comparisons `0..5` = `= != > >= < <=`), or a
script's `GetJournalIndex Q op N` test. A reader is classed by what a marker
could point at: an INFO with an `Actor` (NPC); a script on an NPC_/CREA base;
a script on an object base; an INFO gated only by faction/class/race/cell or
nothing (group); a global script. Pages at index 0 are excluded.

## Results (pages not flagged `Finished`)

| | MW + Tribunal + Bloodmoon | + Tamriel_Data + TR_Mainland |
|---|---|---|
| Journals / pages | 752 / 3,351 (2,433 not Finished) | 2,075 / 11,662 (7,994) |
| NPC, by dialogue | 1,584 (65.1%) | 5,767 (72.1%) |
| NPC, by actor script | 39 (1.6%) | 127 (1.6%) |
| Object script | 25 (1.0%) | 62 (0.8%) |
| Group/anyone dialogue only | 49 (2.0%) | 156 (2.0%) |
| Global script only | 5 (0.2%) | 25 (0.3%) |
| **No reader** | 731 (30.0%) | 1,857 (23.2%) |

Of the no-reader pages, most still have an EARLIER gate open (true at `i`,
false at 0, e.g. `>= 10` at page 20): MW chain 502 NPC-dialogue + 13
actor-script + 4 object + 9 group + 2 global, **201 with nothing (8.3%)**;
TR chain 1,351 + 35 + 8 + 12 + 12, **439 with nothing (5.5%)**.

Ambiguity, all pages: distinct NPC readers other than the actor whose result
writes the page — MW chain 0: 2,192, 1: 763, 2: 210, 3: 73, 4+: 113; TR chain
0: 6,222, 1: 3,248, 2: 1,190, 3: 430, 4+: 572. A page's writer is often the
right target (Mehra Milo reads her own page 10, "meet me in the back"): 1,080
(MW chain) and 2,959 (TR chain) pages have the writer as their only NPC reader.

Checked by hand: `A1_10_MehraMilo` 10 → Mehra Milo; 20/30/40 → none (nothing
tests them); 50 → Caius Cosades' report (`Orders`, `A1_10_MehraMilo >= 50`,
which never checks for the book), Galsa Andrano, Mehra Milo, script
`sleepers`. Sampled no-reader pages (`HR_ArobarKidnap` 20, `BM_MoonSugar` 50)
are real: their gates sit at other indexes only.

Not measured: readers inside result-script `if` blocks, how many reader NPCs
are placed more than once, and which of several readers is the real next step.

**Outcome (2026-12-03).** A reader is not a completion signal: many readers
are reminder lines ("meet me in the back" repeats while you have not). Two
rules built on the page writers were measured and dropped: hiding what the
next step does not prove, and keeping a page open while its own next step is
ahead. The runtime still completes every earlier objective
([objective-completion](../commentary/morrowind_runtime.md#objective-completion)).
