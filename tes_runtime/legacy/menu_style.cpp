#include "menu_style.h"

#include <windows.h>

#include <atomic>
#include <iterator>
#include <string>
#include <unordered_map>

#include "custom_menu.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hero_menu.h"
#include "json.h"
#include "log.h"
#include "paths.h"
#include "settings.h"
#include "spellmaking_forms.h"

namespace tesruntime {

namespace {

// asset_convert/ui/menu_art.py's STYLES and ICON_SETS, in the same order.
constexpr const char* kStyles[] = {"morrowind", "oblivion", "skyrim",
                                   "fallout_green", "fallout_amber", "fallout_white"};
constexpr const char* kIcons[] = {"morrowind", "oblivion", "fallout", "skyrim", "skyrim_blue"};

// The setting's value for the look and icons of the game whose land the player
// is in: past every look, and low enough that a global's float keeps each bit.
// See: docs/commentary/morrowind_runtime.md#automatic-design
constexpr int kAutomatic = 16;

// A game, by its land sidecar's name, with its look and icons.
struct LandLook {
    const char* game;
    int style;
    int icons;
};
constexpr LandLook kLands[] = {{"morrowind", 0, 0}, {"oblivion", 1, 1}, {"fallout3", 3, 2},
                               {"falloutnv", 4, 2}, {"redguard", 2, 3}};
// Skyrim's own land, and any place no converted game made.
constexpr LandLook kSkyrim{"", 2, 3};

// The Skyrim look of a menu opened over Enderal's Hero Menu, which fills that menu's frame.
// See: docs/commentary/enderal.md#hero-menu
constexpr const char* kHeroLook = "enderal";

// A menu every package has in each look, and one it has in each icon set.
constexpr const char* kLookMovie = "morrowind_dialogue";
constexpr const char* kIconMovie = "morrowind_levelup";

// The converter's own choice, beside the ini (package_runtime_dll.py).
constexpr const char* kDefaultsFile = "menu_default.txt";

std::atomic<int> g_style{0};
std::atomic<int> g_icons{0};
std::unordered_map<std::string, LandLook> g_lands;

std::string Lower(std::string text) {
    CharLowerBuffA(text.data(), static_cast<DWORD>(text.size()));
    return text;
}

void ReadLand(const std::string&, const Json& doc) {
    for (const LandLook& look : kLands) {
        if (doc["game"].asString() == look.game) g_lands[Lower(doc["source"].asString())] = look;
    }
}

// The land whose plugin made `place`, a worldspace or a cell.
std::unordered_map<std::string, LandLook>::const_iterator LandOf(void* place) {
    return g_lands.find(place ? Lower(spellmaking::FileOf(place)) : std::string());
}

// The look of the land the player is in.
const LandLook& Here() {
    void* player = mw::gamecalls::PlayerCell() ? mw::gamecalls::PlayerRef() : nullptr;
    void* place = player ? mw::gamecalls::PlaceOf(player) : nullptr;
    const auto land = LandOf(place);
    return land == g_lands.end() ? kSkyrim : land->second;
}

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

int Default(const char* key, int unset = 0) { return ConverterChoice("Menus", key, unset); }

// `bits` with Automatic among them, when there is more than one to pick from.
int WithAutomatic(int bits) { return bits & (bits - 1) ? bits | 1 << kAutomatic : bits; }

// `wanted` when it is shipped, else `fallback`, else the first one shipped.
int Available(int wanted, int fallback, int shipped) {
    for (const int choice : {wanted, fallback}) {
        if (choice >= 0 && choice < 31 && (shipped >> choice & 1)) return choice;
    }
    int first = 0;
    while (shipped && !(shipped >> first & 1)) ++first;
    return first;
}

// `chosen`, or for Automatic `here`'s, the package's own choice, or the first shipped.
int Concrete(int chosen, int here, int fallback, int shipped) {
    return chosen == kAutomatic ? Available(here, fallback, shipped & ~(1 << kAutomatic)) : chosen;
}

// The file `movie` opens from: its copy in the chosen look and icons, in the
// look alone when it shows no icons, or the plain one when it has a single look.
std::string MovieFor(const char* movie) {
    const int style = Concrete(g_style, Here().style, DefaultMenuStyle(), MenuStylesShipped());
    const int icons = Concrete(g_icons, Here().icons, DefaultMenuIcons(), MenuIconsShipped());
    if (style == kSkyrim.style && mw::HeroMenuOpen()) {
        const std::string hero = std::string(movie) + "-" + kHeroLook + "-" + kIcons[icons];
        if (Shipped(hero)) return hero;
    }
    const std::string pair = Pair(movie, style, icons);
    if (Shipped(pair)) return pair;
    const std::string look = Look(movie, style);
    return Shipped(look) ? look : movie;
}

}  // namespace

int MenuStylesShipped() {
    static const int shipped = [] {
        int bits = 0;
        for (int i = 0; i < static_cast<int>(std::size(kStyles)); ++i) bits |= Shipped(Look(kLookMovie, i)) << i;
        return WithAutomatic(bits);
    }();
    return shipped;
}

int MenuIconsShipped() {
    static const int shipped = [] {
        int bits = 0;
        const int style = Available(-1, -1, MenuStylesShipped());
        for (int i = 0; i < static_cast<int>(std::size(kIcons)); ++i) bits |= Shipped(Pair(kIconMovie, style, i)) << i;
        return WithAutomatic(bits);
    }();
    return shipped;
}

int ConverterChoice(const char* section, const char* key, int unset) {
    return static_cast<int>(GetPrivateProfileIntA(section, key, unset, (SidecarDir() + kDefaultsFile).c_str()));
}

int DefaultChargenMenus() { return Default("ClassAndBirthsign", 1); }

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
    Log("menus: %s look (shipped %02x), %s icons (shipped %x)", g_style == kAutomatic ? "each land's" : kStyles[g_style],
        MenuStylesShipped(), g_icons == kAutomatic ? "each land's" : kIcons[g_icons], MenuIconsShipped());
}

void ReadLandLooks() {
    ForEachSidecar("land.json", ReadLand);
    Log("menus: %zu lands with a look of their own", g_lands.size());
}

bool ConvertedLand(void* place) { return LandOf(place) != g_lands.end(); }

}  // namespace tesruntime
