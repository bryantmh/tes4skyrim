#include "old_cosave.h"

#include <windows.h>
#include <shlobj.h>

#include <cstring>
#include <fstream>
#include <sstream>

#include "log.h"

namespace tesruntime {

namespace {

// SKSE's co-save layout (skse64 Serialization.cpp): a file header, then per
// plugin a header and its records, each record a header and its bytes.
struct FileHeader {
    std::uint32_t signature, formatVersion, skseVersion, runtimeVersion, numPlugins;
};
struct PluginHeader {
    std::uint32_t signature, numChunks, length;
};
struct ChunkHeader {
    std::uint32_t type, version, length;
};

template <typename T>
bool Take(const std::string& file, std::size_t* at, T* out) {
    if (*at > file.size() || file.size() - *at < sizeof(T)) return false;
    std::memcpy(out, file.data() + *at, sizeof(T));
    *at += sizeof(T);
    return true;
}

std::string Documents() {
    PWSTR docs = nullptr;
    if (FAILED(SHGetKnownFolderPath(FOLDERID_Documents, 0, nullptr, &docs))) return "";
    char path[MAX_PATH] = {0};
    WideCharToMultiByte(CP_ACP, 0, docs, -1, path, MAX_PATH, nullptr, nullptr);
    CoTaskMemFree(docs);
    return path;
}

// The save folder a game's My Games folder names: sLocalSavePath from its
// ini files (SkyrimCustom.ini last, as the game reads it), else Saves.
std::string SaveFolder(const std::string& myGame) {
    char value[MAX_PATH] = "Saves\\";
    for (const char* ini : {"Skyrim.ini", "SkyrimVR.ini", "SkyrimCustom.ini"}) {
        GetPrivateProfileStringA("General", "sLocalSavePath", value, value, MAX_PATH, (myGame + ini).c_str());
    }
    std::string folder = value;
    if (!folder.empty() && folder.back() != '\\' && folder.back() != '/') folder += '\\';
    return myGame + folder;
}

// The newest <save folder>\<name>.skse under any Documents\My Games\Skyrim*
// folder (SE, GOG, Epic and VR each have their own), as SKSE's MakeSavePath
// builds it.
std::string FindCoSave(const std::string& name) {
    const std::string myGames = Documents() + "\\My Games\\";
    std::string best;
    FILETIME bestTime = {0, 0};
    WIN32_FIND_DATAA game;
    HANDLE games = FindFirstFileA((myGames + "Skyrim*").c_str(), &game);
    if (games == INVALID_HANDLE_VALUE) return "";
    do {
        if (!(game.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
        const std::string path = SaveFolder(myGames + game.cFileName + "\\") + name + ".skse";
        WIN32_FILE_ATTRIBUTE_DATA info;
        if (!GetFileAttributesExA(path.c_str(), GetFileExInfoStandard, &info)) continue;
        if (best.empty() || CompareFileTime(&info.ftLastWriteTime, &bestTime) > 0) {
            best = path;
            bestTime = info.ftLastWriteTime;
        }
    } while (FindNextFileA(games, &game));
    FindClose(games);
    return best;
}

}  // namespace

std::vector<CoSaveRecord> CoSaveRecords(const std::string& file, std::uint32_t id) {
    std::vector<CoSaveRecord> records;
    std::size_t at = 0;
    FileHeader header;
    if (!Take(file, &at, &header) || header.formatVersion == 0) return records;
    for (std::uint32_t p = 0; p < header.numPlugins; ++p) {
        PluginHeader plugin;
        if (!Take(file, &at, &plugin) || file.size() - at < plugin.length) break;
        if (plugin.signature != id) {
            at += plugin.length;
            continue;
        }
        for (std::uint32_t c = 0; c < plugin.numChunks; ++c) {
            ChunkHeader chunk;
            if (!Take(file, &at, &chunk) || file.size() - at < chunk.length) return records;
            records.push_back({chunk.type, chunk.version, file.substr(at, chunk.length)});
            at += chunk.length;
        }
        break;
    }
    return records;
}

std::vector<CoSaveRecord> ReadOldCoSave(const std::string& saveName, std::uint32_t id) {
    std::string name = saveName;
    if (name.size() >= 4 && _stricmp(name.c_str() + name.size() - 4, ".ess") == 0) name.resize(name.size() - 4);
    const std::string path = name.empty() ? "" : FindCoSave(name);
    if (path.empty()) return {};
    std::ifstream in(path, std::ios::binary);
    std::stringstream bytes;
    bytes << in.rdbuf();
    std::vector<CoSaveRecord> records = CoSaveRecords(bytes.str(), id);
    Log("cosave: %zu old record(s) under id %08X in %s", records.size(), id, path.c_str());
    return records;
}

}  // namespace tesruntime
