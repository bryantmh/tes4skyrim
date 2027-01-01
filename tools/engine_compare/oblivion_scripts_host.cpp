// Runs Oblivion's own script runner, compiled from references/tes4decomp, on a script's original compiled bytes.
// Every command it reaches is written out with its arguments; a command that reads the world is answered from FACT lines.
// See: docs/plans/converter_confidence.md#commands
#define private public
#define protected public
#include "Oblivion/Interface/Interface.h"
#include "TESShared/MessageHandler.h"
#include "TESShared/TESForm.h"
#include "TESShared/TESGlobal.h"
#include "TESShared/TESObjectREFR.h"
#include "TESShared/TESQuest.h"
#include "TESShared/TESScript.h"
#include "TESShared/TESScriptCompiler.h"
#include "TESShared/TESScriptRunManager.h"
#include "TESShared/TESScriptShared.h"
#undef private
#undef protected

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#pragma warning(disable : 4074)
#pragma init_seg(compiler)

constexpr unsigned kFunctions = 370, kBlocks = 31, kSlots = 400;
extern SCRIPT_FUNCTION scriptFunctions[];
extern SCRIPT_FUNCTION g_akBlockTypeFunctions[];

static std::map<unsigned, TESForm*> g_forms;
static std::map<const void*, unsigned> g_ids;
static std::map<unsigned, ScriptLocals*> g_locals;
static std::map<std::string, double> g_facts;
static unsigned g_block;

int TypeOf(const void* form) { return g_ids.count(form) ? static_cast<const TESForm*>(form)->cFormType : 0; }

// An engine function the host lacks sits at address 0, so a crash names where the run left what is modeled.
static LONG WINAPI Crashed(EXCEPTION_POINTERS* crash)
{
    const DWORD* const stack = reinterpret_cast<DWORD*>(crash->ContextRecord->Esp);
    const DWORD base = DWORD(uintptr_t(GetModuleHandleA(nullptr)));
    printf("NOT MODELED crash at %lx, called from", DWORD(uintptr_t(crash->ExceptionRecord->ExceptionAddress)) - base);
    for (int i = 0, shown = 0; i < 200 && shown < 6; ++i)
        if (stack[i] > base && stack[i] < base + 0x400000) { printf(" %lx", stack[i] - base); ++shown; }
    printf("\n");
    fflush(stdout);
    _exit(3);
}

// The engine files' global objects are settings and caches built by parts the host lacks; they stay zero.
// This file's own globals are built first, which clears the engine files' entries from the startup table.
#pragma section(".CRT$XCT", long, read)
__declspec(allocate(".CRT$XCT")) void (*g_engineGlobals)() = nullptr;
extern void (*g_engineGlobalsEnd)();

static bool Begin()
{
    SetUnhandledExceptionFilter(&Crashed);
    DWORD before;
    const size_t size = (char*)&g_engineGlobalsEnd - (char*)&g_engineGlobals;
    VirtualProtect(&g_engineGlobals, size, PAGE_READWRITE, &before);
    memset(&g_engineGlobals, 0, size);
    return VirtualProtect(&g_engineGlobals, size, before, &before) != 0;
}

static const bool g_begun = Begin();

[[noreturn]] static void NotModeled(const char* what, unsigned detail)
{
    printf("NOT MODELED %s %u\n", what, detail);
    fflush(stdout);
    exit(3);
}

// The virtual functions a script reaches: whether a form can be carried or placed (slot 2A), and a reference's base
// object (5C), which is not known here. Any other ends the run.
template <unsigned I> struct Slot {
    void* Call()
    {
        const int type = TypeOf(this);
        if (I != 0x2A && I != 0x5C) NotModeled("virtual function", I);
        return reinterpret_cast<void*>(uintptr_t(I == 0x2A && type >= ACTI_ID && type <= SNDG_ID));
    }
};

template <unsigned... I> static void** VirtualTable(std::integer_sequence<unsigned, I...>)
{
    static void* table[] = {(void*)[] {
        void* (Slot<I>::*call)() = &Slot<I>::Call;
        void* address;
        memcpy(&address, &call, sizeof address);
        return address;
    }()...};
    return table;
}

static TESForm* FormOf(unsigned id, int type = 0)
{
    if (!id) return nullptr;
    TESForm*& form = g_forms[id];
    if (!form) {
        static void** const table = VirtualTable(std::make_integer_sequence<unsigned, kSlots>{});
        form = static_cast<TESForm*>(calloc(1, 0x400));
        *reinterpret_cast<void***>(form) = table;
        form->iFormID = id;
        form->iFormFlags = 1 << 14;
        g_ids[form] = id;
    }
    if (type) form->cFormType = ENUM_FORM_ID(type);
    return form;
}

