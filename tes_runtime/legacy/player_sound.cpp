#include "player_sound.h"

#include "addresses.h"
#include "engine.h"
#include "ids.h"

namespace tesruntime {

namespace {

// A BSResource::ID.
struct FileId {
    std::uint32_t words[3] = {};
};

using AudioFn = void* (*)();
using FileIdFn = void* (*)(FileId* id, const char* path);
using BuildFn = void (*)(void* audio, SoundHandle* handle, const FileId* file, std::uint32_t flags,
                         std::uint32_t priority, const char* path);
using HandleFn = bool (*)(SoundHandle* handle);
using CategoryFn = void (*)(SoundHandle* handle, void* category, std::uint32_t ms);
using ModelFn = void (*)(SoundHandle* handle, void* model);
using VolumeFn = bool (*)(SoundHandle* handle, float volume);
using PositionFn = bool (*)(SoundHandle* handle, float x, float y, float z);
using DurationFn = std::uint32_t (*)(const SoundHandle* handle);
using SeekFn = void (*)(SoundHandle* handle, std::uint32_t ms);

// Flags and priority of a voice with no place in the world, as the engine's voice code passes them (0x67b0d4).
constexpr std::uint32_t kInHead = 0x10;
constexpr std::uint32_t kVoicePriority = 0x40;
constexpr std::uint32_t kPlacedPriority = 0x80;
// AudioCategoryVOCGeneral (Skyrim.esm), the Voice volume slider's, under AudioCategoryPausedDuringMenu; AudioCategoryUI,
// which plays in a menu; and a category's sound part.
constexpr std::uint32_t kVoiceCategory = 0x000876bd;
constexpr std::uint32_t kMenuCategory = 0x00064451;
constexpr std::size_t kOffCategory = 0x30;
// An output model's sound part.
constexpr std::size_t kOffModel = 0x20;
// Fallout's own radio volume (fDefaultRadioVolume), against effects at 1.
constexpr float kRadioVolume = 0.5f;
// A recording begun this lately is played from its start.
constexpr unsigned kLeastSeekMs = 150;

AudioFn g_audio = nullptr;
FileIdFn g_fileId = nullptr;
BuildFn g_build = nullptr;
HandleFn g_play = nullptr;
HandleFn g_stop = nullptr;
CategoryFn g_category = nullptr;
ModelFn g_model = nullptr;
VolumeFn g_volume = nullptr;
PositionFn g_position = nullptr;
DurationFn g_duration = nullptr;
SeekFn g_seek = nullptr;

template <typename T>
bool Bind(T& slot, const char* name, std::uint64_t id) {
    if (!slot) slot = reinterpret_cast<T>(Resolve(name, id, nullptr));
    return slot != nullptr;
}

// Builds the sound of the file at `path`, in a category's volume.
void Build(SoundHandle* sound, const std::string& path, std::uint32_t priority, std::uint32_t categoryId) {
    FileId file;
    g_fileId(&file, path.c_str());
    *sound = {};
    g_build(g_audio(), sound, &file, kInHead, priority, path.c_str());
    if (void* category = g_api.lookupForm ? g_api.lookupForm(categoryId) : nullptr) {
        g_category(sound, static_cast<char*>(category) + kOffCategory, 0);
    }
}

}  // namespace

Recording PlayerRecording(const std::string& plugin, const std::string& file, unsigned ms) {
    return {"sound/voice/" + plugin + "/Player/" + file + ".xwm", ms};
}

bool BindPlayerSound() {
    bool ok = Bind(g_audio, "BSAudioManager singleton", ids::kAudioManager);
    ok = Bind(g_fileId, "BSResource::ID from path", ids::kResourceIdFromPath) && ok;
    ok = Bind(g_build, "BSAudioManager build sound from file", ids::kBuildSoundFromFile) && ok;
    ok = Bind(g_play, "BSSoundHandle::Play", ids::kSoundHandlePlay) && ok;
    ok = Bind(g_stop, "BSSoundHandle::Stop", ids::kSoundHandleStop) && ok;
    return Bind(g_category, "BSSoundHandle category", ids::kSoundHandleCategory) && ok;
}

void PlayRecording(SoundHandle* sound, const Recording& line, bool inMenu) {
    Build(sound, line.path, kVoicePriority, inMenu ? kMenuCategory : kVoiceCategory);
    g_play(sound);
}

void StopRecording(SoundHandle* sound) { g_stop(sound); }

bool BindPlacedSound() {
    bool ok = BindPlayerSound();
    ok = Bind(g_model, "BSSoundHandle output model", ids::kSoundHandleModel) && ok;
    ok = Bind(g_volume, "BSSoundHandle volume", ids::kSoundHandleVolume) && ok;
    ok = Bind(g_position, "BSSoundHandle position", ids::kSoundHandlePosition) && ok;
    ok = Bind(g_duration, "BSSoundHandle duration", ids::kSoundHandleDuration) && ok;
    return Bind(g_seek, "BSSoundHandle seek", ids::kSoundHandleSeek) && ok;
}

void PlayRadioRecording(SoundHandle* sound, const std::string& path, const SoundPlace* place, unsigned fromMs) {
    Build(sound, path, place ? kPlacedPriority : kVoicePriority, kMenuCategory);
    if (place) {
        g_model(sound, static_cast<char*>(place->model) + kOffModel);
        g_position(sound, place->at[0], place->at[1], place->at[2]);
    }
    g_volume(sound, place ? place->volume : kRadioVolume);
    g_play(sound);
    if (fromMs > kLeastSeekMs) g_seek(sound, fromMs);
}

unsigned SoundLength(const SoundHandle* sound) { return g_duration(sound); }

}  // namespace tesruntime
