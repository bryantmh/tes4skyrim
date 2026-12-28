#pragma once

namespace tesruntime::mw {

// Shows tree `number` of the open perks menu as no skill: its name stands without a level or a meter, and while the
// player is `inside` it the card names what its perks ask for, the player's own level. Asked every tick, for the menu
// writes both again.
void NameOwnLevelTree(int number, bool inside);

}  // namespace tesruntime::mw