// The engine's memory, text and message services, as plain as they can be; a warning is part of the result.
void* FormHeap_Allocate(unsigned int size) { return calloc(1, size); }
void FormHeap_Free(void* memory) { free(memory); }
char* BSstrcpy(char* to, const char* from) { return strcpy(to, from); }
bool Interface::IsDebugTextVisible() { return false; }
void Interface::PrintLine(const char*, ...) {}
static void Say(const char* format, va_list arguments)
{
    char text[0x400];
    vsnprintf(text, sizeof text, format, arguments);
    for (char* at = text; *at; ++at) if (*at < ' ') *at = ' ';
    printf("WARNING %s\n", text);
}

int MessageHandler::VSend(TES_MESSAGE_TYPES, const char* format, char* arguments)
{
    Say(format, arguments);
    return 0;
}

void (SendProgramFlowMessage)(const char* format, ...)
{
    va_list arguments;
    va_start(arguments, format);
    Say(format, arguments);
    va_end(arguments);
}

TESForm* TESForm::GetFormByNumericID(UInt32 id) { return FormOf(id); }

static ScriptLocals* LocalsOf(unsigned id)
{
    ScriptLocals*& locals = g_locals[id];
    if (!locals) {
        locals = static_cast<ScriptLocals*>(calloc(1, sizeof(ScriptLocals)));
        locals->m_pLocalList = new BSSimpleList<SCRIPT_LOCAL*>;
    }
    return locals;
}

// The world's side of the engine: no script here belongs to an item in someone's inventory.
TESObjectREFR* ExtraDataList::GetReferencePointer() { return nullptr; }
ScriptLocals* TESObjectREFR::GetScriptVariables() { return LocalsOf(iFormID); }

template <class T> static void Append(BSSimpleList<T*>& list, T* item)
{
    BSSimpleList<T*>* node = &list;
    while (node->m_pkNext) node = node->m_pkNext;
    if (node->m_item) node = node->m_pkNext = new BSSimpleList<T*>;
    node->m_item = item;
    node->m_pkNext = nullptr;
}

// Writes a command's arguments the way the engine itself decodes them.
static bool Arguments(const SCRIPT_FUNCTION& function, const char* data, UInt32& offset, TESObjectREFR* subject,
                      TESObjectREFR* container, Script* script, ScriptLocals* locals, std::string& text)
{
    if (!function.pParameters) return true;
    alignas(8) static char values[10][0x400];
    memset(values, 0, sizeof values);
    const int given = *reinterpret_cast<const UInt16*>(data + offset);
    const bool parsed = Script::ParseParameters(
        function.pParameters, data, offset, subject, container, script, locals, values[0], values[1], values[2],
        values[3], values[4], values[5], values[6], values[7], values[8], values[9]);
    char part[0x420];
    for (int i = 0; i < given && i < 10; ++i) {
        const SCRIPT_PARAM_TYPE type = function.pParameters[i].eParamType;
        if (type == SCRIPT_PARAM_FLOAT) snprintf(part, sizeof part, " %g", *reinterpret_cast<float*>(values[i]));
        else if (type == SCRIPT_PARAM_CHAR) snprintf(part, sizeof part, " \"%s\"", values[i]);
        else if (type == SCRIPT_PARAM_AXIS) snprintf(part, sizeof part, " '%c'", values[i][0]);
        else {
            const unsigned value = *reinterpret_cast<unsigned*>(values[i]);
            const auto form = g_ids.find(reinterpret_cast<const void*>(uintptr_t(value)));
            if (form != g_ids.end()) snprintf(part, sizeof part, " #%x", form->second);
            else snprintf(part, sizeof part, " %d", int(value));
        }
        text += part;
    }
    return parsed;
}

template <unsigned I>
static bool Command(const SCRIPT_PARAMETER*, const char* data, TESObjectREFR* subject, TESObjectREFR* container,
                    Script* script, ScriptLocals* locals, double& value, UInt32& offset)
{
    char head[64];
    snprintf(head, sizeof head, "%x %x", I, subject ? unsigned(subject->iFormID) : 0u);
    std::string text = head;
    const bool parsed = Arguments(scriptFunctions[I], data, offset, subject, container, script, locals, text);
    const auto fact = g_facts.find(text);
    value = fact == g_facts.end() ? 0.0 : fact->second;
    printf("%s %s\n", parsed ? "CALL" : "UNPARSED", text.c_str());
    return true;
}

// OnActivate's own function reads the form a script names after it and never compares it (TESScriptFunctions.cpp 6667).
template <unsigned I>
static bool Block(const SCRIPT_PARAMETER*, const char*, TESObjectREFR*, TESObjectREFR*, Script*, ScriptLocals*,
                  double& value, UInt32&)
{
    value = I == g_block;
    return true;
}

template <unsigned... I> static void FillCommands(std::integer_sequence<unsigned, I...>)
{
    ((scriptFunctions[I].pExecuteFunction = &Command<I>), ...);
}

