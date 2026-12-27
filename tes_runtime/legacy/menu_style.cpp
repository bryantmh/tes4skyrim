#include "menu_style.h"

#include <windows.h>

#include <atomic>
#include <iterator>
#include <string>

#include "custom_menu.h"
#include "log.h"
#include "paths.h"
#include "settings.h"

namespace tesruntime {

namespace {

// asset_convert/ui/menu_art.py's STYLES and ICON_SETS, in the same order.
constexpr const char* kStyles[] = {"morrowind", "oblivion", "skyrim",
                                   "fallout_green", "fallout_amber", "fallout_white"};
constexpr const char* kIcons[] = {"morrowind", "oblivion", "fallout"};

// A menu every package has in each look, and one it has in each icon set.
constexpr const char* kLookMovie = "morrowind_dialogue";
constexpr const char* kIconMovie = "morrowind_levelup";

// The converter's own choice, beside the ini (package_runtime_dll.py).
constexpr const char* kDefaultsFile = "menu_default.txt";

std::atomic<int> g_style{0};
std::atomic<int> g_icons{0};

bool Shipped(const std::string& movie) {
    static const std::string folder = [] {
        const std::string plugins = PluginsDir();
        const std::string tail = "SKSE\\Plugins\\";
        return plugins.size() > tail.size() ? plugins.substr(0, plugins.size() - tail.size()) + "Interface\\" : "";
    }();
    return !folder.empty() &&
           GetFileAttributesA((folder + movie + ".swf").c_str()) != INVALID_FILE_ATTRIBUTES;
}

std::string Look(const char* movie, int style) { return std::string(movie) + "-" + kStyles[style]; }

std::string Pair(const char* movie, int style, int icons) { return Look(movie, style) + "-" + kIcons[icons]; }

int Default(const char* key) {
    return static_cast<int>(GetPrivateProfileIntA("Menus", key, 0, (SidecarDir() + kDefaultsFile).c_str()));
}

// `wanted` when it is shipped, else `fallback`, else the first one shipped.
int Available(int wanted, int fallback, int shipped) {
    for (const int choice : {wanted, fallback}) {
        if (choice >= 0 && choice < 31 && (shipped >> choice & 1)) return choice;
    }
    int first = 0;
    while (shipped && !(shipped >> first & 1)) ++first;
    return first;
}

// The file `movie` opens from: its copy in the chosen look and icons, in the
// look alone when it shows no icons, or the plain one when it has a single look.
std::string MovieFor(const char* movie) {
    const std::string pair = Pair(movie, g_style, g_icons);
    if (Shipped(pair)) return pair;
    const std::string look = Look(movie, g_style);
    return Shipped(look) ? look : movie;
}

}  // namespace

int MenuStylesShipped() {
    static const int shipped = [] {
        int bits = 0;
        for (int i = 0; i < static_cast<int>(std::size(kStyles)); ++i) bits |= Shipped(Look(kLookMovie, i)) << i;
        return bits;
    }();
    return shipped;
}

int MenuIconsShipped() {
    static const int shipped = [] {
        int bits = 0;
        const int style = Available(-1, -1, MenuStylesShipped());
        for (int i = 0; i < static_cast<int>(std::size(kIcons)); ++i) bits |= Shipped(Pair(kIconMovie, style, i)) << i;
        return bits;
    }();
    return shipped;
}

int DefaultMenuStyle() { return Available(Default("Style"), -1, MenuStylesShipped()); }

int DefaultMenuIcons() { return Available(Default("Icons"), -1, MenuIconsShipped()); }

bool MenuMovieShipped(const char* movie) { return Shipped(MovieFor(movie)); }

void InstallMenuStyle() {
    WatchSetting(kMenuStyle, [](int style) { g_style = Available(style, DefaultMenuStyle(), MenuStylesShipped()); });
    WatchSetting(kMenuIcons, [](int icons) { g_icons = Available(icons, DefaultMenuIcons(), MenuIconsShipped()); });
    SetMovieVariant(MovieFor);
    if (!MenuStylesShipped()) {
        Log("menus: DEPRECATED -- the menus are an older package's, in one look; package TESRuntime again");
        return;
    }
    Log("menus: %s look (shipped %02x), %s icons (shipped %x)", kStyles[g_style], MenuStylesShipped(),
        kIcons[g_icons], MenuIconsShipped());
}

}  // namespace tesruntime
