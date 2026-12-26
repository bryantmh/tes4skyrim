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

// Flags and priority of a voice with no place in the world, as the engine's voice code passes them (0x67b0d4).
constexpr std::uint32_t kInHead = 0x10;
constexpr std::uint32_t kVoicePriority = 0x40;
// AudioCategoryVOCGeneral (Skyrim.esm), the Voice volume slider's, under AudioCategoryPausedDuringMenu; AudioCategoryUI,
// which plays in a menu; and a category's sound part.
constexpr std::uint32_t kVoiceCategory = 0x000876bd;
constexpr std::uint32_t kMenuCategory = 0x00064451;
constexpr std::size_t kOffCategory = 0x30;

AudioFn g_audio = nullptr;
FileIdFn g_fileId = nullptr;
BuildFn g_build = nullptr;
HandleFn g_play = nullptr;
HandleFn g_stop = nullptr;
CategoryFn g_category = nullptr;

template <typename T>
bool Bind(T& slot, const char* name, std::uint64_t id) {
    if (!slot) slot = reinterpret_cast<T>(Resolve(name, id, nullptr));
    return slot != nullptr;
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
    FileId file;
    g_fileId(&file, line.path.c_str());
    *sound = {};
    g_build(g_audio(), sound, &file, kInHead, kVoicePriority, line.path.c_str());
    if (void* category = g_api.lookupForm ? g_api.lookupForm(inMenu ? kMenuCategory : kVoiceCategory) : nullptr) {
        g_category(sound, static_cast<char*>(category) + kOffCategory, 0);
    }
    g_play(sound);
}

void StopRecording(SoundHandle* sound) { g_stop(sound); }

}  // namespace tesruntime
