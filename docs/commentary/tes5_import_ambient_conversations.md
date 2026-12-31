# tes5_import/dialogue/ambient - Oblivion's ambient NPC-to-NPC conversations

**Code:** `tes5_import/dialogue/ambient/` (`lines.py`, `translate.py`, `voices.py`,
`people.py`, `logic.py`, `walk.py`, `discover.py`, `scene.py`, `records.py`,
`__init__.py`), the voice copies in `asset_convert/audio/audio_converter.py`, and
`DEFAULT_INTERRUPT` in `tes5_import/packages/converter.py`.

Oblivion's NPCs talk to each other: two NPCs near each other exchange a greeting,
a rumor, a reply, and goodbyes.  Skyrim has no such scheduler, but it has a
native vessel for the same thing: the Story Manager's **Actor Dialogue (ADIA)**
event starts a quest whose two aliases are the two actors, and the quest's scene
speaks the lines.  No script, poll, timer or global is involved.

The design comes from a user-submitted specification and plugin
(`TES4AmbientConversations.esp` v7.2, 309 quests), which its author confirmed
in-game in Cyrodiil towns and inns, the Imperial City and the Shivering Isles.
This package builds the same thing inside the converter, generically, from the
converted plugin's own records.  The record layouts (QUST, SCEN, Shared Info,
SMBN/SMQN) are copied from that verified plugin.

## Contents

