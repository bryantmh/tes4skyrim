// What test_backend.cpp needs of the game, for the test programs that link it without one.

#include "engine.h"
#include "inventory_use.h"

namespace tesruntime {

EngineApi g_api;

bool UseItem(void*) { return false; }

}  // namespace tesruntime
