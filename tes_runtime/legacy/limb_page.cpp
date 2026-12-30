// The limb page: Fallout's Vault Boy, each limb whole or broken with its
// condition beside it, and the medicine carried. A Stimpak goes to the limb it
// is clicked on, as on the Pip-Boy; other medicine is used as from the inventory.
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <iterator>

#include "addresses.h"
#include "condition.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "limbs.h"
#include "main_thread.h"
#include "menu_widgets.h"
#include "sheet_layout.h"
#include "sheet_page.h"

namespace tesruntime::mw::sheet {

namespace {

namespace sl = sheet_layout;
using gamecalls::LimbMedicine;
using gamecalls::PlayerRef;

constexpr int kLimbCount = static_cast<int>(std::size(sl::kLimbBoxes));
// The share of a Stimpak's Health given beside the limb it is used on (fMagicVACNoPartTargetedMult).
constexpr float kHealthShare = 0.1f;
// StatsMenu::GetFaceFileNumber: a fifth of health a face, and the withdrawal's face after them.
constexpr int kHealthFaces = 5, kWithdrawnFace = 5;
// Where two pieces overlap, the outer one is meant: limbs, then the head, then the torso.
constexpr int kClickOrder[] = {2, 3, 4, 5, 0, 1};

// StatsMenu::DoEnter's sound, as both Fallouts' converted plugins name it, and SetTileFlashing's fade: from whole to
// nothing and back in a second, over and over.
constexpr const char* kHighlightSound = "UIPipBoyHighlight_SNDR";
constexpr ULONGLONG kFlashMs = 1000;
constexpr double kOpaque = 100.0;

using SoundFn = void (*)(const char* name);
using RestoreFn = void (*)(void* vm, std::uint32_t stack, void* actor, const void* name, float value);

// The medicine a click on a limb uses: the one last clicked, else the first that can be aimed.
void* g_chosen = nullptr;

// The limb the pointer is on while a click there would treat it, and since when it flashes.
int g_target = -1;
ULONGLONG g_flashing = 0;

// The limb medicine carried, those that can be aimed first.
std::vector<LimbMedicine> MedicineCarried() {
    std::vector<LimbMedicine> out;
    for (const LimbMedicine& item : gamecalls::LimbMedicines()) {
        if (Carried(item.form).count > 0) out.push_back(item);
    }
    return out;
}

const LimbMedicine* Chosen(const std::vector<LimbMedicine>& carried) {
    const LimbMedicine* first = nullptr;
    for (const LimbMedicine& item : carried) {
        if (!item.aimed) continue;
        if (item.form == g_chosen) return &item;
        if (!first) first = &item;
    }
    return first;
}

// A Stimpak on a chosen limb: all of its magnitude there, a tenth of it to Health (ValueAndConditionsEffect).
void UseOn(const LimbMedicine& item, int limb) {
    static const auto restore = gamecalls::Native<RestoreFn>("Actor.RestoreActorValue", ids::kActorRestoreValue);
    void* player = PlayerRef();
    if (!player || limbs::Condition(player, limb) >= 100.0f || condition::CountOf(player, item.form) <= 0) return;
    condition::Remove(player, item.form, nullptr);
    limbs::Heal(player, limb, item.points);
    const tesruntime::FixedString health("Health");
    if (restore) restore(PapyrusVm(), 0, player, &health, item.points * kHealthShare);
    gamecalls::NoteUsedItem(FormIdOf(item.form));
}

int Left(int limb) {
    void* player = PlayerRef();
    return player ? std::clamp(static_cast<int>(std::ceil(limbs::Condition(player, limbs::kHead + limb))), 0, 100) : 100;
}

int Face() {
    void* player = PlayerRef();
    if (!player) return 0;
    if (limbs::Withdrawn(player)) return kWithdrawnFace;
    return std::clamp(static_cast<int>(limbs::HealthLost(player) * kHealthFaces), 0, kHealthFaces - 1);
}

std::string Path(const char* name, int index, const char* property) {
    return "_root." + std::string(name) + std::to_string(index) + property;
}

void DrawLimb(CustomMenu& menu, int limb, bool shown) {
    const int left = Left(limb);
    const int* bar = sl::kLimbBars[limb];
    const double gone = (bar[2] - 4) * (100 - left) / 100.0;
    menu.SetNumber(Path("Whole", limb, "._visible").c_str(), shown && left > 0);
    menu.SetNumber(Path("Broken", limb, "._visible").c_str(), shown && left <= 0);
    menu.SetNumber(Path("Bar", limb, "._visible").c_str(), shown && left > 0);
    menu.SetNumber(Path("BarCover", limb, "._visible").c_str(), shown && left > 0 && gone > 0);
    menu.SetNumber(Path("BarCover", limb, "._x").c_str(), Placed().doll.x + bar[0] + bar[2] - 2 - gone);
    menu.SetNumber(Path("BarCover", limb, "._width").c_str(), gone);
    menu.SetText(Path("Crippled", limb, ".text").c_str(), shown && left <= 0 ? "CRIPPLED" : "");
}

// Whether the chosen medicine can go on `limb`: a whole limb is no target.
bool Treatable(int limb) { return Left(limb) < 100 && Chosen(MedicineCarried()); }

// The limb at (`x`, `y`) that can be treated, or -1 (StatsMenu::DoEnter, FNV 0x007dc1b0).
int TargetAt(double x, double y) {
    for (const int limb : kClickOrder) {
        const int* box = sl::kLimbBoxes[limb];
        if (Rect{Placed().doll.x + box[0], Placed().doll.y + box[1], box[2], box[3]}.Contains(x, y) && Treatable(limb)) return limb;
    }
    return -1;
}

void SetOpacity(CustomMenu& menu, int limb, double percent) {
    for (const char* part : {"Whole", "Broken", "Bar", "BarCover"}) menu.SetNumber(Path(part, limb, "._alpha").c_str(), percent);
    for (int i = 0; limb == 0 && i < sl::kFaces; ++i) menu.SetNumber(Path("Face", i, "._alpha").c_str(), percent);
}

}  // namespace

bool LimbsShown() { return PlayerRef() && limbs::Enabled(); }

// The medicine carried: a click chooses what goes on a limb, or uses what cannot be aimed.
void AddLimbs(Lines& out) {
    const std::vector<LimbMedicine> carried = MedicineCarried();
    if (carried.empty()) return;
    Line heading{"Medicine"};
    heading.heading = true;
    out.push_back(std::move(heading));
    const LimbMedicine* chosen = Chosen(carried);
    for (const LimbMedicine& item : carried) {
        const CarriedItem held = Carried(item.form);
        Line line{held.name, std::to_string(held.count)};
        line.lit = chosen && item.form == chosen->form;
        line.click = [item] {
            if (item.aimed) g_chosen = item.form;
            else UseItem(item.form);
        };
        out.push_back(std::move(line));
    }
}

std::string VaultBoyState() {
    std::string state = std::to_string(Face());
    for (int limb = 0; limb < kLimbCount; ++limb) state += ' ' + std::to_string(Left(limb));
    return state;
}

void DrawVaultBoy(CustomMenu& menu, bool shown) {
    const int face = Face();
    for (int limb = 0; limb < kLimbCount; ++limb) DrawLimb(menu, limb, shown);
    for (int i = 0; i < sl::kFaces; ++i) menu.SetNumber(Path("Face", i, "._visible").c_str(), shown && i == face);
}

void HoverVaultBoy(CustomMenu& menu, double x, double y) {
    const int limb = TargetAt(x, y);
    if (limb == g_target) return;
    LeaveVaultBoy(menu);
    if (limb < 0) return;
    g_target = limb;
    g_flashing = GetTickCount64();
    static const auto play = reinterpret_cast<SoundFn>(Resolve("PlayUISound", ids::kPlayMenuSound, nullptr));
    if (play) play(kHighlightSound);
}

void LeaveVaultBoy(CustomMenu& menu) {
    if (g_target >= 0) SetOpacity(menu, g_target, kOpaque);
    g_target = -1;
}

void FlashVaultBoy(CustomMenu& menu) {
    if (g_target < 0) return;
    if (!Treatable(g_target)) {
        LeaveVaultBoy(menu);
        return;
    }
    const double part = static_cast<double>((GetTickCount64() - g_flashing) % kFlashMs) / kFlashMs;
    SetOpacity(menu, g_target, kOpaque * std::fabs(2.0 * part - 1.0));
}

bool ClickVaultBoy(double x, double y) {
    const int limb = TargetAt(x, y);
    if (limb < 0) return false;
    PostToMainThread([item = *Chosen(MedicineCarried()), limb] { UseOn(item, limbs::kHead + limb); });
    return true;
}

}  // namespace tesruntime::mw::sheet
