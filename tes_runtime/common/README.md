# common — source every runtime compiles in

Not a DLL. Each project's `build.bat` compiles the files it needs from here
with `/I..\common`, so a header here is included by name (`#include "log.h"`).
Everything is in namespace `tesruntime`; the Morrowind part's own code is in
`tesruntime::mw`.

| File | What |
|---|---|
| `skse_abi.h` | the slice of the SKSE plugin ABI the runtimes use, plus the Scaleform `GFxValue` types |
| `addresses.*` | Address Library id → address, signature fallback, `VCall`/`At`, vtable slot swap |
| `hook.*` | call-site and vtable-slot patching through a near trampoline |
| `paths.*` | the plugin's name, its sidecar folder `Data\SKSE\Plugins\<name>\`, the SKSE log folder |
| `log.*` | `<name>.log`; `LogVerbose` only while `TESRUNTIME_VERBOSE` is set |
| `json.*` | a small JSON reader for the sidecars |
| `engine.*`, `engine_ids.h` | fixed strings, `FormFromFile`, sidecar walking, main-thread tasks and the shared main-thread timer (`StartMainThreadTick`) |
| `ui_message.*` | opening and closing a registered menu by name |
| `test_runner.*` | headless test cases: the grammar, step loop and harness handshake; each runtime supplies a `TestBackend` |
| `gamebryo_sequence.*` | playing a mesh's own `NiControllerSequence` by name, as `PlayGamebryoAnimation` does: FNV gun parts, Morrowind `PlayGroup` |
| `crafting.h` | the crafting-bench API; the shared part owns the hook (`legacy/crafting.cpp`) |
| `part.h` | what LegacyRuntime's entry point (`legacy/plugin.cpp`) calls on each of its parts |
| `peers.*` | the calls one part of LegacyRuntime offers another, null while that part is off |
| `msvc.bat` | puts MSVC x64 on the environment; every `build.bat` calls it |

A plugin calls `SetPluginName` first thing in `SKSEPlugin_Load`, then
`OpenLog`; the log file and `SidecarDir()` both take that name.

This code is MIT. LegacyRuntime compiles it into a GPL-3.0 binary, which MIT
allows; nothing here may ever include code from `external/openmw/`
([licensing](../../docs/commentary/morrowind_runtime.md#licensing)).
