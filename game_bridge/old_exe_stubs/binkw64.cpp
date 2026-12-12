// binkw64.dll for the headless test instances of SE 1.5.97 and VR 1.4.15,
// which import the original Bink (AE ships only bink2w64.dll). Every export
// answers 0: BinkOpen's null is "no video", which the game skips. Test
// harness only; never shipped to players.
// See: docs/commentary/headless_testing.md#pre-ae-exes

#include <cstdint>

#define STUB(name) extern "C" __declspec(dllexport) std::intptr_t name() { return 0; }

STUB(BinkOpen)
STUB(BinkClose)
STUB(BinkWait)
STUB(BinkPause)
STUB(BinkDoFrame)
STUB(BinkNextFrame)
STUB(BinkCopyToBufferRect)
STUB(BinkOpenDirectSound)
STUB(BinkSetSoundSystem)
