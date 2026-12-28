#include "vr_perk_hints.h"

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstdint>
#include <string>

#include "addresses.h"
#include "custom_menu.h"
#include "ids.h"
#include "log.h"

namespace tesruntime::mw {

namespace {

constexpr const char* kBar = "_root.StatsMenuBaseInstance.menuBar";
constexpr const char* kMenu = "_root.StatsMenuBaseInstance";
constexpr const char* kLegendary = "_root.StatsMenuBaseInstance.AddPerkTextInstance.LegendaryButtonInstance._alpha";
constexpr double kGap = 20.0;
// The middle and the width of the room inside the bar's frame.
constexpr double kBarMiddle = 50.0, kBarWidth = 430.0;

// VR's controllers among the input devices, each kind's pointing hand first, and the thumbstick's press.
constexpr std::uint32_t kFirstController = 3, kLastController = 8, kLastVive = 4;
constexpr std::uint32_t kStickPress = 0x20;
constexpr std::size_t kIdCode = 0x20, kValue = 0x30, kHeldFor = 0x34;

struct Hint {
    const char* clip;
    const char* pad[2];     // the Vive's art, for the right hand and the left
    const char* stick[2];   // everyone else's
    bool pointing;
    std::string label;
};
Hint g_more{"LegacyMore", {"radial_Right_Center", "radial_Left_Center"}, {"thumb_Right_Press", "thumb_Left_Press"}, true, ""};
Hint g_sheet{"LegacyCharacter", {"radial_Left_Center", "radial_Right_Center"}, {"thumb_Left_Press", "thumb_Right_Press"}, false, ""};

double g_barX = 0;
std::atomic<bool> g_legendary{false};

std::string In(const std::string& clip, const char* field) { return std::string(kBar) + '.' + clip + '.' + field; }

double Number(void* view, const std::string& path) {
    double value = 0;
    return MovieGetNumber(view, path.c_str(), &value) ? value : 0;
}

// A copy of the bar's Select, with this hint's art.
void Make(void* view, const Hint& hint, const char* depth) {
    const char* named[] = {hint.clip, depth};
    MovieInvokeTexts(view, (std::string(kBar) + ".SelectButton").c_str(), "duplicateMovieClip", named, 2);
    const bool leftHanded = MovieIsTrue(view, (std::string(kMenu) + ".Handedness").c_str());
    MovieSetText(view, In(hint.clip, "ViveButton").c_str(), hint.pad[leftHanded]);
    MovieSetText(view, In(hint.clip, "OculusButton").c_str(), hint.stick[leftHanded]);
    MovieSetText(view, In(hint.clip, "WindowsMRButton").c_str(), hint.stick[leftHanded]);
    const double platform[] = {Number(view, std::string(kMenu) + ".iPlatform"), 0};
    MovieInvokeMethod(view, (std::string(kBar) + '.' + hint.clip).c_str(), "SetPlatform", platform, 2);
}

// A flat menu's capitals as VR's bar writes its words: each with a capital.
std::string Titled(const char* capitals) {
    std::string words = capitals ? capitals : "";
    for (std::size_t i = 1; i < words.size(); ++i) {
        if (words[i - 1] != ' ') words[i] = static_cast<char>(std::tolower(static_cast<unsigned char>(words[i])));
    }
    return words;
}

void Name(void* view, Hint* hint, const std::string& label) {
    hint->label = label;
    MovieSetText(view, In(hint->clip, "label").c_str(), label.c_str());
}

// Puts a hint after what ends at `x`, as the menu places its own; returns where it ends.
double Lay(void* view, const Hint& hint, double x) {
    MovieSetNumber(view, In(hint.clip, "_alpha").c_str(), hint.label.empty() ? 0 : 100);
    if (hint.label.empty()) return x;
    const double at = x + kGap + Number(view, In(hint.clip, "ButtonArt._width"));
    MovieSetNumber(view, In(hint.clip, "_x").c_str(), at);
    return at + Number(view, In(hint.clip, "textField.textWidth"));
}

// The whole row stays in the middle of its frame, smaller when it would not fit.
void LayAll(void* view) {
    const double start = Number(view, In("BackButton", "_x")) + Number(view, In("BackButton", "textField.textWidth"));
    const double end = Lay(view, g_sheet, Lay(view, g_more, start));
    const double left = Number(view, In("MoveButton", "_x")) - Number(view, In("MoveButton", "ButtonArt._width"));
    const double fit = std::min(1.0, kBarWidth / (end - left));
    for (const char* axis : {"._xscale", "._yscale"}) MovieSetNumber(view, (kBar + std::string(axis)).c_str(), 100 * fit);
    MovieSetNumber(view, (std::string(kBar) + "._x").c_str(), end > start ? kBarMiddle - fit * (left + end) / 2 : g_barX);
}

}  // namespace

void ShowVrPerkHints(const char* character, const char* more) {
    void* view = nullptr;
    void* menu = EngineMenuObject(ids::kPerksMenu, &view);
    if (!menu || !view || Number(view, In("BackButton", "ButtonArt._width")) <= 0) return;
    g_legendary = Number(view, kLegendary) > 0;
    const std::string labels[] = {Titled(character), Titled(more)};
    // A new menu may stand where the last one did, so its bar is asked, not its address.
    const bool made = Number(view, In(g_more.clip, "ButtonArt._width")) > 0;
    if (!made) {
        g_barX = Number(view, std::string(kBar) + "._x");
        Make(view, g_sheet, "7001");
        Make(view, g_more, "7002");
    }
    // A button's text has its width only a frame after it is named, so the bar is laid out every time.
    LayAll(view);
    if (made && labels[0] == g_sheet.label && labels[1] == g_more.label) return;
    Name(view, &g_sheet, labels[0]);
    Name(view, &g_more, labels[1]);
    Log("perks: VR's bar says '%s' and '%s'", labels[0].c_str(), labels[1].c_str());
}

VrPress VrPressOf(void* event) {
    const std::uint32_t device = At<std::uint32_t>(event, ids::kOffInputDevice);
    const bool pressed = device >= kFirstController && device <= kLastController &&
                         At<std::uint32_t>(event, ids::kOffInputType) == ids::kInputButton &&
                         At<std::uint32_t>(event, kIdCode) == kStickPress && At<float>(event, kValue) > 0.0f &&
                         At<float>(event, kHeldFor) == 0.0f;
    if (!pressed || (g_legendary && device <= kLastVive)) return VrPress::None;
    return (device - kFirstController) % 2 == 0 ? VrPress::More : VrPress::Character;
}

}  // namespace tesruntime::mw
