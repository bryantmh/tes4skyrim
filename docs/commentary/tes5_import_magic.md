# tes5_import/record_types/magic.py - magic conversion

**Code:** `tes5_import/record_types/equipment.py`, `tes5_import/record_types/magic.py`, `tes5_import/record_types/magic_variants.py`, `tes5_import/record_types/magic_art.py`, `tes5_import/generated/vanilla_mgef_data.py`, `asset_convert/character/skyrim_overrides.py`

## Contents

- [The problem Phase 1 solved](#problem-phase-1)
- [The four defects, in priority order](#four-defects-priority-order)
- [Path to complete conversion](#path-complete-conversion)
- [Casting type and delivery follow the owner](#owner-casting-type)
- [An Ability draws almost no hit visuals](#ability-hit-visuals)
- [Effect families: HasMagicEffect tests a keyword](#effect-families)
- [An effect on the caster takes no area](#self-area)
- [Magic art](#magic-art)
- [Effect shader particle counts](#effect-shader-particles)
- [A shader that names no particle texture draws no particles](#effect-shader-no-particles)
- [Fallout's effect shaders](#effect-shader-tail)
- [Impact data](#impact-data)
- [Menu display object](#menu-display-object)
- [Rules for working in this area](#rules-working-this-area)
- [Enchantment charge (ANAM to EAMT)](#enchantment-charge-eamt)
- [Weapon skill and stagger](#weapon-skill-and-stagger)
- [No Magnitude makes a value modifier apply 1.0](#no-magnitude-forces-one)
- [Which way a value effect moves, and how far](#value-direction)
- [Casting a buff again replaces it](#recast)
- [Open, Lock and Dispel work at their authored strength](#open-and-lock)
- [Reanimate raises a humanoid of any level](#reanimate)
- [Morrowind's elemental shields](#elemental-shields)
- [A Self effect of a spell cast at someone else](#self-half)
- [An effect that names no value moves Health](#no-actor-value)
- [Fallout's effects name their own value](#fallout-values)

Status as of 2026-07-31. Measured with `python tools/audit/magic_audit.py export/<Plugin>`
(written alongside this doc; re-run it after every change in this area).

**Phase 1 is DONE (2026-07-31).** `MGEF` is a converted record type
(`tes5_import/record_types/magic.py`); the numbers below are the *before*
picture, kept because they are what the remaining phases are measured against.
Current state:

| | Oblivion.esm | Nehrim.esm |
|---|---|---|
| source MGEF records | 145 | 149 |
| converted as our own MGEF | **145** | **149** |
| unmapped → effect dropped | **0** | **0** |
| records losing ALL effects → filler | **0** | **0** |
| phantom table keys (no export uses them) | **0** | **0** |

## The problem Phase 1 solved
<a id="problem-phase-1"></a>

`MGEF` was in `SKIP_TYPES`. Because no magic effect was ever converted, every
effect on every SPEL/ENCH/ALCH/INGR/SGST was re-pointed at a **vanilla Skyrim
MGEF** through a flat 4-char code table (`MGEF_CODE_TO_SKYRIM` /
`MGEF_AV_CODE_TO_SKYRIM` in `skyrim_overrides.py`), and anything the table
could not name was **silently dropped** (`_pack_effects`,
`record_types/equipment.py`).

Measured fallout, before the fix:

| | Oblivion.esm | Nehrim.esm |
|---|---|---|
| source MGEF records | 145 | 149 |
| mapped to a vanilla effect | 74 | 75 |
| **unmapped → effect dropped** | **71** | **74** |
| distinct Skyrim targets used | 51 | 51 |
| records losing **ALL** effects → filler | **382** | **356** |
| SPEL effects dropped | 375 / 1856 (20.2%) | 274 / 1138 (24.1%) |
| ENCH effects dropped | 298 / 2411 (12.4%) | 246 / 2745 (9.0%) |

382 Oblivion records (201 SPEL, 154 ENCH, 22 ALCH, 5 INGR) converted to a
zero-magnitude `AlchRestoreHealth` filler — they existed, they were castable,
and they did nothing. **330 NPC spell-list entries pointed at one of the 201
gutted spells.** Every summon spell in the game was in that set.

The one thing that is *not* a gap: the summon/bound targets are all real
records this pipeline already converts — of 118 MGEFs carrying an `AssocItem`,
33 resolve to a CREA, 13 to a WEAP, 8 to an ARMO, 4 to an NPC\_ (the remaining
60 are actor-value indices, not FormIDs). And all 22 `meshes/magiceffects/*.nif`
are already converted and sitting unused in `output/`.

## The four defects, in priority order
<a id="four-defects-priority-order"></a>

### 1. Whole effect families are dropped because MGEF is never converted

The flat table can only express "Oblivion effect X behaves like Skyrim effect
Y". That works for value modifiers (Restore Health → `AlchRestoreHealth`) and
fails completely for effects whose behaviour is *parameterised by a FormID the
source record carries*:

- **All 33 summons** (`Z001`–`Z019`, `ZCLA`, `ZDAE`, `ZDRE`, `ZFIA`, `ZFRA`,
  `ZGHO`, `ZLIC`, `ZSCA`, `ZSKE`, `ZSPD`, `ZSTA`, `ZWRA`, `ZXIV`, `ZZOM`, …).
  Each is `AssocItem` = the creature to summon. There is no "summon *anything*"
  vanilla effect to point at, so all 33 are unmapped and dropped.
- **Bound weapons/armor** (`BWSW`, `BACU`, `BW01`–`BW08`, `MYHL`): `AssocItem`
  = the WEAP/ARMO to conjure.
- Effects with a plain Skyrim archetype that simply has no vanilla
  value-modifier stand-in: `OPEN` (16 uses), `DSPL` Dispel (55), `TURN` Turn
  Undead (32), `NEYE` Night-Eye (41), `CHRM` Charm (23), `WABR` Water Breathing
  (48), `WAWA` Water Walking (37), `DIAR`/`DIWE` Disintegrate (57).

Skyrim's MGEF `Archtype` enum covers essentially all of these — `18 Summon
Creature`, `17 Bound Weapon`, `16 Open`, `2 Dispel`, `24 Turn Undead`,
`12 Light`, `35 Cloak`, `21 Paralysis`, `1 Script`
(`wbDefinitionsTES5.pas:8145`). The conversion is *possible*; it just requires
emitting MGEF records instead of aliasing to vanilla ones.

### 2. 17 of the 100 table entries are codes that do not exist

The map was written against effect names rather than against the export.
These keys match **no MGEF in either Oblivion or Nehrim** and can never fire:

```
BACT RFDG SMAC SMBO SMCL SMDM SMFL SMFR SMGH SMLI SMSK SMSP SMZB
TNUN WBUA WKFW WKSK
```

The real Oblivion codes for those concepts are `ZFIA`/`ZFRA`/`ZSTA`/`ZDRE`
(summons), `TURN` (turn undead), `WABR` (water breathing), `WKFI`/`WKSH`
(weaknesses) — all of which are in the *unmapped* list. So the summon entries
in the table look like coverage but contribute nothing, while the codes the
game actually uses fall through to 0. `BACU` (Bound Cuirass, 8 uses) is
unmapped while the phantom `BACT` is mapped.

**Every new entry must be validated against `export/*/MGEF.txt`**, not against
a name. `tools/audit/magic_audit.py` reports phantom keys.

### 3. ~~The vanilla DATA blobs are truncated — 96 bytes where 152 are required~~ — FIXED 2026-07-25

`tes5_import/generated/vanilla_mgef_data.py` claimed "152-byte DATA hex" in its
docstring. Every one of its 80 blobs was **96 bytes**.

Cause: `tools/generators/gen_vanilla_mgef_table.py:read_dump` did
`line[9:].split('...')[0]`, and the generic hex fallback in the dump writer
truncates at 192 chars (`tools/esm/tes5_esm_reader.py`) — so the `...` split
silently discarded the tail instead of failing.

Consequence: every MGEF synthesized by `magic_effects.aimed_variant()` was
written with a 96-byte DATA, missing the 14 fields from offset 96 to 151:
`Hit Effect Art`, `Impact Data`, `Skill Usage Multiplier`, `Dual Casting
Art/Scale`, `Enchant Art`, `Hit Visuals`, `Enchant Visuals`, `Equip Ability`,
`Image Space Modifier`, `Perk to Apply`, `Casting Sound Level`, and `Script
Effect AI Score/Delay`.

Resolved by Phase 0 below — all 80 blobs are now full 152-byte structs,
byte-verified against the dump they are generated from.

### 4. All per-effect art, sound and counter-effect data is discarded

Per MGEF, the source carries and the conversion drops:

| field | Oblivion MGEFs carrying it |
|---|---|
| `Model.MODL` (cast art) | 141 |
| casting/bolt/hit/area sounds | 144 |
| `EffectShader` / `EnchantEffect` | 83 |
| `AssocItem` | 118 |
| `Light` | 87 |
| counter effects (ESCE) | 41 |

`EFSH` *is* converted (`record_types/world.py:856`) but nothing references the
result for magic, because no MGEF is written. The 22 magic-effect meshes are
converted and unused. Since the mesh pipeline is now solid, this data is
recoverable — it just has nowhere to land today.

Note also that `EFSH` conversion itself is partial: it writes a 128-byte DATA
populated only through offset 44 (flags, fill color, 6 fill-alpha floats) and
zeroes the rest.

Supporting record types with **no writer at all**: `ARTO`, `RFCT`, `IPDS`,
`EXPL`, `PROJ`, `HAZD`. `ARTO` (art object) is what Skyrim uses for
casting/hit art — it is the destination for those 141 `Model.MODL` paths.
(`SCRL` gained one in Phase 1: sigil stones and enchanted books both write it.)

## Path to complete conversion
<a id="path-complete-conversion"></a>

Ordered so each phase is independently shippable and testable. Phase 0 is a
prerequisite for everything after it.

### Phase 0 — Fix the truncated DATA table (prerequisite) — DONE 2026-07-25

1. **Typed MGEF DATA decoder** (`_dec_mgef_data` in `tools/esm/tes5_esm_reader.py`,
   registered as `('MGEF', 'DATA')`). It emits the hex **untruncated** plus all
   38 named fields with the archetype enum resolved, so the dump is both
   lossless for the generator and readable for analysis. Adding a typed decoder
   rather than raising the global 96-byte hex cap keeps every other record
   type's dump size unchanged.
2. **Regenerated** `references/Skyrim.esm/MGEF.txt` from the real
   `Skyrim.esm` — 950 records, every `DATA.hex` now 152 bytes.
3. **Generator now fails loudly** — `read_dump` no longer does
   `split('...')`; a blob that is not `MGEF_DATA_SIZE` raises `SystemExit`
   naming the offending effects and the exact regeneration command. The
   "wanted FormID not in Skyrim.esm" case is called out as a mapping table
   pointing at an effect that does not exist.
4. **Consumer asserts too** — `magic_effects.aimed_variant()` raises rather
   than writing a short DATA, so a bad table can never reach the output ESM.
5. The generated module now exports `MGEF_DATA_SIZE` alongside the table.

Verified: all 80 blobs are 152 bytes and match the dump **byte-for-byte**
(80/80); a synthesized clone writes a 152-byte DATA with Casting Type=1,
Delivery=2 (Aimed), a real projectile, zeroed counter count, and an intact
tail (`DualCastScale == 1.0` at offset 112 — past the old 96-byte cut).
Re-truncating the dump reproduces the original bug and the generator now exits
1. Regression tests: `TestVanillaMgefDataSize` in `tests/test_import.py`.

Immediate benefit: the aimed-variant clones stop shipping a malformed DATA.

### Phase 1 — Convert MGEF as a real record type — DONE 2026-07-31

`'MGEF'` is out of `SKIP_TYPES`; `convert_MGEF` lives in
`tes5_import/record_types/magic.py` and emits `EDID`, `VMAD`, `FULL`,
`DATA` (152 bytes, FormVersion 44), the `ESCE` array and `DNAM`.

What actually shipped, beyond the sketch below:

1. **Archetype table, validated against the export.** `EFFECT_ARCHETYPES` maps
   all **161 codes** any export defines (Oblivion 145, Nehrim 149,
   Morrowind_ob's masters, the DLCs) to a `(archetype, actor value)` pair. Zero
   missing, zero phantom — enforced by
   `tests/test_import.py::TestMgefConversion::test_every_source_effect_code_has_an_archetype`,
   which reads `export/*/MGEF.txt` rather than trusting a name. The 17 phantom
   keys are deleted from `MGEF_CODE_TO_SKYRIM`, which now survives only as the
   fallback for a plugin whose MGEFs were never exported.

2. **Per-actor-value variants.** Oblivion parameterises one MGEF by the
   attribute or skill each *effect* names — a single `DGAT` is Damage Strength
   on one spell and Damage Endurance on the next, because the AV lives in the
   item's EFIT. Skyrim moved the AV **onto the MGEF**, so a single converted
   `DGAT` could only ever damage one stat. `build_av_variants()` emits one MGEF
   per `(code, actor value)` pair the plugin actually uses (**100 for Oblivion,
   100 for Nehrim**) covering 1,897 effect uses across 8 codes, and names them
   what the item card said: "Damage Strength", not "Damage Attribute".

3. **Script-effect (`SEFF`) variants — Phase 4, brought forward.** `SEFF` was
   the single most-dropped code (143 uses in Oblivion, 176 in Nehrim) and it
   had to land here, because a TES4 script effect names its script **per
   effect** (`ScriptEffect[i].FormID` on the owning record), not on the MGEF.
   `build_seff_variants()` emits one archetype-1 MGEF per distinct
   `(script, delivery)` pair with the converted `ActiveMagicEffect` attached as
   a `VMAD` — **78 for Oblivion, 100 for Nehrim, 34 for Morrowind_ob**. The
   VMADs come from `object_scripts.build_magic_effect_script_plan()`, which is
   where the property-resolution machinery already lives.

4. **AssocItem is type-checked, not copied.** `wbMGEFAssocItemDecider` reads
   Assoc. Item for **10 archetypes only**, and each expects a specific record
   type — Summon Creature an `NPC_`, Bound Weapon a `WEAP`/`ARMO` (what the
   field *accepts*; the engine only implements weapons — see
   [Bound items](#bound-items)). The
   converter resolves the TES4 FormID through a plugin-wide index
   (`_build_assoc_item_index`, masters included) and drops it under any other
   archetype rather than writing a meaningless FormID. Two Oblivion summons
   point at an **LVLC**, which converts to an `LVLN` the archetype rejects, so
   the list's lowest-level entry stands in (chased transitively through nested
   lists).

5. **Dependent plugins read the master's effects.** A plugin like
   Morrowind_ob.esm defines **no MGEF at all** yet has 109 items carrying
   script effects. The effect index, the AssocItem index and the ENCH index all
   merge `ctx.master_export` the same way the outfit index does — without it
   every effect in such a plugin resolved to nothing.

Two defects surfaced while verifying and were fixed in the same pass:

- **Enchanted books were unusable paper.** A TES4 BOOK carrying an `ENAM` is a
  scroll, and Skyrim's BOOK record has **no field for an object effect** — so
  **503 scrolls** across the three plugins (307 Oblivion, 62 Nehrim, 134
  Morrowind_ob) converted to blank books that could never be cast, the Scroll
  of Icarian Flight among them. `convert_BOOK` now emits a **`SCRL`** for those,
  copying the ENCH's effect list onto it (SCRL carries its effects directly),
  and `import_main` files each record by the signature its own bytes carry
  rather than by a per-signature `TYPE_MAP` entry.

  <a id="scroll-text"></a>**A scroll's DESC is plain text**
  (`book_text.plain_text`). The book's text is HTML, and the inventory item
  card renders none: it drops the angle brackets and quoted values and prints
  the rest, so Icarian Flight read "DIV ALIGNFONT COLORFROM THE EARTH ... /FONTBR"
  in game. The words are kept, with tags removed, line breaks as spaces and
  entities decoded. Every vanilla SCRL's DESC is empty; the card then shows
  the effect text instead. A BOOK keeps its HTML, which the BookMenu renders
  (`book_text.fix_book_html`).
  <a id="book-pictures"></a>A picture's `width=440` counts in Oblivion's books without quotes. Skyrim's BookMenu ignores such
  a value and shows every picture as a stamp some 60 units wide: Redguard's star maps, the Black Horse Courier's headers. The text
  field of `Interface/book.swf` is 300 by 475, so a size is quoted and scaled down to the page, its shape kept: 54 of
  Oblivion's 299 pictures, all 3 of Nehrim's and Redguard's 20 are over 100 wide. A picture as wide as the page that opens the book, with no
  line break before it, is not drawn at all, vanilla's own `DBHand.png` neither (21 forms of page opened in game, 2026-12-25):
  it gets one. A break after it changes nothing. `<div align>` is not honored (`<p align>` is), so Oblivion's centered titles
  stand on the left.
- **`tools/esm/tes5_esm_reader.py` had EFIT Area/Duration swapped**, which made
  every dump of a converted spell look wrong. TES5 EFIT is Magnitude, **Area**,
  **Duration** (xEdit `wbEFIT`); settled by census — all **427 vanilla ALCH
  effects** write 0 at offset 4 and 30/60/300/720 at offset 8, which are potion
  durations, and potions have no area. The writer was always correct.

**Archetype legality.** Vanilla Skyrim.esm never uses archetypes 2 (Dispel),
15 (Lock), 16 (Open) or 24 (Turn Undead), so a census cannot license them.
They are legal anyway: `DispelEffect`, `LockEffect`, `OpenEffect` and
`TurnUndeadEffect` are all present in SkyrimSE.exe as RTTI classes with real
vtables and constructors (read via `tools/disasm/skyrim_disasm.py --find Effect`
against the GOG build). Don't "fix" them back to a value modifier.

Original field-derivation sketch, still accurate:

Field derivation (TES4 offsets from `tes4_export/record_types/equipment.py:219`,
TES5 from `wbDefinitionsTES5.pas:8195`):

| TES5 field | off | source |
|---|---|---|
| Flags | 0 | remap TES4 flag bits (they differ — TES4 0x8 = MagnitudePercent, TES5 0x8 = Snap to Navmesh) |
| Base Cost | 4 | `DATA.BaseCost` |
| Assoc. Item | 8 | `DATA.AssocItem`, load-order remapped, **only when the archetype uses it** |
| Magic Skill | 12 | `DATA.School` → Skyrim AV (Alteration/Conjuration/Destruction/Illusion/Restoration; Mysticism has no equivalent — fold to Alteration) |
| Resist Value | 16 | `DATA.ResistValue` → Skyrim AV |
| Counter Effect Count | 20 | `len(ESCE)` — must match the array exactly |
| Casting Light | 24 | `DATA.Light` |
| Hit/Enchant Shader | 32/36 | converted `EFSH` from `DATA.EffectShader` / `DATA.EnchantEffect` |
| **Archtype** | 64 | from the effect code (table below) |
| Actor Value | 68 | from the effect's TES4 attribute/skill AV |
| Projectile | 72 | needed for aimed delivery (see Phase 3) |
| Casting Type / Delivery | 80/84 | from the TES4 flag bits Self/Touch/Target |

The archetype table replaces the current FormID table as the primary mapping.
Sketch, by family:

- summons (`Z0xx`, `Zxxx`) → `18 Summon Creature`, AssocItem = converted CREA/NPC\_
- bound **weapon** (`BW*`) on a castable spell → `17 Bound Weapon`, AssocItem = converted WEAP
- bound **armor** (`BA*`, `MYHL`, `MYTH`), and any bound item on an Ability/Lesser
  Power → `1 Script` + `TES4_BoundItemEffect` ([Bound items](#bound-items))
- `OPEN` → `16 Open`; `LOCK` → `15 Lock`
- `DSPL` → `2 Dispel`; `TURN` → `24 Turn Undead`
- `CHRM`/`CALM` → `6 Calm`; `DEMO` → `7 Demoralize`; `FRNZ` → `8 Frenzy`; `RALY` → `38 Rally`
- `PARA` → `21 Paralysis`; `REAN` → `22 Reanimate`; `STRP` → `23 Soul Trap`
- `INVI`/`CHML` → `11 Invisibility`; `LGHT` → `12 Light`; `NEYE` → `0` + Night-Eye AV
- `TELE` → `20 Telekinesis`; `DTCT` → `19 Detect Life`
- `FISH`/`FRSH`/`LISH` → `35 Cloak`
- damage/restore/fortify/drain/absorb → `0 Value Modifier` / `4 Absorb` / `5 Dual Value Modifier`, with the AV carrying the meaning
- `SEFF` → `1 Script` (see Phase 4)

Keep the vanilla-alias table **only** as a fallback for codes with no sensible
archetype, and delete the 17 phantom keys.

Verification: `magic_audit.py` unmapped count → 0; no record falls back to
filler; dump a converted summon MGEF and diff its DATA field-by-field against
`SummonFlameAtronach` from the Skyrim.esm dump.

### Phase 2 — Wire the art back in — DONE (user-confirmed in-game)

Covered in the sections below:

- [Magic art](#magic-art): the ARTO, PROJ, EXPL and STAT companions, and the
  SNDD sounds.
- [Casting type and delivery follow the owner](#owner-casting-type).
- [Effect shader particle counts](#effect-shader-particles).
- [Impact data](#impact-data).
- [Menu display object](#menu-display-object).

ESCE counter effects landed with Phase 1.

### Phase 3 — Projectiles and delivery — DONE 2026-08-01 (projectile half)

<a id="aimed-ench-null-projectile"></a>
**An Aimed magic item with no projectile is a HARD CRASH, not a dud cast.**
This was written up as a cosmetic problem ("the item casts NOTHING in game",
`magic_effects.py`'s module docstring, and the CK's "is AIMED but has no Magic
Effects with Projectiles assigned" warning). It is not. Traced through the GOG
1.6.659 exe from a real crash log (Nehrim, `EnStaffFrostDamage` + `FRDG`):

```
MagicItem::GetCostliestEffectItem            0x10c9f0
    GetDelivery()  = EnchantmentItem vtable +0x2b8 -> mov eax,[rcx+0xa0]
    when delivery == 2 (Aimed), SKIPS every effect whose
    EffectSetting+0xC8 (the MGEF Projectile) is null          0x10ca7c
    -> with every effect skipped it returns NULL
combat-AI item rating fn                     0x7fb6c0
    calls the above for any Aimed ENCH/SPEL, then
    mov rdi, [rax+0xC8]     <-- no null check                 0x7fb83e
    -> EXCEPTION_ACCESS_VIOLATION reading 0x00000000000000C8
```

So the game dies the moment an actor's combat AI rates such an item — nothing
to do with the player ever casting it.

**Vanilla census (`references/Skyrim.esm`), zero exceptions:** 43/43 Aimed
`ENCH` and 264/264 Aimed `SPEL` reach a projectile through at least one effect.
Individual *effects* may lack one (23 MGEFs do) — those are always secondary
effects riding alongside a primary that supplies one — so **the invariant is
per item, not per effect.**

Two defects, both fixed:

1. `_build_data` never wrote `_O_PROJECTILE` (offset 72) at all. It now resolves
   one for Aimed/Target-Location deliveries the way vanilla picks them: **resist
   type (element) first, then magic school, with cast type selecting the
   Fire-and-Forget vs Concentration variant** (`_resolve_projectile`). Self,
   Contact and Target Actor still get 0, as vanilla mostly does.
   `HealFakeProjectile` (`0x00012FDC`) is the fallback — vanilla's own
   "needs a projectile but has no visual" stand-in, used by 31 of its MGEFs.
2. `magic_effects.has_projectile()` could not see the converter's own MGEFs.
   Its comment claimed "the only other fids flowing through effect lists are
   variants this module generated" — false since `convert_MGEF` landed, when our
   own records became the *normal* answer from `_resolve_mgef`. It returned
   False for them, then `aimed_variant()` returned 0 (our FormIDs aren't in
   `VANILLA_MGEF_DATA` either), so the guard silently did nothing. It now
   consults `magic.emitted_projectile()`.

Ordering trap: Phase 1 converts record types **alphabetically**, so `ENCH` runs
before `MGEF`. The registry is therefore populated in `register_mgef_formids()`
(Phase 0), not as a side effect of `convert_MGEF`.

Measured after the fix, in the built ESMs: Oblivion 332 Aimed ENCH + 330 Aimed
SPEL, Nehrim 366 + 263 — **1,291 records that all previously carried a null
projectile, now 0 exceptions.** Projectiles are assigned selectively (159/349
Nehrim MGEFs, 161/323 Oblivion), not blanket-applied.

The `PROJ` and `EXPL` writers have since landed ([Magic art](#magic-art)).
`aimed_variant` is retired: every effect slot, filler included, is now cloned
onto its owner's delivery, and `fit_delivery` gives any Aimed clone a
projectile ([Cleanup](#phase-5-cleanup)).

### Phase 4 — Script effects (`SEFF`) — DONE 2026-07-31 (with Phase 1)

The single most-used dropped code — **143 uses in Oblivion, 176 in Nehrim** —
used to map to 0, so a script-effect spell converted to an inert filler that
merely held the original duration so `HasMagicEffectByID` polling still saw it.

Done as part of Phase 1 because it could not be separated from it: a TES4
script effect names its script **per effect**, so archetype 1 forces one MGEF
per distinct script (see Phase 1 item 3). `build_seff_variants()` emits them
with the converted `ActiveMagicEffect` attached as a VMAD.

Two script-side gaps had to be closed for these to be more than inert records
(both found by tracing the Scroll of Icarian Flight end to end):

- **`SetNumericGameSetting` was unconverted** — it fell through as a bare call
  that did not compile. SKSE's `Game.SetGameSettingFloat` is the literal
  counterpart but **does not compile against the vanilla headers this pipeline
  builds with** (verified directly against `papyrus.exe`: "undefined function
  `SetGameSettingFloat`", while the *getter* resolves fine). So the settings
  with a per-actor equivalent go through `Actor.ForceActorValue` instead
  (`_GMST_TO_ACTOR_VALUE` in `script_convert/converter.py`), and the *getter*
  is routed to the same channel — otherwise the save/restore idiom these
  scripts use reads back a number the write never changed. Anything with no
  actor-value equivalent keeps a `;TODO` marker rather than a call that
  silently does nothing.
  - **`fJumpHeightMax` does not exist in Skyrim** (only `fJumpHeightMin`) —
    confirmed against both Skyrim.esm's GMST records and the SkyrimSE.exe
    settings strings. Scripts that set both are writing one real setting and
    one Oblivion dropped.
- **`ResetFallDamageTimer` was a no-op** on one half of a paired on/off
  command — the latent soft-lock in
  [papyrus_conversion_notes.md](script_convert.md). Skyrim keeps the
  console command (opcode 4404) but binds no Papyrus equivalent, and
  `fJumpFallHeightMin` has readers but no vanilla writer. It now calls
  `TES4Polyfill.SuppressFallDamage()`, and the converter **injects the paired
  `RestoreFallDamage()` into the teardown event** (synthesizing an
  `OnEffectFinish` when the script has none), so the resistance cannot outlive
  the effect. `SetGhost`/`SetInvulnerable` were rejected: they suppress ALL
  damage, so a levitation scroll would grant temporary immortality — a worse
  defect than the one being fixed. The suppression is now a falling-damage
  perk window, not DamageResist
  ([fall damage is a perk](script_convert.md#fall-damage-is-a-perk)).

### <a id="script-effect-index"></a>A script entry is numbered by the effect it follows

A TES4 script effect's `SCIT` follows the `EFID` + `EFIT` of the effect it
belongs to. `emit_effects` writes it as `ScriptEffect[i]` with `i` that effect's
index, and every reader asks by effect index (`equipment._slot_mgef`,
`magic_variants.build_seff_variants`, `object_scripts.build_magic_effect_script_plan`,
`morroblivion_magic._script_effects`).

The exporter used to number the entries 0, 1, ... in the order they occur. A
record whose script effect is not its first effect then had its script under
index 0 and none at the script effect's own index: the effect was pointed at
the plain script-less `SEFF` record and its script was converted for nothing.
Counted on the game's files: Oblivion.esm 28 of 143 script effects (23 spells,
4 enchantments, 1 potion), Knights.esp 1 of 7, DLCBattlehornCastle.esp 1 of 1,
DLCSpellTomes.esp 1 of 1, the Unofficial Oblivion Patch 3 of 13. No record in
those files has two script effects behind a plain one, the shape that would
have handed the first script effect the second one's script.

A `SCIT` is 4, 12 or 16 bytes: the script alone, or the script with its school
and visual. The exporter skipped the 4-byte form, so those effects lost their
script the same way: 5 more in Oblivion.esm (`MS10ParalyzeSpell` and four test
spells; a sixth names no script). `ScriptEffect[i].School` and `.Visual` are
written only when the entry holds them; nothing reads either.

With both, 140 of Oblivion.esm's 143 script effects find a script against 107
(the other three name a null script), and 93 scripts are reached by an effect
against 76.

<a id="bound-items"></a>
### Bound items — DONE 2026-08-07 (user-confirmed in-game)

**Skyrim has no bound armor.** Archetype `17 Bound Weapon` is a bound *weapon*
implementation. xEdit types the Assoc. Item field as `[WEAP, ARMO, NULL]`, but
that is only what the field **accepts** — it is not evidence the engine equips
armor, and reading it that way cost three round trips. The census settles it:

| | |
|---|---|
| Vanilla archetype-17 effects | 7 |
| …whose AssocItem is a `WEAP` | **7** |
| …whose AssocItem is an `ARMO` | **0** |

Oblivion, by contrast, has a full bound-armor family — `BACU` cuirass, `BAGR`
greaves, `BAGA` gauntlets, `BAHE` helmet, `BABO` boots, `BASH` shield, plus the
Mythic Dawn set (`MYTH`/`MYHL`) — none of which the native archetype can serve.

**Second, independent gap: archetype 17 only fires on a CAST.** Oblivion also
delivers bound gear through Abilities (`SPIT.Type` 4) and Lesser Powers (3),
which Skyrim applies passively and never casts, so even a bound *weapon* dies
when delivered that way. Vanilla census: archetype 17 appears under `Type 0`
only — 8 uses, zero under Type 3/4. Oblivion has 10 Ability + 3 Lesser Power
spells carrying bound effects; the Mythic Dawn assassins in the Imperial Dungeon
wear `AbBoundArmorMaceNoHelmetMD`, an Ability.

So the routing rule keys on **both** the item type and the delivery:

| | Castable spell (Type 0) | Ability / Lesser Power |
|---|---|---|
| **Bound armor** | scripted | scripted |
| **Bound weapon** | native archetype 17 | scripted |

`magic.bound_script_variant()` clones the bound MGEF into an archetype-`1`
(Script) stand-in whose VMAD carries `TES4_BoundItemEffect`, with the item as a
`Form` property (`Assoc. Item` is "Unused" under archetype 1, so it is zeroed).
Clones are cached per source MGEF and allocated inside the serial, sorted record
pass, so the output stays byte-reproducible. The source DATA is registered in
Phase 0 by `register_mgef_formids()`: Phase 1 converts types **alphabetically**,
so SPEL runs *before* MGEF and would otherwise find nothing to clone.

**Teardown is the hard half.** Bound gear is not real equipment: it must vanish
when the effect drops, including on death, so a corpse is never lootable for it.
`OnEffectFinish` alone does **not** achieve that — an Ability is permanent and
never finishes, so on death the engine simply stops processing the actor. The
script therefore reclaims from `OnDying` (which fires while the actor is still
alive, before the body can be searched), `OnDeath`, and `OnEffectFinish`, all
routed through one idempotent function that clears its holder reference first.

**A native bound weapon needs the weapon's own flags.** Archetype 17 only puts the
weapon in the hand. What takes it back out of the inventory is the weapon record: all
of vanilla's bound weapons carry DNAM Flags `0x88` (Can't Drop, Non-Playable) and
Flags2 `0x2000` (Bound Weapon). Ours carried neither, so a cast Bound Dagger went out
of the hand after its 15 seconds and stayed in the inventory (measured: count 1,
equipped 0). `index_conjured_weapons` finds the weapons this plugin's own effects
conjure for something that is **cast**, and `_weapon_dnam` flags them: 6 in Oblivion.esm
(axe, bow, dagger, mace, sword, the priest's dagger), 5 in Nehrim.esm. A weapon only an
Ability holds out stays an ordinary one, since it may be real loot too: the Order
Knights' swords (`BW01`-`BW06`) lie in leveled lists, and `BW07` is the Staff of
Sheogorath, a quest reward.

<a id="held-weapon"></a>**An ability holds out an unflagged copy (2027-01-01).** **Code:** `equipment._held_weapon`.
Players met prison assassins who wore the conjured armor and fought with bare fists. The engine takes back a weapon with
Flags2 `0x2000` that no archetype 17 effect holds (the exact call was not traced). The assassins hold the Bound Mace
through an Ability, whose effect is the script, while a spell conjures the same mace, so it was flagged (since 0.700).
Of 10 assassins spawned one at a time, 4 had the mace; with only that flag cleared in the running game's memory, 10 of
10, and 10 of 10 with the fix built. The script now hands out a copy of the weapon without the flags, `<EditorID>Held`.
Oblivion.esm has three weapons that both a cast conjures and an ability or lesser power holds out: mace (3 spells), dagger
(3), sword (1). Nehrim.esm, its and Oblivion's add-ons, and the three Morrowind masters have none.

**Names.** The script clone keeps its source's `FULL` and `MDOB`. A clone of a vanilla
stand-in (the zero-magnitude fillers a record without enough effects gets) has no name
to show and does nothing, so it is Hide in UI.

Two traps worth keeping written down:

- **`UnequipItem`'s second argument is `abPreventEquip`.** Passing `true` tells
  the engine *not* to re-equip the freed slot, which left the assassins stripped
  after the armor vanished. Every `UnequipItem` call in vanilla Skyrim's own
  scripts uses the defaults.
- **A dying or dead actor never re-evaluates its equipment**, so the engine's
  own re-equip cannot be relied on. The script samples every biped slot (30–61)
  with `GetEquippedArmorInSlot`, plus both hands with `GetEquippedWeapon`,
  *before* equipping, and restores those by name. A bound cuirass covers the
  same slots as whatever was underneath — the Mythic Dawn robe occupies exactly
  the 32/33/37/44 the bound armor takes — so nothing comes back on its own.
  Sweeping the full range matters: the Mythic Dawn *helmet* claims 30/31/41/42/43,
  which a hand-picked head/body/hands/feet set would have missed.

### SPEL needs `ETYP` — DONE 2026-08-07 (user-confirmed in-game)

`ETYP` (Equip Type) names the slot the magic menu files a spell under. **A spell
without one never appears in the menu at all** — it can be added by console but
is invisible and uncastable. All 1137 converted spells were missing it; the
symptom surfaced on the Bound Dagger/Mace spells.

Census of `references/Skyrim.esm`: **827/827 spells carry `ETYP`**, with no
exceptions in any spell type — the strongest possible evidence it is mandatory.
Oblivion has no equivalent field, so it is derived from the spell type using
vanilla's own majority choice per type:

| TES5 type | Vanilla majority | Emitted |
|---|---|---|
| 0 Spell | EitherHand (292/407) | `EitherHand` `0x00013F44` |
| 1 Disease | EitherHand (13/13) | `EitherHand` |
| 2 Power | Voice (24/28) | `Voice` `0x00025BEE` |
| 3 Lesser Power | Voice (2/3) | `Voice` |
| 4 Ability | EitherHand (242/250) | `EitherHand` |

**Diseases and abilities still do not show in the menu, and `ETYP` is not what
keeps them out** — the *spell type* is, which the engine handles. All 13 vanilla
diseases carry `ETYP=EitherHand`, so omitting it for them would be the deviation.
The field that does track "not menu-facing" is `MDOB` (the menu icon): diseases
are the only type with zero (0/13). Every other spell type now gets one
([Menu display object](#menu-display-object)).

The same trap was already known for `SCRL`, where the converter has always
written `ETYP` — `convert_SPEL` was simply never given it.

<a id="phase-5-cleanup"></a>
### Phase 5 — Cleanup — DONE

- **`tes5_import/actors/magic_effects.py` is deleted.**
  - `aimed_variant`, `has_projectile` and `set_tes4_effect_names` are gone,
    and so is the projectile registry in `magic.py` that fed them.
  - Built Oblivion.esm had **0** aimed clones left before the removal. Every
    aimed slot already reached a projectile through `delivery_variant`.
- **Vanilla effects clone like ours.** `magic_variants._parts_of` falls back
  to `vanilla_mgef_data.py` for a vanilla FormID. This covers the filler
  effects and the `MGEF_CODE_TO_SKYRIM` fallback, so the same
  `delivery_variant` fits them to their owner.
- **Fillers take the owner's pair.** The filler for a dropped effect is now
  cloned onto the owner's casting type and delivery. Before, an Aimed spell
  whose only effect dropped carried a Self filler, the null-projectile crash
  above. The fillers are still needed: Oblivion.esm has 6 spells whose only
  codes (`RSWD`, `DUMY`) no Oblivion MGEF defines, and 36 ingredients padded
  to 4 effects.
- **`filler_dur` is deleted.** It kept a dropped effect's duration on the
  filler only so a dropped `SEFF` still answered `HasMagicEffectByID`, and
  SEFF is no longer dropped.
- **`bound_item_assoc` checks the archetype.** It returned the Assoc. Item of
  any effect, so a summon on an ability would have been scripted as a bound
  item. It now answers only for archetype 17.

## <a id="owner-casting-type"></a>Casting type and delivery follow the owner

**Code:** `tes5_import/record_types/magic_variants.py` (`delivery_variant`), `record_types/equipment.py` (`_slot_mgef`)

Skyrim keeps the casting type (Constant, Fire and Forget, Concentration) and
the delivery (Self, Contact, Aimed, ...) on the MGEF. The engine applies an
effect the way *the effect* says, whatever the spell holding it says.
Oblivion has neither field: the item decides.

**The rule, from a census of every vanilla effect slot:** casting type and
delivery match the owner on **2,138 of 2,146** slots.

| Owner | Effect casting type / delivery |
|---|---|
| Ability | Constant / Self |
| Disease | Constant / Contact |
| Apparel enchantment | Constant / Self |
| Potion, poison, ingredient | Fire and Forget / Self (803 of 803) |
| Scroll (owner cast type 3) | Fire and Forget, the owner's delivery |
| Weapon enchantment | Fire and Forget / Contact |
| Spell, power, staff | the owner's casting type and delivery |

**This was the "effects die after a few milliseconds" bug.** On the build
before the fix, 3,097 of about 4,300 effect slots did not match their owner.
Every ability carried Fire-and-Forget effects, so the engine applied them
once and they expired at once. Script-called spells died the same way.

Each slot is re-pointed at a clone of its MGEF carrying the owner's pair.
`delivery_variant` returns the effect itself when it already matches.
Otherwise it writes one clone per (source, casting type, delivery, burst),
hashed at site `MGEF_DELIVERY`, so existing FormIDs are untouched. A spell
whose effects have different ranges gives each effect its own TES4 range; the
spell takes Aimed if any effect is, else Target Actor, else Self
(`owner_delivery`).

**Touch is Target Actor, not Contact.** The CK wiki's Magic Effect page:
Contact "only works for Weapons". None of the 70 vanilla Contact spells is
hand-cast by the player, so a converted Touch spell appeared in the menu but
never cast. Skyrim's hand-cast touch spells (Heal Other, Soul Trap, Fade
Other, the Daedra commands: 19 spells) are Target Actor with a 0 range. A
weapon enchantment is fixed to Contact, the one owner that fires it. Changing
this renumbered every Touch copy (the delivery is in the `MGEF_DELIVERY` key).
The base MGEF follows (`_delivery_and_cast`).

### <a id="ability-hit-visuals"></a>An Ability draws almost no hit visuals

**Code:** `tes5_import/record_types/magic_variants.py` (`ability_variant`), `record_types/equipment.py` (`_slot_mgef`)

Skyrim draws a Constant effect's hit shader and hit art for as long as the
effect lasts. Vanilla uses this on purpose: 47 of Skyrim.esm's 265 Constant
MGEFs carry a hit shader (`AbOnFire`, `AbGhostFire`, `dunSaarthalFlameFX`).
Oblivion does not, so a straight copy set Agronak gro-Malog permanently on
fire: `AbArenaAgronak` holds two magnitude-0 Fire Damage effects. On the
build before the fix, 86 of 150 Constant copies in Oblivion.esm carried a
hit shader.

**Oblivion.exe** (Nehrim install, VAs): `ActiveEffect::Update` (`0x68e670`)
draws an effect's visuals on first apply unless:

- the active effect's flag `0x1` (`+0x14`) is set;
- the MGEF flag bit 27, "No hit effect", is set (already converted);
- the owner's spell type (`+0x28`, from the item's vtable slot 6: a spell
  returns its `SPIT.Type`, an enchantment always 6) is 4, Ability, and
  either `0x41b950(effect code)` returns 0 or the magnitude is 100 or more.
  `0x41b950` is nonzero only for `FISH`, `FRSH`, `LISH`, `SHLD`, `REDG`,
  `RSNW`. Otherwise it sets flag `0x4`, which the visuals builder (`0x69d9f0`)
  reads as "no hit model": only the shader plays.

So an Ability slot points at a copy with hit art cleared, and its hit shader
cleared too unless the code is one of the six under magnitude 100. The copies
are hashed at site `MGEF_ABILITY` on (source, keeps shader). Enchantments and
diseases are untouched: this gate does not reach them.

**Not for Morrowind or Fallout.** OpenMW plays an Ability's effects, looping
(`mwmechanics/spelleffects.cpp`, `playEffects`), so a slot carrying
`MorrowindIndex` keeps its visuals. FO3/FNV's rule is unmeasured, so a
Fallout source keeps them too. A filler we add to an empty Ability has no
authored visuals anywhere, so it always loses them.

### <a id="creature-attack-spells"></a>A creature's touch spell rides its melee attacks, as Contact

**Code:** `tes5_import/actors/creature_races.py` (`creature_touch_attack_spell`), `record_types/equipment.py` (`attack_spell`)

Vanilla's melee casters name a spell as each attack's ATKD Attack Spell: the
flame atronach's four ordinary `attackStart_*` entries name
`crAtronachFlameMeleeAttack` (109 attack entries in Skyrim.esm carry one), and
that spell is Contact (`SPIT` delivery 1). The TES4 analogue is a creature's
castable Touch spell with no Target effect. The same spell can also be a
player's (`StandardParalyze3Journeyman`, Morrowind's `frostbite`), which must
be Target Actor. So the attack names a Contact copy, `<EditorID>Attack`,
hashed at site `SPEL_ATTACK` on the spell's EditorID. Its effect copies carry
the Contact key every Touch copy had before, so they keep their FormIDs.
Measured on the built plugins: 9 such spells in Morrowind_ob, 24 in
Tamriel_Data, 17 in TR_Mainland, 6 in Oblivion.esm.

Measured on the rebuilt Oblivion.esm:

- 600 of 601 ability slots are Constant/Self.
- All 1,782 worn-enchantment slots match.
- Every spell slot matches.
- What still differs is intended: the scroll ENCH records, and the Self half
  of mixed-range spells.

**Dual casting needs nothing extra.** 944 of 950 vanilla effects carry no Dual
Cast Art. Dual Cast Scale 1.0 and the either-hand `ETYP` were already written.

### <a id="actor-powers-in-hand"></a>An actor's Powers are cast from a hand

**Code:** `tes5_import/record_types/equipment.py` (`hand_spell`, `_ai_cast`), `tes5_import/actors/actor_spells.py`

Oblivion's AI casts Powers (SPIT type 2) and Lesser Powers (type 3) like any
spell: the ghost's only attacks are the Lesser Powers `LpGhostCurseFatigue`
(Touch) and `LpGhostFrostDamageTarget` (Target). Skyrim puts the player's
powers in the Voice slot (26 of 31 vanilla type 2/3 SPELs), but a
Voice-slotted SPEL is neither a hand spell nor a shout: the AI's voice attacks
are SHOU records (75 in Skyrim.esm, 485 NPC_ spell-list entries: dragons,
draugr, the Dwarven Centurion's steam breath) wrapping type-11 spells. Vanilla
gives a creature a Power in a hand instead: `crSprigganHeal01/02`, type 2,
LeftHand, on `EncSpriggan` and `EncSprigganMatron`.

So every Power or Lesser Power named by a CREA or NPC_ spell list or a leveled
spell list becomes `<EditorID>Hand`, an EitherHand copy hashed at site
`SPEL_HAND` on the EditorID (`_ai_cast` also shapes the touch `<EditorID>Attack`
copy). The original keeps the Voice slot for the player (birthsign, vampire
powers). The copy costs 0 with Manual Cost set, as Oblivion never charges for a
power and vanilla's `crSprigganHeal01` is BaseCost 0. A Lesser Power's copy is
also a **Spell (type 0)**: measured on the headless instance (2026-12-18, Crypt
of Rielle, bystanders killed), a ghost holding only its type-3 hand copies never
cast at 25, 150 or 500 magicka with every magic skill forced to 100, while the
same ghost given vanilla `IceSpike` (type 0) and Destruction 100 hit the player.
A Power keeps type 2, its once-a-day limit: the AI casting a hand type-2 spell
is unproven (the same ghost given `crSprigganHeal01/02` at 6/18 health did not
heal), but it never cast before either. Ice Spike also needed Destruction 25+
(the ghost's converted magic skills are 15); the converted effects' Minimum
Skill is 0, so that gate does not touch these copies. A shout wrapper was not
used: generated creature graphs have no shout states, and a shout's recovery
time would slow attacks Oblivion repeats freely. Census of `export/Oblivion.esm`:
CREA lists name type 2/3 spells 354 times (278 offensive Lesser Powers), NPC_
lists 441 times; 22 type 2/3 spells sit in LVSPs.

### <a id="actor-touch-reach"></a>An actor casts a touch spell at touch distance

**Code:** `tes5_import/record_types/touch_reach.py`, `magic_art.touch_projectile`, `equipment.hand_spell`

A converted touch spell is Target Actor, and Skyrim's AI casts that from anywhere it stands: Morrowind's
`alit_diseased` kept 1,100 units away and poisoned the player without a pause with its bite spell (about 1,000 damage
in 15 s, measured 2026-12-22). SPIT's Range does not stop it: 6 feet written into the live spell changed nothing.

The sources author a distance. Oblivion.exe's `fMagicDefaultTouchDistance` is 256 (static initializer 0x9ee680; no
plugin overrides it). Morrowind closes to `fCombatDistance`, 128 (OpenMW `suggestCombatRange`), between the actors'
surfaces (`getDistanceMinusHalfExtents`), and Skyrim's range is center to center, so it is 128 plus twice the 28.48 half
width of a person (OpenMW's default actor half extents). Written as a bare 128, creatures with nothing but touch spells
stopped at 127 to 138 units and hardly cast: `wraith_sul_senipul` landed 3 hits in 14 s at range 128, 22 at 160 and 27
at 192 and 256 (projectile range poked in the running game). So the spell list of an
actor, and a leveled spell list, names an Aimed copy `<EditorID>Hand` whose effects fly an unseen projectile
(`HealFakeProjectile`'s empty model) of exactly that range. Copied are Spells, Powers and Lesser Powers with a hostile
Touch effect and no Target one. The player's own spell stays Target Actor, and a helpful touch keeps its delivery. The
copies are hashed at `SPEL_HAND` and their effects at `MGEF_DELIVERY` with the reach in the key, so no FormID moves.

### <a id="summon-and-strike"></a>A spell that summons and attacks is two spells for an actor

**Code:** `tes5_import/record_types/split_summon.py`, `equipment.actor_spells`

Morroblivion's Dagoth Endus has two spells that summon atronachs on himself and disintegrate armor on the target in the same
cast. Skyrim puts the summon in front of him at once and the bolt strikes it, so the storm atronach takes its master for its
combat target: he went from 291 health to dead in about a second of every fight, 2,300 units from the player as
well as beside the player. An actor's list names `<EditorID>Summon` (the summoning effects) and `<EditorID>Strike` (the rest)
instead, each at the source's cost, and the AI casts them one after the other. Census of the eight Oblivion- and
Morrowind-format plugins: those two spells are the only ones an actor carries (Nehrim's `01SetBonusSpellRoterberg` belongs to an
armor set). The player's own copy stays whole. The halves are hashed at `SPEL_HALF`, so no FormID moves.

## <a id="influence"></a>Calm, Frenzy, Demoralize, Rally and Turn Undead name the value they move

**Code:** `tes5_import/record_types/magic.py` (`AV_AGGRESSION`, `AV_CONFIDENCE`), `magic_morrowind.py`

All 64 influence effects of Skyrim.esm name Aggression (Calm 13, Frenzy 10) or Confidence (Demoralize 21, Rally 7,
Turn Undead 13) in DATA's Actor Value. Ours wrote -1, and the engine then wrote the change to a value that is not
there. Measured with `spell_sweep` on a bandit of 35 health hurt by 10: Calm, Charm and Demoralize killed it, Frenzy
left 3 health and Rally 4, and neither value moved. With the right value poked into the running effect all five left
25 health, and Aggression or Confidence moved as it should. Every Oblivion, Nehrim, Morrowind and Arktwend build
before 2026-12-24 is affected.

## <a id="self-half"></a>A Self effect of a spell cast at someone else

**Code:** `tes5_import/record_types/self_half.py`, `script_convert/static_scripts/TES4_SelfHalfEffect.psc`

TES3 and TES4 choose a range for each effect, so a spell can hurt its target and heal its caster. Skyrim has one
delivery for the whole spell and gives every effect to its target (measured in game with a made spell). Vampire's Kiss
healed the victim, Lover's Kiss tired the target instead of the player, and a weapon's Self enchantment blessed
whoever it struck. Converted that way until 2026-12-23, by plugin:

| Plugin | Mixed spells | Mixed enchantments | Weapons whose enchantment has a Self effect |
|---|---|---|---|
| Oblivion.esm | 5 | 4 | 1 |
| Nehrim.esm | 6 | 4 | 1 |
| Morrowind.esm | 8 | 15 | 64 |
| Tribunal.esm | 1 | 3 | 5 |
| Bloodmoon.esm | 0 | 3 | 5 |
| Arktwend_English.esm | 9 | 22 | 81 |
| Morrowind_ob.esm | 9 | 17 | 12 |

The Self effects of such an item now make a free Self spell `<EditorID>Self`, and one Script effect in their place
casts it on the caster when the rest reaches a target. On a weapon that is TES3's own rule. A bolt that hits nobody
gives its caster nothing, where the source games give it at the cast. Diseases, abilities, worn enchantments, potions
and Fallout's items are not split, nor are sigil stones: their Self effects are for apparel and their Touch effects
for a weapon, never one cast. The script effect is named after what it does ("Restore Health on Self") and
carries the keyword `TES4FX_selfhalf`, which the spellmaking sidecar lists as closed.

New records are hashed at `SPEL_SELF`, `MGEF_AUTHORED` and `KYWD_SELF_HALF`. A delivery clone only a Self slot used is
no longer written.

## <a id="no-actor-value"></a>An effect that names no value moves Health

**Code:** `tes5_import/record_types/magic.py` (`build_data`, `VALUE_ARCHETYPES`)

The engine moves Health for a Value Modifier, Peak, Dual or Absorb effect whose Actor Value is -1 (the CK says so too:
`invalid primary Actor Value! HEALTH used.`). Skyrim.esm has no such effect. Ours had been written that way for every
value without a Skyrim counterpart, on the belief that it did nothing. Measured with `spell_sweep` on a bandit:
Morrowind's Disintegrate Weapon and Disintegrate Armor (30 points for 3 seconds) took 106 to 148 health in all eight
copies. `build_data` now writes them as Script effects without a script, which the engine keeps on the actor for their
duration and which move nothing.

## <a id="fallout-values"></a>Fallout's effects name their own value

**Code:** `tes5_import/record_types/magic_falloutnv.py`, `equipment._pack_effects` (`magnitude_scale`),
`dialogue/morrowind_teleport.py` (`special_effects`)

FO3/FNV write the archetype and the actor value on the MGEF. Until 2026-12-23 only scripted and radiation effects read
them; the other 172 of New Vegas named no value and so [moved Health](#no-actor-value). Measured in game: Med-X healed
25, Buffout 65, Jet 15, Mentats 5, and none gave what it names.

| Authored value | FNV effects (uses) | FO3 effects (uses) | Becomes |
|---|---|---|---|
| one Skyrim has (`FALLOUT_AV_TO_TES5`) | 54 (469) | 44 (298) | that value: Peak with Recover, else Value Modifier |
| SPECIAL | 66 (248) | 48 (121) | the shared attribute, ten points for one, as the runtime's Fortify, Drain, Restore or Damage Attribute |
| a custom skill (Guns, Explosives, Science) | 4 more (33) | 2 more (21) | the runtime's `fortify.` and `damage.` rows |
| Rad Level, Rad Resistance | 10 (151) | 8 (94) | [radiation](tes_runtime_radiation.md#effects), unchanged |
| Action Points, Fatigue | 6 (25) | | Stamina, point for point: what an action spends, and what a stun takes |
| Damage Threshold | 1 (23) | | the runtime's own index 1001, added to what [worn armor stops](tes_runtime_condition.md#armor) |
| Turbo | 1 (2) | | Slow Time at `fTurboTimeMultiplier` (0.35, `FalloutNV.exe` 0x1021f44) |
| none of these | the rest | the rest | a Script effect that moves nothing |

The last row does nothing in New Vegas either, or has nothing to act on here: energy and EMP resistance are
registered and never read; the hardcore needs act in hardcore mode alone; the `DummyNV` markers are text; Bloody Mess
comes from perks, which are not converted; Survival is a skill the conversion does not have. Limb condition (12
effects: Doctor's Bag, Hydra, the dart gun) needs crippled limbs, which Skyrim lacks. Scripts read them as inert too
([names](script_convert.md#fallout-actor-value-names)). Stimpak (34) heals, Invisibility (12), Light (13) and
Paralysis (24) have Skyrim twins; Cure Addiction, Concussion and Restore Limbs do not.

A Damage Resistance magnitude is a percentage, so it is divided by 0.12, as an [armor's DR](tes4_export_falloutnv.md#armor-dr)
is: Med-X's 25 becomes 208 armor points, which stop 25% of a hit.

## <a id="command"></a>Command Creature and Command Humanoid

**Code:** `tes5_import/record_types/magic_command.py`

They were Skyrim's Command Summoned archetype, which takes conjured creatures only: 0 of 3 casts took hold of a level 1
bandit. Skyrim takes over the living with Animal Allegiance: `VoiceCharmFactionScript` puts the target in
`VoiceAnimalAllegianceFaction`, makes it a teammate, and undoes both at the end. The effect carries that script. Its
conditions are the source games' rules: a creature or a humanoid (`ActorTypeNPC`), of at most the magnitude in level
(a condition on the spell's own effect slot, since only that knows the magnitude), and never someone who already
follows the player, whom the end of the effect would dismiss. Only the player can command: the script knows no other
side. A spell made at a spellmaker carries no slot condition, so there Command has no level limit.

## <a id="self-area"></a>An effect on the caster takes no area

**Code:** `tes5_import/record_types/equipment.py` (`slot_area`)

Skyrim gives a Self effect with an area to everyone around the caster and not to the caster (Bane of the Undead,
Harmony, Detect Life: 108 such slots in Skyrim.esm). Measured in game with `spell_sweep` on Fortify Magicka
Multiplier, Sun Damage and Detect Life: with an area of 0 each takes hold of the caster, with 10 or more never, five
casts each. Oblivion ignores the number on a Self effect, and its data holds junk there: `LpWelkyndStone` 28401512,
`LpBoundDagger` 1599894386. 9 slots of Oblivion.esm and 4 of Nehrim.esm are affected.

## <a id="effect-families"></a>Effect families: HasMagicEffect tests a keyword

**Code:** `tes5_import/record_types/magic.py` (`settle_family_keywords`), `record_types/magic_variants.py` (`_emit`), `tes5_import/base/conditions.py` (`_effect_family`), `script_convert/commands.py` (`has_magic_effect`, `is_spell_target`)

One source effect becomes several MGEFs: the base, a copy per owner casting
type and delivery, per actor value, per script, and scripted bound items.
A spell carries a copy, but `HasMagicEffect` compares one exact MGEF. So a
script asking for the base effect never saw the copy on the actor.

The failure that exposed it: New Vegas's `GenericScript` ends with
`If Player.HasMagicEffect Concussion == 0` → `CastImmediateOnSelf
PlayerConcussed`. The spell is Fire and Forget / Self, so its effect is the
copy `TES4ConcussionFFSelf`, not `Concussion`. The test never passed, and the
converted poll re-cast the spell every 0.5 s. The player piled up dozens of
"Concussion" and "Reduced Perception" entries, each 315,360,000 s (87,600 h).

**The fix:** every MGEF a plugin can reference gets one keyword,
`TES4FX_<effect EditorID, lowercase>`. The base and every copy carry it in
`KWDA`.
- The keyword is written in the magic pre-scan, before any record converts. It
  is hashed at site `KYWD_MGEF_FAMILY` on the effect's EditorID, so no existing
  FormID moves.
- A master's effect adopts the master's keyword by EditorID. A dependent
  plugin writes keywords only for its own effects that the masters lack.
- Scripts: `HasMagicEffect X`, where X is an MGEF, becomes
  `HasMagicEffectWithKeyword(TES4FX_x)`. The property binds through
  `WELL_KNOWN_PROPERTIES`. Any other argument keeps the plain call.
- `IsSpellTarget S` tests the family of S's first effect that has an MGEF
  record. It used to test the vanilla Skyrim alias of that effect, which no
  converted spell carries since MGEF became a converted record, so it always
  read false.
- Conditions: `HasMagicEffect` (214) on an effect with a family becomes
  `HasMagicEffectKeyword` (699) with the keyword.

Not yet confirmed in-game.

## <a id="magic-art"></a>Magic art

**Code:** `tes5_import/record_types/magic_art.py`; meshes in [asset_convert_magic_art.md](asset_convert_magic_art.md#phase-meshes)

Each TES4 MGEF's `Model.MODL` is split per phase on the asset side. The import
writes one companion record per phase the **source** NIF authors, keyed on the
authored model path, so effects sharing a mesh share the record:

| MGEF DATA field | Companion | Mesh | Values with no Oblivion source |
|---|---|---|---|
| Casting Art (92) | ARTO, DNAM 0 | `_cast` | - |
| Hit Effect Art (96) | ARTO, DNAM 1 | `_hit`, else `_summon` | - |
| Projectile (72) | PROJ, Missile | `_projectile` | FireboltProjectile01's fade 0.5, impact force 1.5, collision radius 10, relaunch 0.25, VNAM 1 |
| Explosion (76) | EXPL | `_area` | FireBallExp01's radius 320, image-space radius 1024, flags 0x41, sound level 1; force 0 |

A few PROJ and EXPL fields do have Oblivion sources:

- **Projectile speed** is 1000 × `DATA.ProjectileSpeed`. 1000 is Oblivion.exe's
  `fMagicProjectileBaseSpeed` default, and no plugin overrides it.
- **Projectile range** is 10000, Oblivion.exe's `fMagicProjectileMaxDistance`.
- **Projectile light** is `DATA.Light`, and its sound is the `BoltSound` SNDR.
- **Explosion sound** is the `AreaSound` SNDR.

An explosion is written only for an effect slot with a TES4 area on an aimed
delivery. That area burst belongs to that use of the effect alone, so it is
part of the `delivery_variant` key.

**Sounds** go in `SNDD`: the casting sound as Release (3) and the hit sound as
On Hit (5). An SNDR exists only for a SOUN carrying `FNAM.Filename`; its FormID
is `derive_formid('SNDR', soun)`.

Measured on Oblivion.esm, out of 703 emitted effects:

| Field | Effects |
|---|---|
| casting art | 581 |
| hit art | 564 |
| an explosion | 44 |
| their own projectile | 182 |
| an SNDD | 702 |

## <a id="master-effects"></a>A master's effect keeps its master's art

**Code:** `tes5_import/record_types/magic.py` (`_fill_art`), `magic_art.py` (`master_effect_data`, `_master_sound_set`)

A dependent plugin rebuilds its copies of a master's effects (per delivery,
per actor value) from the master's EXPORT record. Two parts of that record
cannot be resolved from the child:

- **Art.** `magic_art` finds an effect's phases by reading its source NIF
  from the CURRENT plugin's mesh tree; the master's effect meshes are in the
  master's. Measured on Morrowind_ob.esm: **all 535** of its copies of
  Oblivion.esm's effects had no casting art, no hit art and no sound set, so
  a Morroblivion spell that needed a copy showed nothing in the hand. One that
  could use Oblivion's effect directly (Frost Bolt → `FRDG`) showed Oblivion's
  art.
- **FormIDs.** Its SOUNs are numbered in the master's own master list.

The same goes for the effect's own FormID, so `register_mgef_formids` finds a
master's effect by EditorID in the master's converted plugin
(`find_by_edid`). Taking the export's FormID was correct only where the
master's list happens to line up with the child's (Morrowind_ob over
Oblivion.esm). Elsewhere it named a record that does not exist. Tamriel_Data's
patch effects became Tamriel_Data's own index: 295 of 1,000 effect slots,
238 spells. TR_Mainland's became Tamriel_Data's: 180 spells. Skyrim drops such
a spell from the magic menu. Every slot whose delivery matched the master's
effect pointed at the bad id, and the copies were keyed on it. The fix
renumbered those copies.

So a copy of a master's effect takes Assoc. Item, Casting Art, Hit Effect Art
and Projectile from the master's converted MGEF (`find_by_edid`, then
`record`, which restates `DATA` 8/72/92/96 and `SNDD` in the child's ids), and
its SNDD likewise. These REPLACE the rebuilt values rather than filling gaps: a
rebuilt Assoc. Item is numbered in the master's own list, so in TR_Mainland it
can name the wrong file's record. Routing a bound item to the script stand-in
types the item the same way (`master_signature`), since `known_sigs` keys a
master's records by the master's export ids. None of those fields is part of a
variant key, but routing is: bound armor, and any bound effect on a never-cast
spell, now becomes a `...Scripted` copy. Measured: 2 Tamriel_Data and 5
TR_Mainland `...BoundXConstantSelf` copies, all with no item before, were
replaced by scripted ones.
The effect's area burst (Explosion) still comes only from the plugin's own
meshes, because adding it would change the `MGEF_DELIVERY` key.

## <a id="effect-shader-particles"></a>Effect shader particle counts

**Code:** `tes5_import/record_types/world.py` (`convert_EFSH`, `_particle_count`)

EFSH DATA offsets 124 and 128 are ratios (0 to 1) in TES4. TES5 reads them as
**counts**: Full Particle Birth Ratio and Persistent Particle Count. Vanilla
writes 40 to 150 for most; its fire shaders write 90 and 70. Copied as-is, a
ratio of 1.0 spawned about one particle, so hit shaders barely showed.

**A ratio of 1.0 is 78 particles.** New Vegas upgrades an old record the moment it
loads it: `TESEffectShader` multiplies either field by
`ParticleShader::GetShaderParticleCount()` when it is above 0 and at most 1, and that
count is 26 + 52 = 78 on a shader model 2 renderer (`references/fnv_decomp`,
`teseffectshader.cpp`, `particleshader.cpp`). New Vegas's own file carries records saved
after that step: 78.0 (13 times), 31.2 (0.4) and 7.8 (0.1). A value above 1 is a count
already and is copied; Fallout 3 and New Vegas hold both kinds.

The factor was 300 until 2026-12-21, taken from the one record `LifeDetected`, which
Bethesda redesigned rather than ported, and it was applied to every value. A flame
atronach's additive fire (300 particles of 30 to 36 units) was a white blob with no
creature in it, and New Vegas's 1200-particle shaders asked for 360,000.

## <a id="effect-shader-tail"></a>Fallout's effect shaders carry a sprite sheet

**Code:** `tes4_export/record_types/effect_shader_falloutnv.py`, `tes5_import/record_types/world.py` (`_put_shader_tail`)

FO3/FNV's EFSH DATA is 308 bytes, and every field up to there has Skyrim's offset. The export read TES4's 224, so 63
shaders (35 New Vegas, 28 Fallout 3) lost their particle rotation, holes, second edge block and Texture Count U and V.
`Flames01` draws from a sheet of 4 by 2 flames, and with counts of 1 each particle showed all eight, a block of small
flames in rows. The rest of the block is now copied over the defaults. The Frame Count stays 0, with which vanilla's
own 4 by 2 fire atlas gives each particle one frame. Addon Models names a DEBR, which has no converted record, so it
stays empty.

## <a id="effect-shader-no-particles"></a>A shader that names no particle texture draws no particles

**Code:** `tes5_import/record_types/world.py` (`_shader_flags`)

`MagicShaderHitEffect` builds its particles only when the flag "No Particle Shader" (8) is clear **and** the record
names a particle texture (`references/fnv_decomp`, `magicshaderhiteffect.cpp`). Such a shader borrows a vanilla
texture set so its membrane is not black, and with it came a particle texture the source never had. The records
that lack a particle texture and leave flag 8 clear are 7 in Oblivion (`effectFireShield`, `effectFrostShield`,
`effectShockShield`, `effectTelekinesis`, `effectLock`, two tests) and 12 in Nehrim. They now get flag 8.

Every sigil stone script plays `player.pms effectFireShield` with no duration, which lasts for good. Its fill
keeps an alpha of 0 and its edge 0.1, so next to nothing should stay after the flash. Here the player shed
1-unit particles for the rest of the game, each showing the whole 4 by 2 sheet of `FXFireAtlas02.dds`. They are
born inside the body and stay where they were born for a second, so **they show only once the player moves**: a
check that stands still finds nothing.

## <a id="impact-data"></a>Impact data

**Code:** `tes5_import/record_types/magic.py` (`fit_delivery`, `IMPACT_BY_PROJECTILE`)

Oblivion has no impact data sets, so the decals and impact sounds a bolt
leaves on the world are borrowed from vanilla. Vanilla puts an impact set on
140 of 199 Aimed and 34 of 36 Target Location effects. It follows the
projectile, and each vanilla bolt's MGEFs almost always share one set:

| Vanilla projectile | Impact set | MGEFs flying it that carry the set |
|---|---|---|
| FireboltProjectile01 | MAGFirebolt01ImpactSet | 12 of 20 |
| FlamesProjectile | MAGFlames01ImpactSet | 6 of 7 |
| FrostIcicleProjectile01 | MAGFrostBolt01ImpactSet | 5 of 6 |
| FrostSprayProjectile01 | MAGFrost01ImpactSet | 4 of 4 |
| ShockBoltAim | MAGShock02ImpactSet | 5 of 5 |
| ShockBoltConAim | MAGShock01ImpactSet | 11 of 12 |
| AbsorbBeam01 | MAGAbsorbRedImpactSet | 8 of 8 |
| SpiderSpitProjectile | MAGSpiderSpitImpactSet | 6 of 6 |
| Illusion01Projectile | MAGIllusionImpactSet | 13 of 14 |
| IllusionNeg01Projectile | MAGIllusionNegImpactSet | 10 of 14 |
| ReanimateProjectile | MAGReanimatelImpactSet | 10 of 11 |
| TurnUndeadProjectile | MAGTurnUnlImpactSet | 10 of 10 |
| HealFakeProjectile, ParalyzeProjectile | none (the majority) | - |

`fit_delivery` gives every aimed MGEF the impact set of the vanilla bolt its
element and school call for. It does this even when the effect flies its own
Oblivion projectile, so a converted fireball leaves the Firebolt scorch.
Non-aimed deliveries get none, matching the projectile rule.

## <a id="menu-display-object"></a>Menu display object

**Code:** `tes5_import/record_types/magic.py` (`menu_display_object`), `magic_variants.menu_object`, `equipment.convert_SPEL`

`MDOB` names the STAT the magic menu shows for a spell or an effect.
Census of Skyrim.esm:

- **SPEL:** every type carries MDOB except Disease (0 of 13). That is 342 of
  407 spells, 28 of 28 powers, 3 of 3 lesser powers, 122 of 250 abilities and
  112 of 115 shouts. All 618 targets are STATs.
- **MGEF:** 835 of 950 carry one. `MagicHatMarker` (0x000435A5) is the most
  common: 646 MGEFs and 275 spells.
- **The specific art lives on the spell.** 292 of 618 spells show different
  art from their first effect.

**Menu art is vanilla Skyrim's, picked the way vanilla picks it.** Our own
Cast-phase meshes were invisible and then flickered in the menu
([asset_convert_magic_art.md](asset_convert_magic_art.md#menu-art)).

The rule comes from vanilla spells of types 0, 2 and 3, grouped by their first
effect. The first rule that matches wins:

1. **By archetype.** The vanilla majority for that archetype:

   | Archetype | Menu STAT |
   |---|---|
   | Summon | MAGINVSummon (16 of 17) |
   | Reanimate | MAGINVReanimate (18 of 19) |
   | Turn Undead | MAGINVTurnUndead (10 of 11) |
   | Invisibility | MAGINVInvisibility (6 of 6) |
   | Paralysis | MAGInvParalyze (6 of 7) |
   | Bound Weapon | MAGINVBoundWeapon (5 of 5) |
   | Detect Life | MAGInvDetectLife |
   | Light | MAGINVLightSpellArt |
   | Telekinesis | MAGINVTelekinesis |
   | Calm, Rally | MAGINVIllusionLight01 |
   | Demoralize, Frenzy | MAGINVIllusionDarkt01 |
   | Command Summoned, Soul Trap | MAGINVBanish |

2. **By element (resist actor value).**
   - Fire: FireballInvArt (52 of 59 Destruction fire spells).
   - Frost: IceSpellArt.
   - Shock: ShockSpellArt.
   - Magic: MAGINVAbsorb.
3. **By school.** Alteration (and Mysticism, which folds into it): MAGINVAlteration
   (10 of 11). Restoration: HealSpellArt (15 of 19).
4. **Otherwise** `MagicHatMarker`.

A spell takes the art its first **written** effect calls for: the clone the
slot resolved to, filler included. Every type gets one but Disease. Each
converted MGEF (base, per-AV and script variants) carries the same rule's
answer.

No STAT is written, so no FormID is derived for menu art.

## Rules for working in this area
<a id="rules-working-this-area"></a>

- **Validate every effect code against `export/*/MGEF.txt`.** 17 of the old
  alias table's 100 entries were codes no Oblivion or Nehrim record uses. A
  plausible-looking 4-char code is not evidence. A regression test now enforces
  this in both directions (nothing missing, nothing phantom).
- **A vanilla census cannot license an archetype.** Skyrim.esm uses only 39 of
  the 47 archetypes; the ones it skips (Dispel, Lock, Open, Turn Undead) are
  still fully implemented engine classes. Check the exe's RTTI before assuming
  an unused enum value is dead.
- **…but an xEdit type signature cannot license one either — it says what a
  field ACCEPTS, not what the engine IMPLEMENTS.** `Assoc. Item` is typed
  `[WEAP, ARMO, NULL]` under archetype 17, and bound *armor* still does nothing
  in game: all 7 vanilla uses name a WEAP, none an ARMO. When the two disagree,
  a unanimous vanilla census is the stronger evidence — 0/7 is a finding, not a
  coincidence. (Cost three round trips; see [Bound items](#bound-items).)
- **A field every vanilla record carries is mandatory until proven otherwise.**
  827/827 spells have `ETYP`, and the spells we shipped without it were
  invisible in the magic menu. "n/n with no exceptions" is the strongest signal
  this codebase gets — treat a 100% census as a requirement, not a convention.
- **`Assoc. Item` is typed by archetype and the target must be re-checked, not
  copied.** A CREA converts to an NPC_ (fine for Summon Creature) but an LVLC
  converts to an LVLN, which that archetype rejects.
- **A dependent plugin usually defines NO magic effects.** Every index in this
  area (effects, AssocItem targets, enchantments) must merge
  `ctx.master_export`, exactly like the outfit wardrobe index.
- **Skyrim has vanilla Papyrus GMST readers but NO writer.** `Game.GetGameSetting*`
  compiles; `Game.SetGameSetting*` is SKSE-only and this pipeline builds against
  vanilla headers. Route a runtime setting write through the actor value it
  changes, and route the matching READ through the same channel.
- **TES5 EFIT is Magnitude, Area, Duration** — in that order. All 427 vanilla
  ALCH effects put the potion duration at offset 8.
- **A hand-built TES5 MGEF DATA is 152 bytes, FormVersion 44.** Verified
  against both `wbDefinitionsTES5.pas:8195` and the Skyrim.esm dump.
- **`Counter Effect Count` (offset 20) must equal the number of `ESCE`
  subrecords** or the CK reads garbage counter slots.
- **`AssocItem` is archetype-dependent** (`wbMGEFAssocItemDecider`): it is a
  LIGH/WEAP+ARMO/NPC\_/HAZD/SPEL/RACE/ENCH/KYWD depending on the archetype.
  Writing a creature FormID under a value-modifier archetype is meaningless.
- Never introduce a null `EFID` — it crashes the inventory menu as soon as the
  item card is shown. That constraint is why filler effects exist and it
  survives this plan.
- Re-run `python tools/audit/magic_audit.py export/Oblivion.esm` **and**
  `export/Nehrim.esm` after each change; Nehrim exercises 16 mod-authored
  effect codes (`BA01`–`BA10`, `BW09`, `BW10`, `DISE`, `DUMY`, `RSWD`, `Z020`)
  that Oblivion does not, and its strings are German (the tool forces UTF-8
  output for this reason).

## <a id="enchantment-charge-eamt"></a>Enchantment charge (ANAM to EAMT)

An enchanted weapon carries two things: the ENCH it invokes, and the size of
the charge pool it spends per cast. Both games store the pair as one struct —
xEdit builds it from a single shared `wbEnchantment(aCapacity)` in
`wbDefinitionsCommon.pas:8046`, whose members are
`IsTES4(ENAM, EITM)` for the effect and `IsTES4(ANAM, EAMT)` for the u16
capacity. TES4's `ANAM` and TES5's `EAMT` are therefore the same field under
two names, and the value converts with no transformation.

`convert_WEAP` wrote `EITM` and dropped `ANAM`, so every converted enchanted
weapon reached Skyrim with a zero charge pool. Staves were the visible casualty
because a staff's only function is to cast: with no charge it reads as fully
depleted and does nothing when used. Enchanted swords degraded more quietly —
they still swing, they just never fire their effect.

Measured evidence:

- Real `Skyrim.esm` (binary, not a dump): 2484 WEAP records, **2273 `EAMT`
  subrecords, every one exactly 2 bytes**. Sample values 1500/2000/3000.
- Vanilla pairing: 2293 WEAP carry `EITM`, **2272 of those carry `EAMT`**
  (99.1%). An enchanted weapon without one is the rare exception.
- TES4 source authors it universally: **221/221 Oblivion staves and 242/242
  Nehrim staves** with an `ENAM` also carry `ANAM`, as do 720/721 and
  559/560 enchanted weapons of all types respectively.

<a id="enchantment-names"></a>
**A nameless enchantment is called by its first effect.** Skyrim's enchanting menu
lists what the player has learned by the enchantment's own name. Morrowind and most
of Oblivion and Nehrim give none (708 of 708, 1502 of 1542, 1721 of 1734), so
a learned one was a blank line.

ARMO deliberately does **not** get this field: 0 of 2167 enchanted vanilla
`ARMO` records carry `EAMT`, because apparel enchantments in Skyrim are
permanent while worn rather than charge-consuming. The TES4 `ANAM` on an
armor record has no TES5 counterpart and is correctly discarded.

**A Morrowind weapon's number is something else.** `WPDT` stores how much the
weapon can be enchanted with; the pool is its enchantment's own charge (`ENDT`).
Read as the pool, 253 of Morrowind.esm's 282 enchanted weapons came out short:
the Hellfire Staff had 14 for a cost of 16, not 200, and ran dry on its first strike.

**The cost is the authored one.** A weapon's or staff's enchantment is written
No Auto-Calc with the source's `ENIT` cost, which both editors store for computed
costs too. Skyrim's own formula on the converted effects gave 0.3 to 12 times
Oblivion's cost, so a pool lasted the wrong number of uses. A cost of 0
stays computed.

The u16 clamp is real, not defensive: the field is 2 bytes on disk, so an
authored `ANAM` above 65535 must saturate rather than wrap to a near-zero
pool.

## <a id="weapon-skill-and-stagger"></a>Weapon skill and stagger

**Code:** `tes5_import/record_types/equipment.py` (`convert_WEAP`),
`tes5_import/base/equivalents.py` (`WEAPON_ANIM_SKILL`, `WEAPON_ANIM_STAGGER`,
`weapon_skill_stagger`), tested by `tests/test_weapon_skill_stagger.py`.

In the 100-byte SSE WEAP `DNAM`, offset 76 is the weapon's governing SKILL, an
int32 actor-value index, and the stagger is the FLOAT at offset 96 (xEdit
`wbDefinitionsTES5.pas`, WEAP `DNAM`: `Skill` is an `itS32`, `Stagger` the last
float). `convert_WEAP` wrote a table named `WEAPON_ANIM_STAGGER` as one BYTE at
offset 76 (5 Normal, 6 Ragdoll, 7 Large Ragdoll, 0 None) and nothing at 96.
Read as a skill, that gave every converted bow, staff and firearm actor value 0
and every dagger actor value 5, and left every weapon with stagger 0.0. The
table's 6 and 7 happen to be OneHanded and TwoHanded, so the other melee types
already parsed to the right skill.

Both fields are now written per Skyrim animation type. `convert_WEAP` is the
only WEAP `DNAM` writer in the tree: Oblivion, FO3/FNV and Morrowind weapons all
go through it. An override keeps its master's converted `DNAM` unless the plugin
changes a field that lands in it; then convert-and-diff substitutes this
converter's whole `DNAM`.

The values are a census of the real Skyrim.esm (2,484 WEAP, all with a 100-byte
DNAM), by `DNAM` offset 0, value × count:

| Animation type | Skill at 76 | Stagger at 96 | Written |
|---|---|---|---|
| 0 HandToHand | 6 ×17, −1 ×1 | 0.0 ×17, 1.0 ×1 | no row: −1, 0.0 |
| 1 Sword | 6 ×373, 7 ×3 | 0.75 ×367, 0.0 ×7, 1.25 ×2 | 6, 0.75 |
| 2 Dagger | 6 ×292 | 0.0 ×288, 0.25 ×4 | 6, 0.0 |
| 3 WarAxe | 6 ×305 | 0.85 ×293, 0.0 ×12 | 6, 0.85 |
| 4 Mace | 6 ×285 | 1.0 ×282, 0.0 ×3 | 6, 1.0 |
| 5 GreatSword | 7 ×303 | 1.1 ×298, 1.5 ×3, 0.75 ×2 | 7, 1.1 |
| 6 Battleaxe / Warhammer | 7 ×577 | 1.15 ×298, 1.25 ×277, 0.85 ×2 | 7, 1.15 |
| 7 Bow | 8 ×254, 7 ×3 | 0.0 ×257 | 8, 0.0 |
| 8 Staff | 20 ×23, 19 ×14, 21 ×12, 22 ×9, −1 ×5, 7 ×5, 18 ×3 | 0.0 ×71 | −1, 0.0 |
| 9 Crossbow | none in Skyrim.esm (Dawnguard.esm: 8 ×36) | none in Skyrim.esm (Dawnguard.esm: 0.75 ×36) | 8, 0.0 (the bow's) |

6 is OneHanded, 7 TwoHanded, 8 Marksman, 18–22 the magic schools, −1 none.

- **Type 6 is two weapons.** Battleaxes carry 1.15 and warhammers 1.25: 294 of
  the 298 records with 1.15 have `battleaxe` in their EditorID, 273 of the 277
  with 1.25 have `warhammer`. The converter picks axe or mace from the mesh name
  for one-handed blunt weapons only; a two-handed one is type 6 either way, so
  it takes the battleaxe's 1.15, the more common value.
- **A staff takes −1.** 61 of the 71 vanilla staves carry a magic school, 5
  carry TwoHanded and 5 carry −1. The converted staff's school is not read at
  this point, so it takes the value vanilla writes for no skill.
- **Type 0 has no row.** No path emits it: `_weapon_anim_type` returns 1 to 8
  from the TES4 type and the mesh name, or 9 for an FO3/FNV firearm. The 17
  vanilla type-0 records with skill 6 are trap darts and effect weapons
  (`TrapDartWeapon…`, `FXdustDrop…WEP`, `GasTrapDummy`); the real `Unarmed`
  (`000001F4`) carries −1 and 0.0.
- **An animation type in neither table** takes −1 and 0.0
  (`weapon_skill_stagger`), which is `Unarmed`'s pair.
- **The crossbow's stagger is the bow's, not vanilla's.** All 36 crossbows of
  Dawnguard.esm carry 0.75. Type 9 is written only for a converted firearm,
  and whether each shot of one should stagger has not been decided.
- **`tools/esm/tes5_esm_reader.py` prints the same layout** (`DNAM.Skill`,
  `DNAM.Stagger`); it used to print offset 76 as a stagger enum and offset 96
  as `ColorRemapIdx`.
- **Unconfirmed in game.** The bytes are checked by parse-back
  (`tests/test_weapon_skill_stagger.py`); which skill a converted weapon then
  uses, what −1 does to a staff, and how the stagger feels have not been looked
  at in Skyrim.

## <a id="power-affects"></a>Power Affects Magnitude / Duration

**Code:** `tes5_import/record_types/magic.py` (`_power_affects`)

TES5 MGEF flags `0x200000` and `0x400000` decide what skill, perks, alchemy
effectiveness and dual-casting scale. Neither TES3 nor TES4 has them, and the
import set neither, so a potion brewed from converted ingredients ignored the
player's Alchemy and every perk: `AlchemyMenu::ModEffectivenessFunctor`
(`0x906e90` on 1.6.1170) applies entry point 66 and the skill factor only
behind those two bits.

Census over the 950 MGEFs of Skyrim.esm: an effect WITH magnitude carries
Power Affects Magnitude (438 + 151) far more than Duration (100 + 14, mostly
summon, bound, invisibility and paralysis archetypes, which the import already
marks No Magnitude); an effect with NO magnitude carries Power Affects
Duration (87 of 94). Both at once is 4 records. So the rule is magnitude when
the effect has one, else duration when it has one. The rest are authored
one-offs -- perk abilities, diseases, fixed-strength armor spells -- that a
converted effect has no field to express.

## <a id="no-magnitude-forces-one"></a>No Magnitude makes a value modifier apply 1.0

**Code:** `tes5_import/record_types/magic.py` (`magnitude_flag_allowed`), `tes5_import/base/owned_records.py` (`_MGEF_FALL_FLAGS`)

**The engine ignores the authored magnitude of a No Magnitude value modifier.**
The `ValueModifierEffect` constructor (1.6.1170 `0x5d8210`) tests MGEF flag
`0x400` and, when set, stores `1.0` as the effect's magnitude. It also forces an
actor value outside 0..0xA4 to Health (0x18). `PeakValueModifierEffect`
(`0x5cb2d0`) and `DualValueModifierEffect` (`0x5b7ce0`) both call it.
`GetMagnitude` (`0x5ac570`) returns that stored value, and the per-frame update
(`0x5d8780`) adds magnitude × frame time to the actor value.

**Vanilla uses the flag on value modifiers only for on/off actor values.** Of
Skyrim.esm's 461 value-modifier MGEFs, 19 carry No Magnitude: 10
Invisibility, 6 Water Breathing / Water Walking, and three one-offs
(`NN01PerkEffect`, `ArmorFFSelf100`, `VoiceDragonrendEffectScript`). Every
Oblivion and Nehrim spell authors magnitude 0 on its no-magnitude effects, so
1.0 is right exactly where 1 means "on".

**The rule:** a value-modifier archetype keeps No Magnitude only on Paralysis,
Invisibility, Night Eye, Water Breathing or Water Walking; anywhere else the flag
is dropped and the authored magnitude applies.

**Found through the Shivering Isles Gatekeeper.** Its script calls
`ResetFallDamageTimer` every frame, which casts `TES4NoFallDamage` on every poll
(about every 0.37 s). That effect was a No Magnitude value modifier on Health,
so each 10 s cast healed 1 HP/s. About 27 copies overlapped, for roughly
28 HP/s of extra healing, measured in game. The bone arrows' weakness (Damage
Health 8/s, paired with his Regeneration 8/s on every level) could never catch
up.

Silence, Stunted Magicka and Reanimate: [no amount](#value-direction).

## <a id="value-direction"></a>Which way a value effect moves, and how far

**Code:** `tes5_import/record_types/magic_values.py`, `magic.py` (`effect_flags`, `EFFECT_ARCHETYPES`)

The Detrimental bit says whether an effect lowers its actor value. The converter copied it although some effects land
on a different value than the source's, where the direction is the opposite. Measured in game on 2026-12-24:

| Effect | Source value | Skyrim value | Until then |
|---|---|---|---|
| Feather, Burden (TES4) | encumbrance | CarryWeight | Feather 150 took 150 carry weight, Burden 1000 gave 1000 |
| Silence (TES4) | none | Magicka | nothing happened |
| Stunted Magicka | none | MagickaRateMult | nothing happened |
| Blind (Morrowind) | none | Blindness | lowered; vanilla's `AbBlind` raises it |
| Sun Damage (Morrowind) | health | Health | healed the vampire: TES3 does not mark it harmful |

**No amount.** Silence, Stunted Magicka and [Reanimate](#reanimate) take everything and author no magnitude, so theirs
is 0xFFFF. Magicka comes back when a Silence ends, and the engine stops regeneration at zero however low the
multiplier goes. Skyrim's costs and prices are the base cost times magnitude to the power of 1.1, so the MGEF's base
cost is divided by that and every spell, potion and enchantment costs what it did.

**Other values.** Spell Absorption is Skyrim's own AbsorbChance and Reflect Damage its ReflectDamage; they were Magic
Resistance and armor. Without the first, a character with Stunted Magicka had no way to refill it. Morrowind's Reflect
bounces spells, so it is Magic Resistance like Oblivion's Reflect Spell, not ReflectDamage, which is for melee hits.
Vampirism and Corprus only name the state: Oblivion's Vampirism gave its magnitude, up to 100, as health.

## <a id="attribute-effects-skip-scenery"></a>Attribute effects skip scenery

**Code:** `magic_morrowind.py` (`ACTORS_ONLY`), `magic_variants.py` (`build_av_variants`).

An attribute effect (Drain, Damage, Restore, Fortify, Absorb) is a Script effect the runtime sums up on actors. Skyrim also
applies Script effects to whatever a bolt strikes, a wall too: a reference that is no actor gets a list of its own
(`NonActorMagicTarget`), and each later hit ages the whole list by one second. A 10-second drain therefore stays on the wall
until ten more bolts have struck it. Projectiles run on several job threads, and nothing locks that list.

Nehrim MQ08 (2026-12-26, full30): the game faulted at SkyrimSE+0x5acc43 (1.6.1170) in the fight on the square. A guard's
Frostpfeil struck scenery 0521FFD0; its list held two of the spell's Drain Speed effects, 1 and 2 seconds old of 10, and a
third already freed (full dump). Suspected, not seen: two threads in that list at once; no second one was in it when the
dump was taken. So these effects have the condition `IsActor`: none ever lies on scenery. Vanilla's lasting Script effects
nearly all have a condition too. No script of Nehrim, Oblivion or Knights waits for an attribute effect on an object.

Open: a scripted effect (`SEFF`) still lands on scenery, as Nehrim's soul fragments need.

## <a id="recast"></a>Casting a buff again replaces it

**Code:** `tes5_import/record_types/magic_shield.py`, `script_convert/static_scripts/TES4_SecondValueEffect.psc`

A Value Modifier adds up on every cast; a Peak Value Modifier keeps one copy of an effect. Shield 40 cast three times
gave 120 armor. Shield, Feather, Burden and Morrowind's elemental shields are the peak kind now.

Oblivion's Fire, Frost and Shock Shield raise armor and a resistance. One effect raises two values only as the Dual
kind, and that one adds up. They are the peak kind on armor, with a script that holds the resistance while the effect
lasts. Two other ways failed or do not fit: vanilla's "dispel effects with these keywords" flag ends the copies of
other spells but not of the same one (measured: 30, then 60), and a second effect for the resistance has no room on an
ingredient, which holds exactly four.

## <a id="open-and-lock"></a>Open, Lock and Dispel work at their authored strength

**Code:** `tes5_import/record_types/magic.py` (`_convert_flags`), `magic_variants.py` (`slot_reach`), `tes_runtime/legacy/lock_spells.cpp`

Until 2026-12-24 no Open or Lock spell worked in any converted game, and a Dispel left strong spells running.

**Strength.** All three archetypes read the effect's magnitude: Open (1.6.1170 `0x5caeb0`) unlocks when the level its
magnitude reaches is at least the lock's, Lock (`0x5bb2d0`) writes it as the lock level, and Dispel (`0x5b7bb0`) ends
every spell of type Spell or 13 whose magicka cost is at most `fMagicDispelMagnitudeMult` (5) × magnitude, which is
Oblivion's own rule (UESP). The converter put No Magnitude on them. The source's own flags decide now.

**Target.** The engine asks a per-archetype function whether an effect may land (`0x3169ad0`). Lock's (`0x5bb380`) and
Open's (`0x5caf40`) pass the constants 0x1D (door) and 0x1C (container) to a test for 0x3D..0x46 (reference types), so
they refuse every target. No record or script gets past it: the effect is never added, and a script effect on an object
is given no target. LegacyRuntime puts a check in both rows that asks the target's base form.

**Touch.** Skyrim's Target Actor delivery finds only actors, so a touch spell that works a lock flies the unseen touch
missile an actor's touch copy uses ([actor touch reach](#actor-touch-reach)), as far as its game's touch.

**Morrowind's Dispel** is a chance of magnitude percent for each spell. Skyrim compares magnitude with cost instead.

## <a id="reanimate"></a>Reanimate raises a humanoid of any level

**Code:** `tes5_import/record_types/magic_command.py` (`slot_magnitude`, `command_conditions`), `magic.py` (`magnitude_flag_allowed`)

Skyrim raises a corpse only when its level is at most the effect's magnitude (1.6.1170 `0x5cc230`, `0x5abe20`).
Oblivion has no such limit and authors no magnitude, so until 2026-12-24 the Staff of Worms and Risen Flesh raised
nobody. The magnitude is now [above any level](#value-direction), and No Magnitude is dropped, which had read it as 0. UESP:
the effect does not work on creatures, so it asks for ActorTypeNPC.

## <a id="elemental-shields"></a>Morrowind's elemental shields

**Code:** `tes5_import/record_types/magic_shield.py`, `script_convert/static_scripts/TES4_ElementalShieldEffect.psc`

Fire, Lightning and Frost Shield add their magnitude to the bearer's resistance to the element (OpenMW
`spellresistance.cpp`), and a melee striker loses `fElementalShieldMult` (0.1) x magnitude x (1 - 0.01 x resisted)
health (`combat.cpp`, `applyElementalShields`). They were a Cloak that named no spell, so they did nothing until
2026-12-24. The effect is now a value modifier on the resistance, and its script answers a melee hit. What the striker
resists is 1.25 x Destruction x stamina share less a 0-99 roll, plus the resistance. Morrowind also counts a fifth of
Willpower and a tenth of Luck there, which the script leaves out. Oblivion's shields hurt nobody and raise armor
and resistance, as they convert.

## <a id="resist-paralysis"></a>Resist Paralysis is a keyword, never the Paralysis actor value

**Code:** `tes5_import/record_types/magic.py` (`effect_keywords`, `PARALYSIS_CONDITIONS`)

Skyrim's `Paralysis` actor value is not a resistance. Any value above 0 means
the actor *is* paralyzed. The import used to map Oblivion's Resist Paralysis
(RSPA, and Morrowind effect 99) to a Peak Value Modifier on it, so an ability
authored as "Resist Paralysis 100%" paralyzed its owner for good. Measured
live (2026-09-25) on the Shivering Isles Gatekeeper `SE02Gatekeeper6`, whose
`SEAbGKMagicResistance6` carries RSPA 100: Paralysis 100, entirely a Temp
modifier from `TES4RSPAConstantSelfAbility`. He lay stiff and never acted.
Paralysis effects also named Paralysis as their resist value.

Vanilla has no paralysis resistance at all, only immunity. Races and actors
carry the `ImmuneParalysis` keyword (0xF23C5). All 19 Paralysis-archetype
MGEFs in Skyrim.esm have ResistValue -1; 17 carry
`HasKeyword(ImmuneParalysis) == 0` and 15 `HasKeyword(ActorTypeDragon) == 0`.
No vanilla MGEF carries the keyword itself.
The import now does the same:

* RSPA and Morrowind 99 become a script-archetype effect with no script,
  whose only job is to carry `ImmuneParalysis`. Every clone carries it too
  (`magic_variants._emit`).
* Every Paralysis-archetype effect gets vanilla's two conditions plus
  `HasMagicEffectKeyword(ImmuneParalysis) == 0`, and no resist value.
  `HasKeyword` checks only the actor's base record, so without the third
  condition an ability-granted immunity would do nothing.

Oblivion's partial resist (a percent chance to shrug a paralysis off) has no
Skyrim equivalent, and any magnitude now grants full immunity. Every creature
and quest ability in Oblivion.esm authors 100; the partial values (10-60%)
are only on enchantments and ingredients.

## <a id="sun-damage"></a>Sun Damage burns only outdoors by day

**Code:** `tes5_import/record_types/magic.py` (`mgef_tail`, `SUN_CONDITIONS`)

Oblivion's Sun Damage (SUDG) and Morrowind's effect 135 hurt only in
sunlight; the engine gates them. Skyrim has no sunlight archetype, so SUDG
converts to a Health value modifier. On an ability, Skyrim applies that every
second wherever the owner stands. Measured headless (2026-10-30) on Tamriel
Rebuilt's Velyn Alari in Sadalvel Ancestral Tomb: his script adds Morroblivion's
`vampire sun damage` (Morrowind_ob `0vampireSsunSdamage`, SUDG 5), and his
113 health ran out in about 20 s, indoors and out of combat. Removing that one
spell by console stopped the drain at once.

Every Sun Damage effect now carries the window Skyrim.esm puts on its own
vampire sun-damage spells: `IsInInterior == 0`, `GameHour >= 5`,
`GameHour <= 19`. Vanilla's fourth condition, a worldspace test, is the next
section's.

Sources carrying it: Oblivion.esm's player vampirism abilities
(`Vampirism50/75/100`), one test spell and one constant enchantment
(`DBenAppHands`); three Nehrim item enchantments; Morrowind_ob's vampire spell
and Mantle of Woe enchantment; Morrowind.esm's `vampire sun damage`. Before
this, each drained its owner or wearer nonstop.

### <a id="sunless-worlds"></a>Nor in a world whose weathers carry no Sun Damage

**Code:** `tes5_import/record_types/sunless_worlds.py`, called by `_prescan_effect_families` and `mgef_tail`

Every Oblivion weather has a Sun Damage value (WTHR `DATA`), and it is 0 on the weathers of the Oblivion realms,
Camoran's Paradise and the dream worlds: a vampire does not burn there. 18 of Oblivion.esm's 84 worldspaces have a
climate that lists only such weathers; Nehrim, Morrowind_ob and Knights have none. Measured in game before this
(2026-12-27, `OblivionMQKvatch`, noon, `Vampirism100`): 8 health lost a second.

Skyrim exempts its own such worlds with a list: Update.esm's `VampireSunDamage01` tests
`GetInWorldspace(FLST 01000969) == 0` (Skyrim.esm's version named Sovngarde alone), and Dawnguard's soul horse effect
tests a FormList of worldspaces on an MGEF. So a plugin with sunless worldspaces gets one FLST,
`TES4SunDamageExceptionWorldSpaces`, and its Sun Damage effects test it and every master's list. A worldspace whose
climate or weathers belong to a master cannot be judged from the plugin's export and is left out.

Mechanism and measurement by indyfive11 (PR #106).

## <a id="morrowind-effects"></a>Morrowind effects key on an index, not a code

**Code:** `tes5_import/record_types/magic_morrowind.py`

Morrowind has no four-character effect codes: its 143 effects are an
engine-fixed table addressed by index, so `EFFECT_ARCHETYPES` cannot describe
them and must not be extended to try. `MW_EFFECT_ARCHETYPES` is the parallel
table, keyed by index, and nothing in it is reachable from the Oblivion path --
`convert_MGEF` consults it only for a record carrying `MorrowindEffectIndex`.

The export writes each effect's EditorID (`MW014FireDamage`) as the `EFID`,
and `register_mgef_formids` already indexes `_code_to_fid` by EditorID, so
`_resolve_mgef` resolves Morrowind effects with **no change at all**.

### Most are native; 9 await the runtime

Most Morrowind effects are ordinary Skyrim ones -- fire damage is fire damage.
The mapping was checked against `wbActorValueEnum` and against real vanilla
records, which turned up actor values the Oblivion tables never needed and so
never defined:

| Effect | Actor value | Vanilla record proving it |
|---|---|---|
| Blind | 84 Blindness | `AbBlind` |
| Sound | 92 Movement Noise Mult | `AbVampireMuffle` |
| SpellAbsorption | 83 Absorb Chance | `RaceBretonAbsorbSpellChance` |
| Jump | 62 Jumping Bonus | `wbActorValueEnum` |

Vampirism (index 133) is the instructive case, and it cuts both ways. Skyrim
ships an entire vampire system, so reimplementing one would be waste -- but
`VampireChangeEffect` is **archetype 1 (Script)** with a null Assoc. Item: the
transformation lives in attached Papyrus, not in the archetype, so copying the
archetype alone would convert to a no-op. Vampirism and Corprus are script-less Script
effects that only name the state ([value direction](#value-direction)). Attaching the full
vampire quest chain is runtime work, not record work.

The 13 with no Skyrim mechanism carry `NATIVE_NONE` and convert as a
script-less Script effect that MorrowindRuntime acts on: Mark, Recall and the
two Interventions ([teleport effects](morrowind_runtime.md#teleport-effects)),
SwiftSwim, Levitate, SlowFall and Sanctuary (below), Disintegrate Weapon and
Armor and ExtraSpell ([what they wear](morrowind_runtime.md#disintegrate-and-extraspell)),
and [Detect Enchantment and Key](morrowind_runtime.md#detect-key-and-enchantment).
(Until 2026-12-23 the last five were Value Modifiers with no value, which
[took health](#no-actor-value).)

The five attribute effects (Drain, Damage, Restore, Fortify, Absorb Attribute;
`MW_ATTRIBUTE_EFFECTS`) are Script effects too, but keep one variant per
attribute, because MorrowindRuntime sums them onto the attributes it keeps
([attribute effects](morrowind_runtime.md#attribute-effects)). They no longer
land on stand-in actor values. `mw_needs_runtime` counts them, so Morroblivion's
gap patch restores each Morroblivion record whose vanilla effects carry one,
as it does for the teleports.

<a id="disintegrate-spares-the-player"></a>
### TES4 Disintegrate Armor and Weapon skip the player and followers

**Code:** `magic.WEAR_CONDITIONS`

TES4 wears down the condition of a worn item, which a repair hammer undoes. Skyrim has no condition of its own
(LegacyRuntime's is what [Morrowind's two](morrowind_runtime.md#disintegrate-and-extraspell) use), so
the effect lowers DamageResist (weapon: MeleeDamage). All 57 Oblivion uses have duration 0, so each hit is
permanent, and on the player nothing could undo it: one minotaur lord (`LpMinotaurLordDisArmor`, 300
points) took a player from 100 to below -90,000 armor rating in one fight, and every later hit from
anything landed up to 80 times as hard. The effect now carries two conditions, not the player and not a
follower; an enemy still loses the points.

A Recover flag was tried first and dropped: with duration 0 it cancels the effect for everyone, the
player's Disintegrate weapons (30 enchantments) included. Lowering a worn piece's own health (SKSE
`WornObject`) would be the full equivalent on the player; not built.

<a id="runtime-effects-read-the-active-effect-list"></a>
### SwiftSwim, Levitate, SlowFall and Sanctuary

**Code:** `magic_morrowind.py` (`MW_RUNTIME_EFFECTS`, `MW_EFFECT_PERKS`, `register_effect_perks`), `magic.py` (`_morrowind_perk`), `tes_runtime/legacy/game_calls_flight.cpp`, `game_calls_sanctuary.cpp`

All four are confirmed in game.

The magic-effect apply sink reports only when an effect *starts*, and these
four last. None of them needs an end signal: each is an effect the engine's
own active-effect list holds, magnitude and all, for as long as it lasts.

| Effect | Converts as | What acts on it | OpenMW source |
|---|---|---|---|
| SwiftSwim 1 | script-less Script effect | MorrowindRuntime swim speed | `actor.hpp`: swim speed × (1 + 0.01 × magnitude) |
| Levitate 10 | script-less Script effect | MorrowindRuntime flight | `npc.cpp` `getMaxSpeed`, `worldimp.cpp` `isFlying` |
| SlowFall 11 | script-less Script effect + PERK `MWSlowFallPerk` | the perk, and MorrowindRuntime | `movementsolver.cpp`, `mtphysics.cpp` |
| Sanctuary 42 | script-less Script effect + PERK `MWSanctuaryPerk` | the perk, on a rank MorrowindRuntime sets | `creaturestats.cpp` `getEvasion`, `combat.cpp` `getHitChance` |

🛑 **No effect parks its state on a vanilla actor value, obsolete or not.**
The first build put Levitate, SlowFall and Sanctuary on the limb conditions
(50-52). Those carry an implicit engine base (they are on the CK wiki's Actor
Value notes list), and the exe still carries Fallout's limb damage
(`fCombatPlayerLimbDamageMult`). So Levitate read as always on and overwrote
every jump: the player could not jump at all. Instead, the runtime sums a
runtime-carried effect's magnitude straight off the actor's active-effect list
(`ActiveMagnitude`). A perk reads a rank in a converter-owned faction.

**SwiftSwim** is runtime-carried; the speed scaling is in
[Levitate and SlowFall](morrowind_runtime.md#levitate-and-slowfall).
🛑 **SpeedMult gated on `IsSwimming` does not work.** The first two builds
converted it as vanilla Frost Slow turned around: a Peak Value Modifier on
SpeedMult with an MGEF condition `IsSwimming == 1`. In game the player's
SpeedMult stayed at 100 for the potion's whole run, swimming included, so the
refresh (`ModActorValue` CarryWeight ±0.1, the CK wiki's recipe) was never
the problem: the gated effect never switched on. No vanilla MGEF gates on
`IsSwimming`; all 27 live-state MGEF conditions are `IsInInterior`.

**Sanctuary** is vanilla `DeftMovement`'s dodge: a Mod Incoming Damage entry
(36, Multiply Value, 3 tabs) that rolls `GetRandomPercent` and multiplies the
hit by 0. A roll cannot compare against a magnitude, so `MWSanctuaryPerk`
carries one entry per point, 1 to 100. Each entry tests
`GetFactionRank(MWSanctuaryFaction) == k`, then rolls `GetRandomPercent < k`,
and rank 100 always dodges. MorrowindRuntime holds each holder's rank at its
summed Sanctuary, capped at 100: OpenMW adds `min(100, Sanctuary)` to evasion,
so stacked Sanctuaries add. OpenMW's evasion lowers weapon hit chance only,
and Mod Incoming Damage fires on weapon hits only. The faction is hidden and
rankless; `effects_formid.txt` names it for the runtime
([Sanctuary](morrowind_runtime.md#sanctuary)).

**SlowFall's damage** is exact: OpenMW calls `land()` every step while
SlowFall is above 0 (`mtphysics.cpp`), so no fall under it ever hurts.
`MWSlowFallPerk` carries the same unconditioned zeroing entry as
`TES4NoFallDamagePerk` (`owned_records.FALL_DAMAGE_ENTRY`). It is a separate
perk so that a converted `RestoreFallDamage` dispelling its spell cannot also
remove SlowFall's protection. The slower drift down is the runtime's job
([Levitate and SlowFall](morrowind_runtime.md#levitate-and-slowfall)).

**PerkToApply** is how an effect gives its target a perk; vanilla does this
on 9 MGEFs. `register_effect_perks` adopts a master's perk and faction by
EditorID, else writes them, before any MGEF or variant is built. Every
delivery clone copies the base DATA, so every clone applies the same perk.

Open question for the first in-game test: whether the engine refcounts a perk
applied by two overlapping effects.

<a id="morrowind-borrowed-art"></a>
### Art is borrowed from vanilla Skyrim

**Code:** `tes5_import/record_types/magic_art_morrowind.py`, `magic.py` (`_borrow_art`), `tes4_export/record_types/morrowind_magic.py` (`_emit_sounds`)

A TES3 effect names its visuals by the ID of a shared VFX record (`CVFX`
cast, `BVFX` bolt, `HVFX` hit, `AVFX` area) and tints them per effect with a
particle texture (`PTEX`). OpenMW swaps that texture in wherever the mesh
uses its first root `NiTexturingProperty` (`nifloader.cpp`, `mwrender/util.cpp`).
In Morrowind.esm's 137 effects:

| Job | Distinct VFX records | Effects using one |
|---|---|---|
| Cast | 15 | 134 |
| Bolt | 9 | 113 |
| Hit | 17 | 105 |
| Area | 11 | 116 |
| Particle texture | 35 | 137 |

Morrowind splits its art by school the way Skyrim does, so each cast and hit
VFX ID maps to the vanilla effect that does the same job. The converted
effect copies that effect's Casting Art and Casting Light (cast) or Hit
Effect Art and Hit Shader (hit); vanilla fire, frost and shock burn their
targets through the hit shader, not hit art. Fire, Shock and Frost Damage
(engine indices 14 to 16) take their element's own vanilla effect instead:
TES3 draws them through the generic destruction meshes, told apart only by
the texture. The donors' DATA is baked into `vanilla_mgef_data.py`.

- **Bolts** already come from the element/school projectile rule, which
  splits the same way Morrowind's 9 bolt records do.
- **Area bursts** take a vanilla explosion's mesh by area VFX, with the
  effect's own area sound ([area bursts](#area-bursts)).
- **What does not map:** Mysticism has no Skyrim school (Soul Trap's art
  stands in); Levitate borrows Waterbreathing, Poison the Absorb Stamina hand
  and the generic damage hit; the 35 per-effect tints are lost.

<a id="area-bursts"></a>
**Area bursts.** Skyrim hurts everyone inside an effect's area with or without
an explosion. On the arena a person 120 units aside lost the same health as the
one hit, for an aimed, a touch and an on-strike effect of area 10, and one 700
units aside lost none. The explosion is only the picture and the sound, so
`magic_art.explosion` writes one with no force, for every effect with an area
that lands on others (Skyrim plays a touch effect's too). Oblivion's comes from
the model's AreaEffect phase; its frost cloud authors none, so frost areas have
no burst there either. A Morrowind effect takes the mesh of a vanilla explosion
by its `AVFX` (`magic_art_morrowind.AREA_BURSTS`), Fire Damage the fireball's.

<a id="strike-area"></a>
**A strike's area must hold the one struck.** Skyrim measures a strike's area
from the point the weapon hits, about chest height, to each person's feet. On the
arena a Contact effect of area 1 to 5 did nothing at all, not even to the person
struck, and spent no charge; from 6 it worked every time. Morrowind's Hellfire Staff
(area 5) and Oblivion's Mace of Sunfire never fired. So an area of 1, which
reaches nobody else, is written 0, and any other is at least 8, which leaves room
for a large creature. Aimed and touch effects always reach the one they hit.

<a id="summons-need-hit-art"></a>
**Summons need hit art.** Skyrim shows a conjured creature only through the
effect's Hit Effect Art (offset 96). Without it the cast is paid and the effect
runs its 60 seconds with no creature: on the arena a scamp came 0 of 3 times
without and 3 of 3 with Skyrim's own (ARTO 0003F811, every vanilla conjuration's),
whatever the delivery or flags. No Morrowind summon names an `HVFX`: the engine
draws `VFX_Summon_Start` on its own (OpenMW `summoning.cpp`). So any Summon
Creature effect left without one takes `SummonFlameAtronach`'s, and the ability
copy that drops hit visuals leaves a summon alone.

**And the No Hit Effect flag (`0x08000000`).** Without it the caster plays the art
too, and each playing conjures: counted in the engine's list of nearby actors, 5
of 10 casts paid once and brought two creatures, one of which stayed behind when
the spell ended. With the flag alone it was one in 5 of 5. All 34 vanilla summon
effects set it and none of ours did, so every Summon Creature effect now does.
Oblivion's, which play their own converted art, brought one creature in 6 of 6
with the flag and in 6 of 6 without.

**Sounds.** Only 14 of the 137 effects author `CSND`/`BSND`/`HSND`/`ASND`.
An unset one plays the school's default, the SOUN `"<school> cast"` (and
`bolt`, `hit`, `area`) (OpenMW `mwworld/store.cpp`, `spellcasting.cpp`), so
the export writes that. In Morroblivion mode the effects live in the
compatibility patch and their SOUNs in Morrowind_ob.esm, so `magic_art._sndr`
resolves a master's SOUN through `master_sound_descriptor`, the same way the
ACTI/CONT/DOOR/LIGH slots do.

**A dependent plugin inherits a master effect's sounds from the master's
conversion.** TR_Mainland and Tamriel_Data define no MGEF; their per-delivery
copies are rebuilt from the patch's EXPORT record, whose SOUN FormIDs are
numbered in the patch's own master list (`Oblivion, Morrowind_ob`) and mean
nothing in the child's. `load_master_export` re-keys only each record's own id,
not the ids inside it. So `sound_set` takes a master effect's SNDD from the
master's converted MGEF (`find_by_edid`, then `record`, which restates it in
the child's ids; `SNDD` is in `_FORMID_FIELDS_BY_SIG`). Before this, every copy
shipped with no sound set at all: 0 of TR_Mainland's 404 MGEFs carried an SNDD.
