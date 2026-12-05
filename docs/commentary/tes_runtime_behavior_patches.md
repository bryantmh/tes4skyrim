# CreatureRuntime: merging behavior patches

**Code:** `tes_runtime/creature/behavior_patch.cpp`, `packfile.cpp`, `hkx_layout.cpp`
(table: `hkx_layouts.inc` from `tools/generators/hkx_class_layouts.py`),
`asset_convert/havok/behavior_patch.py`, `asset_convert/havok/humanoid_graph.py`.
Schema: [tes_runtime_fragments.md#behavior-patches](../reference/tes_runtime_fragments.md#behavior-patches).

## Why

The FO3/FNV gun patch and the Morrowind NPC animation patch each shipped
`0_master.hkx`, `1hm_behavior.hkx` and the character files patched from
vanilla at the vanilla paths; installed together, one overwrote the other,
and any behavior mod (Nemesis/Pandora output) overwrote both or lost to them.
Each plugin now ships only its changes, recorded as named operations, and
CreatureRuntime replays them onto whatever copy the game opens.

## <a id="engine-hook"></a>Where the engine opens a behavior file

Read off SkyrimSE 1.6.1170. The behavior database (`BShkbHkxDB`) loads every
project, character and behavior packfile through one stream-open routine,
`0x53f4b0` (`(db, entry, const char* path, location, Stream** out) -> int`),
called from exactly two sites in the database: `0xbab097` in `0xbaaf50` and
`0xbab843` in `0xbab7f0`. Its third caller, `0x53f2a1`, belongs to another
database. The stream it returns is wrapped in `BShkbHkxDB::StreamAdaptor`
(vtable `0x19866a8`, built at `0xba7b8a`) and handed to the packfile loader;
the path never reaches the loader, so the hook sits on those two calls, where
it is still in hand. The shared resource-open helper the animation cache
parsers use (id 69839, `0xd0a100`) is not on this path.

## <a id="class-layouts"></a>Class layouts

A packfile carries no type information (`__types__` is empty in Skyrim), so
editing one needs each class's member offsets. The HKX2 library
(`references/Pandora/.../HKX2`) records them in a comment per member
(`offset: 144`); the generator reads those for every class reachable from the
humanoid files' class set and writes the C++ table. Classes outside the table
are carried byte-for-byte and never edited.

## <a id="packfile-edits"></a>Editing a packfile in place

The loaded file's `__data__` bytes stay as they are. New objects, grown
arrays and changed strings are appended after them, and the relocation tables
(local: pointers into the same section, i.e. array contents and strings;
global: pointers to objects; virtual: an object's class) are rebuilt as maps
keyed by the address that holds the pointer, so moving an array re-keys a
range. Vanilla's tables are neither sorted nor padded, and objects sit in
address order with their arrays and strings after them. Arrays store
`size | 0x80000000` (don't-deallocate) as capacity; object headers are zero.
Parsing and rewriting the vanilla `1hm_behavior.hkx`, `0_master.hkx` and
`defaultmale.hkx` unchanged decodes (hkxconv) to XML identical to the original.

A class signature can begin with `0xFF` (`hkbVariableBindingSet`:
`ff d4 8a 33`), so the class-name section ends where a record's fifth byte is
not the `0x09` separator, not at the first `0xFF`.

## Renumbering the new objects

Event, variable and character property indices are per file. The patch carries
the patched file's tables by name; the runtime finds or appends each name in
the loaded file and rewrites every index in the absorbed objects: the `id` of
every `hkbEventProperty`/`hkbEvent` struct, every int32 member named `eventId`
or ending in `EventId`/`EventIndex`, `syncVariableIndex`,
`assignmentVariableIndex`, and each binding's `variableIndex` (a variable or,
for `BINDING_TYPE_CHARACTER_PROPERTY`, a property).
