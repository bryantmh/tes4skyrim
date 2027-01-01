// Calls Oblivion's own condition functions, compiled from references/tes4decomp, on conditions sent as text.
#include "TESShared/TESCondition.h"
#include "TESShared/TESConditionItem.h"
#include "TESShared/TESForm.h"
#include "TESShared/TESGlobal.h"
#include "TESShared/TESObjectREFR.h"
#include "TESShared/TESParameters.h"
#include "TESShared/TESScript.h"
#include "TESShared/TESScriptShared.h"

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
static bool Condition(TESObjectREFR* subject, void* p0, void* p1, double& value)
{
    return Ask(I, IdOf(subject), IdOf(p0), IdOf(p1), value);
}

SCRIPT_FUNCTION scriptFunctions[kFunctions];
static SCRIPT_PARAMETER g_params[kFunctions][2];

template <unsigned... I>
static void Fill(std::integer_sequence<unsigned, I...>)
{
    static bool (*const table[])(TESObjectREFR*, void*, void*, double&) = {&Condition<I>...};
    for (unsigned i = 0; i < kFunctions; ++i) {
        const Signature& s = g_signatures[i];
        if (!s.known) continue;
        for (int k = 0; k < 2; ++k) g_params[i][k].eParamType = s.isRef[k] ? SCRIPT_PARAM_OBJECTREF : SCRIPT_PARAM_TYPE(1);
        scriptFunctions[i].bReferenceFunction = s.needsRef;
        scriptFunctions[i].sParamCount = UInt16(s.params);
        scriptFunctions[i].pParameters = g_params[i];
        scriptFunctions[i].pConditionFunction = table[i];
    }
}

void Prepare() { Fill(std::make_integer_sequence<unsigned, kFunctions>{}); }

// The world's side of the engine. A script effect's second target (ExtraXTarget) is not modeled: no reference has one.
TESObjectREFR* TESObjectREFR::GetXTarget() { return nullptr; }

// Lookups in the function table, which this host fills from the signatures it is sent.
UInt32 TESParameters::GetParamCount(UInt32 function) { return scriptFunctions[function].sParamCount; }
bool TESParameters::GetParamIsReference(UInt32 function, UInt32 param)
{
    return param < GetParamCount(function) && g_signatures[function].isRef[param];
}

bool Evaluate(const std::vector<Line>& lines, unsigned subject, unsigned target, unsigned inherited)
{
    struct Node { TESConditionItem* item; Node* next; };
    static_assert(sizeof(Node) == sizeof(TESCondition), "a condition is the first node of its list");
    std::vector<Node> nodes(lines.size() + 1);
    for (size_t i = 0; i < lines.size(); ++i) {
        const Line& line = lines[i];
        if (line.func >= kFunctions || !g_signatures[line.func].known) {
            fprintf(stderr, "NOT MODELED: function %u without a signature\n", line.func);
            exit(3);
        }
        CONDITION_ITEM_DATA* const data = static_cast<CONDITION_ITEM_DATA*>(calloc(1, sizeof(TESConditionItem)));
        data->iFlags = char(line.flags & ~4u);
        data->fValue = line.flags & 4 ? g_globals[line.global] : line.value;
        data->FunctionData.iFunction = UInt16(line.func);
        data->FunctionData.pParam[0] = reinterpret_cast<void*>(line.p0);
        data->FunctionData.pParam[1] = reinterpret_cast<void*>(line.p1);
        nodes[i] = {reinterpret_cast<TESConditionItem*>(data), i + 1 < lines.size() && i + 1 != inherited ? &nodes[i + 1] : nullptr};
    }
    bool refused = false;
    TESCondition* const more = inherited && inherited < lines.size() ? reinterpret_cast<TESCondition*>(&nodes[inherited]) : nullptr;
    const bool answer = reinterpret_cast<TESCondition*>(nodes.data())->IsTrue(RefOf(subject), RefOf(target), refused, more);
    for (size_t i = 0; i < lines.size(); ++i) free(nodes[i].item);
    return answer;
}

int main() { return Serve(); }
