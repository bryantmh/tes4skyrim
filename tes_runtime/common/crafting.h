// Skyrim's crafting menu, opened on one bench's sub-menu with no furniture in
// use. CraftingMenu's own open reads the player's furniture and, finding none,
// builds nothing; its ProcessMessage is swapped so an open asked for here
// builds the sub-menu the way that bench's case of its switch does.
//
// ONE owner for the swap: a vtable slot swapped once is refused a second
// time. legacy/crafting.cpp is the hook; every part of LegacyRuntime opens a
// bench through it.
// See: docs/commentary/tes_runtime_alchemy.md#crafting-bench

#pragma once

namespace tesruntime {

// The benches CraftingMenu's switch builds, by the WBDT bench type it reads.
enum class Bench { kEnchanting, kAlchemy };

// What a caller learns about the session it opened: the sub-menu was built,
// and the crafting menu closed. Either may be null.
struct BenchSession {
    void (*opened)() = nullptr;
    void (*closed)() = nullptr;
};

// Posts the crafting menu's open; that open builds `bench`. False when the
// hook is not installed, in which case nothing is posted.
bool OpenBench(Bench bench, const BenchSession& session = {});

// Making an item reports the furniture the player uses, unchecked, and a bench opened here has none: the player
// stands in for it until the step is over. Called as the craft trains the skill, just before that read.
// See: docs/commentary/tes_runtime_alchemy.md#lent-bench
void LendBench(void* player);

// True once the swap went in.
bool CraftingInstalled();

// Resolves the sub-menu builders and swaps CraftingMenu::ProcessMessage.
// Nothing is swapped when any address is missing.
void InstallCrafting();

}  // namespace tesruntime
