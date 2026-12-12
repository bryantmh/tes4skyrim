#include "paths.h"

#include <windows.h>
#include <shlobj.h>

#include <cstring>

#include "log.h"

namespace tesruntime {

namespace {
std::string g_pluginName = "LegacyRuntime";

bool Exists(const std::string& path) {
    return GetFileAttributesA(path.c_str()) != INVALID_FILE_ATTRIBUTES;
}

// Whether `key` is in `section` of the ini at `path`, and its value.
bool IniValue(const std::string& path, const char* section, const char* key, int* out) {
    char text[32] = {0};
    GetPrivateProfileStringA(section, key, "\x01", text, sizeof(text), path.c_str());
    if (text[0] == '\x01') return false;
    *out = static_cast<int>(GetPrivateProfileIntA(section, key, 0, path.c_str()));
    return true;
}
}  // namespace

void SetPluginName(const char* name) { g_pluginName = name; }

const std::string& PluginName() { return g_pluginName; }

std::string PluginsDir() {
    char exe[MAX_PATH] = {0};
    if (!GetModuleFileNameA(nullptr, exe, MAX_PATH)) return "";
    std::string path(exe);
    const std::size_t slash = path.find_last_of("\\/");
    if (slash == std::string::npos) return "";
    return path.substr(0, slash + 1) + "Data\\SKSE\\Plugins\\";
}

std::string SidecarDir() {
    const std::string plugins = PluginsDir();
    return plugins.empty() ? "" : plugins + g_pluginName + "\\";
}

std::string OldFolderBeside(const std::string& root, const char* old) {
    std::string parent = root;
    while (!parent.empty() && (parent.back() == '\\' || parent.back() == '/')) parent.pop_back();
    const std::size_t slash = parent.find_last_of("\\/");
    if (slash == std::string::npos || _stricmp(parent.c_str() + slash + 1, old) == 0) return "";
    return parent.substr(0, slash + 1) + old + "\\";
}

std::string FindSidecar(const std::string& root, const std::string& relative, const char* old) {
    const std::string current = root + relative;
    if (Exists(current)) return current;
    for (const char* name : kOldRuntimes) {
        if (old && _stricmp(old, name) != 0) continue;
        const std::string folder = OldFolderBeside(root, name);
        if (folder.empty() || !Exists(folder + relative)) continue;
        Log("sidecar: DEPRECATED -- %s read from %s; rebuild its plugin to move it to %s",
            relative.c_str(), folder.c_str(), root.c_str());
        return folder + relative;
    }
    return current;
}

std::string SidecarFile(const std::string& name) { return FindSidecar(SidecarDir(), name); }

int IniInt(const char* section, const char* key, int fallback) {
    int value = fallback;
    if (IniValue(SidecarDir() + g_pluginName + ".ini", section, key, &value)) return value;
    for (const char* old : kOldRuntimes) {
        const std::string ini = PluginsDir() + old + "\\" + old + ".ini";
        if (!IniValue(ini, section, key, &value)) continue;
        Log("ini: DEPRECATED -- [%s] %s read from %s; set it in %s%s.ini", section, key, ini.c_str(),
            SidecarDir().c_str(), g_pluginName.c_str());
        return value;
    }
    return fallback;
}

std::wstring LogDir() {
    PWSTR docs = nullptr;
    if (FAILED(SHGetKnownFolderPath(FOLDERID_Documents, 0, nullptr, &docs))) return L"";
    std::wstring path = docs;
    CoTaskMemFree(docs);
    wchar_t exe[MAX_PATH] = {0};
    GetModuleFileNameW(nullptr, exe, MAX_PATH);
    const wchar_t* name = wcsrchr(exe, L'\\');
    const bool vr = _wcsicmp(name ? name + 1 : exe, L"SkyrimVR.exe") == 0;
    path += vr ? L"\\My Games\\Skyrim VR\\SKSE\\" : L"\\My Games\\Skyrim Special Edition\\SKSE\\";
    CreateDirectoryW(path.c_str(), nullptr);
    return path;
}

}  // namespace tesruntime
