// The terminal's and the hacking screen's sounds, the ones FalloutNV.exe's
// ComputersMenu and HackingMenu play: the fan hum while the screen is up, a
// scroll tick as text types, a tick per letter of a "> " line, a key click on a pick or a new word under the
// pointer, a good or bad chime for a guess, and the power-down on close.
// Each is the SNDR the import converted from the game's own SOUN, named in
// the terminals sidecar's `sounds` block.
// See: docs/commentary/tes_runtime_terminals.md#sounds

#pragma once

namespace tesruntime {
class Json;
}

namespace tesruntime::fallout {

enum class TermSound { Hum, Scroll, Enter, Single, Good, Bad, Off, Count };

// Notes a sidecar's `sounds` block ({role: {id, file}}); per role, the first sidecar whose
// plugin is loaded wins (a New Vegas game beside Fallout 3's sidecars keeps its own).
void LoadTerminalSounds(const Json& block);

// Resolves the noted sounds through the load order; once, at install.
void ResolveTerminalSounds();

// Plays a one-shot sound from the player.
void PlayTerminalSound(TermSound sound);

// Plays a one-shot sound `delayMs` from now (the engine's PlayAfter); PumpTerminalSounds plays it when due.
void QueueTerminalSound(TermSound sound, unsigned delayMs);
void PumpTerminalSounds(unsigned long long now);
void ClearQueuedTerminalSounds();

// The fan hum, which loops until stopped.
void StartTerminalHum();
void StopTerminalHum();

}  // namespace tesruntime::fallout
