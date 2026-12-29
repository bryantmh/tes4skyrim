// The game's own rendered frame, saved from its swap chain's back buffer.
//
// A window capture (PrintWindow) reads what Windows composes, which under Auto
// HDR is the HDR-converted surface and comes out brightened and clipped. The
// back buffer is the game's SDR frame before that, so this is the faithful
// picture. Nothing is hooked until the first request.

#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace bridge {

// Saves the next presented frame to `path` as a 24-bit BMP. Returns false with
// `error` set when the hook cannot be installed, the format is not 8-bit RGBA,
// or no frame is presented within `timeoutMs`.
bool CaptureFrame(const std::string& path, unsigned timeoutMs, std::string* error);

// One frame's camera: x, y, z, pitch, yaw.
struct FilmPose { float v[5]; };

// Films presented frames into the standard input of `command` (an encoder reading raw 4-byte pixels) until `poses`
// runs out, one pose a frame, written to `camera` before it. The game keeps its speed: frames leave through GPU copies
// and a thread of their own. `warmup` frames hold the first pose unfilmed.
bool StartFilm(const std::string& command, std::uintptr_t camera, std::vector<FilmPose> poses, unsigned warmup,
               std::string* error);

// Frames still to film (0 when idle), the longest time between two of its frames in milliseconds, and in `error` why
// the last film failed.
unsigned FilmLeft(double* slowest, std::string* error);

}  // namespace bridge
