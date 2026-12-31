# docs/ — where documentation goes

Sorted by KIND, not by subject: the big files all span several subjects, but an
agent always knows which KIND it just produced.

## Where does my new document go?

1. Not prose (image, icon, data table)? → `assets/`
2. Describes a format or contract that exists independent of our code? → `reference/`
3. Describes work not yet done? → `plans/`, with `Status: PLAN` on line 2
4. A dated count over a corpus? → `audits/`
5. Explains code that EXISTS? → `commentary/`, named `<package>_<subsystem>.md`

**Naming:** `lower_snake_case.md`, named for its SUBJECT only. No ALLCAPS, no
`Title_Case`, no dates, and **no kind suffix** — the folder already states the
kind. `audits/aggression_faction.md`, not `..._audit.md`;
`commentary/asset_convert_nif.md`, not `..._notes.md`;
`reference/pipeline.md`, not `..._reference.md`.

**One kind per file.** A dated fix narrative inside a reference doc, or a
"verified correct, do NOT fix" finding inside an audit, belongs in `notes/`.
Split it out rather than appending to whichever file looked closest.

`python tools/validate/doc_links.py --index` checks that every link resolves
and that every doc below appears in this table.

## `reference/`

What a format or contract IS. Stable; no dates, no status.

| Doc | Covers |
|---|---|
| [address_library_formats.md](reference/address_library_formats.md) | Address Library database formats 1/2/5, and why VR resolves by signature |
| [creature_bug_reports.md](reference/creature_bug_reports.md) | User-filed creature bug reports, verbatim |
| [creature_race_equivalence.md](reference/creature_race_equivalence.md) | Skyrim ↔ Oblivion Creature Equivalence Map |
| [development.md](reference/development.md) | Running from source, the command line, the pipeline phases and the project layout |
| [dialogue_engine_contracts.md](reference/dialogue_engine_contracts.md) | Dialogue contracts read out of SkyrimSE.exe |
| [engine_hooking.md](reference/engine_hooking.md) | Finding SkyrimSE functions through RTTI, which prologues a detour can move, and the console dispatcher's target argument |
| [havok_contact_hook.md](reference/havok_contact_hook.md) | The engine's contact callback: classes, slot 8, stable IDs |
| [item_swap_table.md](reference/item_swap_table.md) | Oblivion → Skyrim Item Swap Table (MISC + Ingredients/Food) |
| [morrowind_dialogue_format.md](reference/morrowind_dialogue_format.md) | TES3 DIAL/INFO export vocabulary the Morrowind runtime reads |
| [navmesh_engine_contracts.md](reference/navmesh_engine_contracts.md) | How the pathfinder reads NVNM: neighbour slots, point lookup, lookup grid, clearance |
| [nexus_requirements.md](reference/nexus_requirements.md) | What to enter as file requirements on the Nexus page; the page text itself is [nexus_page.txt](reference/nexus_page.txt) |
| [package_ai_contracts.md](reference/package_ai_contracts.md) | PACK / AI Package & CTDA Engine Contracts |
| [pipeline.md](reference/pipeline.md) | Pipeline Reference — orchestration, caching, layout, export format |
| [prior_art_php_scriptconverter.md](reference/prior_art_php_scriptconverter.md) | PHP ScriptConverter (Skyblivion) — Comprehensive Analysis |
| [daily_triage.md](reference/daily_triage.md) | The daily job that hands new GitHub and Discord reports to an Opus session: what counts as new, skipped days, its files |
| [python_tools.md](reference/python_tools.md) | Python Tools Reference |
| [record_mapping.md](reference/record_mapping.md) | TES4 → TES5 Record Mapping Reference |
| [script_convert_architecture.md](reference/script_convert_architecture.md) | `script_convert/` architecture — read this BEFORE writing any code here |
| [skyrim_commands.md](reference/skyrim_commands.md) |  |
| [skyrim_mountable_actor.md](reference/skyrim_mountable_actor.md) | What makes a Skyrim actor mountable |
| [swf_as2_bytecode.md](reference/swf_as2_bytecode.md) | SWF tag stream and AVM1 actions; how to trace a UI data path |
| [tes4_record_definitions.md](reference/tes4_record_definitions.md) | TES4 (Oblivion) Complete Binary Record Definitions |
| [quest_target_guide.md](reference/quest_target_guide.md) | Choosing and checking what a quest marker points at: the rules the writing agents follow |
| [tes5_import_architecture.md](reference/tes5_import_architecture.md) | `tes5_import/` architecture — read this BEFORE writing any code here |
| [tes5_binary_format.md](reference/tes5_binary_format.md) | Skyrim SE (TES5/SSE) Binary File Format — Exact Layout |
| [tes_runtime_fragments.md](reference/tes_runtime_fragments.md) | CreatureRuntime animation cache fragments — the schema any mod emits |
| [xedit_scripting.md](reference/xedit_scripting.md) | xEdit Scripting Reference (historical) |

