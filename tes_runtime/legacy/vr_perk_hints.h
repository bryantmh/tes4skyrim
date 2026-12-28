// The perks menu's two hints in Skyrim VR, where no flat movie and no mouse reaches: they stand in the menu's own
// bar, after Move, Select and Back, and answer a press of the thumbstick (the pad's middle on a Vive), which no
// menu of VR's uses. The hand that points takes More Perks, the other one the character sheet.
// See: docs/plans/more_perks.md#vr

#pragma once

namespace tesruntime::mw {

// Shows the hints with these labels, null for none; from the UI's own time, as often as asked.
void ShowVrPerkHints(const char* character, const char* more);

// What a controller's button asks for: nothing, the character sheet, or the other perks.
enum class VrPress { None, Character, More };
VrPress VrPressOf(void* event);

}  // namespace tesruntime::mw
