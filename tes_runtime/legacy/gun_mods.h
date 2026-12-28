// New Vegas weapon mods: clicking a kit in the inventory puts it on a gun the
// player carries. A gun with its mods on is a weapon of its own (the sidecar's
// `mods` rows), so the plain one is swapped for it in the condition it was in.
// See: docs/commentary/tes_runtime_guns.md#weapon-mods

#pragma once

#include <cstdint>
#include <string>

namespace tesruntime {

// One row of a sidecar: `kit` on `gun` makes `modded`, each a plugin-local FormID and its file.
struct GunModRow {
    std::uint32_t kit = 0, gun = 0, modded = 0;
    std::string kitFile, gunFile, moddedFile;
};

void AddGunModRow(GunModRow row);

// After DataLoaded: the rows whose forms are all loaded, and the inventory's click on a kit.
void InstallGunMods();

// Whether `gun` carries at least one mod.
bool IsModded(void* gun);

}  // namespace tesruntime
