#include "settings.h"

#include <windows.h>

#include <cstdint>
#include <cstring>
#include <iterator>
#include <map>
#include <string>

#include "engine.h"
#include "ids.h"
#include "log.h"
#include "mod_event.h"
#include "paths.h"

namespace tesruntime {

namespace {

// The events the MCM sends from a setting's GlobalVariable, the setting named
// "Section.Key" in the string argument; the write carries the new value.
constexpr const char* kReadEvent = "LegacyRuntimeReadSetting";
constexpr const char* kWriteEvent = "LegacyRuntimeWriteSetting";

// TESGlobal's form type (SKSE GameForms.h kFormType_Global).
constexpr std::uint8_t kFormTypeGlobal = 0x09;

// The MCM's codes for the mouse's buttons (SkyUI's DXScanCodes: 256 left, then
// right, middle and the two side buttons), by their virtual-key codes.
constexpr int kMouseDx = 256;
constexpr int kMouseVk[] = {VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2};

// A DirectInput scan code's extended-key bit, and the scan-code prefix Windows gives it.
constexpr int kDxExtended = 0x80;
constexpr unsigned kScanExtended = 0xe000;

constexpr const IniSetting* kSettings[] = {&kSheetEnabled, &kSheetSkillCap, &kSheetHotkey,
                                           &kGunsReloadKey, &kGunsZoomKey, &kDismembermentEnabled,
                                           &kDeferredMovement, &kConditionEnabled, &kConditionSkyrim,
                                           &kConditionRepairKey, &kGunsBashKey, &kQuestMarkers,
                                           &kPlayerVoice, &kRopeHints, &kLimbsEnabled,
                                           &kMenuStyle, &kMenuIcons, &kMenuStylesShipped,
                                           &kMenuIconsShipped, &kBattleMusicByLand, &kChargenMenus,
                                           &kJournalStageText, &kLimbsNotices};

std::map<const IniSetting*, void (*)(int)> g_apply;

const IniSetting* Named(const char* name) {
    for (const IniSetting* setting : kSettings) {
        const std::string full = std::string(setting->section) + "." + setting->key;
        if (name && full == name) return setting;
    }
    return nullptr;
}

// A virtual-key code as the MCM's key code; -1 when it has none.
int VkToDx(int vk) {
    for (int i = 0; i < static_cast<int>(std::size(kMouseVk)); ++i) {
        if (kMouseVk[i] == vk) return kMouseDx + i;
    }
    const unsigned scan = MapVirtualKeyA(static_cast<UINT>(vk), MAPVK_VK_TO_VSC_EX);
    if (!scan) return -1;
    return static_cast<int>(scan & 0x7f) | ((scan & 0xff00) == kScanExtended ? kDxExtended : 0);
}

// The MCM's key code as a virtual-key code; 0 when it has none (a gamepad button).
int DxToVk(int dx) {
    if (dx >= kMouseDx && dx < kMouseDx + static_cast<int>(std::size(kMouseVk))) return kMouseVk[dx - kMouseDx];
    if (dx <= 0 || dx >= kMouseDx) return 0;
    const unsigned scan = (dx & 0x7f) | ((dx & kDxExtended) ? kScanExtended : 0);
    return static_cast<int>(MapVirtualKeyA(scan, MAPVK_VSC_TO_VK_EX));
}

void Publish(void* global, const IniSetting& setting) {
    const int value = SettingValue(setting);
    At<float>(global, mw::ids::kOffGlobalValue) = static_cast<float>(setting.keyCode ? VkToDx(value) : value);
}

// Writes the MCM's value to the ini and applies it; a key with no virtual-key
// code is refused and the ini keeps its value.
void Store(const IniSetting& setting, float sent) {
    const int value = setting.keyCode ? DxToVk(static_cast<int>(sent)) : static_cast<int>(sent);
    if (setting.keyCode && !value) {
        Log("settings: [%s] %s: MCM key %.0f has no virtual-key code; kept", setting.section, setting.key, sent);
        return;
    }
    const std::string ini = SidecarDir() + PluginName() + ".ini";
    const bool written = WritePrivateProfileStringA(setting.section, setting.key, std::to_string(value).c_str(),
                                                    ini.c_str()) != 0;
    Log("settings: [%s] %s = %d (%s)", setting.section, setting.key, value, written ? "saved" : "NOT saved");
    const auto apply = g_apply.find(&setting);
    if (apply != g_apply.end()) apply->second(value);
}

class SettingsSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName) return 0;
        const bool read = std::strcmp(event->eventName, kReadEvent) == 0;
        if (!read && std::strcmp(event->eventName, kWriteEvent) != 0) return 0;
        const IniSetting* setting = Named(event->strArg);
        void* global = event->sender;
        if (!setting || !global || At<std::uint8_t>(global, kFormType) != kFormTypeGlobal) {
            Log("settings: %s for '%s' from %p ignored", event->eventName, event->strArg ? event->strArg : "",
                global);
            return 0;
        }
        if (!read) Store(*setting, event->numArg);
        Publish(global, *setting);
        return 0;
    }
};

SettingsSink g_sink;

}  // namespace

int SettingValue(const IniSetting& setting) {
    const int unset = setting.unset ? setting.unset()
                                    : ConverterChoice(setting.section, setting.key, setting.fallback);
    return IniInt(setting.section, setting.key, unset);
}

void WatchSetting(const IniSetting& setting, void (*apply)(int value)) {
    g_apply[&setting] = apply;
    apply(SettingValue(setting));
}

bool InstallSettingsEvents(SKSEMessagingInterface* messaging) {
    return AddModEventSink(messaging, &g_sink, "settings");
}

}  // namespace tesruntime
