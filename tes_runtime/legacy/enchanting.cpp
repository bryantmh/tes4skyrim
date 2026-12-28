#include "enchanting.h"

#include <algorithm>
#include <string>

#include "../tes/ids.h"
#include "addresses.h"
#include "condition.h"
#include "crafting.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "persuasion.h"
#include "script_tables.h"
#include "spellmaking_forms.h"

namespace tesruntime::enchanting {

namespace {

namespace ids = tesruntime::ids;
using mw::PostToMainThread;
using spellmaking::EffectItem;

constexpr const char* kEvent = "LegacyRuntimeEnchanting";
constexpr const char* kSkill = "Enchanting";
// Skyrim's setting that holds the question asked before an item is enchanted.
constexpr const char* kQuestion = "sEnchantItem";
constexpr std::uint32_t kGold = 0xF;

using UserEventFn = bool (*)(void* subMenu, void* event);

UserEventFn g_userEvent = nullptr;
void** g_userEvents = nullptr;

// The enchanter at work: who, how far the player's skill was moved to match, and the price last agreed to.
struct Service {
    bool active = false;
    spellmaking::Seller seller;
    float skillMoved = 0.0f;
    int price = 0;
    void* menu = nullptr;
};
Service g_service;

float SkillOf(const std::string& actor) {
    const auto value = mw::Hooks().actorValue;
    return value ? value(actor, kSkill) : 0.0f;
}

void MoveSkill(float delta) {
    if (delta != 0.0f && mw::Hooks().modActorValue) mw::Hooks().modActorValue("player", kSkill, delta);
}

// ---------------------------------------------------------------- the price ----

// The effects the menu made for the chosen item, soul and strength.
float CostOfEffects(void* menu, bool worn) {
    const auto* items = At<const EffectItem*>(menu, ids::kOffEnchantEffects);
    const std::uint32_t count = items ? At<std::uint32_t>(menu, ids::kOffEnchantEffects + ids::kOffArrayCount) : 0;
    float gold = 0.0f;
    for (std::uint32_t i = 0; i < count; ++i) {
        const spellmaking::Numbers numbers{items[i].magnitude, static_cast<int>(items[i].duration),
                                           static_cast<int>(items[i].area)};
        const spellmaking::Pricing* own = spellmaking::PricingOf(items[i].effect);
        gold += own && own->rules == spellmaking::Rules::kMorrowind
                    ? spellmaking::MorrowindEnchantCost(*own, numbers, worn) *
                          mw::GmstNumber("fEnchantmentValueMult", 1000.0f)
                    : items[i].cost;
    }
    return gold;
}

// Whether an item, an enchantment and a soul are chosen, on a page that enchants.
bool ReadyToCraft(void* menu) {
    return At<std::uint32_t>(menu, ids::kOffEnchantPage) != 0 && At<void*>(menu, ids::kOffEnchantItem) &&
           At<void*>(menu, ids::kOffEnchantSoul) && At<std::uint32_t>(menu, ids::kOffEnchantChosen) != 0;
}

int PriceNow(void* menu) {
    void* item = At<void*>(menu, ids::kOffEnchantItem);
    const bool worn = At<std::uint32_t>(item, ids::kOffEnchantItemKind) == ids::kEnchantItemArmor;
    const int cost = std::max(1, static_cast<int>(CostOfEffects(menu, worn)));
    return mw::BarterOffer(g_service.seller.id, cost, true);
}

// The gold leaves once the menu is done with the inventory: it still holds the item's entry while it trains the skill.
void Pay(int price, std::uint32_t sellerRef) {
    void* gold = g_api.lookupForm(kGold);
    void* seller = sellerRef ? mw::gamecalls::RefByRuntimeId(sellerRef) : nullptr;
    if (gold) condition::Remove(mw::gamecalls::PlayerRef(), gold, nullptr, price, seller);
    Log("enchanting: item made, %d gold paid", price);
}

// ------------------------------------------------------------ the craft button ----

bool IsCraftEvent(void* event) {
    void* events = g_userEvents ? *g_userEvents : nullptr;
    return event && events && At<void*>(event, 0) == At<void*>(events, ids::kOffUserEventCraft);
}

// Skyrim's own question with the price under it: the message copies the setting's text as it is built.
bool AskWithPrice(void* menu, void* event) {
    auto* setting = reinterpret_cast<const char**>(mw::gamecalls::GameSettingFloat(kQuestion));
    if (!setting || !*setting) return g_userEvent(menu, event);
    const char* own = *setting;
    const std::string text = std::string(own) + "\n" + mw::GmstText("sCost", "Cost") + ": " +
                             std::to_string(g_service.price) + " " + mw::GmstText("sGold", "Gold");
    *setting = text.c_str();
    const bool result = g_userEvent(menu, event);
    *setting = own;
    return result;
}

bool OnUserEvent(void* menu, void* event) {
    if (!g_service.active || !IsCraftEvent(event) || !ReadyToCraft(menu)) return g_userEvent(menu, event);
    g_service.menu = menu;
    g_service.price = PriceNow(menu);
    if (g_service.price > mw::PlayerGold()) {
        Log("enchanting: refused -- %d gold asked, %d carried", g_service.price, mw::PlayerGold());
        mw::gamecalls::Notify(mw::GmstText("sNotifyMessage18", "You do not have enough gold."));
        return true;
    }
    return AskWithPrice(menu, event);
}

// ---------------------------------------------------------------- the session ----

void Closed() {
    MoveSkill(-g_service.skillMoved);
    Log("enchanting: done with '%s', the player's skill moves back by %.0f", g_service.seller.id.c_str(),
        g_service.skillMoved);
    g_service = Service();
}

class AltarSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (event && event->eventName && _stricmp(event->eventName, kEvent) == 0) {
            PostToMainThread([] { Open({}); });
        }
        return 0;
    }
};

