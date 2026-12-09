// The game's own rendered frame, saved from its swap chain's back buffer.
//
// A window capture (PrintWindow) reads what Windows composes, which under Auto
// HDR is the HDR-converted surface and comes out brightened and clipped. The
// back buffer is the game's SDR frame before that, so this is the faithful
// picture. Nothing is hooked until the first request.

#pragma once

#include <string>

namespace bridge {

// Saves the next presented frame to `path` as a 24-bit BMP. Returns false with
// `error` set when the hook cannot be installed, the format is not 8-bit RGBA,
// or no frame is presented within `timeoutMs`.
bool CaptureFrame(const std::string& path, unsigned timeoutMs, std::string* error);

}  // namespace bridge
