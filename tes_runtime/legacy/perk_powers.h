// What Fallout's perks do that no perk record of Skyrim's can: blasts of the player's that reach
// farther, corpses that burst, a nuclear blast near death, karma that starts over, a campfire to
// sleep at, a damage threshold, crippled limbs counted, cases saved, a knockdown. How many ranks
// of each are held is looked up on a tick, so any thread may ask.
// See: docs/plans/more_perks.md#wastelander

#pragma once

namespace tesruntime::mw {

enum class PerkPower {
    SplashDamage,
    Meltdown,
    ShotgunSurgeon,
    AdamantiumSkeleton,
    BloodyMess,
    HomeOnTheRange,
    NuclearAnomaly,
    ThoughtYouDied,
    JustLuckyAlive,
    AintLikeThat,
    HitTheDeck,
    NerdRage,
    AndStayBack,
    HandLoader,
    VigilantRecycler,
    LivingAnatomy,
    Count
};

// Whether the player holds it. Any thread.
bool PlayerHasPower(PerkPower power);

// Hooks explosions and starts the tick; once the game's data is loaded.
void InstallPerkPowers();

// `killer` just killed `dead`, both by reference. Any thread.
void NotePerkKill(void* dead, void* killer);

// How many points of a target's damage threshold this weapon's hit ignores, for the player's hit.
float ThresholdIgnored(void* attacker, void* weapon);

// What the player's perks add to the damage threshold a hit with `weapon` (null for none) meets; 0 for anyone else.
float ThresholdAdded(void* target, void* weapon);

// Whether Nerd Rage! is on: the player has it and 20% of Health or less.
bool NerdRages();

// What the player's perks multiply the chance of saving a fired round's case by, with `weapon`.
float CaseChanceScale(void* weapon);

// Whether the player's use of a campfire was taken to ask whether to craft or to sleep.
bool CampfireTakesActivation(void* base, void* ref, void* activator);

}  // namespace tesruntime::mw
