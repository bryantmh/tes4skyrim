// A recording played as the player's own voice: no place in the world, at the
// Voice slider's volume, or in a menu, where Skyrim holds every voice back, as
// one of the interface's sounds. One BSSoundHandle per speaker of such lines.
// See: docs/commentary/tes_runtime_player_voice.md

#pragma once

#include <cstdint>
#include <string>

namespace tesruntime {

// A BSSoundHandle, as the engine's play-this-file code (1.6.1170 0x551ba0) builds it.
struct SoundHandle {
    std::uint32_t id = 0xffffffff;
    std::uint8_t valid = 0;
    std::uint8_t pad[3] = {};
    std::uint32_t state = 0;
};

// One recorded line: its file under Data, and how long it lasts.
struct Recording {
    std::string path;
    unsigned ms = 0;
};

// The recording `file` of `plugin`'s player lines.
Recording PlayerRecording(const std::string& plugin, const std::string& file, unsigned ms);

// Resolves the engine's calls; safe to call again. False, logged, when one is missing.
bool BindPlayerSound();

void PlayRecording(SoundHandle* sound, const Recording& line, bool inMenu = false);
void StopRecording(SoundHandle* sound);

// Fallout's own radio volume (fDefaultRadioVolume), against effects at 1.
constexpr float kOwnRadioVolume = 0.5f;

// Where a sound with a place in the world is, how it fades (a BGSSoundOutput form) and how loud it is.
struct SoundPlace {
    void* model = nullptr;
    float at[3] = {};
    float volume = 1.0f;
};

// Resolves what placed sounds need besides BindPlayerSound's calls. False, logged, when one is missing.
bool BindPlacedSound();
// Plays the file at `path` from `fromMs` on at `volume`: from `place`, or in the player's ears without one. Under the
// Effects slider, in a category no menu holds back.
void PlayRadioRecording(SoundHandle* sound, const std::string& path, const SoundPlace* place, float volume,
                        unsigned fromMs);
void SetSoundVolume(SoundHandle* sound, float volume);
// How long the file lasts, 0 until it is open.
unsigned SoundLength(const SoundHandle* sound);

}  // namespace tesruntime
