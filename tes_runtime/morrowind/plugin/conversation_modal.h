// The list modal, its own menu (Interface/morrowind_persuasion.swf) over the
// Morrowind dialogue window or Skyrim's Dialogue Menu: a title, the player's
// gold, up to layout::kModalRows clickable rows and Cancel. Persuasion and Travel are both
// this window with different rows, as they are two MyGUI layouts of one shape
// in OpenMW. Resolved in C++ against menu_layout.h, like the window itself.
// See: docs/commentary/morrowind_runtime.md#the-list-modal

#pragma once

#include <string>
#include <vector>

namespace tesruntime::mw {

// One row: what it says, and whether it can be clicked. A disabled row is
// listed greyed, which is how OpenMW leaves a bribe or a fare the player
// cannot pay.
struct ModalRow {
    std::string text;
    bool enabled = true;
};

// What the opener does with the row the player clicked.
using ModalChosen = void (*)(int row);

// Registers the modal's menu; false when the engine refused it.
bool InstallListModal();

// Shows the modal. Rows past layout::kModalRows are dropped.
void OpenListModal(std::string title, std::vector<ModalRow> rows,
                   ModalChosen onChosen);
void CloseListModal();
bool ListModalOpen();

// Clicks row `row` (0-based) as the player would; false when the modal is
// closed or the row is missing or disabled.
bool ListModalChoose(int row);

// Clicks the row that reads `text` (any case); false as ListModalChoose, or when no row reads it.
bool ListModalPick(const std::string& text);

}  // namespace tesruntime::mw