## `commentary/`

Why the SHIPPED code is the way it is. Named after the code it explains; opens with `**Code:**`. The DEFAULT.

| Doc | Covers |
|---|---|
| [assets_redguard_visual_overhaul.md](commentary/assets_redguard_visual_overhaul.md) | assets/redguard/visual_overhaul/ — the optional Redguard Visual Overhaul: remodels over the converted meshes, original collision, paths found by model name |
| [asset_convert_animation.md](commentary/asset_convert_animation.md) | asset_convert/havok/hkx_anim.py — animation and behaviour graphs |
| [asset_convert_armor.md](commentary/asset_convert_armor.md) | asset_convert/character/body_wrap.py — worn armor, skin and fitting |
| [asset_convert_arrows.md](commentary/asset_convert_arrows.md) | asset_convert/character/arrow_meshes.py - arrow length and the flight mesh |
| [asset_convert_audio.md](commentary/asset_convert_audio.md) | asset_convert/audio/audio_converter.py - sound and music |
| [asset_convert_bsa.md](commentary/asset_convert_bsa.md) | asset_convert/sources/bsa_pack.py — BSA packing, and archive-only output: dropping loose copies and reading packed output |
| [asset_convert_collision.md](commentary/asset_convert_collision.md) | asset_convert/collision/collision.py — Havok collision |
| [asset_convert_creature.md](commentary/asset_convert_creature.md) | asset_convert/havok/creature_pipeline.py - creature conversion |
| [asset_convert_facegen.md](commentary/asset_convert_facegen.md) | asset_convert/character/facegen_tri.py - faces, skin tone and tints |
| [asset_convert_falloutnv.md](commentary/asset_convert_falloutnv.md) | asset_convert/collision/collision_material_falloutnv.py — FO3/FNV meshes |
| [asset_convert_magic_art.md](commentary/asset_convert_magic_art.md) | asset_convert/nif/magic_art.py - spell effect meshes per phase and hand loops |
| [asset_convert_loose_files.md](commentary/asset_convert_loose_files.md) | asset_convert/sources/loose_assets.py, asset_refs.py — which loose files in a shared Data folder a plugin owns: overrides, named paths, naming rules, texture closure |
| [asset_convert_mod_ingest.md](commentary/asset_convert_mod_ingest.md) | asset_convert/sources/mod_ingest.py - mod archive ingest |
| [asset_convert_nif.md](commentary/asset_convert_nif.md) | asset_convert/nif/nif_converter.py — NIF conversion |
| [asset_convert_nif_core.md](commentary/asset_convert_nif_core.md) | asset_convert/nif/nifcore.py — native NIF object model (C++ core behind a PyFFI-compatible NifFormat) |
| [asset_convert_shader.md](commentary/asset_convert_shader.md) | asset_convert/nif/nif_converter.py - shader values |
| [asset_convert_remaster.md](commentary/asset_convert_remaster.md) | Oblivion Remastered's models for Oblivion's and Nehrim's items, weapons, furniture, containers, plants and clutter: the step, which mesh a model gets, how the game's files are read |
| [asset_convert_redguard_movies.md](commentary/asset_convert_redguard_movies.md) | asset_convert/video_redguard.py, bink_file.py, native/src/bink/ - Redguard's Smacker movies made into Bink by our own encoder |
| [asset_convert_speedtree.md](commentary/asset_convert_speedtree.md) | asset_convert/speedtree/, native/src/speedtree/ - SpeedTree conversion |
| [asset_convert_stage_stamps.md](commentary/asset_convert_stage_stamps.md) | asset_convert/sources/stage_stamp.py - a mod's shared asset work runs once |
| [asset_convert_terrain.md](commentary/asset_convert_terrain.md) | asset_convert/lod/terrain_lod.py — terrain, LOD and grass |
| [asset_convert_texture.md](commentary/asset_convert_texture.md) | asset_convert/texture/parallax.py — textures, shaders and parallax |
| [asset_convert_ui.md](commentary/asset_convert_ui.md) | asset_convert/ui/ui_menus.py - Oblivion UI in Skyrim |
| [asset_convert_ui_item_icons.md](commentary/asset_convert_ui_item_icons.md) | SkyUI icons and type names (greaves, pauldrons, sided gauntlets, guns) for converted items |
| [ck_exe_disassembly.md](commentary/ck_exe_disassembly.md) | tools/disasm/ - CreationKit.exe as a source |
| [ck_navmesh_generation.md](commentary/ck_navmesh_generation.md) | tools/navmesh/ - how the CK generates navmesh |
| [ck_reference_init_hang.md](commentary/ck_reference_init_hang.md) | tes5_import/base/writer.py - the CK reference-init hang |
| [ck_vs_game_missing_objects.md](commentary/ck_vs_game_missing_objects.md) | tes5_import/ - objects in the CK, missing in game |
| [ck_warnings.md](commentary/ck_warnings.md) | tes5_import/ - what the CK complains about |
| [core_gui.md](commentary/core_gui.md) | gui.py, core/gui/, tools/release/build_exe.py - the TESRACT window and TESRACT.exe |
| [core_run_log.md](commentary/core_run_log.md) | core/run_log.py - per-run logs and their profiling timestamps |
| [core_setup_check.md](commentary/core_setup_check.md) | TES Auto-Convert.cmd, core/setup_check.py - the launcher and its install checks |
| [enderal.md](commentary/enderal.md) | core/gui/destinations.py, tools/release/make_enderal_*_esp.py - converted games inside Enderal: installing, the start mod, Nehrim by Enderal's progression |
| [headless_fallout.md](commentary/headless_fallout.md) | tools/live/fallout_instance.py, game_bridge/fallout_driver/ - the original Fallout 3 and New Vegas, headless, for comparison |
| [headless_testing.md](commentary/headless_testing.md) | tools/live/test_instance.py, game_bridge/sandbox/ - isolated, hidden, muted Skyrim for automated tests |
| [ingame_testing.md](commentary/ingame_testing.md) | tools/dialog/ - in-game test methodology |
| [morrowind_runtime.md](commentary/morrowind_runtime.md) | tes_runtime/morrowind/, external/openmw/ - Morrowind dialogue and MWScript in-engine |
| [performance.md](commentary/performance.md) | the whole pipeline - performance and parallelism |
| [script_convert.md](commentary/script_convert.md) | script_convert/ - TES4 script to Papyrus |
| [script_convert_morrowind.md](commentary/script_convert_morrowind.md) | script_convert/ - what TES3 scripts do differently |
| [tes4_export_falloutnv.md](commentary/tes4_export_falloutnv.md) | tes4_export/record_types/falloutnv.py - FO3/FNV export deltas |
| [tes4_export_morrowind.md](commentary/tes4_export_morrowind.md) | tes4_export/tes3_reader.py, export_morrowind.py - TES3 export and Morroblivion compatibility |
| [tes4_export_redguard.md](commentary/tes4_export_redguard.md) | tes4_export/redguard_*.py - Redguard's readers: CD image and cabinet, models, archives, land, scenes |
| [tes4_export_text_encoding.md](commentary/tes4_export_text_encoding.md) | tes4_export/text_encoding.py, core/skyrim_language.py - source code page per plugin, Skyrim output code page |
| [tes5_import_ambient_conversations.md](commentary/tes5_import_ambient_conversations.md) | tes5_import/dialogue/ambient/ - Oblivion's NPC-to-NPC conversations as Story Manager quests and scenes |
| [tes5_import_conditions.md](commentary/tes5_import_conditions.md) | tes5_import/base/conditions.py - CTDA translation |
| [tes5_import_dialogue.md](commentary/tes5_import_dialogue.md) | tes5_import/dialogue/converter.py - dialogue and voice |
| [tes5_import_actors.md](commentary/tes5_import_actors.md) | tes5_import/record_types/actor_common.py, npc.py, creature.py - actor conversion |
| [tes5_import_falloutnv_actors.md](commentary/tes5_import_falloutnv_actors.md) | tes5_import/record_types/actors_falloutnv.py - FO3/FNV actor templates |
| [tes5_import_landscape.md](commentary/tes5_import_landscape.md) | tes5_import/record_types/region.py - REGN, LSCR and WATR |
| [tes5_import_magic.md](commentary/tes5_import_magic.md) | tes5_import/record_types/magic.py - magic conversion |
| [tes5_import_mod_merge.md](commentary/tes5_import_mod_merge.md) | tes5_import/overrides/manifest.py - merging a mod stack |
| [tes5_import_navmesh.md](commentary/tes5_import_navmesh.md) | tes5_import/navmesh/ - PGRD to NAVM, LAND and worldspace |
| [tes5_import_override.md](commentary/tes5_import_override.md) | tes5_import/overrides/nested.py - plugins with masters |
| [tes5_import_pipeline.md](commentary/tes5_import_pipeline.md) | tes5_import/pipeline*.py - phase ordering and the finalize pass |
| [tes5_import_addiction_falloutnv.md](commentary/tes5_import_addiction_falloutnv.md) | tes5_import/record_types/addiction_falloutnv.py - Fallout's addictions: chance, withdrawal, the notice |
| [tes5_import_radio_falloutnv.md](commentary/tes5_import_radio_falloutnv.md) | tes5_import/dialogue/radio_falloutnv.py - Fallout's radio stations: what they play, who hears them |
| [tes5_import_reputation_falloutnv.md](commentary/tes5_import_reputation_falloutnv.md) | tes5_import/actors/reputation_falloutnv.py - New Vegas reputations: fame, infamy, titles, conditions, crimes |
| [tes5_import_notes_falloutnv.md](commentary/tes5_import_notes_falloutnv.md) | tes5_import/record_types/note_falloutnv.py - FO3/FNV notes as books, their has-note flags, holotape playback |
| [tes5_import_recipes_falloutnv.md](commentary/tes5_import_recipes_falloutnv.md) | tes5_import/record_types/recipe_falloutnv.py - FNV crafting recipes and benches |
| [tes5_import_package.md](commentary/tes5_import_package.md) | tes5_import/packages/converter.py - AI packages |
| [tes5_import_quest.md](commentary/tes5_import_quest.md) | tes5_import/base/object_scripts.py - quests and quest scripts |
| [tes5_import_sound.md](commentary/tes5_import_sound.md) | tes5_import/record_types/sound.py - SOUN, SNDR and SOPM |
| [tes5_import_world.md](commentary/tes5_import_world.md) | tes5_import/record_types/world.py - CELL, WRLD and placed references |
| [tes5_import_weather.md](commentary/tes5_import_weather.md) | tes5_import/record_types/world.py - weather and climate |
| [tesgameselect.md](commentary/tesgameselect.md) | tools/release/make_game_select_esp.py, TESGameSelect/ - the new-game menu, held openings, starting gear and the Elder Scroll travel item |
| [tes_runtime_alchemy.md](commentary/tes_runtime_alchemy.md) | tes_runtime/tes/alchemy*.cpp, tes_runtime/legacy/crafting.cpp, tes5_import/record_types/apparatus.py - alchemy apparatus open Skyrim's menu and scale the potion; the shared crafting bench |
| [tes_runtime_enchanting.md](commentary/tes_runtime_enchanting.md) | tes_runtime/legacy/enchanting.cpp - Oblivion's enchanting altar and Morrowind's enchanters on Skyrim's menu: whose skill, the price, no skill gain |
| [tes_runtime_spellmaking.md](commentary/tes_runtime_spellmaking.md) | tes_runtime/legacy/spellmaking*.cpp, tes5_import/record_types/spellmaking.py - one spellmaking window for every game: blank spells, which effects are listed, each game's costs, saving |
| [tes_runtime_condition.md](commentary/tes_runtime_condition.md) | tes_runtime/legacy/condition*.cpp, repair*.cpp, tes5_import/record_types/weapon_condition.py, repair_service.py - weapon condition, wear, repair tools and sellers |
| [tes_runtime_anim.md](commentary/tes_runtime_anim.md) | tes_runtime/legacy/anim_playing.cpp - TES4 IsAnimPlaying answered from an object's own NIF sequences |
| [tes_runtime_archives.md](commentary/tes_runtime_archives.md) | tes_runtime/archive_loader/ (ArchiveLoader.dll) - mounts each active plugin's "<stem> - Part N.bsa" archives in the engine's own per-plugin mount |
| [tes_runtime_behavior_patches.md](commentary/tes_runtime_behavior_patches.md) | tes_runtime/creature/behavior_patch.cpp, asset_convert/havok/behavior_patch.py - every plugin's humanoid graph changes merged at load onto whatever copy the game opens |
| [tes_runtime_crime.md](commentary/tes_runtime_crime.md) | tes_runtime/tes/crime.cpp, tes5_import/record_types/crime.py - bounty realms, jails and the arrest |
| [tes_runtime_dialogue.md](commentary/tes_runtime_dialogue.md) | tes_runtime/tes/exit_hold.cpp - a converted conversation cannot be left while a line's choices are offered |
| [tes_runtime_radiation.md](commentary/tes_runtime_radiation.md) | tes_runtime/legacy/radiation.cpp, tes5_import/actors/radiation_falloutnv.py - Fallout radiation: rads and resistance globals, sickness-stage abilities, rad effects, placed radiation, rad meter, health-bar penalty beside Survival |
| [tes_runtime_karma.md](commentary/tes_runtime_karma.md) | tes_runtime/morrowind/plugin/karma.cpp, tes5_import/actors/karma_falloutnv.py - Fallout karma: the player's global, actors' faction ranks, conditions, RewardKarma, notices, sheet row |
| [tes_runtime_custom_skills.md](commentary/tes_runtime_custom_skills.md) | tes_runtime/legacy/custom_skills.cpp, game_calls_skills.cpp - Guns, Energy Weapons, Explosives, Science, Medicine and Unarmored as real skills: use experience, Skyrim's notice, level progress, conditions, gun damage |
| [tes_runtime_side_panel.md](commentary/tes_runtime_side_panel.md) | tes_runtime/legacy/sheet_page.cpp, sheet_view.cpp - the character sheet's topics: the Vault Boy, radiation, standing, records, radio |
| [tes_runtime_limbs.md](commentary/tes_runtime_limbs.md) | tes_runtime/legacy/limbs.cpp - crippled limbs: the store, Fallout's numbers, penalties, healing, the panel on the character sheet |
| [tes_runtime_guns.md](commentary/tes_runtime_guns.md) | tes_runtime/legacy/fire.cpp - the gun shot, reload key and ammo restriction in FalloutRuntime |
| [tes_runtime_movement_queue.md](commentary/tes_runtime_movement_queue.md) | tes_runtime/legacy/movement_queue.cpp - the freeze when more far-away actors move at once than the engine's 1024-node movement pool holds, and the deferred drain that fixes it |
| [tes_runtime_player_voice.md](commentary/tes_runtime_player_voice.md) | tes4_export/redguard_player_voice.py, redguard_remarks.py, tes_runtime/legacy/player_voice.cpp, player_remarks.cpp - Cyrus says the line the player picks and his remarks, in his recorded voice; the skip key, the setting |
| [tes_runtime_battle_music.md](commentary/tes_runtime_battle_music.md) | tes_runtime/legacy/battle_music.cpp - whose battle music a fight plays: every loaded game's in turn, or each game's in its own lands |
| [tes_runtime_settings.md](commentary/tes_runtime_settings.md) | tes_runtime/legacy/settings.cpp, tes_runtime/mcm/, tools/release/make_runtime_mcm.py - LegacyRuntime.ini's settings, applied live, and their SkyUI MCM page talking to the DLL by mod events |
| [tes_runtime_quest_markers.md](commentary/tes_runtime_quest_markers.md) | Quest markers for Redguard and Morrowind-format games: the gate, the MCM switch, how targets are authored |
| [tes_runtime_terminals.md](commentary/tes_runtime_terminals.md) | tes_runtime/legacy/terminal.cpp, tes_runtime/common/custom_menu.cpp - FO3/FNV terminals on Fallout's terminal screen, per the decompiled ComputersMenu |
| [tes_runtime_journal.md](commentary/tes_runtime_journal.md) | tes_runtime/legacy/journal_objectives.cpp, asset_convert/ui/journal_script.py - a clicked quest objective shows its stage's text |
| [version_upgrade_planning.md](commentary/version_upgrade_planning.md) | version.py - which steps a new release owes |

