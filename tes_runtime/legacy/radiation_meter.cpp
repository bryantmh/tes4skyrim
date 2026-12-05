#include "radiation_meter.h"

#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <string>

#include "custom_menu.h"
#include "log.h"
#include "paths.h"

namespace tesruntime::mw {

namespace {

// The meter's range: UpdateRadMeter slides its needle from x 15 to 315 over 0 .. 1000 rads.
constexpr float kFullRads = 1000.0f;
constexpr double kPointerFrom = 15.0;
constexpr double kPointerTravel = 300.0;
// How long the meter stays after the last rads taken: UpdateHUDRadiation adds DAT_01073490 to the
// millisecond clock, the double __real@409f400000000000 (fnv_decomp build/units.json) = 2000.
constexpr ULONGLONG kHoldMs = 2000;
// UpdateRadMeter's fade in and out: 0.25 s.
constexpr ULONGLONG kFadeMs = 250;

constexpr const char* kMovie = "fallout_rads";
constexpr const char* kPointer = "_root.Meter.Pointer._x";
constexpr const char* kAlpha = "_root.Meter._alpha";
constexpr const char* kGain = "_root.Meter.Gain.text";
constexpr const char* kLabel = "_root.Meter.Label.text";

ULONGLONG g_until = 0;
float g_gain = 0.0f;
// 0 not tried, 1 installed, -1 unavailable for this session.
int g_state = 0;

CustomMenu& Menu() {
    static CustomMenu menu("FalloutRadMeter", kMovie, true);
    return menu;
}

// Whether the movie is in Data\Interface (the runtime mod ships it loose), and the menu registered.
bool Ready() {
    if (g_state) return g_state > 0;
    const std::string plugins = PluginsDir();
    const std::string tail = "SKSE\\Plugins\\";
    const std::string data = plugins.size() > tail.size() ? plugins.substr(0, plugins.size() - tail.size()) : "";
    const std::string movie = data + "Interface\\" + kMovie + ".swf";
    const bool present = !data.empty() && GetFileAttributesA(movie.c_str()) != INVALID_FILE_ATTRIBUTES;
    g_state = present && Menu().Install() ? 1 : -1;
    Log("radiation: meter movie %s -- %s", movie.c_str(),
        g_state > 0 ? "installed" : present ? "menu NOT registered" : "absent, no meter");
    return g_state > 0;
}

}  // namespace

void TickRadiationMeter(float rads, float change, bool exposed, const char* label) {
    const ULONGLONG now = GetTickCount64();
    if (change > 0.0f) g_gain += change;
    if (change > 0.0f || exposed) g_until = now + kHoldMs;
    if (!g_until || !Ready()) return;
    const ULONGLONG fading = now > g_until ? now - g_until : 0;
    if (fading >= kFadeMs) {
        g_until = 0;
        g_gain = 0.0f;
        Menu().Close();
        return;
    }
    char gain[16];
    std::snprintf(gain, sizeof gain, "+%d", std::max(1, static_cast<int>(g_gain)));
    Menu().SetText(kLabel, label);
    Menu().SetText(kGain, gain);
    if (!Menu().IsOpen()) Menu().Open();
    Menu().SetNumber(kPointer, kPointerFrom + kPointerTravel * std::clamp(rads / kFullRads, 0.0f, 1.0f));
    Menu().SetNumber(kAlpha, 100.0 * (1.0 - static_cast<double>(fading) / kFadeMs));
}

}  // namespace tesruntime::mw
