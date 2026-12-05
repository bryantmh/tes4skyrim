// old_cosave_test: CoSaveRecords takes one plugin's records out of a co-save
// file's bytes, in SKSE's layout, and nothing from a truncated or foreign file.
// Prints OK and exits 0 when every check holds.

#include <cstdio>
#include <cstring>
#include <string>

#include "old_cosave.h"

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    if (!ok) {
        std::printf("FAIL: %s\n", what);
        ++g_failed;
    }
}

void Put(std::string* out, std::uint32_t value) {
    out->append(reinterpret_cast<const char*>(&value), sizeof(value));
}

// A plugin block: its header, then each record's header and body.
void PutPlugin(std::string* out, std::uint32_t id, std::uint32_t type, const std::string& body) {
    Put(out, id);
    Put(out, 1);
    Put(out, static_cast<std::uint32_t>(12 + body.size()));
    Put(out, type);
    Put(out, 2);
    Put(out, static_cast<std::uint32_t>(body.size()));
    out->append(body);
}

}  // namespace

int main() {
    std::string file;
    for (std::uint32_t value : {0x534B5345u, 1u, 0x02000000u, 0x01060640u, 2u}) Put(&file, value);
    PutPlugin(&file, 'MWRT', 'MWST', "state");
    PutPlugin(&file, 'TES4', 'JRNL', "journal");

    const auto records = tesruntime::CoSaveRecords(file, 'TES4');
    Check(records.size() == 1, "one record under TES4");
    Check(!records.empty() && records[0].type == 'JRNL' && records[0].version == 2 && records[0].body == "journal",
          "the journal record's type, version and body");
    Check(tesruntime::CoSaveRecords(file, 'ABCD').empty(), "nothing under an id no plugin saved");
    Check(tesruntime::CoSaveRecords(file.substr(0, file.size() - 3), 'TES4').empty(),
          "nothing from a truncated record");
    Check(tesruntime::CoSaveRecords("SKSE", 'TES4').empty(), "nothing from a file shorter than its header");

    if (g_failed) return 1;
    std::printf("OK\n");
    return 0;
}