## `plans/`

Designed, NOT yet built. Opens with `Status: PLAN`. Becomes commentary when built.

| Doc | Covers |
|---|---|
| [character_sheet.md](plans/character_sheet.md) | Character sheet in TESRuntime: attributes, legacy skills, Nehrim leveling takeover; converter bugs found on the way |
| [converter_confidence.md](plans/converter_confidence.md) | Testing without full quest runs: engine functions compared directly, audits on every import, small game tests; the pilot and its bar |
| [crippled_limbs.md](plans/crippled_limbs.md) | Crippled limbs: built; what the space beside the character sheet can hold next, risks to watch in play |
| [e2e_blast_radius_and_proof.md](plans/e2e_blast_radius_and_proof.md) | Map each change to the E2E cases it reaches (tool + gate); proof as a real in-game check |
| [fallout_skill_experience.md](plans/fallout_skill_experience.md) | Guns/Explosives/Science experience from Fallout's own experience awards instead of borrowed Skyrim rates (on hold) |
| [fnv_gun_parity.md](plans/fnv_gun_parity.md) | What converted FO3/FNV guns still do differently: critical data, pairs, combat styles, NPC bursts |
| [horse_rideability.md](plans/horse_rideability.md) | Rideable Horse Conversion: Oblivion CREA → Skyrim Mountable Actor |
| [more_perks.md](plans/more_perks.md) | More Perks: a perk menu for Unarmored and the Fallout skills, new Energy Weapons and Medicine skills, a smaller character sheet |
| [navmesh_native_rewrite.md](plans/navmesh_native_rewrite.md) | Navmesh generator as one C++ process on a thread pool, bit-identical to the Python reference |
| [redguard_support.md](plans/redguard_support.md) | Redguard as a source game: TamrielMerge's readers ported, TES4 export, Oblivion dialogue path, SOUP scripts on its Papyrus engine |
| [redguard_remodel_priorities.md](plans/redguard_remodel_priorities.md) | Ranked Redguard models to remodel (usage x benefit, complete families), vanilla swaps instead, coverage |
| [source_view.md](plans/source_view.md) | Convert loose files by ownership and read assets from the source (loose or archive) instead of extracted `export/` trees |
| [oblivion_native_scripts.md](plans/oblivion_native_scripts.md) | Run TES4 scripts on MorrowindRuntime's tick and the vendored interpreter, one ported command at a time |
| [morrowind_object_scripts.md](plans/morrowind_object_scripts.md) | Move TES3 object scripts off the lossy Papyrus path onto the vendored interpreter |
| [in_app_update.md](plans/in_app_update.md) | In-app update: download only what changed — design plan |
| [vanilla_creature_swap.md](plans/vanilla_creature_swap.md) | Plan — "Vanilla Creature Swap" ESP generator + GUI |
| [vanilla_item_swap.md](plans/vanilla_item_swap.md) | Plan — "Vanilla Item Swap" (ingredients, food, clutter) + preview renderer |
| [vanilla_swaps.md](plans/vanilla_swaps.md) | Plan — curated vanilla swaps (creatures, ingredients, harvestables, items), user decisions and the review page |

