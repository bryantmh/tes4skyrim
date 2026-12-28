#include "behavior_patch.h"

#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <cctype>
#include <cstring>
#include <fstream>
#include <map>
#include <regex>
#include <sstream>

#include "log.h"
#include "packfile.h"

namespace tesruntime {

namespace {

constexpr std::uint32_t kNone = 0xFFFFFFFFu;
constexpr std::int16_t kDisableCondition = 256;
const char* const kHandTypeVars[] = {"iRightHandType", "iLeftHandType", "iRightHandEquipped", "iLeftHandEquipped"};

std::string Lower(std::string s) {
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

bool ReadFile(const std::string& path, std::string& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    std::ostringstream ss;
    ss << f.rdbuf();
    out = ss.str();
    return true;
}

std::vector<std::string> ListDir(const std::string& dir, bool folders) {
    std::vector<std::string> out;
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA((dir + "\\*").c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return out;
    do {
        const std::string name = fd.cFileName;
        const bool isDir = (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        if (name == "." || name == "..") continue;
        if (isDir == folders) out.push_back(name);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
    std::sort(out.begin(), out.end(), [](const std::string& a, const std::string& b) { return Lower(a) < Lower(b); });
    return out;
}

void CollectPatches(const std::string& root, const std::string& source, const std::string& dir,
                    std::vector<BehaviorPatch>& out) {
    for (const std::string& name : ListDir(dir, false)) {
        if (Lower(name).size() < 5 || Lower(name).compare(name.size() - 5, 5, ".json") != 0) continue;
        std::string text, err;
        if (!ReadFile(dir + "\\" + name, text)) continue;
        BehaviorPatch p;
        p.source = source;
        p.spec = Json::Parse(text, &err);
        if (!err.empty() || p.spec["version"].asInt() != 1) {
            Log("behavior: %s\\%s unreadable (%s), skipped", dir.c_str(), name.c_str(), err.c_str());
            continue;
        }
        p.target = BehaviorKey(p.spec["target"].asString());
        const std::string objects = p.spec["objects"].asString();
        if (!objects.empty() && !ReadFile(dir + "\\" + objects, p.objects)) {
            Log("behavior: %s\\%s names a missing objects file %s, skipped", dir.c_str(), name.c_str(), objects.c_str());
            continue;
        }
        out.push_back(std::move(p));
    }
    for (const std::string& sub : ListDir(dir, true)) CollectPatches(root, source, dir + "\\" + sub, out);
}

// ------------------------------------------------------------------ applier --

class Applier {
public:
    Applier(Packfile& pf, const BehaviorPatch& patch) : pf_(pf), patch_(patch), spec_(patch.spec) {}

    bool Run(std::string& why) {
        IndexNames();
        if (!MapTables(why) || !AbsorbObjects(why)) return false;
        for (const Json& op : spec_["ops"].items())
            if (!Apply(op, why)) return false;
        return true;
    }

private:
    // ---- lookups --------------------------------------------------------
    std::uint32_t Member(std::uint32_t obj, const char* m) const { return pf_.MemberAt(obj, m); }

    std::string Name(std::uint32_t obj) const {
        const std::uint32_t at = Member(obj, "name");
        const HkMember* m = FindHkMember(pf_.ClassAt(obj), "name");
        return at == kNone || !m || m->type != HkType::TYPE_STRINGPTR ? std::string() : pf_.String(at);
    }

    void IndexNames() {
        for (const auto& [off, cls] : pf_.Objects()) {
            const std::string n = Name(off);
            if (!n.empty()) named_[cls + "|" + n].push_back(off);
        }
    }

    std::uint32_t First(const char* cls) const {
        const auto all = pf_.OfClass(cls);
        return all.empty() ? kNone : all.front();
    }

    // An element of the array member `m` of `obj`: its offset, or kNone.
    std::uint32_t Element(std::uint32_t obj, const HkMember& m, int index) const {
        const std::uint32_t at = obj + m.offset;
        if (index < 0 || index >= pf_.ArraySize(at)) return kNone;
        return pf_.ArrayData(at) + static_cast<std::uint32_t>(index) * HkElementSize(m);
    }

    std::uint32_t ResolveAnchor(const Json& a) const {
        auto it = named_.find(a["class"].asString() + "|" + a["name"].asString());
        if (it == named_.end() || it->second.size() != 1) return kNone;
        std::uint32_t cur = it->second.front();
        const HkClass* cls = pf_.ClassAt(cur);
        const auto& path = a["path"].items();
        for (std::size_t i = 0; i < path.size() && cur != kNone; ++i) {
            const HkMember* m = FindHkMember(cls, path[i].asString());
            if (!m) return kNone;
            const bool indexed = i + 1 < path.size() && path[i + 1].isNumber();
            if (m->type == HkType::TYPE_ARRAY && indexed) {
                const std::uint32_t el = Element(cur, *m, path[++i].asInt());
                if (el == kNone) return kNone;
                if (m->subtype == HkType::TYPE_POINTER) {
                    cur = pf_.Pointer(el);
                    cls = pf_.ClassAt(cur);
                } else {
                    cur = el;
                    cls = FindHkClass(m->cls);
                }
            } else if (m->type == HkType::TYPE_POINTER) {
                cur = pf_.Pointer(cur + m->offset);
                cls = pf_.ClassAt(cur);
            } else {
                return kNone;
            }
        }
        return cur;
    }

    // A ref: "#id" (a new object), an anchor object, or null. False when it names nothing.
    bool ResolveRef(const Json& r, std::uint32_t& out) const {
        if (r.isNull()) { out = kNone; return true; }
        if (r.isString()) {
            auto it = refs_.find(r.asString());
            out = it == refs_.end() ? kNone : it->second;
        } else {
            out = ResolveAnchor(r);
        }
        return out != kNone;
    }

    std::vector<std::uint32_t> States(std::uint32_t machine) const {
        std::vector<std::uint32_t> out;
        const std::uint32_t at = Member(machine, "states");
        if (at == kNone) return out;
        for (std::int32_t i = 0; i < pf_.ArraySize(at); ++i) out.push_back(pf_.Pointer(pf_.ArrayData(at) + 8u * i));
        return out;
    }

    std::uint32_t StateWhere(std::uint32_t machine, const std::string* name, int id) const {
        for (std::uint32_t s : States(machine)) {
            if (s == kNone) continue;
            if (name ? Name(s) == *name : pf_.I32(Member(s, "stateId")) == id) return s;
        }
        return kNone;
    }

    std::uint32_t MachineOf(std::uint32_t state) const {
        for (std::uint32_t m : pf_.OfClass("hkbStateMachine"))
            for (std::uint32_t s : States(m))
                if (s == state) return m;
        return kNone;
    }

    std::vector<std::string> StringArray(std::uint32_t obj, const char* member) const {
        std::vector<std::string> out;
        const std::uint32_t at = obj == kNone ? kNone : Member(obj, member);
        if (at == kNone) return out;
        for (std::int32_t i = 0; i < pf_.ArraySize(at); ++i) out.push_back(pf_.String(pf_.ArrayData(at) + 8u * i));
        return out;
    }

    std::string BoundVariable(std::uint32_t obj, const char* member) const {
        const std::uint32_t at = Member(obj, "variableBindingSet");
        const std::uint32_t set = at == kNone ? kNone : pf_.Pointer(at);
        if (set == kNone) return {};
        const HkMember* bindings = FindHkMember(pf_.ClassAt(set), "bindings");
        const HkClass* bc = FindHkClass("hkbVariableBindingSetBinding");
        const auto names = StringArray(First("hkbBehaviorGraphStringData"), "variableNames");
        for (int i = 0;; ++i) {
            const std::uint32_t b = Element(set, *bindings, i);
            if (b == kNone) return {};
            if (pf_.String(b + FindHkMember(bc, "memberPath")->offset) != member) continue;
            const std::int32_t v = pf_.I32(b + FindHkMember(bc, "variableIndex")->offset);
            return v >= 0 && v < static_cast<std::int32_t>(names.size()) ? names[v] : std::string();
        }
    }

    // ---- tables ---------------------------------------------------------
    std::int32_t AppendString(std::uint32_t obj, const char* member, const std::string& s) {
        const std::uint32_t at = Member(obj, member);
        const std::int32_t index = pf_.ArraySize(at);
        pf_.SetString(pf_.ArrayInsert(at, 8, -1, 1), s);
        return index;
    }

    std::uint32_t AppendStruct(std::uint32_t obj, const char* member) {
        const HkMember* m = FindHkMember(pf_.ClassAt(obj), member);
        return pf_.ArrayInsert(obj + m->offset, HkElementSize(*m), -1, 1);
    }

    std::int32_t Event(const std::string& name) {
        const std::uint32_t strings = First("hkbBehaviorGraphStringData");
        const auto names = StringArray(strings, "eventNames");
        for (std::size_t i = 0; i < names.size(); ++i)
            if (names[i] == name) return static_cast<std::int32_t>(i);
        AppendStruct(First("hkbBehaviorGraphData"), "eventInfos");
        return AppendString(strings, "eventNames", name);
    }

    std::int32_t Variable(const std::string& name, int type, std::int32_t value) {
        const std::uint32_t strings = First("hkbBehaviorGraphStringData");
        const auto names = StringArray(strings, "variableNames");
        for (std::size_t i = 0; i < names.size(); ++i)
            if (names[i] == name) return static_cast<std::int32_t>(i);
        const std::uint32_t data = First("hkbBehaviorGraphData");
        const std::uint32_t info = AppendStruct(data, "variableInfos");
        pf_.SetU8(info + FindHkMember(FindHkClass("hkbVariableInfo"), "type")->offset, static_cast<std::uint8_t>(type));
        const std::uint32_t values = pf_.Pointer(Member(data, "variableInitialValues"));
        pf_.SetI32(AppendStruct(values, "wordVariableValues"), value);
        return AppendString(strings, "variableNames", name);
    }

    bool MapTables(std::string& why) {
        const bool graph = First("hkbBehaviorGraphStringData") != kNone;
        for (const Json& e : spec_["events"].items()) events_.push_back(graph ? Event(e.asString()) : -1);
        for (const Json& v : spec_["variables"].items())
            variables_.push_back(graph ? Variable(v.at(0).asString(), v.at(1).asInt(), v.at(2).asInt()) : -1);
        const auto props = StringArray(First("hkbBehaviorGraphStringData"), "characterPropertyNames");
        for (const Json& p : spec_["properties"].items()) {
            auto it = std::find(props.begin(), props.end(), p.asString());
            if (it == props.end()) { why = "no character property " + p.asString(); return false; }
            properties_.push_back(static_cast<std::int32_t>(it - props.begin()));
        }
        return true;
    }

    // ---- new objects ----------------------------------------------------
    static bool IsEventStruct(const char* cls) {
        return !std::strcmp(cls, "hkbEventProperty") || !std::strcmp(cls, "hkbEvent") || !std::strcmp(cls, "hkbEventBase");
    }

    static bool IsEventId(const std::string& n) {
        auto ends = [&](const char* s) { const std::size_t k = std::strlen(s); return n.size() >= k && n.compare(n.size() - k, k, s) == 0; };
        return n == "eventId" || ends("EventId") || ends("EventIndex");
    }

    void Remap(std::uint32_t at, const std::vector<std::int32_t>& table) {
        const std::int32_t v = pf_.I32(at);
        if (v >= 0 && v < static_cast<std::int32_t>(table.size())) pf_.SetI32(at, table[v]);
    }

    void RemapBinding(std::uint32_t at) {
        const HkClass* bc = FindHkClass("hkbVariableBindingSetBinding");
        const bool property = pf_.U8(at + FindHkMember(bc, "bindingType")->offset) == 1;
        Remap(at + FindHkMember(bc, "variableIndex")->offset, property ? properties_ : variables_);
    }

    void RemapStruct(std::uint32_t at, const HkClass* cls) {
        ForEachHkMember(cls, [&](const HkMember& m) {
            if (m.ignored) return;
            const std::uint32_t p = at + m.offset;
            if (m.type == HkType::TYPE_STRUCT) {
                if (IsEventStruct(m.cls)) Remap(p, events_);
                else RemapStruct(p, FindHkClass(m.cls));
            } else if (m.type == HkType::TYPE_ARRAY && m.subtype == HkType::TYPE_STRUCT) {
                const std::uint32_t data = pf_.ArrayData(p);
                const std::uint32_t size = HkElementSize(m);
                for (std::int32_t i = 0; data != kNone && i < pf_.ArraySize(p); ++i) {
                    const std::uint32_t el = data + size * static_cast<std::uint32_t>(i);
                    if (IsEventStruct(m.cls)) Remap(el, events_);
                    else if (!std::strcmp(m.cls, "hkbVariableBindingSetBinding")) RemapBinding(el);
                    else RemapStruct(el, FindHkClass(m.cls));
                }
            } else if (m.type == HkType::TYPE_INT32) {
                const std::string n = m.name;
                if (IsEventId(n)) Remap(p, events_);
                else if (n == "syncVariableIndex" || n == "assignmentVariableIndex") Remap(p, variables_);
            }
        });
    }

    bool AbsorbObjects(std::string& why) {
        if (patch_.objects.empty()) return true;
        Packfile objects;
        if (!objects.Parse(patch_.objects, &why)) return false;
        const HkMember* nv = FindHkMember(FindHkClass("hkRootLevelContainer"), "namedVariants");
        const HkClass* nvc = FindHkClass("hkRootLevelContainerNamedVariant");
        std::map<std::string, std::uint32_t> ids;
        for (std::int32_t i = 0; i < objects.ArraySize(nv->offset); ++i) {
            const std::uint32_t el = objects.ArrayData(nv->offset) + nvc->size * static_cast<std::uint32_t>(i);
            ids[objects.String(el)] = objects.Pointer(el + FindHkMember(nvc, "variant")->offset);
        }
        std::map<std::uint32_t, std::uint32_t> redirect;
        for (const auto& [id, anchor] : spec_["stubs"].fields()) {
            const std::uint32_t at = ResolveAnchor(anchor);
            if (at == kNone || !ids.count(id)) { why = "anchor of " + id + " not found"; return false; }
            redirect[ids[id]] = at;
            refs_[id] = at;
        }
        const std::uint32_t base = pf_.Absorb(objects, redirect, {0});
        for (const auto& [id, off] : ids) {
            if (redirect.count(off)) continue;
            refs_[id] = off + base;
            RemapStruct(off + base, FindHkClass(objects.Objects().at(off)));
        }
        return true;
    }

    // ---- edits ----------------------------------------------------------
    std::uint32_t Expression(const std::string& expr) {
        const std::uint32_t c = pf_.NewObject(FindHkClass("hkbExpressionCondition"));
        pf_.SetString(Member(c, "expression"), expr);
        return c;
    }

    std::string ConditionText(std::uint32_t cond) const {
        return cond == kNone ? std::string("\x01null") : pf_.String(Member(cond, "expression"));
    }

    std::int32_t AddState(std::uint32_t machine, const std::string& name, const Json& id, std::uint32_t gen) {
        const std::uint32_t existing = StateWhere(machine, &name, 0);
        if (existing != kNone) return pf_.I32(Member(existing, "stateId"));
        std::int32_t sid = id.asInt();
        if (id.isNull()) {
            sid = 0;
            for (std::uint32_t s : States(machine)) sid = std::max(sid, pf_.I32(Member(s, "stateId")) + 1);
        }
        const std::uint32_t st = pf_.NewObject(FindHkClass("hkbStateMachineStateInfo"));
        pf_.SetPointer(Member(st, "generator"), gen);
        pf_.SetString(Member(st, "name"), name);
        pf_.SetI32(Member(st, "stateId"), sid);
        pf_.SetF32(Member(st, "probability"), 1.0f);
        pf_.SetU8(Member(st, "enable"), 1);
        pf_.SetPointer(pf_.ArrayInsert(Member(machine, "states"), 8, -1, 1), st);
        return sid;
    }

    // The first transition of `array`, else of `machine` (wildcards, then
    // each state in order), else of the file: humanoid_graph._template_transition.
    std::uint32_t TemplateTransition(std::uint32_t array, std::uint32_t machine) const {
        const HkMember* t = FindHkMember(FindHkClass("hkbStateMachineTransitionInfoArray"), "transitions");
        std::vector<std::uint32_t> arrays = {array, pf_.Pointer(Member(machine, "wildcardTransitions"))};
        for (std::uint32_t s : States(machine)) arrays.push_back(s == kNone ? kNone : pf_.Pointer(Member(s, "transitions")));
        for (std::uint32_t a : pf_.OfClass("hkbStateMachineTransitionInfoArray")) arrays.push_back(a);
        for (std::uint32_t a : arrays)
            if (a != kNone && Element(a, *t, 0) != kNone) return Element(a, *t, 0);
        return kNone;
    }

    bool AddTransition(const Json& op, std::string& why) {
        const bool wildcard = op.has("wildcard");
        std::uint32_t machine = kNone, holder = kNone;
        if (wildcard) {
            if (!ResolveRef(op["wildcard"], machine)) { why = "no wildcard machine"; return false; }
            holder = machine;
        } else {
            if (!ResolveRef(op["state"]["machine"], machine)) { why = "no machine for a transition"; return false; }
            const std::string sname = op["state"]["state"].asString();
            holder = StateWhere(machine, &sname, 0);
            if (holder == kNone) { why = "no state " + sname; return false; }
        }
        const std::string to = op["to"].asString();
        const std::uint32_t target = StateWhere(machine, &to, 0);
        if (target == kNone) { why = "no target state " + to; return false; }
        const std::int32_t eventId = Event(op["event"].asString());
        const std::int32_t toId = pf_.I32(Member(target, "stateId"));
        const std::string cond = op["condition"].isNull() ? std::string("\x01null") : op["condition"].asString();

        const std::uint32_t slot = Member(holder, wildcard ? "wildcardTransitions" : "transitions");
        std::uint32_t array = pf_.Pointer(slot);
        const HkClass* tc = FindHkClass("hkbStateMachineTransitionInfo");
        const HkMember* tm = FindHkMember(FindHkClass("hkbStateMachineTransitionInfoArray"), "transitions");
        auto field = [&](std::uint32_t t, const char* m) { return t + FindHkMember(tc, m)->offset; };
        for (int i = 0; array != kNone && Element(array, *tm, i) != kNone; ++i) {
            const std::uint32_t t = Element(array, *tm, i);
            if (pf_.I32(field(t, "eventId")) == eventId && pf_.I32(field(t, "toStateId")) == toId &&
                ConditionText(pf_.Pointer(field(t, "condition"))) == cond)
                return true;
        }
        const std::uint32_t tpl = TemplateTransition(array, machine);
        if (tpl == kNone) { why = "no transition to copy the layout from"; return false; }
        std::vector<std::uint8_t> bytes(pf_.Bytes(tpl), pf_.Bytes(tpl) + tc->size);
        std::uint32_t effect = pf_.Pointer(field(tpl, "transition"));
        if (op.has("effect") && !ResolveRef(op["effect"], effect)) { why = "no transition effect"; return false; }
        if (array == kNone) {
            array = pf_.NewObject(FindHkClass("hkbStateMachineTransitionInfoArray"));
            pf_.SetPointer(slot, array);
        }
        const std::uint32_t t = pf_.ArrayInsert(array + tm->offset, tc->size, op["first"].asBool() ? 0 : -1, 1);
        for (std::uint32_t i = 0; i < tc->size; ++i) pf_.SetU8(t + i, bytes[i]);
        pf_.SetPointer(field(t, "transition"), effect);
        pf_.SetPointer(field(t, "condition"), op["condition"].isNull() ? kNone : Expression(cond));
        pf_.SetI32(field(t, "eventId"), eventId);
        pf_.SetI32(field(t, "toStateId"), toId);
        pf_.SetI32(field(t, "fromNestedStateId"), 0);
        pf_.SetI32(field(t, "toNestedStateId"), 0);
        pf_.SetI16(field(t, "priority"), static_cast<std::int16_t>(op["priority"].asInt()));
        pf_.SetI16(field(t, "flags"), static_cast<std::int16_t>(op["flags"].asInt()));
        return true;
    }

    // Every transition element (offset) in the file whose event is `eventId`.
    std::vector<std::uint32_t> TransitionsOn(std::int32_t eventId) const {
        std::vector<std::uint32_t> out;
        const HkClass* tc = FindHkClass("hkbStateMachineTransitionInfo");
        const HkMember* tm = FindHkMember(FindHkClass("hkbStateMachineTransitionInfoArray"), "transitions");
        const std::uint32_t ev = FindHkMember(tc, "eventId")->offset;
        for (std::uint32_t a : pf_.OfClass("hkbStateMachineTransitionInfoArray"))
            for (int i = 0; Element(a, *tm, i) != kNone; ++i)
                if (pf_.I32(Element(a, *tm, i) + ev) == eventId) out.push_back(Element(a, *tm, i));
        return out;
    }

    void Gate(const Json& op) {
        const HkClass* tc = FindHkClass("hkbStateMachineTransitionInfo");
        const std::uint32_t cond = FindHkMember(tc, "condition")->offset;
        const std::uint32_t flags = FindHkMember(tc, "flags")->offset;
        for (std::uint32_t t : TransitionsOn(Event(op["event"].asString()))) {
            if (pf_.Pointer(t + cond) != kNone) continue;
            pf_.SetPointer(t + cond, Expression(op["condition"].asString()));
            pf_.SetI16(t + flags, static_cast<std::int16_t>(pf_.I16(t + flags) & ~kDisableCondition));
        }
    }

    void Widen(const Json& op) {
        const std::string o = std::to_string(op["old"].asInt()), n = std::to_string(op["new"].asInt());
        const std::regex ne("\\((i(?:Right|Left)HandType) != " + o + "\\)");
        const std::regex eq("\\((i(?:Right|Left)HandType) == " + o + "\\)");
        const std::regex whole("^(i(?:Right|Left)HandType) == " + o + "$");
        std::vector<std::uint32_t> skip;
        const std::uint32_t cond = FindHkMember(FindHkClass("hkbStateMachineTransitionInfo"), "condition")->offset;
        for (const Json& e : op["skip"].items()) {
            const auto names = StringArray(First("hkbBehaviorGraphStringData"), "eventNames");
            if (std::find(names.begin(), names.end(), e.asString()) == names.end()) continue;
            for (std::uint32_t t : TransitionsOn(Event(e.asString()))) skip.push_back(pf_.Pointer(t + cond));
        }
        for (std::uint32_t c : pf_.OfClass("hkbExpressionCondition")) {
            const std::string expr = pf_.String(Member(c, "expression"));
            std::string out = std::regex_replace(expr, ne, "(($1 != " + o + ") && ($1 != " + n + "))");
            if (std::find(skip.begin(), skip.end(), c) == skip.end()) {
                out = std::regex_replace(out, eq, "(($1 == " + o + ") || ($1 == " + n + "))");
                out = std::regex_replace(out, whole, "($1 == " + o + ") || ($1 == " + n + ")");
            }
            if (out != expr) pf_.SetString(Member(c, "expression"), out);
        }
    }

    bool Slots(const Json& op, std::string& why) {
        const int type = op["type"].asInt(), last = op["last"].asInt();
        std::map<std::string, std::uint32_t> replace;
        for (const auto& [name, ref] : op["replace"].fields())
            if (!ResolveRef(ref, replace[name])) { why = "no generator for slot " + name; return false; }
        auto handType = [&](std::uint32_t obj, const char* member) {
            const std::string v = BoundVariable(obj, member);
            for (const char* h : kHandTypeVars) if (v == h) return true;
            return false;
        };
        for (std::uint32_t el : pf_.OfClass("hkbManualSelectorGenerator")) {
            if (!handType(el, "selectedGeneratorIndex")) continue;
            const std::string name = Name(el);
            const std::uint32_t at = Member(el, "generators");
            std::vector<std::uint32_t> gens;
            for (std::int32_t i = 0; i < pf_.ArraySize(at); ++i) gens.push_back(pf_.Pointer(pf_.ArrayData(at) + 8u * i));
            const std::int32_t size = static_cast<std::int32_t>(gens.size());
            if (gens.empty() || (!replace.count(name) && !(last < size && size <= type))) continue;
            while (static_cast<int>(gens.size()) <= type) gens.push_back(gens.back());
            gens[type] = replace.count(name) ? replace[name] : gens[last];
            if (size < static_cast<std::int32_t>(gens.size())) pf_.ArrayInsert(at, 8, -1, static_cast<std::int32_t>(gens.size()) - size);
            for (std::size_t i = 0; i < gens.size(); ++i) pf_.SetPointer(pf_.ArrayData(at) + 8u * static_cast<std::uint32_t>(i), gens[i]);
        }
        for (std::uint32_t el : pf_.OfClass("hkbStateMachine")) {
            if (!handType(el, "startStateId")) continue;
            const std::string name = Name(el);
            const std::uint32_t lastState = StateWhere(el, nullptr, last);
            if (!replace.count(name) && lastState == kNone) continue;
            const std::uint32_t gen = replace.count(name) ? replace[name] : pf_.Pointer(Member(lastState, "generator"));
            const std::string ours = "TES4Type" + std::to_string(type) + "_" + name;
            const std::uint32_t stale = StateWhere(el, nullptr, type);
            if (stale == kNone) {
                AddState(el, ours, Json(static_cast<double>(type)), gen);
            } else if (replace.count(name) || Name(stale) != ours) {
                pf_.SetPointer(Member(stale, "generator"), gen);
                pf_.SetString(Member(stale, "name"), ours);
            }
        }
        return true;
    }

    void Animations(const Json& op) {
        const std::uint32_t strings = First("hkbCharacterStringData");
        if (strings == kNone) return;
        std::vector<std::string> have;
        for (const std::string& n : StringArray(strings, "animationNames")) have.push_back(Lower(n));
        for (const Json& n : op["names"].items()) {
            if (std::find(have.begin(), have.end(), Lower(n.asString())) != have.end()) continue;
            have.push_back(Lower(n.asString()));
            AppendString(strings, "animationNames", n.asString());
        }
    }

    bool Apply(const Json& op, std::string& why) {
        const std::string kind = op["op"].asString();
        std::uint32_t a = kNone, b = kNone;
        if (kind == "state") {
            if (!ResolveRef(op["machine"], a) || !ResolveRef(op["generator"], b)) { why = "state " + op["name"].asString() + ": unresolved"; return false; }
            AddState(a, op["name"].asString(), op["id"], b);
            return true;
        }
        if (kind == "transition") return AddTransition(op, why);
        if (kind == "gate") { Gate(op); return true; }
        if (kind == "widen") { Widen(op); return true; }
        if (kind == "slots") return Slots(op, why);
        if (kind == "animations") { Animations(op); return true; }
        if (kind == "generator") {
            if (!ResolveRef(op["selector"], a) || !ResolveRef(op["generator"], b)) { why = "generator: unresolved"; return false; }
            const std::string member = op["member"].asString("generators");
            pf_.SetPointer(pf_.ArrayInsert(Member(a, member.c_str()), 8, -1, 1), b);
            return true;
        }
        why = "unknown op " + kind;
        return false;
    }

    Packfile& pf_;
    const BehaviorPatch& patch_;
    const Json& spec_;
    std::map<std::string, std::vector<std::uint32_t>> named_;
    std::map<std::string, std::uint32_t> refs_;
    std::vector<std::int32_t> events_, variables_, properties_;
};

}  // namespace

std::string BehaviorKey(const std::string& path) {
    std::string s = Lower(path);
    std::replace(s.begin(), s.end(), '/', '\\');
    for (const char* prefix : {"data\\", "meshes\\"})
        if (s.compare(0, std::strlen(prefix), prefix) == 0) s.erase(0, std::strlen(prefix));
    return s;
}

bool ClaimOf(const Json& item, std::string& set, int& precedence) {
    const Json& claim = item["claim"];
    if (!claim.isObject()) return false;
    set = Lower(claim["set"].asString());
    precedence = claim["precedence"].asInt();
    return !set.empty();
}

void NoteClaim(const Json& item, std::map<std::string, int>& best) {
    std::string set;
    int precedence = 0;
    if (!ClaimOf(item, set, precedence)) return;
    auto it = best.find(set);
    if (it == best.end() || it->second < precedence) best[set] = precedence;
}

bool LosesClaim(const Json& item, const std::map<std::string, int>& best) {
    std::string set;
    int precedence = 0;
    if (!ClaimOf(item, set, precedence)) return false;
    auto it = best.find(set);
    return it != best.end() && precedence < it->second;
}

// Every patch under `dir`, less those whose set another plugin claims at a higher precedence.
std::vector<BehaviorPatch> LoadBehaviorPatches(const std::string& dir) {
    std::vector<BehaviorPatch> all, out;
    for (const std::string& source : ListDir(dir, true)) CollectPatches(dir, source, dir + "\\" + source, all);
    std::map<std::string, int> best;
    for (const BehaviorPatch& p : all) NoteClaim(p.spec, best);
    for (BehaviorPatch& p : all) {
        if (LosesClaim(p.spec, best)) {
            Log("claim: %s from %s dropped; a higher claim ships it", p.target.c_str(), p.source.c_str());
            continue;
        }
        out.push_back(std::move(p));
    }
    return out;
}

bool ApplyBehaviorPatches(const std::string& key, const std::string& base,
                          const std::vector<BehaviorPatch>& patches, std::string& out) {
    out.clear();
    Packfile pf;
    std::string err;
    bool any = false, parsed = false;
    for (const BehaviorPatch& p : patches) {
        if (p.target != key) continue;
        if (!parsed && !pf.Parse(base, &err)) {
            Log("behavior: %s is not a 64-bit packfile (%s); left as loaded", key.c_str(), err.c_str());
            return false;
        }
        parsed = true;
        Packfile work = pf;
        std::string why;
        if (!Applier(work, p).Run(why)) {
            Log("behavior: %s from %s NOT applied: %s", key.c_str(), p.source.c_str(), why.c_str());
            continue;
        }
        pf = std::move(work);
        any = true;
        Log("behavior: %s patched by %s", key.c_str(), p.source.c_str());
    }
    if (any) out = pf.Write();
    return any;
}

std::vector<std::string> PatchedAnimationNames(const std::string& key, std::vector<std::string> names,
                                               const std::vector<BehaviorPatch>& patches) {
    std::vector<std::string> have;
    for (const std::string& n : names) have.push_back(Lower(n));
    for (const BehaviorPatch& p : patches) {
        if (p.target != key) continue;
        for (const Json& op : p.spec["ops"].items()) {
            if (op["op"].asString() != "animations") continue;
            for (const Json& n : op["names"].items()) {
                if (std::find(have.begin(), have.end(), Lower(n.asString())) != have.end()) continue;
                have.push_back(Lower(n.asString()));
                names.push_back(n.asString());
            }
        }
    }
    return names;
}

std::vector<std::string> CharacterAnimationNames(const std::string& bytes) {
    std::vector<std::string> out;
    Packfile pf;
    if (!pf.Parse(bytes, nullptr)) return out;
    const auto all = pf.OfClass("hkbCharacterStringData");
    if (all.empty()) return out;
    const std::uint32_t at = pf.MemberAt(all.front(), "animationNames");
    for (std::int32_t i = 0; i < pf.ArraySize(at); ++i) out.push_back(pf.String(pf.ArrayData(at) + 8u * i));
    return out;
}

}  // namespace tesruntime