AltarSink g_sink;

}  // namespace

void Install(SKSEMessagingInterface* messaging) {
    g_userEvents = reinterpret_cast<void**>(Resolve("UserEvents singleton", ids::kUserEventsSingleton, nullptr));
    if (g_userEvents) {
        g_userEvent = reinterpret_cast<UserEventFn>(SwapVtableSlot(
            "EnchantConstructMenu::ProcessUserEvent",
            Resolve("EnchantConstructMenu vtable", ids::kEnchantMenuVtable, nullptr), ids::kUserEventSlot,
            Resolve("EnchantConstructMenu::ProcessUserEvent", ids::kEnchantMenuUserEvent, nullptr),
            reinterpret_cast<void*>(&OnUserEvent)));
    }
    const bool events = AddModEventSink(messaging, &g_sink, "enchanting");
    Log("enchanting: altars %s, enchanters %s", events ? "heard" : "NOT heard",
        g_userEvent ? "hooked" : "NOT hooked (the player's own bench opens)");
}

// Game thread.
void Open(const spellmaking::Seller& seller) {
    if (!CraftingInstalled() || g_service.active) return;
    if (seller.id.empty() || !g_userEvent) {
        OpenBench(Bench::kEnchanting);
        return;
    }
    g_service.active = true;
    g_service.seller = seller;
    g_service.skillMoved = SkillOf(seller.id) - SkillOf("player");
    Log("enchanting: '%s' (%08X) enchants at skill %.0f, the player's is %.0f", seller.id.c_str(), seller.ref,
        SkillOf(seller.id), SkillOf("player"));
    MoveSkill(g_service.skillMoved);
    OpenBench(Bench::kEnchanting, {nullptr, Closed});
}

void Revert() { g_service = Service(); }

bool TakeSkillUse() {
    if (!g_service.active) return false;
    if (!g_service.menu || !g_service.price || !At<std::uint32_t>(g_service.menu, ids::kOffEnchantPage)) return true;
    PostToMainThread([price = g_service.price, ref = g_service.seller.ref] { Pay(price, ref); });
    g_service.price = 0;
    return true;
}

}  // namespace tesruntime::enchanting
