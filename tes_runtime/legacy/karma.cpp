#include "karma.h"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <string>

#include "dialogue_state.h"
#include "log.h"
#include "peers.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

// The player's karma in the dialogue state, and each global's last written value.
constexpr const char* kOwner = "karma|player";
constexpr const char* kValue = "value";
constexpr const char* kGlobalOwner = "karmaglobal|";

// The notice settings, by KarmaChange::kind (karma_notice.h's icon order).
constexpr const char* kNotices[] = {"sKarmaMinorGained", "sKarmaMajorGained", "sKarmaMinorLost", "sKarmaMajorLost"};

// A `karma.<setting>` row as a number, or `fallback` when no sidecar has it.
float Setting(const char* name, float fallback) {
    const std::string text = KarmaText(name);
    return text.empty() ? fallback : static_cast<float>(std::atof(text.c_str()));
}

std::string GlobalKey(const FormRef& global) {
    return global.plugin + '|' + std::to_string(global.formId & 0x00FFFFFF);
}

// The notice's text: the plugin's own GMST, else the notice setting's name.
std::string NoticeText(const char* notice) {
    std::string key = notice;
    std::transform(key.begin(), key.end(), key.begin(), [](unsigned char c) { return std::tolower(c); });
    const std::string text = KarmaText(key);
    return text.empty() ? notice : text;
}

// Fallout's notice with its icon, else Skyrim's text notice; then the sound.
void Announce(const KarmaChange& change) {
    const std::string text = NoticeText(change.notice);
    const auto icon = PeerCalls().karmaNotice;
    if (!(icon && icon(change.kind, text.c_str())) && Hooks().notify) Hooks().notify(text);
    const FormRef* sound = KarmaForm(change.up ? "sound.up" : "sound.down");
    if (sound && Hooks().playSoundForm) Hooks().playSoundForm(sound->plugin, sound->formId);
}

// Makes `value` the player's karma, in the state and in every game's global.
void Settle(float value) {
    State().SetVar(kOwner, kValue, value);
    for (const FormRef& global : KarmaGlobals()) {
        float* slot = Hooks().globalSlot(global.plugin, global.formId);
        if (!slot) continue;
        *slot = value;
        State().SetVar(kGlobalOwner, GlobalKey(global), value);
    }
}

}  // namespace

KarmaSettings LoadKarmaSettings() {
    KarmaSettings out;
    out.min = Setting("ikarmamin", out.min);
    out.max = Setting("ikarmamax", out.max);
    out.threshold = Setting("ikarmachangethreshold", out.threshold);
    return out;
}

KarmaChange ApplyKarmaChange(float current, float delta, const KarmaSettings& settings) {
    KarmaChange out;
    out.up = delta > 0.0f;
    if (out.up) {
        delta = std::min(delta, settings.max - current);
        out.kind = delta < settings.threshold ? 0 : 1;
    } else {
        delta = std::max(delta, settings.min - current);
        out.kind = delta < -settings.threshold ? 3 : 2;
    }
    out.notice = kNotices[out.kind];
    const bool capped = out.up ? current >= settings.max : current <= settings.min;
    out.value = capped ? current : current + delta;
    return out;
}

bool KarmaActive() { return !KarmaGlobals().empty(); }

float KarmaValue() {
    if (State().HasVar(kOwner, kValue)) return State().Var(kOwner, kValue);
    for (const FormRef& global : KarmaGlobals()) {
        float* slot = Hooks().globalSlot ? Hooks().globalSlot(global.plugin, global.formId) : nullptr;
        if (slot) return *slot;
    }
    return 0.0f;
}

void SyncKarma() {
    if (PeerCalls().karmaNoticeTick) PeerCalls().karmaNoticeTick();
    if (!KarmaActive() || !Hooks().globalSlot) return;
    float current = KarmaValue();
    float delta = 0.0f;
    for (const FormRef& global : KarmaGlobals()) {
        const float* slot = Hooks().globalSlot(global.plugin, global.formId);
        const std::string key = GlobalKey(global);
        if (slot && State().HasVar(kGlobalOwner, key)) delta += *slot - State().Var(kGlobalOwner, key);
    }
    if (delta != 0.0f) {
        const KarmaChange change = ApplyKarmaChange(current, delta, LoadKarmaSettings());
        Log("karma: %+g from scripts, %g -> %g", delta, current, change.value);
        current = change.value;
        Announce(change);
    }
    Settle(current);
}

void ResetKarma() {
    if (KarmaActive() && Hooks().globalSlot) Settle(0.0f);
}

}  // namespace tesruntime::mw
