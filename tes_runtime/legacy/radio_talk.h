// What Fallout's radio stations say, on the player's radio and on the radios
// standing in the world: each station's talk with itself, line by line, on one
// clock, whether or not a menu stands open.
// See: docs/commentary/tes5_import_radio_falloutnv.md#playing

#pragma once

#include <functional>

namespace tesruntime::mw {

// Where the player is: their cell indoors, their worldspace outdoors.
struct RadioListener {
    void* place = nullptr;
    float at[3] = {};
};

// Goes on with every station somebody listens to; `reaches` says whether a station is heard here. Main thread.
void TalkOnRadios(const RadioListener& player, const std::function<bool(int layer, int number)>& reaches);

// Stops every sound and forgets every talk, for another game to load.
void QuietRadios();

// `ref` was activated and did what its kind does: a world radio is switched on or off. Any thread.
void NoteActivated(void* ref);

}  // namespace tesruntime::mw
