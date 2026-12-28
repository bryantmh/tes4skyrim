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

// How well a station comes in where the player is, 1 to 100 percent or 0 out of its reach, and whether it broadcasts.
struct RadioSignal {
    int percent = 0;
    bool onAir = false;
};

// Goes on with every station somebody listens to, each as `signalOf` says it comes in. Main thread.
void TalkOnRadios(const RadioListener& player, const std::function<RadioSignal(int layer, int number)>& signalOf);

// Stops every sound and forgets every talk, for another game to load.
void QuietRadios();

// `ref` was activated and did what its kind does: a world radio is switched on or off. Any thread.
void NoteActivated(void* ref);

}  // namespace tesruntime::mw
