// Calls New Vegas's own condition functions, compiled from references/fnv_decomp, on conditions sent as text.
#include "../../references/fnv_decomp/include/TESForm.h"
#include "../../references/fnv_decomp/include/TESConditionItem.h"
#include "../../references/fnv_decomp/include/PerkEntryConditionSet.h"
#include "../../references/fnv_decomp/include/TESGlobal.h"
#include "../../references/fnv_decomp/include/TESObjectREFR.h"
#include "../../references/fnv_decomp/include/TESTopicInfoData.h"
#include "../../references/fnv_decomp/src/fallout_shared/tesconditionitem_packet.h"

#include "host.h"

#include <utility>

static std::map<unsigned, TESObjectREFR*> g_refs;
static std::map<const void*, unsigned> g_refIds;

static TESObjectREFR* RefOf(unsigned id)
{
    if (!id) return nullptr;
    TESObjectREFR*& ref = g_refs[id];
    if (!ref) {
        ref = static_cast<TESObjectREFR*>(calloc(1, 0x400));
        g_refIds[ref] = id;
    }
    return ref;
}

static unsigned IdOf(const void* p)
{
    const auto found = g_refIds.find(p);
    return found == g_refIds.end() ? unsigned(reinterpret_cast<uintptr_t>(p)) : found->second;
}

template <unsigned I>
static bool __cdecl Condition(TESObjectREFR* subject, TESObjectREFR* p0, void* p1, double& value)
{
    return Ask(I, IdOf(subject), IdOf(p0), IdOf(p1), value);
}

CommandInfo g_scriptCommands[kFunctions];

template <unsigned... I>
static void Fill(std::integer_sequence<unsigned, I...>)
{
    static bool(__cdecl * const table[])(TESObjectREFR*, TESObjectREFR*, void*, double&) = {&Condition<I>...};
    for (unsigned i = 0; i < kFunctions; ++i) {
        if (!g_signatures[i].known) continue;
        g_scriptCommands[i].needsRef = g_signatures[i].needsRef;
        g_scriptCommands[i].eval = table[i];
    }
}

void Prepare() { Fill(std::make_integer_sequence<unsigned, kFunctions>{}); }

// The world's side of the engine. A script effect's second target (ExtraXTarget) is not modeled: no reference has one.
TESObjectREFR* TESObjectREFR::TESObjectREFR_GetXTarget() { return nullptr; }

bool ScriptFunctionData::GetParamIsReference(FUNCTION_DATA* data, unsigned int param)
{
    const Signature& s = g_signatures[data->iFunction];
    return param < unsigned(s.params) && s.isRef[param];
}

// One-line field readers, as the decomp has them in files this host does not need otherwise.
unsigned int TESConditionItem::GetConditionFunction() { return m_usFunctionCode; }
bool TESConditionItem::IsFlagSet() { return Data & 1; }
bool TESConditionItem::GetParamCount() { return Data & 4; }
int TESConditionItem::GetComparisonCondition() { return (Data & 0xe0) >> 5; }
unsigned int TimeGlobal::GetTimeStamp() { return reinterpret_cast<unsigned int*>(this)[5]; }
BSSimpleList<TESTopic*>* TESTopicInfoData::GetLinkToList() { return reinterpret_cast<BSSimpleList<TESTopic*>*>(reinterpret_cast<char*>(this) + 8); }
template <class T> T& BSSimpleList<T>::GetItem() { return m_item; }
template <class T> BSSimpleList<T>* BSSimpleList<T>::GetNext() { return m_pkNext; }
template <class T> bool BSSimpleList<T>::IsEmpty() { return !m_item; }
template TESConditionItem*& BSSimpleList<TESConditionItem*>::GetItem();
template BSSimpleList<TESConditionItem*>* BSSimpleList<TESConditionItem*>::GetNext();
template bool BSSimpleList<TESConditionItem*>::IsEmpty();

bool __cdecl CompareFloatsByCondition(int, float, float);
bool Compare(int condition, float left, float right) { return CompareFloatsByCondition(condition, left, right); }

using Node = BSSimpleList<TESConditionItem*>;

// The engine asks the quest's list and the line's apart, and needs both (testopicinfo.cpp's condition check).
static bool Holds(Node* list, unsigned subject, unsigned target)
{
    bool deferred = false;
    return reinterpret_cast<PerkEntryConditionSet*>(list)->IsTrue(RefOf(subject), RefOf(target), deferred, false);
}

bool Evaluate(const std::vector<Line>& lines, unsigned subject, unsigned target, unsigned inherited)
{
    std::vector<TESConditionItem*> items;
    Node* const nodes = static_cast<Node*>(calloc(lines.size() + 2, sizeof(Node)));
    for (size_t i = 0; i < lines.size(); ++i) {
        const Line& line = lines[i];
        if (line.func >= kFunctions || !g_signatures[line.func].known) {
            fprintf(stderr, "NOT MODELED: function %u without a signature\n", line.func);
            exit(3);
        }
        TESConditionItem* const item = static_cast<TESConditionItem*>(calloc(1, sizeof(TESConditionItem)));
        item->Data = char(line.flags & ~4u);
        item->m_comparisonValue = line.flags & 4 ? g_globals[line.global] : line.value;
        item->m_usFunctionCode = static_cast<unsigned short>(line.func);
        item->m_data0C = line.p0;
        item->m_data10 = line.p1;
        item->m_objectType = int(line.runOn);
        item->m_objectRef = RefOf(line.ref);
        const size_t slot = i < inherited ? i : i + 1;
        nodes[slot].m_item = item;
        nodes[slot].m_pkNext = i + 1 < lines.size() && i + 1 != inherited ? &nodes[slot + 1] : nullptr;
        items.push_back(item);
    }
    const bool answer = Holds(&nodes[0], subject, target) && Holds(&nodes[inherited + 1], subject, target);
    for (TESConditionItem* item : items) free(item);
    free(nodes);
    return answer;
}

int main() { return Serve(); }
