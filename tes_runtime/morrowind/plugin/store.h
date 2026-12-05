// The TES3 dialogue the runtime filters over, read from the export text.
//
// Loaded once on kMessage_DataLoaded from
// Data\SKSE\Plugins\MorrowindRuntime\<plugin>\{DIAL,INFO}.txt -- the same
// KEY=VALUE blocks tes4_export writes, so there is no second format to keep in
// step with the exporter.
// See: docs/reference/morrowind_dialogue_format.md

#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

namespace tesruntime::mw {

// Which of the five kinds a topic is; DIAL.DATA's first byte.
enum class DialType { Topic, Voice, Greeting, Persuasion, Journal, Unknown };

// One SCVR filter. `function` is the rule's kind letter ('1' numbered, '2'
// global, '3' local, '4' journal, ...); `index` is the numbered function when
// that kind is '1', else -1.
struct Condition {
    char        function = 0;
    char        varType = 0;
    char        comparison = 0;
    int         index = -1;
    std::string variable;
    bool        isFloat = false;
    float       valueFloat = 0.0f;
    std::int32_t valueInt = 0;
};

// One response. Identity is (topic, id): 99 ids repeat ACROSS topics in
// Morrowind.esm, so `id` alone is not unique.
// See: docs/reference/morrowind_dialogue_format.md#info-identity
struct Info {
    // The sidecar that staged it: a sibling plugin's response is never
    // offered. See scope.h.
    int         layer = -1;
    std::string id;
    std::string topic;
    // The response it follows (PNAM), which OpenMW's InfoOrder places it by.
    std::string prev;
    // A tombstone: this plugin deletes the response of this id.
    bool        deleted = false;
    DialType    type = DialType::Unknown;
    int         disposition = 0;
    int         journalIndex = 0;
    int         rank = -1;
    int         gender = -1;
    int         pcRank = -1;
    bool        factionLess = false;
    std::string actor;
    std::string race;
    std::string clazz;
    std::string faction;
    std::string cell;
    std::string pcFaction;
    std::string voice;
    std::string response;
    std::string resultScript;
    std::string questStatus;
    std::vector<Condition> conditions;
};

// A topic: every sidecar's responses, and the order each view offers them in.
// Morrowind takes the FIRST match, so that order IS the filter precedence.
struct Topic {
    std::string       id;
    DialType          type = DialType::Unknown;
    // Every sidecar's responses, masters' first, each in file order.
    std::vector<Info> infos;
    // Per view: `infos` merged by OpenMW's InfoOrder over the sidecars that
    // view sees, deleted ones removed. Built by OrderTopic.
    std::vector<std::vector<const Info*>> views;
    // Every sidecar that stages this DIAL.
    std::vector<int>  layers;
};

// Whether any sidecar staging `topic` is visible to the current layer.
bool TopicVisible(const Topic& topic);

// Merges `topic.infos` into `topic.views`, as OpenMW's Dialogue::readInfo
// and setUp do for each plugin in load order. LoadStore calls it for every
// topic; a test that fills `infos` by hand calls it itself.
// See: docs/plans/morrowind_object_scripts.md#cumulative-gather-must-go
void OrderTopic(Topic& topic);

// The responses the current layer's view offers from `topic`, in order.
const std::vector<const Info*>& ViewInfos(const Topic& topic);

struct StoreStats {
    std::size_t files = 0;
    std::size_t topics = 0;
    std::size_t infos = 0;
    std::size_t scripts = 0;
};

// Reads every sidecar under Data\SKSE\Plugins\LegacyRuntime. Safe to call
// again; the previous contents are dropped first.
StoreStats LoadStore();

// The same, from a caller-named root, so the loader is testable with no game
// install. `root` holds one subfolder per plugin, and sits in
// `<Data>\SKSE\Plugins\`, whose plugins' headers say who sees whom.
StoreStats LoadStoreFrom(const std::string& root);

// The loaded topics, keyed by their lowercased id -- every sidecar's, so a
// caller listing them skips what TopicVisible rejects.
const std::unordered_map<std::string, Topic>& Topics();

// The topic with this id, or null when no visible sidecar stages it.
// Case-insensitive, as TES3 ids are.
const Topic* FindTopic(const std::string& id);

// Reverses tes4_export's escaping: \\ \n \r \t.
std::string Unescape(const std::string& text);

// Parses one KEY=VALUE export file into records. Exposed for the tests.
std::vector<std::unordered_map<std::string, std::string>> ParseExport(
    const std::string& text);

// The old runtime folder whose per-plugin sidecars a build before
// LegacyRuntime staged, read when `root` has no folder of the same name.
// See: docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths
constexpr const char* kOldSidecarRoot = "MorrowindRuntime";

// The per-plugin subfolder names under `root`, which is where each plugin's
// own dialogue and actor index live, then (DEPRECATED) those only the
// kOldSidecarRoot folder beside it has. A folder the loaded-check rejects is
// left out.
std::vector<std::string> SidecarPlugins(const std::string& root);

// `plugin`'s folder from SidecarPlugins(root), with a trailing backslash.
std::string PluginDir(const std::string& root, const std::string& plugin);

// Whether the sidecar folder `plugin` under `root` belongs to a plugin in this
// load order. With none set (the headless tests) every folder counts.
//
// 🛑 Every table keeps the FIRST row per id, so a stale folder for a plugin
// that is not loaded shadows the live one and every id in it resolves to
// nothing -- the journal never starts, `->AIFollow` finds no reference.
// See: docs/commentary/morrowind_runtime.md#load-order
using SidecarLoadedFn = bool (*)(const std::string& root,
                                 const std::string& plugin);
void SetSidecarLoadedCheck(SidecarLoadedFn check);

// A whole file as text, or "" when it cannot be read.
std::string ReadFile(const std::string& path);

// One base record a sidecar folder stages for its OWN plugin: the plugin's
// file name as staged (`Tribunal.esm`) and the record's FormID.
struct OwnForm {
    std::string file;
    std::uint32_t formId = 0;
};

// The first base record in the folder `dir` (with a trailing separator) whose
// row names `plugin`'s own file, from the quest, base, item, faction and GLOB
// tables. False when no row names it.
bool FindOwnForm(const std::string& dir, const std::string& plugin,
                 OwnForm* out);

}  // namespace tesruntime::mw
