// Calls Skyrim's own condition functions, compiled from references/skyrim_decomp, on conditions sent as text.
#include "skyrim_shared/conditions/TESCondition_4a6fa0.h"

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
        ref->refCount = 0x200;
        ref->formType = FormType::ActorCharacter;
        g_refIds[ref] = id;
    }
    return ref;
}

static unsigned IdOf(const void* p)
{
    const auto found = g_refIds.find(p);
    return found == g_refIds.end() ? unsigned(reinterpret_cast<std::uintptr_t>(p)) : found->second;
}

[[noreturn]] static void NotModeled(const char* what)
{
    fprintf(stderr, "NOT MODELED: %s\n", what);
    exit(3);
}

template <unsigned I>
static bool Condition(TESObjectREFR* subject, void* p0, void* p1, double& value)
{
    return Ask(I, IdOf(subject), IdOf(p0), IdOf(p1), value);
}

ScriptFunctionInfo g_scriptFunctions[kFunctions];
static ScriptParamInfo g_params[kFunctions][2];

template <unsigned... I>
static void Fill(std::integer_sequence<unsigned, I...>)
{
    static ConditionFunction* const table[] = {&Condition<I>...};
    for (unsigned i = 0; i < kFunctions; ++i) {
        const Signature& s = g_signatures[i];
        if (!s.known) continue;
        for (int k = 0; k < 2; ++k) g_params[i][k].paramType = s.isRef[k] ? 4 : 1;
        g_scriptFunctions[i].needsReference = s.needsRef;
        g_scriptFunctions[i].numParams = std::uint16_t(s.params);
        g_scriptFunctions[i].params = g_params[i];
        g_scriptFunctions[i].condition = table[i];
    }
}

void Prepare() { Fill(std::make_integer_sequence<unsigned, kFunctions>{}); }

// The world's side of the engine: what a handle or an alias leads to.
static bool Resolve(unsigned id, NiPointer<TESObjectREFR>& out)
{
    TESObjectREFR* const ref = RefOf(id);
    if (ref) ref->IncRefCount();
    out.ptr = ref;
    return ref != nullptr;
}

template <>
bool BSPointerHandleManagerInterface<TESObjectREFR>::GetSmartPointer(const BSPointerHandle<TESObjectREFR>& handle, NiPointer<TESObjectREFR>& out)
{
    return Resolve(handle.handle, out);
}

template <>
bool BSPointerHandleManagerInterface<TESObjectREFR>::GetSmartPointer(BSPointerHandle<TESObjectREFR>& handle, NiPointer<TESObjectREFR>& out)
{
    return Resolve(handle.handle, out);
}

BSPointerHandle<TESObjectREFR> TESQuest::CreateRefHandleByAliasID(std::uint32_t alias)
{
    const auto found = g_aliases.find(alias);
    unsigned id = found == g_aliases.end() ? 0 : found->second;
    return *reinterpret_cast<BSPointerHandle<TESObjectREFR>*>(&id);
}

TESObjectREFR* TESObjectREFR::GetLinkedRef(BGSKeyword*) { NotModeled("linked reference"); }
BSPointerHandle<TESObjectREFR> BGSStoryEvent::GetRef_5329f0(std::uint32_t) const { NotModeled("story event"); }
BGSStoryEventManager::BGSStoryEventManager() {}
BGSStoryEventManager::~BGSStoryEventManager() {}
std::uint32_t BGSStoryEventManager::FindMember_533280(std::uint32_t, std::uint32_t) const { NotModeled("story event"); }
IPackageData* BGSPackageDataList::GetByUID(std::uint8_t) const { NotModeled("package data"); }
bool TESParameters::GetParamIsTESForm(std::uint32_t) const { NotModeled("package data"); }
BSFixedString::~BSFixedString() {}
extern const BSFixedString g_typeNameInt31e91a8{};
extern const BSFixedString g_typeNameFloat31e9198{};
extern const BSFixedString g_typeNameBool31e91a0{};
__declspec(thread) TESQuest* Script_tls_0x620;
__declspec(thread) BGSPackageDataList* Script_tls_0x640;
__declspec(thread) TESObjectREFR* Script_tls_0x648;
__declspec(thread) BGSStoryEvent* Script_tls_0x650;

bool Evaluate(const std::vector<Line>& lines, unsigned subject, unsigned target, unsigned quest)
{
    const size_t size = lines.size() + 1;
    auto* const items = static_cast<TESConditionItem*>(calloc(size, sizeof(TESConditionItem)));
    auto* const globals = static_cast<TESGlobal*>(calloc(size, sizeof(TESGlobal)));
    for (size_t i = 0; i < lines.size(); ++i) {
        const Line& line = lines[i];
        if (line.func >= kFunctions || !g_signatures[line.func].known) NotModeled("function without a signature");
        TESConditionItem& item = items[i];
        item.next = i + 1 < lines.size() ? &items[i + 1] : nullptr;
        item.data.flags = char(line.flags);
        item.data.object = static_cast<CONDITIONITEMOBJECT>(line.runOn);
        item.data.runOnRef.handle = line.ref;
        item.data.dataID = line.data;
        item.data.functionData.function.functionIndex = std::uint16_t(line.func);
        item.data.functionData.params[0] = NumberToParameter(line.p0);
        item.data.functionData.params[1] = NumberToParameter(line.p1);
        if (line.flags & 4) {
            globals[i].value = g_globals[line.global];
            item.data.comparisonValue.g = &globals[i];
        } else {
            item.data.comparisonValue.f = line.value;
        }
    }
    TESCondition condition{lines.empty() ? nullptr : items};
    ConditionCheckParams params{};
    params.actionRef = RefOf(subject);
    params.targetRef = RefOf(target);
    params.quest = reinterpret_cast<TESQuest*>(std::uintptr_t(quest));
    const bool answer = condition.IsTrue(params, ConditionItemIsTrue{});
    free(items);
    free(globals);
    return answer;
}

int main() { return Serve(); }
