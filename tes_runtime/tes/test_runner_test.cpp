// Headless gate for common/test_runner.cpp: the case grammar, and the
// handshake through which the harness runs console lines and judges
// conditions. A fake game and a fake harness stand in for both sides.

#include <windows.h>

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "test_runner.h"

using namespace tesruntime::test;

namespace {

int g_failures = 0;

void Check(bool ok, const char* what) {
    std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failures;
}

std::vector<std::string> ReadLines(const std::string& path) {
    std::ifstream in(path);
    std::vector<std::string> lines;
    for (std::string line; std::getline(in, line);) lines.push_back(line);
    return lines;
}

void Write(const std::string& path, const std::string& text) {
    std::ofstream out(path, std::ios::trunc);
    out << text;
}

bool InWorld() { return true; }

std::vector<std::string> g_listed = {"Rumors", "The Emperor"};
std::string g_asked;

bool Talking() { return true; }
std::vector<std::string> Topics() { return g_listed; }
bool Ask(const std::string& topic) {
    g_asked = topic;
    return topic == "The Emperor";
}

void ParsesTheGrammar() {
    std::istringstream in(
        "# a comment\n"
        "case escape\n"
        "run\n"
        "player.moveto CellDoorRef\n"
        "coc ImperialPrison\n"
        "until 900 GetStage Tutorial >= 10\n"
        "ask \"The Emperor\"\n"
        "unlisted \"Rumors\"\n"
        "end\n");
    const std::vector<TestCase> cases = ParseTestCases(in);
    Check(cases.size() == 1 && cases[0].name == "escape", "one case, named");
    const std::vector<TestStep>& steps = cases[0].steps;
    Check(steps.size() == 6, "run, settle, until, ask, settle, unlisted (a check: no settle)");
    Check(steps[0].kind == TestStep::Kind::kRun &&
              steps[0].text == "player.moveto CellDoorRef\ncoc ImperialPrison\n",
          "a run body takes every line up to the next step");
    Check(steps[1].kind == TestStep::Kind::kWait && steps[1].number == 2, "an action settles 2 ticks");
    Check(steps[2].kind == TestStep::Kind::kUntil && steps[2].number == 900 &&
              steps[2].text == "GetStage Tutorial >= 10",
          "until keeps its ticks and condition");
    Check(steps[3].kind == TestStep::Kind::kAsk && steps[3].text == "The Emperor",
          "ask drops the quotes");
    Check(steps[5].kind == TestStep::Kind::kUnlisted && steps[5].text == "Rumors", "unlisted drops the quotes");
}

// Ticks until the runner writes `count` result lines, or gives up.
std::vector<std::string> TickUntil(const std::string& results, std::size_t count) {
    for (int i = 0; i < 1500 && ReadLines(results).size() < count; ++i) TickTestRunner();
    return ReadLines(results);
}

// Removes what an earlier run of this gate left beside `results`.
void Fresh(const std::string& results) {
    for (const char* suffix : {"", ".ack", ".answer"}) DeleteFileA((results + suffix).c_str());
}

void Acknowledge(const std::string& results, int count, const std::string& answer) {
    Write(results + ".answer", answer);
    Write(results + ".ack", std::to_string(count));
}

void RelaysToTheHarness(const std::string& dir) {
    const std::string cases = dir + "\\cases.tes4test";
    const std::string results = dir + "\\results.jsonl";
    Write(cases,
          "case relay\n"
          "run\n"
          "player.moveto CellDoorRef\n"
          "expect GetStage Tutorial == 10\n"
          "talk 0001A2B3\n"
          "ask The Emperor\n"
          "ask Nobody\n"
          "end\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    TestBackend game;
    game.inWorld = InWorld;
    game.activate = [](const std::string&) { return true; };
    game.talking = Talking;
    game.topics = Topics;
    game.ask = Ask;
    SetTestBackend(game);
    Check(TestCasesRequested(), "TES_TEST_CASES asks for the runner");

    std::vector<std::string> lines = TickUntil(results, 1);
    Check(lines.size() == 1 && lines[0] == "{\"run\":\"player.moveto CellDoorRef\\n\",\"actor\":\"player\"}",
          "a run with no backend runner goes to the harness");
    for (int i = 0; i < 20; ++i) TickTestRunner();
    Check(ReadLines(results).size() == 1, "the runner waits for the harness's ack");
    Acknowledge(results, 1, "1");
    lines = TickUntil(results, 2);
    Check(lines.size() == 2 && lines[1] == "{\"judge\":\"GetStage Tutorial == 10\",\"actor\":\"player\"}",
          "an expect with no backend judge goes to the harness");
    Acknowledge(results, 2, "0 5.00");
    lines = TickUntil(results, 3);
    Check(g_asked == "Nobody", "the clicks ran after the answer");
    Check(lines.size() == 3 && lines[2].find("\"ok\":false") != std::string::npos &&
              lines[2].find("{\"expect\":\"GetStage Tutorial == 10\",\"result\":0,\"left\":5.00}") !=
                  std::string::npos &&
              lines[2].find("topic 'Nobody' not listed; listed: Rumors; The Emperor") != std::string::npos,
          "the case line carries the harness's verdict, its left side and the listed topics");
    lines = TickUntil(results, 4);
    Check(lines.size() == 4 && lines[3] == "{\"done\":true,\"passed\":0,\"failed\":1,\"skipped\":0}",
          "the summary closes the run");
}

std::vector<SpokenLine> g_toSpeak;
std::string g_walkedTo;
int g_walkTicks = 0;

std::vector<SpokenLine> Spoken() {
    std::vector<SpokenLine> lines;
    lines.swap(g_toSpeak);
    return lines;
}

// `hear` waits for the speaker's line, each line goes to the results the tick
// it is spoken, and `walk` hands its target over and waits for arrival.
void HearsAndWalks(const std::string& dir) {
    const std::string cases = dir + "\\hear.tes4test";
    const std::string results = dir + "\\hear.jsonl";
    Write(cases,
          "case speech\n"
          "walk 0001A2B3\n"
          "hear 300 0000BEEF Stop right there\n"
          "hear 5 0000BEEF anything else\n"
          "end\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    TestBackend game;
    game.inWorld = InWorld;
    game.spoken = Spoken;
    game.walkTo = [](const std::string& where) { g_walkedTo = where; };
    game.walkDone = []() { return ++g_walkTicks >= 10; };
    SetTestBackend(game);
    ResetTestRunner();
    for (int i = 0; i < 80; ++i) TickTestRunner();
    Check(g_walkedTo == "0001A2B3", "walk hands its target to the game");
    g_toSpeak = {{"0000BEEF", "Stop right there, criminal scum!"}};
    std::vector<std::string> lines = TickUntil(results, 3);
    Check(!lines.empty() &&
              lines[0].find("{\"speaker\":\"0000BEEF\",\"text\":\"Stop right there, criminal scum!\"") == 0,
          "a spoken line goes to the results the tick it is heard");
    Check(lines.size() == 3 && lines[1].find("hear: 0000beef never said 'anything else'; heard: "
                                             "0000BEEF: Stop right there, criminal scum!") !=
                                   std::string::npos,
          "a later hear does not take a line an earlier one took, and names what was heard");
    Check(lines.size() == 3 && lines[1].find("\"said\":[{\"speaker\":\"0000BEEF\"") != std::string::npos,
          "the case line lists what was said during it");
}

// A line begun while one case still ran -- a force-greet its last stage
// started -- is there for the next case's `hear`.
void HearsAcrossCases(const std::string& dir) {
    const std::string cases = dir + "\\hear_across.tes4test";
    const std::string results = dir + "\\hear_across.jsonl";
    Write(cases,
          "case greet_starts\n"
          "wait 20\n"
          "end\n"
          "case greeted\n"
          "hear 5 0000BEEF Halt\n"
          "end\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    TestBackend game;
    game.inWorld = InWorld;
    game.spoken = Spoken;
    SetTestBackend(game);
    ResetTestRunner();
    g_toSpeak = {{"0000BEEF", "Halt! Who goes there?"}};
    const std::vector<std::string> lines = TickUntil(results, 4);
    Check(lines.size() == 4 && lines[0].find("\"during\":\"greet_starts\"") != std::string::npos &&
              lines[3] == "{\"done\":true,\"passed\":2,\"failed\":0,\"skipped\":0}",
          "a hear takes a line begun during the case before it");
}

// A box that is still closing for a few ticks after its click, and the next one
// opening as it goes, as the runtime's class quiz chains them.
bool g_boxShown = false;
int g_boxClosing = 0;
int g_boxId = 0;
int g_boxesLeft = 0;
std::vector<int> g_pressedOn;

bool BoxOpen(const std::string& name) { return name == "MessageBoxMenu" && (g_boxShown || g_boxClosing > 0); }

void PressBox(int) {
    g_pressedOn.push_back(g_boxId);
    g_boxShown = false;
    g_boxClosing = 5;
}

void TickBoxes() {
    if (g_boxClosing > 0 && --g_boxClosing == 0 && g_boxesLeft > 0) {
        --g_boxesLeft;
        ++g_boxId;
        g_boxShown = true;
    }
}

// Each `button` clicks a box of its own, never one an earlier step clicked that is still closing.
void ButtonsClickEachBoxOnce(const std::string& dir) {
    const std::string cases = dir + "\\buttons.tes4test";
    const std::string results = dir + "\\buttons.jsonl";
    Write(cases, "case quiz\nbutton 0\nbutton 0\nbutton 0\nend\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    TestBackend game;
    game.inWorld = InWorld;
    game.menuOpen = BoxOpen;
    game.pressButton = PressBox;
    SetTestBackend(game);
    ResetTestRunner();
    g_boxShown = true;
    g_boxId = 1;
    g_boxesLeft = 2;
    for (int i = 0; i < 400; ++i) {
        TickBoxes();
        TickTestRunner();
    }
    Check(g_pressedOn == std::vector<int>({1, 2, 3}), "each button clicks the next box, not a closing one");
}

// `bye locked` passes when the game refuses the Goodbye and fails when the conversation is left.
void ByeLockedNeedsARefusal(const std::string& dir) {
    const std::string cases = dir + "\\bye_locked.tes4test";
    const std::string results = dir + "\\bye_locked.jsonl";
    Write(cases, "case refused\nbye locked\nend\ncase left\nbye locked\nend\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    static int byes = 0;
    TestBackend game;
    game.inWorld = InWorld;
    game.talking = Talking;
    game.bye = []() { return ++byes > 1; };
    SetTestBackend(game);
    ResetTestRunner();
    const std::vector<std::string> lines = TickUntil(results, 3);
    Check(lines.size() == 3 && lines[0].find("\"ok\":true") != std::string::npos &&
              lines[1].find("Goodbye was not locked") != std::string::npos,
          "bye locked passes on a refused Goodbye and fails on a left conversation");
}

bool g_open = false;
std::vector<std::string> g_topicsAsked;

// A conversation cut off between two topics is opened again from its `talk`; one that never opens again fails.
void CutConversationIsOpenedAgain(const std::string& dir) {
    const std::string cases = dir + "\\retalk.tes4test";
    const std::string results = dir + "\\retalk.jsonl";
    Write(cases, "case cut\ntalk 1\nask One\nask Two\nend\ncase no_talk\nask One\nend\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    TestBackend game;
    game.inWorld = InWorld;
    game.talking = []() { return g_open; };
    game.activate = [](const std::string&) { return g_open = true; };
    game.ask = [](const std::string& topic) {
        g_topicsAsked.push_back(topic);
        // The first answer is cut off; the last one ends the conversation.
        if (g_topicsAsked.size() == 1 || topic == "Two") g_open = false;
        return true;
    };
    SetTestBackend(game);
    ResetTestRunner();
    const std::vector<std::string> lines = TickUntil(results, 3);
    Check(g_topicsAsked == std::vector<std::string>({"One", "One", "Two"}), "the cut conversation starts over");
    Check(lines.size() == 3 && lines[0].find("\"ok\":true") != std::string::npos &&
              lines[1].find("no conversation is open") != std::string::npos,
          "a case with no talk of its own still fails");
}

}  // namespace

// `shot` asks the harness for a capture and waits for its ack; SHOT_AT asks for one when that step is done;
// a failed case names the step it stopped at.
void CapturesForProof(const std::string& dir) {
    const std::string cases = dir + "\\capture.tes4test";
    const std::string results = dir + "\\capture.jsonl";
    Write(cases,
          "case shoot\n"
          "shot door -- the door\n"
          "wait 3\n"
          "end\n"
          "case stops\n"
          "wait 2\n"
          "until 5 GetStage Tutorial >= 10\n"
          "end\n");
    Fresh(results);
    SetEnvironmentVariableA("TES_TEST_CASES", cases.c_str());
    SetEnvironmentVariableA("TES_TEST_RESULTS", results.c_str());
    SetEnvironmentVariableA("TES_TEST_SHOT_AT", "shoot\t2");
    TestBackend game;
    game.inWorld = InWorld;
    game.judge = [](const std::string&, const std::string&, std::string*) { return 0; };
    SetTestBackend(game);
    ResetTestRunner();
    std::vector<std::string> lines = TickUntil(results, 1);
    Check(lines.size() == 1 &&
              lines[0] == "{\"capture\":\"shot\",\"what\":\"door -- the door\",\"in\":\"shoot\",\"step\":0}",
          "a shot step hands its capture to the harness");
    for (int i = 0; i < 20; ++i) TickTestRunner();
    Check(ReadLines(results).size() == 1, "the runner waits for the capture's ack");
    Acknowledge(results, 1, "");
    lines = TickUntil(results, 2);
    Check(lines.size() >= 2 && lines[1] == "{\"capture\":\"shot\",\"what\":\"at_step\",\"in\":\"shoot\",\"step\":2}",
          "SHOT_AT captures when the case reaches that step count");
    Acknowledge(results, 3, "");
    lines = TickUntil(results, 4);
    Check(lines.size() >= 4 && lines[2].find("\"ok\":true") != std::string::npos &&
              lines[3].find("\"ok\":false") != std::string::npos && lines[3].find("\"step\":2") != std::string::npos,
          "a failed case names the step count it stopped at");
    SetEnvironmentVariableA("TES_TEST_SHOT_AT", nullptr);
}

int main() {
    char temp[MAX_PATH];
    GetTempPathA(MAX_PATH, temp);
    const std::string dir = std::string(temp) + "tes_test_runner_test";
    CreateDirectoryA(dir.c_str(), nullptr);
    ParsesTheGrammar();
    RelaysToTheHarness(dir);
    HearsAndWalks(dir);
    HearsAcrossCases(dir);
    ButtonsClickEachBoxOnce(dir);
    ByeLockedNeedsARefusal(dir);
    CutConversationIsOpenedAgain(dir);
    CapturesForProof(dir);
    std::printf("%s\n", g_failures ? "FAILED" : "all passed");
    return g_failures ? 1 : 0;
}
