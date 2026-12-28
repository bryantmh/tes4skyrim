// The Pip-Boy's waveform beside the stations (MapMenu::UpdateWaveform, FNV 0x0079c0c0): Fallout's wave slides behind
// its window while the radio plays, and a flat line stands there while it does not.
// See: docs/commentary/tes_runtime_side_panel.md#waveform
#include <windows.h>

#include <cmath>
#include <iterator>
#include <random>

#include "sheet_layout.h"
#include "sheet_page.h"

namespace tesruntime::mw::sheet {

namespace {

// radiowave.nif: the texture's part shown at rest, and how far each of its three clips slides it in a second.
struct Clip {
    double from, to;
};
constexpr double kWindow = 0.29;
constexpr Clip kClips[] = {{-1.774, -1.904}, {-1.113, -1.235}, {-1.374, -1.503}};
constexpr double kClipSeconds = 1.0;
// A clip is left for another, any of the three, this long after it began.
constexpr ULONGLONG kChangeMs = 750;
// Beside the clip the texture jumps a tenth of its width, at most this often.
constexpr ULONGLONG kJumpMs = 10;
constexpr double kJump = 0.1;

struct Wave {
    std::size_t clip = 0;
    ULONGLONG began = 0;
    ULONGLONG jumped = 0;
    double jump = 0.0;
};
Wave g_wave;

// Where the window stands on the texture at `now`, in shares of its width.
double At(ULONGLONG now) {
    static std::mt19937 random(std::random_device{}());
    if (now - g_wave.began >= kChangeMs) {
        if (g_wave.began) g_wave.clip = std::uniform_int_distribution<std::size_t>(0, std::size(kClips) - 1)(random);
        g_wave.began = now;
    }
    if (now - g_wave.jumped >= kJumpMs) {
        g_wave.jump = std::fmod(g_wave.jump + kJump, 1.0);
        g_wave.jumped = now;
    }
    const Clip& clip = kClips[g_wave.clip];
    const double slid = clip.from + (clip.to - clip.from) * static_cast<double>(now - g_wave.began) / (1000.0 * kClipSeconds);
    const double at = kWindow + slid + g_wave.jump;
    return at - std::floor(at);
}

}  // namespace

void DrawWaveform(CustomMenu& menu, bool shown) {
    const bool plays = shown && RadioPlays();
    menu.SetNumber("_root.WaveMeter._visible", shown);
    menu.SetNumber("_root.WaveLine._visible", shown && !plays);
    menu.SetNumber("_root.Wave._visible", plays);
    if (plays) menu.SetNumber("_root.Wave.Strip._x", -At(GetTickCount64()) * sheet_layout::kWaveTextureW);
}

}  // namespace tesruntime::mw::sheet
