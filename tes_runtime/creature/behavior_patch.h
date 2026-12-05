// Behavior patches: what a converted plugin adds to a humanoid behavior or
// character packfile, replayed by name onto whatever copy of that file the
// game loads (vanilla, another mod's, or one an earlier patch already edited).
//
//   Data\SKSE\Plugins\CreatureRuntime\behavior\<plugin>\<target>.json
//   Data\SKSE\Plugins\CreatureRuntime\behavior\<plugin>\<target>.objects.hkx
//
// The JSON names the target path under meshes\, the patched file's event,
// variable and character property tables, the anchors its new objects point
// at, and the edits (states, transitions, conditions, hand-type slots,
// animation names). The objects file is a packfile of the new nodes.
// Schema: docs/reference/tes_runtime_fragments.md#behavior-patches
// Mirrors asset_convert/havok/humanoid_graph.py; tests/test_behavior_patch.py
// proves the two agree.

#pragma once

#include <map>
#include <string>
#include <vector>

#include "json.h"

namespace tesruntime {

struct BehaviorPatch {
    std::string source;   // the plugin folder the patch came from
    std::string target;   // lower-case, backslashes, relative to meshes\ .
    Json        spec;
    std::string objects;  // the objects packfile's bytes ("" when none)
};

// Every patch under `dir`: one subfolder per plugin, sorted by folder name,
// each walked recursively for *.json. Unreadable patches are logged and skipped.
std::vector<BehaviorPatch> LoadBehaviorPatches(const std::string& dir);

// `path` lower-cased with forward slashes made backslashes and any leading
// "data\" and "meshes\" removed: the key a patch's target is compared with.
std::string BehaviorKey(const std::string& path);

// Applies every patch whose target is `key` to the packfile `base`, in
// order. A patch that fails is logged and left out whole. Returns false
// (and leaves `out` empty) when no patch targets `key` or none applied.
bool ApplyBehaviorPatches(const std::string& key, const std::string& base,
                          const std::vector<BehaviorPatch>& patches, std::string& out);

// The animation names character file `key` holds after every patch is
// applied to a file whose own list is `base`: what animdata clip indices
// resolve against. See: docs/reference/tes_runtime_fragments.md#behavior-patches
std::vector<std::string> PatchedAnimationNames(const std::string& key, std::vector<std::string> base,
                                               const std::vector<BehaviorPatch>& patches);

// An item's claim: the set it serves and its precedence, or false when it carries none.
// See: docs/reference/tes_runtime_fragments.md#claims
bool ClaimOf(const Json& item, std::string& set, int& precedence);

// Whether `item` loses its claim to `best` (set -> highest precedence claimed).
bool LosesClaim(const Json& item, const std::map<std::string, int>& best);

// Raises `best` with `item`'s claim, if it carries one.
void NoteClaim(const Json& item, std::map<std::string, int>& best);

// The animationNames list of a character packfile (empty when it is not one).
std::vector<std::string> CharacterAnimationNames(const std::string& packfile);

}  // namespace tesruntime
