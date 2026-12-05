// behavior_patch_test.exe -- runs the behavior patch merge offline.
//
//   behavior_patch_test.exe <base.hkx> <patch_root> <key> <out.hkx>
//       applies every patch under <patch_root>\<plugin>\ targeting <key>
//   behavior_patch_test.exe --roundtrip <in.hkx> <out.hkx>
//       parses and rewrites a packfile unchanged
//   behavior_patch_test.exe --animations <character.hkx> <patch_root> <key>
//       prints the animation names the patched character file will hold
//
// tests/test_behavior_patch.py drives it.

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

#include "behavior_patch.h"
#include "log.h"
#include "packfile.h"

using namespace tesruntime;

namespace {

std::string Slurp(const char* path) {
    std::ifstream f(path, std::ios::binary);
    std::ostringstream ss;
    ss << f.rdbuf();
    return ss.str();
}

int Dump(const char* path, const std::string& bytes) {
    std::ofstream f(path, std::ios::binary);
    f.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    return f ? 0 : 3;
}

}  // namespace

int main(int argc, char** argv) {
    LogToStdout(true);
    const std::string mode = argc > 1 ? argv[1] : "";
    if (mode == "--roundtrip" && argc == 4) {
        Packfile pf;
        std::string err;
        if (!pf.Parse(Slurp(argv[2]), &err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 2; }
        return Dump(argv[3], pf.Write());
    }
    if (mode == "--animations" && argc == 5) {
        const auto patches = LoadBehaviorPatches(argv[3]);
        for (const std::string& n : PatchedAnimationNames(BehaviorKey(argv[4]), CharacterAnimationNames(Slurp(argv[2])), patches))
            std::printf("%s\n", n.c_str());
        return 0;
    }
    if (argc != 5) {
        std::fprintf(stderr, "usage: behavior_patch_test <base.hkx> <patch_root> <key> <out.hkx>\n");
        return 1;
    }
    std::string out;
    if (!ApplyBehaviorPatches(BehaviorKey(argv[3]), Slurp(argv[1]), LoadBehaviorPatches(argv[2]), out)) return 4;
    return Dump(argv[4], out);
}
