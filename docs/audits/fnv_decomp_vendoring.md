# Vendoring the FNV decomp's creature animation into the runtime — measured size

Measured 2026-12-09 against `references/fnv_decomp` at `2b07cb3e` (CC0 1.0, 68,667 functions in
2,989 units) and SkyrimSE 1.6.1170. Question: how big would vendoring FNV's KF animation system
(Animation/AnimData, BSAnimGroupSequence, TESAnimGroup, idles, Gamebryo `nianimation`) into
LegacyRuntime be, and how many connection points would it need?

## Method

- **Dependencies:** each unit in `build/units.json` lists every external symbol it resolves, with its
  address. A unit-level walk over those tables needs no C++ parsing. Units were assigned to areas by
  path (`gamebryo2.2/`, `havok/`, `bs*` = Bethesda core, the rest = game). Unassigned `staging/`
  functions take the majority area of their 64 KB block (marked "est").
- **Seeds:** 140 units, 1,503 functions: `fallout_shared/animation.cpp`, `bsanimgroupsequence*`,
  `tesanimgroup`, `tesanimation`, `bsanimnotereceiver`, `tesidleform*`, `tesidlemanager`, all of
  `gamebryo2.2/corelibs/nianimation/`, `nimain/nitimecontroller`.
- Counts are **upper bounds**: the walk is per unit, so one used function pulls in its whole unit.
  Calls through vtables are not seen (a vtable shows up only as a data reference).

## Dependencies and the boundary

| Cut | Vendored functions | Boundary functions (adapted to Skyrim) | Mutable globals |
|---|---|---|---|
| Gamebryo only | 5,973 (433 units) | 863: game 357 + 232 est, Bethesda core 121 + 75 est, Havok 15 + 63 est | 2,712 (1,836 unnamed `DAT_`) |
| Gamebryo + Havok + Bethesda core | 19,271 (1,370 units) | 1,336 game (701 + 635 est) | — |
| No cut (everything reachable) | about 51,000 | — | 35,086 data refs |

The game-side boundary concentrates in a few units: `modelloader.cpp` 33, `actor.cpp` 19, `tesform.cpp` 19,
`extradatalist.cpp` 11, `interface.cpp` 11, `tescondition.cpp` 8. The largest est rows are the
`staging/blk_00c40000` blocks (76), whose area estimate is least certain.

## x64

Syntax-checked with MSVC 18 (`/Zs /std:c++14 /permissive`) on four units:

| Unit | x86 errors | x64 errors |
|---|---|---|
| `fallout_shared/animation.cpp` | 0 | 99 |
| `fallout_shared/bsanimgroupsequence.cpp` | 0 | 57 |
| `nianimation/nicontrollersequence.cpp` | 9 | 28 |
| `nianimation/nitransforminterpolator.cpp` | 1 | 27 |

- The x86 errors are trivial: intrinsic redeclarations and a namespaced `operator new`.
- Nearly all x64 errors are the decomp's own layout checks
  (`typedef char X_size_check[(sizeof(X) == 156) ? 1 : -1]`) firing, because pointers are 8 bytes.
- The real porting work is raw byte-offset field access (`*(void**)((char*)this + 0x44)`). Lines per
  file: `animation.cpp` 79, `nitransforminterpolator.cpp` 35, `nicontrollersequence.cpp` 32,
  `nicontrollermanager.cpp` 20, `niblendinterpolator.cpp` 7; `bsanimgroupsequence.cpp` and
  `tesanimgroup.cpp` have none.
- Rewriting a raw offset as a named field is a change the decomp's own `match` check verifies on x86. The
  x64-ready source can therefore be proven byte-identical to the original before it is compiled for x64.

## The Skyrim side

Engine-side graph vocabulary (`asset_convert/havok/behavior_vocabulary.py`): 103 event and variable
names. `ck_strref.py` on 1.6.1170 finds direct `.text` references for 40 of them (`IsAttacking`,
`bAnimationDriven`, `Speed`, `HitFrame`, `attackStop`, `iGetUpType`, ...). The other 63, among them
`moveStart`, `weaponDraw`, `swimStart` and `staggerStart`, have no rip-relative `lea`. They are reached
another way, presumably through pointer tables in data, which `ck_strref` does not index, so this census
is **incomplete**.