- [Oblivion's rules](#oblivions-rules)
- [The conversation graph](#the-conversation-graph)
- [What is converted](#what-is-converted)
- [The walk](#the-walk)
- [Condition translation](#condition-translation)
- [Existence conditions](#existence-conditions)
- [Scene compilation](#scene-compilation)
- [Records](#records)
- [Voice files](#voice-files)
- [Random conversations package flag](#random-conversations-package-flag)
- [Speed and a stable result](#speed-and-a-stable-result)
- [Known limits](#known-limits)

## Oblivion's rules

- A conversation starts only with a HELLO line whose Link From is blank; every
  later line must name the previous topic or ANY in its Link From.
- The next speaker comes from the line's DATA: Target, Self, or Either (modelled
  50/50).  The next speaker picks at random among the Link To topics it has a
  valid line in; with none, it says GOODBYE.
- Inside a topic, lines are ordered by owning-quest priority, then record order;
  the first valid line wins, except that a run of valid Random lines is one
  uniform pick, closed by a Random End line.
- A Goodbye-flagged line ends the conversation; a GOODBYE line whose Link To
  names GOODBYE hands back to the other speaker, who says a return goodbye.
- A **pairing variable** links an opener to its reply: the setter's result
  script runs `set Quest.VAR to 1`, the reply is conditioned
  `GetQuestVariable Quest VAR == 1`.  In Skyrim this becomes structure: the path
  itself knows the variable is set.
- An NPC whose current package has Skip Fallout Behavior neither starts nor joins
  a conversation; on any other package it can be drawn in.

## The conversation graph

`lines.Graph` reads every DIAL, QUST and INFO into topics of `Line`s in pick
order.  A line carries its owning quest's own conditions in front of its own
(Oblivion evaluates quest conditions first; the converter's regular dialogue
does the same through `quest_dialog_ctdas`).

<a id="running-quests"></a>Oblivion offers a quest's lines only while the quest
runs.  The scenes speak every line through one holder quest that always runs, so
a line of a quest that is not start-enabled (571 of the 1,893 greetings), or that
some script stops (229 quests), carries `GetQuestRunning` of its own quest first.

A line is **clean** when its result script is empty or only
`set <quest>.<var> to <n>` statements on **hand-off variables** -- variables a
line sets AND a line condition reads.  A `set` on a variable only a quest script
reads (MQ13's `convDone`, TG03's `TrackConversation`) advances a quest, so such a
line is not clean.  Unclean lines never appear in a conversation.

## What is converted

`discover.Discovery` finds three kinds of conversation.  Each is a builder:
`build(steps)` walks it with that many topics allowed past its forced opening,
so a scene past the phase limit is rebuilt shorter.

- **Rumor** -- one per pairing variable (and setter topic and route).  The
  greeting pool is every starter whose Link To reaches the setter's topic
  (direct shape), or reaches a question topic whose lines link to it
  (question-led shape: greeting, "What's new with you?", rumor, reply).  After
  the reply: one in-between topic (NeutralReceive, TRANSITION) and the goodbyes.
  Setters are included only when their Link To reaches a reply topic.
- **Unpaired** -- one per (entry topic, owning quest) of the entry lines that
  set nothing and link to no other entry topic.  This produces the Golden Saint
  and Dark Seducer dismissals ("Away, mortal...") and Oblivion's unpaired rumor
  content (FGConversations, NQDWilderness, ...), each followed by its reaction.
- **Family** -- one per owning quest of the starters that lead to no rumor:
  pinned chains (Blades, Mages Guild, Dark Brotherhood sanctuary, SE37 Highcross,
  guard talk, Kvatch refugees) and greet-only openers.  A starter with no Link To
  starts a greet-and-goodbye only when it pins no speaker: a quest greeting that
  names its speaker with `GetIsID(npc) == 1` and leads nowhere is the quest's
  greeting of the player ("The lifter of curses returns!"), while an unpinned one
  addresses whoever is near (beggars, the palace knights, the Saints).
  A family whose own-quest closure contains an unclean line advances a quest and
  is left to the NPCConv driver (`dialogue/conversations.py`), as are the HELLO
  heads that driver replays.

**Blocking.** A family starter that outranks every rumor greeting (higher quest
priority) wins Oblivion's greeting pick, so its speaker never gossips.  The
rumor node of the Story Manager carries the negation of every such starter on
the initiator, in CNF.

<a id="small-talk"></a>**Small talk.** Six families share their quest with
rumor greetings: "How are you?" and "How goes it?" are 4 of the 52 starters of
`Generic`, the lowest-ranked greetings of all.  Oblivion picks among the whole
pool, so these families do not block rumors.  Each gets a branch before the
rumors that passes a `GetRandomPercent` roll of its share (8% for `Generic`),
and all are listed once more after the rumors, for a pair with no rumor to tell.
The first version put every family ahead of every rumor, and the Roxey Inn heard
nothing but small talk.

## The walk

`walk.Walk` unrolls Oblivion's rules into decision nodes.  At a node one speaker
picks among topics; each topic's pool is split into **parts** by the node each
line leads to (who speaks next, where its Link To goes, the Goodbye flag, the
variables it sets).  Parts that lead to the same next node are one part.  An
Either line contributes half its weight to each speaker's successor.  A node
whose real options all fail falls back to GOODBYE.  Nodes with identical pools,
state and successors are one node, so one goodbye tail serves every path that
reaches it.

A pool is cut after a line that always wins: non-random, no conditions, and
recorded for every conversation voice -- nothing after it can ever be picked.

## Condition translation

`translate.Translator` resolves what is constant for two NPCs before converting
through `base/conditions.convert_ctda`:

| TES4 | Result |
|---|---|
| `GetIsID(player)` on either actor | false: neither actor is ever the player |
| `GetDead` | 0: both actors stand and talk |
| `GetDisposition` | 50: no relationship record exists, so every pair is neutral |
| `GetQuestVariable` of a hand-off variable | read from the path's own state |
| any other `GetQuestVariable`, `GetScriptVariable`, `GetActorValue`, `GetFactionRankDifference` | the line is unusable |
| `GetPlayerInSEWorld` | membership in the speaker's second bounty-realm faction (`record_types/crime.py`), else 0 |
| a function with no TES5 form | the line is unusable -- never a looser line |
| run on target | run on the other actor's alias |

`GetInCell` prefix families are expanded by `base/cell_family.py`, exactly as for
the converter's regular dialogue.

## Existence conditions

Skyrim silently skips a dialogue action whose topic has no valid line and the
scene carries on; Oblivion never skips.  Every step is therefore guarded by the
condition "some line of this part is valid for this speaker".

`people.People` is every placed or levelled NPC_ with a converted race voice;
identity, faction (with rank), race, sex, class and voice type are fixed per NPC,
so an atom on the speaker testing one of them is a bitmask.  `logic.any_of`
distributes the OR of the lines into CNF, drops every clause no real NPC can
falsify, and absorbs implied clauses.

A condition is exact when it fits the CTDA budget (48 on a phase, 160 on the
Story Manager event).  Past that, world state (quest stages, cells, globals) is
taken as satisfiable and, in order: no condition when every NPC of the head's
voice group has some line (computed directly on the NPC bitmasks); the
attribute-only CNF when it fits; the NPCs with no line excluded by
`GetIsID(npc) == 0` when there are few enough; else nothing, counted as
"heads without an existence check" in the build log.  The hour is handled by
the scene's hour bands.

Measured on Oblivion.esm: GOODBYE pools (35-54 lines) have exact CNFs of 400 to
1,300 CTDAs even over NPC attributes alone, because every race, faction and
voice gate multiplies; the direct gap test shows most voice groups have no gap
at all.  With it, 504 heads build without a check (from 10,064 without it).

**Blocking** (4,448 CTDAs) negates each outranking starter exactly, its recorded voices
included; a starter nobody recorded cannot be said and blocks nothing.  The first
version allowed 8 CTDAs per starter and, past that, took its world conditions as
holding, and it counted unrecorded starters: MS45's leftover "I think we should
get out of here, quick!" has no recording and no condition, so it blocked rumors
for every citizen, and no rumor could start in the Roxey Inn.

<a id="opening-check"></a>The **forced opening** -- the greeting, the question, the setter -- goes on the
quest's Story Manager event conditions (run on the event actors R1/R2): the quest
never starts for a pair that cannot say it, and the Story Manager tries another
quest, which is Oblivion picking another topic.  This check is always exact,
world state included, because nothing downstream catches a wrong one: a silent
opener counts as spoken, so the pair only says goodbye.

285 of the 407 openings do not fit one CNF (a pool of 29 lines needs 4,740
CTDAs).  Such a pool is halved until each part's CNF fits 300 CTDAs, 2 to 12
parts, and the quest is listed under one quest node per part, each node carrying
its part's CNF.  Vanilla lists 55 quests under several nodes the same way.
Quests with the same split share the nodes.  Quests with two splits sit under a
branch of their own, so their many nodes weigh as one in the random pick; there
the split most quests share (the greeting) is checked once, on a branch, and the
other one on the quest nodes below it.

The first version let such an opening through unchecked.  In game (Roxey Inn, a
new character) three families then started for every pair, since their greetings
need finished Daedric quests or a faction rank, and all ten lines heard were
goodbyes.

## Scene compilation

`scene.Compiler` orders the nodes parents first and gives every part head phases.
A head starts only if the path reached its node (an OR of
`IsSceneActionComplete` over the heads that lead there), no earlier head of the
node ran, the speaker has a line in the part, and a random roll lands in the
part's share.

Shares are Oblivion's pick odds, computed per NPC class (NPCs no fixed atom of
the pool tells apart) and per hour band (the day cut at every GameHour the pool
tests): a uniform pick among the available topics, then the in-topic pick with
its Random runs.  Each class turns its odds into sequential shares
`p_i / sum(p_j, j >= i)`; a voice type's share is the average over the NPCs that
have the part, since only they reach its head.  Shares are rounded to 5%, and
voice types with equal shares in equal hour bands share one head phase.  The last
available part needs no roll.

<a id="uncertain-lines"></a>A line whose condition depends on the world (a quest
stage, the listener, the cell) may turn out not to hold when its turn comes.
The parts after it therefore keep a share for that case, computed without the
earlier parts' world-dependent lines, and the parts most sure to have a line are
tried last, so a node does not end silent.  The first version took every such
condition as holding: one test greeting for a dead listener ("That's a real
shame."), first in its pool and not Random, took the whole share, and "How are
you?" and "How goes it?" got no phase at all.

A scene has at most 62 phases (vanilla's largest); a walk past that is rebuilt
with one step fewer.

## Records

- `TES4ACShared` (Start Game Enabled, priority 40, in the `.seq`): one IDAT topic
  per source topic holds each line once, with its text and voice.
- One quest per conversation: priority 30, `ENAM ADIA`, the event conditions
  between the first NEXT and ANAM, two aliases (`Starter` from R1, `Partner` from
  R2, flags Allow Reserved).
- One scene per quest, flags Begin on Quest Start | Stop Quest on End | 0x4, one
  dialogue action per phase.
- Scene topics (category Scene, SNAM `SCEN`) owned by the quest -- a scene only
  plays its own quest's topics -- holding Shared Info references (`DNAM`) with
  the line's conditions, its Random / Say Once / Random End flags copied.
- Story Manager: one branch under the ADIA event node (Skyrim.esm `00015FCE`),
  after the last vanilla child (`001092DE`), requiring both actors to speak a
  converted voice; a Random branch of quest nodes for the families, then one for
  rumors and unpaired lines carrying the blocking conditions.  Every child may rerun after
  24 hours; `RNAM` stores hours times 24 (vanilla: 576 for a day on 250 of 346
  quests, 24 for an hour), as xEdit's 1/24 scale says.

FormIDs are derived from authored data: the conversation key (quest EditorID and
variable, or topic and quest EditorIDs), and source INFO FormIDs.  The pass runs
after every other derivation, including the late creature bindings and the
packages' keep copies: a hash collision rehashes the key derived LATER, so the
~274,000 new ids placed last can only ever move each other, never an existing
record.  Run before the keep copies, it moved 106 of them.

The graph is snapshotted before the regular dialogue pass, which strips Link To
entries into the NPC-to-NPC topics it drops and reparents the NPCConv driver's
heads.

Measured on Oblivion.esm: 407 quests (305 rumor, 59 unpaired, 43 family), 3,567
shared lines, scenes of 3-53 phases, 0 dangling references, and 15,050 voice
copies made by the sound stage.

### <a id="one-topic-for-equal-conditions"></a>One topic for equal conditions

A phase is keyed by its speaker, its lines and the whole state of the walk. Two
phases often differ only in state none of their lines test, so they need the same
topic: `_scene_topics` shares one whenever `state_read` is equal for every line.
A topic whose lines do test the difference gets a FormID of its own, keyed by what
they read, and conditions from that phase's state.

Until 2026-12-31 the cache compared the whole state while the FormID was made from
the speaker and lines alone, so Oblivion.esm carried 920 DIAL and 76,478 INFO
records written again under an id already used.

### <a id="a-pair-on-a-stair"></a>A pair on a stair

**Code:** `records.py` (`_within_reach`).

Shivering Isles SE05 (2026-12-28): Anya Herrick met a guard on the palace steps, both stopped facing each other, and
neither spoke or moved again for the rest of the day, so the quest's next step never came. The engine (1.6.1170) uses
one number, `iAISocialDistanceToTriggerEvent` (200), in two different ways:

- The initiator's walk is a path request with an arrival range of 180 to 220. On the steps she had arrived, 210 to
  219 away on the flat, so every further request was finished before its first step.
- The scene of an ADIA quest then waits (`+0xB2`), and only 0x71f950 lets it go: when the two are less than 200 apart
  in three dimensions. They stood 226 to 255 apart (57 to 144 of it height), so it waited for good.

Nothing ends the package or the quest while the scene waits. So the Partner alias carries the engine's own test as a
condition, `GetDistance(Starter) < 200`: a pair that could not begin gets no quest. Measured in the Roxey Inn by changing
the loaded condition's value: at 200, 4 to 11 talks in 75 seconds of test time; at 1 (every pair refused) none, and nobody
stopped for one, because the game makes the package only for a quest that can start; back at 200, the talks returned. On the
steps: two of four sessions froze before, none of the 9 logged ones after. Vanilla puts conditions on event-filled aliases 3,482 times.

## Voice files

A line is gated to the voice types that hold a recording of it
(`voices.recorded_voices`, routed exactly as the sound stage routes the file).
The shared copy of a line is voiced under the holder's quest and topic, so the
importer writes `<plugin>.voicecopies.txt` to the plugin's ledger (source INFO ->
holder prefix and FormID) and the sound stage copies each converted recording to
that name.

## Random conversations package flag

Skyrim offers an actor to the ADIA event only when its running package allows
Random conversations (PKDT interrupt flag `0x02`).  Every converted package
carries it (`DEFAULT_INTERRUPT = 0x0046`) except those with TES4's Skip Fallout
Behavior.  See [tes5_import_package.md](tes5_import_package.md#skip-fallout-behavior).

## Speed and a stable result

Compiling the scenes is the slow part of an Oblivion import. Under the same load the first version took 266 s and
this one 44 s, with byte-identical records. What did it: a node's result is cached and shared by every quest that
walks through it; atoms are bitmasks over NPCs and clauses are bit sets; voice groups and packed conditions are
cached.

A second pass (2026-12-28) took another 25% of its CPU time (old and new in turn on the same inputs: 53.0 and 45.0 s
against 40.1 and 33.5 s), with the same scenes. The existence CNF is kept by what its lines read of the state, not by
the whole state (5,171 of 7,372 questions were repeats); `_absorb` compares a clause only with those filed under one of
its atoms; and a node's pick odds are computed once for all NPC classes that the same lines apply to. It is still the
import's longest single-core step.

The first version's output also changed with Python's hash seed, because live alternatives were kept in a set.
They are kept in dict order now; three seeds give the same records.

## Known limits

- Built for masterless plugins only; a plugin with masters voices its rumors
  from its master's recordings, which its own sound stage does not hold.
- Continuation after an in-between line into a new rumor collapses to GOODBYE:
  a scene is one exchange.
- Greet-back (a greeting that links back to HELLO) is not modelled.
- Disposition is resolved at 50 because the converter writes no relationship
  records; if it ever does, re-derive the tiers from GetRelationshipRank toward
  the other alias.
- A goodbye can still be silent for a speaker with no goodbye line at all.
