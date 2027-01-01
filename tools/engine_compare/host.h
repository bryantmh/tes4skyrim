// The text protocol both engine hosts speak, and the table of facts that stands in for the game world.
// See: docs/plans/converter_confidence.md#calling
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>

struct Line { unsigned flags, func; float value; unsigned global, p0, p1, runOn, ref, data; };
struct Signature { bool known, needsRef; int params; int isRef[2]; };
using Fact = std::tuple<unsigned, unsigned, unsigned, unsigned>;

constexpr unsigned kFunctions = 1024;
inline Signature g_signatures[kFunctions];
inline std::map<Fact, double> g_facts;
inline std::map<unsigned, float> g_globals;
inline std::map<unsigned, unsigned> g_aliases;
inline std::vector<Fact> g_missing;

// What the engine hears when it asks `func` of `subject`; an unlisted fact is reported, never guessed.
inline bool Ask(unsigned func, unsigned subject, unsigned p0, unsigned p1, double& value)
{
    const Fact key(func, subject, p0, p1);
    const auto found = g_facts.find(key);
    if (found == g_facts.end()) {
        g_missing.push_back(key);
        return false;
    }
    value = found->second;
    return true;
}

// Each host supplies this: the engine's own answer for a list of conditions whose first `inherited` are the quest's.
bool Evaluate(const std::vector<Line>& lines, unsigned subject, unsigned target, unsigned inherited);
void Prepare();

inline int Serve()
{
    static char text[1 << 16];
    std::vector<Line> lines;
    unsigned subject = 0, target = 0, quest = 0;
    Prepare();
    while (fgets(text, sizeof text, stdin)) {
        std::istringstream in(text);
        std::string word;
        in >> word >> std::hex;
        if (word == "FN") {
            unsigned index, needs, count, first, second;
            in >> index >> needs >> count >> first >> second;
            if (index < kFunctions) g_signatures[index] = {true, needs != 0, int(count), {int(first), int(second)}};
            Prepare();
        } else if (word == "CASE") {
            lines.clear(); g_facts.clear(); g_globals.clear(); g_aliases.clear(); g_missing.clear();
            in >> subject >> target >> quest;
        } else if (word == "C") {
            Line line{};
            unsigned bits;
            in >> line.flags >> line.func >> bits >> line.p0 >> line.p1 >> line.runOn >> line.ref >> line.data;
            memcpy(&line.value, &bits, 4);
            line.global = line.flags & 4 ? bits : 0;
            lines.push_back(line);
        } else if (word == "K") {
            unsigned func, who, p0, p1;
            std::string number;
            in >> func >> who >> p0 >> p1 >> number;
            g_facts[Fact(func, who, p0, p1)] = atof(number.c_str());
        } else if (word == "G") {
            unsigned id;
            std::string number;
            in >> id >> number;
            g_globals[id] = float(atof(number.c_str()));
        } else if (word == "A") {
            unsigned alias, ref;
            in >> alias >> ref;
            g_aliases[alias] = ref;
        } else if (word == "RUN") {
            unsigned inherited = 0;
            in >> inherited;
            const bool answer = Evaluate(lines, subject, target, inherited);
            printf("%d", answer);
            for (const Fact& f : g_missing)
                printf(" %x:%x:%x:%x", std::get<0>(f), std::get<1>(f), std::get<2>(f), std::get<3>(f));
            printf("\n");
            fflush(stdout);
        }
    }
    return 0;
}
