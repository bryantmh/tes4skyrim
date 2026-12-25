#include "spellmaking_forms.h"

#include <cstdio>

#include "activation.h"
#include "engine.h"

namespace tesruntime::spellmaking {

namespace {

// TESForm: its file list at +0x08 (data, count), a file's name at +0x58. TESDataHandler: one form array
// (data, capacity, size) per form type from +0x10.
constexpr std::size_t kFormFiles = 0x08, kFileCount = 0x08, kFileName = 0x58;
constexpr std::size_t kFormArrays = 0x10, kArrayStride = 0x18, kArrayCount = 0x10;

// The form id: a light plugin's local id is its last 12 bits.
constexpr std::uint32_t kLightIndex = 0xfe;

// A condition: the next one, then its data, whose function id is at +0x18.
constexpr std::size_t kConditionFunction = 0x18;
constexpr std::uint16_t kHasPerk = 448;

}  // namespace

std::vector<void*> FormsOfType(std::size_t type) {
    void* handler = g_api.dataHandler ? *g_api.dataHandler : nullptr;
    if (!handler) return {};
    const std::size_t at = kFormArrays + type * kArrayStride;
    void** forms = At<void**>(handler, at);
    const std::uint32_t count = At<std::uint32_t>(handler, at + kArrayCount);
    return forms ? std::vector<void*>(forms, forms + count) : std::vector<void*>();
}

std::string TextAt(void* form, std::size_t offset) {
    const char* text = At<const char*>(form, offset);
    return text ? text : "";
}

void SetName(void* spell, const std::string& name) {
    void* text = &At<void*>(spell, kSpellName);
    g_api.fixedStringDtor(text);
    g_api.fixedStringCtor(text, name.c_str());
}

std::string FileOf(void* form) {
    void* files = At<void*>(form, kFormFiles);
    void** list = files ? At<void**>(files, 0) : nullptr;
    if (!list || !At<std::uint32_t>(files, kFileCount) || !list[0]) return "";
    return static_cast<const char*>(list[0]) + kFileName;
}

std::string RefOf(void* form) {
    char local[8];
    const std::uint32_t id = mw::FormIdOf(form);
    std::snprintf(local, sizeof(local), "%06X", (id >> 24) == kLightIndex ? id & 0xfff : id & 0xffffff);
    return FileOf(form) + ":" + local;
}

bool NeedsPerk(const EffectItem& item) {
    for (void* node = item.conditions; node; node = At<void*>(node, 0)) {
        if (At<std::uint16_t>(node, kConditionFunction) == kHasPerk) return true;
    }
    return false;
}

bool Alike(void* a, void* b) {
    for (const std::size_t at : {kMgefFlags, kMgefBaseCost, kMgefResist, kMgefTaperWeight, kMgefTaperCurve,
                                 kMgefTaperDuration, kMgefSecondWeight, kMgefArchetype, kMgefValue, kMgefCast,
                                 kMgefDelivery, kMgefSecondValue}) {
        if (Data<std::uint32_t>(a, at) != Data<std::uint32_t>(b, at)) return false;
    }
    for (const std::size_t at : {kMgefItem, kMgefHitShader, kMgefProjectile, kMgefExplosion, kMgefCastArt,
                                 kMgefHitArt}) {
        if (Data<void*>(a, at) != Data<void*>(b, at)) return false;
    }
    return true;
}

}  // namespace tesruntime::spellmaking