## `audits/`

A dated sweep over a corpus, with counts. Frozen once written; a re-audit is a NEW file.

| Doc | Covers |
|---|---|
| [aggression_faction.md](audits/aggression_faction.md) | Aggression / Ally / Enemy Conversion Audit |
| [ck_warnings.md](audits/ck_warnings.md) | CK Warnings Audit — Oblivion.esm |
| [cold_build_profile_2026-12-13.md](audits/cold_build_profile_2026-12-13.md) | Cold Oblivion.esm build profiled: wall/CPU per stage, serial waste, navmesh and voice costs, the 2.3x scheduling ceiling |
| [cold_build_profile_2026-12-14.md](audits/cold_build_profile_2026-12-14.md) | The same cold build after the native NIF core: 1,493 s (1.62x), navmesh and voice now 78% of CPU, PyFFI 2%, memory low points |
| [hook_gate_census.md](audits/hook_gate_census.md) | What each Claude hook blocked in 256 sessions, how often wrongly, and the times the user asked why the game was open |
| [import_speed_2026-12-28.md](audits/import_speed_2026-12-28.md) | Import speed and memory against 12-14: what the new features cost, seven hotspots fixed with the same output, what is left |
| [edit_gate_refusals.md](audits/edit_gate_refusals.md) | What agents hit at the code-rules and shell gates, the four shell holes closed, and a replay of the fix |
| [repeated_failures_2026-11-29.md](audits/repeated_failures_2026-11-29.md) | Oblivion / SI quest-run bugs with repeated failed fixes: what is measured, every wrong attempt, what is open |
| [diagnosis_sources.md](audits/diagnosis_sources.md) | Which sources actually solved bugs, from 46 fixes across 35 sessions — the evidence for CLAUDE.md's source order |
| [headless_quest_runs.md](audits/headless_quest_runs.md) | Every fix from the headless Morrowind and Arktwend quest runs, by quest, and the findings left open |
| [journal_page_readers.md](audits/journal_page_readers.md) | How many TES3 journal pages have an authored reader (dialogue or script gate), for objective completion and quest markers |
| [quest_test_coverage.md](audits/quest_test_coverage.md) | How many of each game's journal quests the headless quest cases check, and which questlines pass |
| [fnv_decomp_vendoring.md](audits/fnv_decomp_vendoring.md) | Size of vendoring the FNV decomp's creature animation into the runtime: dependency boundary, x64 porting work, engine graph contract |
| [fallout_nv_mesh_conversion.md](audits/fallout_nv_mesh_conversion.md) | Fallout NV / FO3 mesh conversion — what already works, and the particle-NIF defect |
| [morroblivion_mesh_axis_rotation.md](audits/morroblivion_mesh_axis_rotation.md) | Morroblivion's hand-authored pitch and Z re-seat fixes, and which a dependent plugin must re-apply |
| [morrowind_opcode_testplan.md](audits/morrowind_opcode_testplan.md) | The fewest TR_Mainland quests that exercise every MWScript opcode, with quest giver and `coc` target |
| [morrowind_opcode_testplan_morrowind.md](audits/morrowind_opcode_testplan_morrowind.md) | The same opcode test plan over Morrowind.esm's journal quests |
| [morrowind_opcode_testplan_merged.md](audits/morrowind_opcode_testplan_merged.md) | One opcode test plan over Morrowind.esm and TR_Mainland.esm's quests together |
| [mwscript_full_runs.md](audits/mwscript_full_runs.md) | The mwscript full-run worklog: standing rules, generic mechanisms, every quest's status and failed attempts |
| [mwscript_full_runs_archive_1.md](audits/mwscript_full_runs_archive_1.md) | Superseded detail from the mwscript worklog, 10-31 .. 11-04 |
| [mwscript_full_runs_archive_2.md](audits/mwscript_full_runs_archive_2.md) | The mwscript worklog before its 11-11 compaction: pin coordinates, probe names, disasm chains, batch results |
| [oblivion_quest_runs.md](audits/oblivion_quest_runs.md) | The Oblivion (.tes4test) quest-run worklog: TES4-specific lessons, launch, run ledger, every quest's status |
| [oblivion_quest_runs_archive_1.md](audits/oblivion_quest_runs_archive_1.md) | Superseded detail moved out of the Oblivion quest-run worklog when it was compacted |
| [fallout_quest_runs.md](audits/fallout_quest_runs.md) | The Fallout 3 / New Vegas (.tes4test) quest-run worklog: launch, run ledger, the opening quests' status, fixes ported from the ThyMrMan fork |
| [fallout_quest_runs_archive_1.md](audits/fallout_quest_runs_archive_1.md) | Superseded detail moved out of the Fallout quest-run worklog when it was compacted |
| [redguard_quest_runs.md](audits/redguard_quest_runs.md) | The Redguard (.tes4test) quest-run worklog: lessons, launch, run ledger, status per quest |
| [navmesh_since_0.686.md](audits/navmesh_since_0.686.md) | Navmesh release chart: area, cracks, islands, time and memory, 0.686 against the current build on six plugins |
| [mwscript_opcodes.md](audits/mwscript_opcodes.md) | Which of MWScript's 298 commands MorrowindRuntime implements, by call-site cost |
| [wiring.md](audits/wiring.md) | Script-to-record wiring in converted plugins: unbound/dangling/mistyped properties, hosts, conditions, coverage, verified findings |
| [script_command_fidelity.md](audits/script_command_fidelity.md) | How each TES4 command converts to Papyrus (native, inline, polyfill, partial, dropped), by call site, from real converter runs |
| [oblivion_native_script_runtime.md](audits/oblivion_native_script_runtime.md) | TES4 commands a native script runtime would need beyond MorrowindRuntime, by call-site cost |
| [package_conversion.md](audits/package_conversion.md) | PACK Conversion Audit — 2026-08-17 |
| [quest.md](audits/quest.md) | Quest Completability Audit — Oblivion.esm conversion |
| [quest_script_conversion.md](audits/quest_script_conversion.md) | Quest Script Conversion Audit |
| [skse_conversion.md](audits/skse_conversion.md) | SKSE / OBSE Convertibility Audit — Grounded in the Original Nehrim Scripts |
| [magic_effect_sweep_2026-12-23.md](audits/magic_effect_sweep_2026-12-23.md) | Every distinct magic effect of the converted games cast in game: what worked, looked right, and was fixed |
| [fix_types_2026-12-31.md](audits/fix_types_2026-12-31.md) | Every fix the quest runs led to in December 2026, by type of failure and by the kind of sweep that could have caught it |
| [worn_armor_sweep_2026-12-22.md](audits/worn_armor_sweep_2026-12-22.md) | Every worn mesh of five games checked for holes and skin poke-through, before and after |
| [worldspace_havok_range.md](audits/worldspace_havok_range.md) | Worldspace extents vs the Havok ±64-cell band; why recentering does not help |

## `releases/`

Hand-written release notes, one file for the release after each named version
([how they are used](commentary/version_upgrade_planning.md#written-notes)).

| Doc | What it holds |
|---|---|
| [after_0.699.md](releases/after_0.699.md) | The Redguard release |
| [after_0.700.md](releases/after_0.700.md) | Fixes after the Redguard release |

## `assets/`

Non-prose files. `banner.png` and `favicon.ico` are loaded at RUNTIME by `gui.py`.
| [preexisting_test_failures.md](audits/preexisting_test_failures.md) | 50 tests failing on clean `master`, and why |
