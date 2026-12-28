// FO3/FNV radiation on the player. The player's rads are each Fallout plugin's
// TES4Rads global (converted effects and scripts move it); this keeps the one
// value behind them in the dialogue state, adds what placed radiation gives off
// the way New Vegas does, gives the player the ability of the sickness stage the
// rads are in (with Fallout's notices), plays the Geiger loop, shows the rad
// meter, and folds the stage's max-health cut into the HUD's health-penalty
// overlay beside Survival Mode's own.
// See: docs/commentary/tes_runtime_radiation.md

#pragma once

#include <cstddef>
#include <string>

struct SKSEMessagingInterface;

namespace tesruntime::mw {

// What one placed source gives off at `distance`: MemoryLevelManager::
// ResetActorReferences (FNV 0x009777a0) scales its level by how far inside its
// radius the player stands (ScaleByInverseRatio, FNV 0x00648ea0 in staging).
float SourceExposure(float level, float radius, float distance);

// The multiplier rad resistance leaves (Actor_GetRadiationResistanceMult, FNV
// 0x008c4330): 1 - resist / 100, resist held to 0 .. `maxResist`.
float ResistanceMultiplier(float resist, float maxResist);

// Rads gained over `seconds` at `exposure` (HighProcess::UpdateReferenceTime,
// FNV 0x00903620): exposure * accumulation - |decay|, per second, and nothing
// while no source reaches the player.
float RadsGained(float exposure, float accumulation, float decay, float seconds);

// The stage `rads` is in, given each stage's threshold lowest first: the last
// whose threshold it reaches (GetStageForLevel, FNV 0x00592220), or -1.
int StageFor(float rads, const float* thresholds, std::size_t count);

// The HUD's health-penalty percent once `radPenalty` of max health is also cut:
// `maxPermanent` is max health without temporary modifiers (the stage's cut is
// permanent, so it is already out), `survivalPercent` the cold penalty Survival
// Mode put on the meter (0 .. 100), a temporary cut of that same permanent max.
float CombinedPenaltyPercent(float maxPermanent, float survivalPercent, float radPenalty);

// What the character sheet's radiation page shows. `on` is false until a game with radiation is loaded.
struct RadiationView {
    bool on = false;
    float rads = 0.0f, resistance = 0.0f, exposure = 0.0f, healthCut = 0.0f;
    std::string sickness;
};
RadiationView CurrentRadiation();

// Starts the radiation tick on the game's main thread, and the listener for
// explosions' radiation; nothing runs until a loaded sidecar defines radiation.
void StartRadiation(SKSEMessagingInterface* messaging);

// Takes every rad off the player. Game thread.
void ClearRads();

}  // namespace tesruntime::mw
