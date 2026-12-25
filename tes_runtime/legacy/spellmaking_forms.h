// The engine's magic records as spellmaking reads and writes them: an effect's
// DATA, a spell's effect items, and the form lists of the load order. The
// offsets are one layout on SE, AE and VR.
// See: docs/commentary/tes_runtime_spellmaking.md#engine-layout

#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "addresses.h"

namespace tesruntime::spellmaking {

constexpr std::size_t kTypeMgef = 0x12, kTypeSpell = 0x16;

// EffectSetting: its name, menu object, keywords and DATA.
constexpr std::size_t kMgefName = 0x28, kMgefMenuObject = 0x38, kMgefKeywords = 0x48, kMgefKeywordCount = 0x50;
constexpr std::size_t kMgefFlags = 0x68, kMgefBaseCost = 0x6c, kMgefItem = 0x70, kMgefSkill = 0x78,
                      kMgefResist = 0x7c, kMgefTaperWeight = 0x90, kMgefHitShader = 0x98, kMgefTaperCurve = 0xb4,
                      kMgefTaperDuration = 0xb8, kMgefSecondWeight = 0xbc, kMgefArchetype = 0xc0, kMgefValue = 0xc4,
                      kMgefProjectile = 0xc8, kMgefExplosion = 0xd0, kMgefCast = 0xd8, kMgefDelivery = 0xdc,
                      kMgefSecondValue = 0xe0, kMgefCastArt = 0xe8, kMgefHitArt = 0xf0, kMgefText = 0x180;
constexpr std::uint32_t kHostile = 0x1, kRecover = 0x2, kDetrimental = 0x4, kNoDuration = 0x200, kNoMagnitude = 0x400,
                        kNoArea = 0x800, kHiddenInUi = 0x8000;
constexpr int kArchetypeValue = 0, kArchetypeScript = 1, kArchetypeDualValue = 5;

// MagicItem and SpellItem: the name, the effect list, what the engine derives from it, then SPIT.
constexpr std::size_t kSpellName = 0x38, kSpellEffects = 0x58, kSpellEffectCount = 0x68, kSpellHostile = 0x70,
                      kSpellMainEffect = 0x78, kSpellMenuObject = 0xa8, kSpellCost = 0xc0, kSpellType = 0xc8,
                      kSpellCast = 0xd0, kSpellDelivery = 0xd4;
constexpr int kTypeOrdinary = 0, kTypePower = 2, kTypeLesserPower = 3;

// One effect in a spell.
struct EffectItem {
    float magnitude;
    std::uint32_t area;
    std::uint32_t duration;
    std::uint32_t pad;
    void* effect;
    float cost;
    std::uint32_t pad1c;
    void* conditions;
};
static_assert(sizeof(EffectItem) == 0x28, "MagicItem::EffectItem");

// Every loaded form of a type. Game thread.
std::vector<void*> FormsOfType(std::size_t type);

// The plugin that defines `form`, and the form as "File.esm:LLLLLL".
std::string FileOf(void* form);
std::string RefOf(void* form);

// Gives a spell another name until the game closes.
void SetName(void* spell, const std::string& name);

// The BSFixedString at `offset`, and a field of an effect's DATA.
std::string TextAt(void* form, std::size_t offset);
template <typename T>
T Data(void* effect, std::size_t offset) { return At<T>(effect, offset); }
inline std::uint32_t FlagsOf(void* effect) { return Data<std::uint32_t>(effect, kMgefFlags); }

// Whether an effect only works for a player with a perk.
bool NeedsPerk(const EffectItem& item);

// Whether two effects act and look alike, and cost the same.
bool Alike(void* a, void* b);

}  // namespace tesruntime::spellmaking
