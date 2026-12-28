#include "inventory_use.h"

#include <cstdint>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "log.h"
#include "movie.h"
#include "skse_abi.h"
#include "ui_message.h"

namespace tesruntime {

namespace {

using AcceptFn = void (*)(void* menu, void* processor);
using ProcessFn = void (*)(void* processor, void* name, void* callback);
using CallbackFn = void (*)(void* args);
using SelectedItemFn = void* (*)(void* itemList);
using UpdateFn = void (*)(void* owner, void* form);

std::vector<UseItemFn> g_handlers;
AcceptFn g_accept = nullptr;
CallbackFn g_itemSelect = nullptr;
CallbackFn g_closeTween = nullptr;
SelectedItemFn g_selectedItem = nullptr;
UpdateFn g_update = nullptr;
// The click being handled, for LeaveInventory.
void* g_args = nullptr;
// The inventory last opened: alive while a menu of its name is open.
void* g_menu = nullptr;

// The form of the entry the inventory has highlighted, or null.
void* SelectedIn(void* menu) {
    const std::size_t listOffset = IsVr() ? ids::kVrOffInventoryItemList : ids::kOffInventoryItemList;
    void* list = menu ? At<void*>(menu, listOffset) : nullptr;
    void* entry = list ? g_selectedItem(list) : nullptr;
    return entry ? At<void*>(entry, 0) : nullptr;
}

void ItemSelect(void* args) {
    g_args = args;
    const bool taken = UseItem(SelectedIn(At<void*>(args, ids::kOffDelegateArgsHandler)));
    g_args = nullptr;
    if (!taken) g_itemSelect(args);
}

// Stands in for the processor Accept registers through: `ItemSelect` is
// handed OUR callback, every other registration passes through untouched.
struct ProcessorProxy {
    void** vtable;
    void* real;
};

void ProxyDtor(ProcessorProxy*) {}

void ProxyProcess(ProcessorProxy* self, void* name, void* callback) {
    void* chosen = callback == reinterpret_cast<void*>(g_itemSelect) ? reinterpret_cast<void*>(&ItemSelect) : callback;
    VCall<ProcessFn>(self->real, 1)(self->real, name, chosen);
}

void* g_proxyVtable[] = {reinterpret_cast<void*>(&ProxyDtor), reinterpret_cast<void*>(&ProxyProcess)};

void InventoryAccept(void* menu, void* processor) {
    g_menu = menu;
    ProcessorProxy proxy{g_proxyVtable, processor};
    g_accept(menu, &proxy);
}

template <typename Fn>
Fn Address(const char* name, std::uint64_t id) {
    return reinterpret_cast<Fn>(Resolve(name, id, nullptr));
}

bool Install() {
    g_itemSelect = Address<CallbackFn>("InventoryMenu ItemSelect", ids::kInventoryItemSelect);
    g_closeTween = Address<CallbackFn>("InventoryMenu CloseTweenMenu", ids::kInventoryCloseTween);
    g_selectedItem = Address<SelectedItemFn>("ItemList::GetSelectedItem", ids::kItemListSelected);
    g_update = Address<UpdateFn>("inventory update message", ids::kInventoryUpdate);
    if (!g_itemSelect || !g_closeTween || !g_selectedItem) return false;
    g_accept = reinterpret_cast<AcceptFn>(SwapVtableSlot(
        "InventoryMenu::Accept", Resolve("InventoryMenu vtable", ids::kInventoryMenuVtable, nullptr), ids::kAcceptSlot,
        Resolve("InventoryMenu::Accept", ids::kInventoryMenuAccept, nullptr),
        reinterpret_cast<void*>(&InventoryAccept)));
    return g_accept != nullptr;
}

}  // namespace

bool OnInventoryUse(UseItemFn handler) {
    const bool installed = g_accept || Install();
    Log("inventory: item clicks %s", installed ? "handled" : "NOT handled -- an address is missing");
    if (installed) g_handlers.push_back(handler);
    return installed;
}

void* HighlightedItem() { return MenuIsOpen(ids::kInventoryMenuName) ? SelectedIn(g_menu) : nullptr; }

bool UseItem(void* form) {
    for (UseItemFn handler : g_handlers) {
        if (form && handler(form)) return true;
    }
    return false;
}

bool ClickedLeftHand() {
    if (!g_args || At<std::uint32_t>(g_args, ids::kOffDelegateArgsCount) == 0) return false;
    const GFxValue* hand = At<GFxValue*>(g_args, ids::kOffDelegateArgsValues);
    return (hand->type & ids::kGfxTypeMask) == ids::kGfxTypeNumber && hand->data.number == ids::kSelectLeftHand;
}

void RefreshInventory(void* owner) {
    if (g_update) g_update(owner, nullptr);
}

void LeaveInventory() {
    if (g_args) g_closeTween(g_args);
    CloseMenuNamed(ids::kInventoryMenuName);
}

}  // namespace tesruntime
