#include "karma_notice.h"

#include <windows.h>

#include <string>

#include "custom_menu.h"
#include "log.h"
#include "paths.h"

namespace tesruntime {

namespace {

// How long a notice stays up: QueueUIMessage's 2.0 s in RewardKarma.
constexpr ULONGLONG kShowMs = 2000;
constexpr int kKinds = 4;
constexpr const char* kMovie = "fallout_karma";
constexpr const char* kText = "_root.Notice.Text.text";

int g_kind = 0;
ULONGLONG g_until = 0;
// 0 not tried, 1 installed, -1 unavailable for this session.
int g_state = 0;

CustomMenu& Menu() {
    static CustomMenu menu("FalloutKarmaNotice", kMovie, true);
    return menu;
}

// Only the shown notice's icon is visible.
void ShowIcon() {
    for (int i = 0; i < kKinds; ++i) {
        const std::string path = "_root.Notice.Icon" + std::to_string(i) + "._visible";
        Menu().SetNumber(path.c_str(), i == g_kind ? 1 : 0);
    }
}

// Whether the movie is in Data\Interface (the runtime mod ships it loose),
// and the menu registered.
bool Ready() {
    if (g_state) return g_state > 0;
    const std::string plugins = PluginsDir();
    const std::string tail = "SKSE\\Plugins\\";
    const std::string data = plugins.size() > tail.size() ? plugins.substr(0, plugins.size() - tail.size()) : "";
    const std::string movie = data + "Interface\\" + kMovie + ".swf";
    const bool present = !data.empty() && GetFileAttributesA(movie.c_str()) != INVALID_FILE_ATTRIBUTES;
    MenuInput input;
    input.opened = ShowIcon;
    Menu().SetInput(input);
    g_state = present && Menu().Install() ? 1 : -1;
    Log("karma: notice movie %s -- %s", movie.c_str(),
        g_state > 0 ? "installed" : present ? "menu NOT registered" : "absent, Skyrim's text notice instead");
    return g_state > 0;
}

}  // namespace

bool ShowKarmaNotice(int kind, const char* text) {
    if (kind < 0 || kind >= kKinds || !Ready()) return false;
    g_kind = kind;
    g_until = GetTickCount64() + kShowMs;
    Menu().SetText(kText, text ? text : "");
    if (Menu().IsOpen()) {
        ShowIcon();
    } else {
        Menu().Open();
    }
    return true;
}

void TickKarmaNotice() {
    if (g_until && GetTickCount64() >= g_until) {
        g_until = 0;
        Menu().Close();
    }
}

}  // namespace tesruntime
