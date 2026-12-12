// steam_api64.dll for the headless test instances of SE 1.5.97 and VR 1.4.15.
// They import the old unversioned accessors (SteamUser, SteamFriends,
// SteamUserStats) that AE's steam_api64.dll no longer exports. SteamAPI_Init
// answers false and every accessor null; both exes keep that result as a flag
// and null-test each accessor, so the game runs without Steam. Test harness
// only; never shipped to players.
// See: docs/commentary/headless_testing.md#pre-ae-exes

#include <cstdint>

#define STUB(name) extern "C" __declspec(dllexport) std::intptr_t name() { return 0; }

STUB(SteamAPI_Init)
STUB(SteamAPI_RunCallbacks)
STUB(SteamAPI_RegisterCallback)
STUB(SteamAPI_UnregisterCallback)
STUB(SteamAPI_RegisterCallResult)
STUB(SteamAPI_UnregisterCallResult)
STUB(SteamUser)
STUB(SteamFriends)
STUB(SteamUserStats)
