// Moves and turns the objects Redguard's scripts move, 30 times a second, as
// Redguard did: tasks that add up while they run, about the object's own axes.
// TMRgSoup.psc sends each as a "RGMotion" mod event.
// See: docs/commentary/tes4_export_redguard.md#moves-and-turns

#pragma once

#include <cstdint>
#include <string>

#include "skse_abi.h"

namespace tesruntime::redguard {

// Listens for the events and starts the tick. False when a native is missing.
bool InstallMotion(SKSEMessagingInterface* messaging);

// The co-save: every moved object's place, angles and tasks still running.
void SaveMotion(SKSESerializationInterface* intfc);
bool LoadMotionRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                      const std::string& body);
void RevertMotion();

}  // namespace tesruntime::redguard