template <unsigned... I> static void FillBlocks(std::integer_sequence<unsigned, I...>)
{
    ((g_akBlockTypeFunctions[I].pExecuteFunction = &Block<I>, g_akBlockTypeFunctions[I].bReferenceFunction = false), ...);
}

static std::vector<char> Bytes(const std::string& hex)
{
    std::vector<char> out;
    for (size_t i = 0; i + 1 < hex.size(); i += 2) out.push_back(char(std::stoi(hex.substr(i, 2), nullptr, 16)));
    return out;
}

// Runs the script once and writes every variable's value after it.
static void Run(std::vector<char>& bytes, const std::vector<std::pair<unsigned, unsigned>>& references, unsigned owner,
                unsigned subject)
{
    LocalsOf(owner);
    for (const auto& entry : g_locals) {
        TESForm* const form = FormOf(entry.first);
        if (TypeOf(form) == QUST_ID) reinterpret_cast<TESQuest*>(form)->pScriptLocals = entry.second;
    }
    Script* const script = static_cast<Script*>(calloc(1, sizeof(Script)));
    script->iFormFlags = 8;
    script->m_header.dataSize = UInt32(bytes.size());
    script->m_header.refObjectCount = UInt32(references.size());
    script->m_data = bytes.data();
    for (const auto& reference : references) {
        SCRIPT_REFERENCED_OBJECT* const object = new SCRIPT_REFERENCED_OBJECT;
        object->pForm = FormOf(reference.first);
        object->uiVariableID = reference.second;
        Append(script->listRefObjects, object);
    }
    ScriptRunner* const runner = static_cast<ScriptRunner*>(calloc(1, sizeof(ScriptRunner)));
    TESObjectREFR* const self = reinterpret_cast<TESObjectREFR*>(FormOf(subject));
    runner->Run(script, self, LocalsOf(owner), nullptr, false, false, false, 0.0f);
    for (const auto& entry : g_locals)
        for (auto* node = entry.second->m_pLocalList; node && node->m_item; node = node->m_pkNext)
            printf("LOCAL %x %x %.17g\n", entry.first, unsigned(node->m_item->uiID), node->m_item->fValue);
    printf("DONE %d\n", int(script->m_header.dataSize != 0));
    fflush(stdout);
}

// One script: BYTES <quest?> <hex>, REF <form|0> <variable id> per referenced object, then any number of runs.
int main()
{
    FillCommands(std::make_integer_sequence<unsigned, kFunctions>{});
    FillBlocks(std::make_integer_sequence<unsigned, kBlocks>{});
    static char line[1 << 20];
    std::vector<char> bytes;
    std::vector<std::pair<unsigned, unsigned>> references;
    while (fgets(line, sizeof line, stdin)) {
        std::istringstream in(line);
        std::string word, hex;
        in >> word >> std::hex;
        unsigned id = 0, variable = 0;
        if (word == "BYTES") {
            in >> hex;
            bytes = Bytes(hex);
            references.clear();
        } else if (word == "REF") {
            in >> id >> variable;
            references.push_back({id, variable});
        } else if (word == "TYPE") {
            in >> id >> variable;
            FormOf(id, int(variable));
        } else if (word == "CLEAR") {
            g_facts.clear();
            g_locals.clear();
        } else if (word == "VAR") {
            std::string text;
            bool whole = false;
            in >> id >> variable >> whole >> text;
            SCRIPT_LOCAL* const local = new SCRIPT_LOCAL;
            local->uiID = variable;
            local->bIsInteger = whole;
            local->fValue = atof(text.c_str());
            Append(*LocalsOf(id)->m_pLocalList, local);
        } else if (word == "FORMVAR") {
            unsigned form = 0;
            in >> id >> variable >> form;
            SCRIPT_LOCAL* const local = new SCRIPT_LOCAL;
            local->uiID = variable;
            local->bIsInteger = false;
            FormOf(form);
            Script::PutNumericIDInDouble(form, local->fValue);
            Append(*LocalsOf(id)->m_pLocalList, local);
        } else if (word == "GLOBAL") {
            std::string text;
            in >> id >> text;
            reinterpret_cast<TESGlobal*>(FormOf(id, GLOB_ID))->fValue = float(atof(text.c_str()));
        } else if (word == "FACTFORM") {
            std::string key;
            in >> id;
            std::getline(in >> std::ws, key);
            FormOf(id);
            g_facts[key] = 0.0;
            if (id) Script::PutNumericIDInDouble(id, g_facts[key]);
        } else if (word == "FACT") {
            std::string text, key;
            in >> text;
            std::getline(in >> std::ws, key);
            g_facts[key] = atof(text.c_str());
        } else if (word == "RUN") {
            unsigned owner = 0, subject = 0;
            in >> g_block >> owner >> subject;
            Run(bytes, references, owner, subject);
        }
    }
    return 0;
}
