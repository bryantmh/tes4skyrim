// The test runner's `strike`: the player's attack with the weapon in hand.

#pragma once

#include <string>

namespace tesruntime::mw::gamecalls {

// Puts the player in front of `npc`, readies the weapon and swings once; false when `npc` is no actor.
bool PlayerStrike(const std::string& npc);

}  // namespace tesruntime::mw::gamecalls
