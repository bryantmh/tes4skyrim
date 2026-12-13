// What a cut limb leaves behind, as FO3/FNV's Actor::DismemberLimb and Actor::ExplodeLimb spawn it:
// the limb replacement model, the part's explosion, its debris and its impact data set.
// See: docs/commentary/asset_convert_falloutnv.md#dismemberment

#pragma once

#include <string>
#include <vector>

namespace tesruntime {

// One DEBR model as the movable static the converter minted for it.
struct DebrisModel {
    int percent = 0;
    bool collision = false;
    void* form = nullptr;
};

// One of a part's two effect sets (explodable or severable), resolved.
struct GoreEffects {
    void* explosion = nullptr;
    void* impact = nullptr;
    const std::vector<DebrisModel>* debris = nullptr;
    int debrisCount = 0;
    float debrisScale = 1.0f;
};

// Where and what: the dying actor, the cut's world position (the part's gore
// bone), the body's center (the limb leaves away from it, and the impact set is
// picked toward it), and the limb to drop.
struct GoreSite {
    void* actor = nullptr;
    float pos[3] = {};
    float body[3] = {};
    void* limbForm = nullptr;
    float limbScale = 1.0f;
};

// A uniform random integer in [0, n), from a generator seeded once per thread
// (the CRT's rand() restarts from seed 1 on every thread).
int RandomBelow(int n);

// Resolves the Papyrus natives the effects call; false when PlaceAtMe or SetPosition is missing.
bool ResolveGoreNatives();

// Drops the limb, then the debris, the explosion and the impact set; a summary for the log.
std::string SpawnGore(const GoreSite& site, const GoreEffects& fx);

}  // namespace tesruntime
