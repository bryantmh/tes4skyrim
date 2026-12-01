#include "conversation_modal.h"

#include <cstdint>
#include <cstring>
#include <utility>

#include "menu.h"
#include "menu_layout.h"
#include "menu_widgets.h"
#include "persuasion.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

constexpr Rect kModal{layout::kModalX, layout::kModalY, layout::kModalW,
                      layout::kModalH};
constexpr Rect kCancel{layout::kModalCancelX, layout::kModalCancelY,
                       layout::kModalCancelW, layout::kModalCancelH};

// Over a dialogue window at the build's own depth (10), so it draws and takes input above it.
constexpr std::uint8_t kModalDepth = 11;

bool g_open = false;
int g_hoverRow = -1;
bool g_hoverCancel = false;
int g_gold = 0;
std::string g_title;
std::vector<ModalRow> g_rows;
ModalChosen g_onChosen = nullptr;

// Its own menu, so it opens over the Morrowind dialogue window and over Skyrim's Dialogue Menu alike.
CustomMenu& ModalMenu() {
    static CustomMenu menu("MorrowindPersuasionMenu", "morrowind_persuasion");
    return menu;
}

// Row `index`'s hit rect: row 0 from the layout, the rest a pitch down.
Rect RowRect(int index) {
    return {layout::kModalRowX, layout::kModalRowY + index * layout::kRowHeight,
            layout::kModalRowW, layout::kModalRowH};
}

std::string Path(const char* base, const char* property) {
    return std::string(base) + property;
}

std::string RowPath(int row, const char* property) {
    return layout::kFieldModalRow + std::to_string(row) + property;
}

int RowCount() { return static_cast<int>(g_rows.size()); }

bool RowEnabled(int row) {
    return row >= 0 && row < RowCount() && g_rows[row].enabled;
}

unsigned RowColor(int row) {
    if (!RowEnabled(row)) return Colors().disabled;
    return row == g_hoverRow ? Colors().normalOver : Colors().normal;
}

int RowAt(double x, double y) {
    for (int row = 0; row < RowCount(); ++row) {
        if (RowRect(row).Contains(x, y)) return row;
    }
    return -1;
}

void PushRows() {
    for (int row = 0; row < RowCount(); ++row) {
        ModalMenu().SetText(RowPath(row, ".text").c_str(), g_rows[row].text.c_str());
        ModalMenu().SetNumber(RowPath(row, ".textColor").c_str(), RowColor(row));
    }
}

void PushCancel() {
    ModalMenu().SetText(Path(layout::kFieldModalCancel, ".text").c_str(),
                        GmstText("sCancel", "Cancel").c_str());
    ModalMenu().SetNumber(Path(layout::kFieldModalCancel, ".textColor").c_str(),
                          g_hoverCancel ? Colors().normalOver : Colors().normal);
}

// Writes every field: the title, the gold, the rows in use (the rest hidden), Cancel.
void PushListModal() {
    for (int row = 0; row < layout::kModalRows; ++row) {
        ModalMenu().SetNumber(RowPath(row, "._visible").c_str(), row < RowCount() ? 1 : 0);
    }
    ModalMenu().SetText(Path(layout::kFieldModalTitle, ".text").c_str(), g_title.c_str());
    const std::string gold = GmstText("sGold", "Gold") + ": " + std::to_string(g_gold);
    ModalMenu().SetText(Path(layout::kFieldModalGold, ".text").c_str(), gold.c_str());
    PushRows();
    PushCancel();
}

void ListModalHover(double x, double y) {
    const int row = RowAt(x, y);
    const bool cancel = kCancel.Contains(x, y);
    if (row != g_hoverRow) {
        g_hoverRow = row;
        PushRows();
    }
    if (cancel != g_hoverCancel) {
        g_hoverCancel = cancel;
        PushCancel();
    }
}

void ListModalClick(double x, double y) {
    if (kCancel.Contains(x, y)) {
        CloseListModal();
        return;
    }
    if (kModal.Contains(x, y)) ListModalChoose(RowAt(x, y));
}

}  // namespace

bool InstallListModal() {
    MenuInput input;
    input.click = ListModalClick;
    input.hover = ListModalHover;
    input.cancel = CloseListModal;
    input.opened = []() {
        PickColors(ModalMenu());
        PushListModal();
    };
    input.closed = []() { g_open = false; };
    ModalMenu().SetInput(input);
    ModalMenu().SetDepth(kModalDepth);
    return ModalMenu().Install();
}

void OpenListModal(std::string title, std::vector<ModalRow> rows,
                   ModalChosen onChosen) {
    if (rows.size() > static_cast<std::size_t>(layout::kModalRows)) {
        rows.resize(layout::kModalRows);
    }
    g_open = true;
    g_title = std::move(title);
    g_rows = std::move(rows);
    g_onChosen = onChosen;
    g_gold = PlayerGold();
    g_hoverRow = -1;
    g_hoverCancel = false;
    ModalMenu().Open();
}

void CloseListModal() {
    if (!g_open) return;
    g_open = false;
    ModalMenu().Close();
}

bool ListModalOpen() { return g_open; }

bool ListModalChoose(int row) {
    if (!g_open || !RowEnabled(row)) return false;
    const ModalChosen chosen = g_onChosen;
    CloseListModal();
    if (chosen) chosen(row);
    return true;
}

bool ListModalPick(const std::string& text) {
    for (int row = 0; row < RowCount(); ++row) {
        if (_stricmp(g_rows[row].text.c_str(), text.c_str()) == 0) return ListModalChoose(row);
    }
    return false;
}

}  // namespace tesruntime::mw
