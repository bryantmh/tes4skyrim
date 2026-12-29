// The game's own rendered frame. See frame_capture.h.
//
// HOW
// ---
// Every DXGI swap chain shares dxgi.dll's vtable, so a throwaway swap chain on
// a hidden window gives the address of the slot holding Present (index 8).
// That slot is swapped for HookPresent: no code is relocated, unlike a detour.
// On a pending request the hook copies back buffer 0 into a CPU-readable
// staging texture before the frame is shown, and writes it out.

#include "frame_capture.h"

#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#include "log.h"

namespace bridge {

namespace {

using PresentFn = HRESULT(STDMETHODCALLTYPE*)(IDXGISwapChain*, UINT, UINT);

constexpr int kPresentSlot = 8;

std::mutex        g_installMutex;
PresentFn         g_original = nullptr;
std::mutex        g_requestMutex;
std::string       g_path;
std::string       g_error;
HANDLE            g_done = nullptr;
std::atomic<bool> g_pending{false};

// Writes `width` x `height` pixels of RGBA or BGRA rows (`pitch` bytes apart) as a bottom-up 24-bit BMP.
bool WriteBmp(const std::string& path, const std::uint8_t* rows, UINT pitch, UINT width, UINT height,
              bool bgra) {
    const UINT stride = (width * 3 + 3) & ~3u;
    BITMAPFILEHEADER file = {};
    BITMAPINFOHEADER info = {};
    file.bfType = 0x4D42;
    file.bfOffBits = sizeof(file) + sizeof(info);
    file.bfSize = file.bfOffBits + stride * height;
    info.biSize = sizeof(info);
    info.biWidth = static_cast<LONG>(width);
    info.biHeight = static_cast<LONG>(height);
    info.biPlanes = 1;
    info.biBitCount = 24;
    FILE* out = nullptr;
    if (fopen_s(&out, path.c_str(), "wb") != 0 || !out) return false;
    fwrite(&file, sizeof(file), 1, out);
    fwrite(&info, sizeof(info), 1, out);
    std::vector<std::uint8_t> line(stride, 0);
    for (UINT y = height; y-- > 0;) {
        const std::uint8_t* src = rows + static_cast<std::size_t>(y) * pitch;
        for (UINT x = 0; x < width; ++x) {
            const std::uint8_t* p = src + x * 4;
            line[x * 3 + 0] = bgra ? p[0] : p[2];
            line[x * 3 + 1] = p[1];
            line[x * 3 + 2] = bgra ? p[2] : p[0];
        }
        fwrite(line.data(), 1, stride, out);
    }
    fclose(out);
    return true;
}

// Whether `format` is an 8-bit four-channel layout this can write, and whether its bytes run B, G, R.
bool Readable(DXGI_FORMAT format, bool* bgra) {
    switch (format) {
        case DXGI_FORMAT_R8G8B8A8_UNORM:
        case DXGI_FORMAT_R8G8B8A8_UNORM_SRGB:
            *bgra = false;
            return true;
        case DXGI_FORMAT_B8G8R8A8_UNORM:
        case DXGI_FORMAT_B8G8R8A8_UNORM_SRGB:
        case DXGI_FORMAT_B8G8R8X8_UNORM:
            *bgra = true;
            return true;
        default:
            return false;
    }
}

// Hands `use` the pixels of `chain`'s back buffer (rows, pitch, width, height, bgra); returns why it could not, or "".
template <class Use>
std::string ReadBackBuffer(IDXGISwapChain* chain, Use use) {
    ID3D11Texture2D* back = nullptr;
    if (FAILED(chain->GetBuffer(0, __uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&back))))
        return "the swap chain has no D3D11 back buffer";
    D3D11_TEXTURE2D_DESC desc;
    back->GetDesc(&desc);
    bool bgra = false;
    if (!Readable(desc.Format, &bgra)) {
        back->Release();
        return "back buffer format " + std::to_string(desc.Format) + " is not 8-bit RGBA";
    }
    ID3D11Device* device = nullptr;
    ID3D11DeviceContext* context = nullptr;
    back->GetDevice(&device);
    device->GetImmediateContext(&context);
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    desc.MiscFlags = 0;
    desc.SampleDesc.Count = 1;
    desc.SampleDesc.Quality = 0;
    ID3D11Texture2D* staging = nullptr;
    std::string error;
    if (SUCCEEDED(device->CreateTexture2D(&desc, nullptr, &staging))) {
        context->CopyResource(staging, back);
        D3D11_MAPPED_SUBRESOURCE mapped;
        if (SUCCEEDED(context->Map(staging, 0, D3D11_MAP_READ, 0, &mapped))) {
            error = use(static_cast<const std::uint8_t*>(mapped.pData), mapped.RowPitch, desc.Width, desc.Height, bgra);
            context->Unmap(staging, 0);
        } else {
            error = "could not map the staging copy";
        }
        staging->Release();
    } else {
        error = "could not create a staging texture";
    }
    context->Release();
    device->Release();
    back->Release();
    return error;
}

// Copies `chain`'s back buffer to g_path; the reason in g_error when it cannot.
void SaveBackBuffer(IDXGISwapChain* chain) {
    g_error = ReadBackBuffer(chain, [](const std::uint8_t* rows, UINT pitch, UINT w, UINT h, bool bgra) {
        return std::string(WriteBmp(g_path, rows, pitch, w, h, bgra) ? "" : "could not write " + g_path);
    });
}

// GPU copies in flight: a frame is read two frames after it was copied, when the GPU is done with it, so the read
// never holds the game up.
constexpr std::size_t kInFlight = 3;

// The film being taken. The game's thread copies and reads frames; `writer` sends them to the encoder's `input`.
struct Film {
    HANDLE                                 input = nullptr;
    std::uintptr_t                         camera = 0;
    std::vector<FilmPose>                  poses;
    std::size_t                            next = 0;
    unsigned                               warmup = 0;
    ID3D11Texture2D*                       copies[kInFlight] = {};
    std::size_t                            read = 0;
    LARGE_INTEGER                          last = {};
    double                                 slowest = 0;
    std::thread                            writer;
    std::mutex                             queueMutex;
    std::condition_variable                queued;
    std::deque<std::vector<std::uint8_t>>  queue;
    bool                                   ended = false;
};
std::mutex            g_filmMutex;
std::unique_ptr<Film> g_film;
std::string           g_filmError;
double                g_filmSlowest = 0;

// Sends queued frames to the encoder until the film has ended and the queue is empty.
void WriteFrames(Film* film) {
    for (;;) {
        std::vector<std::uint8_t> frame;
        {
            std::unique_lock<std::mutex> lock(film->queueMutex);
            film->queued.wait(lock, [&] { return film->ended || !film->queue.empty(); });
            if (film->queue.empty()) break;
            frame = std::move(film->queue.front());
            film->queue.pop_front();
        }
        DWORD wrote = 0;
        for (std::size_t at = 0; at < frame.size(); at += wrote) {
            const DWORD part = static_cast<DWORD>(std::min<std::size_t>(frame.size() - at, 1 << 24));
            if (!WriteFile(film->input, frame.data() + at, part, &wrote, nullptr) || !wrote) break;
        }
    }
    CloseHandle(film->input);
}

// Reads the oldest GPU copy into the writer's queue.
void QueueFrame(Film* film, ID3D11DeviceContext* context) {
    ID3D11Texture2D* copy = film->copies[film->read++ % kInFlight];
    D3D11_TEXTURE2D_DESC desc;
    copy->GetDesc(&desc);
    D3D11_MAPPED_SUBRESOURCE mapped;
    if (FAILED(context->Map(copy, 0, D3D11_MAP_READ, 0, &mapped))) {
        g_filmError = "could not map a frame's copy";
        return;
    }
    const std::size_t row = desc.Width * 4;
    std::vector<std::uint8_t> frame(row * desc.Height);
    for (UINT y = 0; y < desc.Height; ++y)
        std::memcpy(&frame[y * row], static_cast<const std::uint8_t*>(mapped.pData) + std::size_t(y) * mapped.RowPitch,
                    row);
    context->Unmap(copy, 0);
    std::lock_guard<std::mutex> lock(film->queueMutex);
    film->queue.push_back(std::move(frame));
    film->queued.notify_one();
}

// Copies `chain`'s back buffer on the GPU, and queues the copy made two frames before; at the last frame, all of them.
void CopyFrame(Film* film, IDXGISwapChain* chain) {
    ID3D11Texture2D* back = nullptr;
    if (FAILED(chain->GetBuffer(0, __uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&back)))) {
        g_filmError = "the swap chain has no D3D11 back buffer";
        return;
    }
    ID3D11Device* device = nullptr;
    ID3D11DeviceContext* context = nullptr;
    back->GetDevice(&device);
    device->GetImmediateContext(&context);
    ID3D11Texture2D*& copy = film->copies[film->next % kInFlight];
    if (!copy) {
        D3D11_TEXTURE2D_DESC desc;
        back->GetDesc(&desc);
        desc.Usage = D3D11_USAGE_STAGING;
        desc.BindFlags = 0;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        desc.MiscFlags = 0;
        if (FAILED(device->CreateTexture2D(&desc, nullptr, &copy))) g_filmError = "could not create a frame's copy";
    }
    if (copy) context->CopyResource(copy, back);
    ++film->next;
    const std::size_t behind = film->next >= film->poses.size() ? 0 : kInFlight - 1;
    while (g_filmError.empty() && film->read + behind < film->next) QueueFrame(film, context);
    context->Release();
    device->Release();
    back->Release();
}

// Frees the GPU copies and lets the writer send what is queued, which ends the encoder's file.
void EndFilm() {
    for (ID3D11Texture2D* copy : g_film->copies)
        if (copy) copy->Release();
    g_filmSlowest = g_film->slowest;
    {
        std::lock_guard<std::mutex> lock(g_film->queueMutex);
        g_film->ended = true;
        g_film->queued.notify_one();
    }
    std::thread([film = std::move(g_film)] { film->writer.join(); }).detach();
}

// Films the frame about to be shown and sets the camera for the one after it.
void FilmFrame(IDXGISwapChain* chain) {
    std::lock_guard<std::mutex> lock(g_filmMutex);
    if (!g_film) return;
    LARGE_INTEGER now, tick;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&tick);
    if (g_film->warmup) {
        --g_film->warmup;
    } else {
        g_film->slowest = std::max(g_film->slowest, 1000.0 * (now.QuadPart - g_film->last.QuadPart) / tick.QuadPart);
        CopyFrame(g_film.get(), chain);
        if (!g_filmError.empty() || g_film->next >= g_film->poses.size()) return EndFilm();
    }
    g_film->last = now;
    std::memcpy(reinterpret_cast<void*>(g_film->camera), g_film->poses[g_film->next].v, sizeof(FilmPose));
}

HRESULT STDMETHODCALLTYPE HookPresent(IDXGISwapChain* chain, UINT sync, UINT flags) {
    if (g_pending.exchange(false)) {
        std::lock_guard<std::mutex> lock(g_requestMutex);
        SaveBackBuffer(chain);
        SetEvent(g_done);
    }
    FilmFrame(chain);
    return g_original(chain, sync, flags);
}

// The address of dxgi's Present slot, from a throwaway device and swap chain on a hidden window.
void** PresentSlot(std::string* error) {
    WNDCLASSEXW wc = {sizeof(wc)};
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"TESGameBridgeFrameProbe";
    RegisterClassExW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"", WS_OVERLAPPED, 0, 0, 8, 8, nullptr, nullptr,
                                wc.hInstance, nullptr);
    DXGI_SWAP_CHAIN_DESC sd = {};
    sd.BufferCount = 1;
    sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = hwnd;
    sd.SampleDesc.Count = 1;
    sd.Windowed = TRUE;
    IDXGISwapChain* chain = nullptr;
    ID3D11Device* device = nullptr;
    ID3D11DeviceContext* context = nullptr;
    void** slot = nullptr;
    if (SUCCEEDED(D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0,
                                                D3D11_SDK_VERSION, &sd, &chain, &device, nullptr, &context))) {
        slot = *reinterpret_cast<void***>(chain) + kPresentSlot;
        chain->Release();
        context->Release();
        device->Release();
    } else {
        *error = "could not create a probe swap chain";
    }
    DestroyWindow(hwnd);
    return slot;
}

// Swaps dxgi's Present slot for HookPresent once.
bool Install(std::string* error) {
    std::lock_guard<std::mutex> lock(g_installMutex);
    if (g_original) return true;
    void** slot = PresentSlot(error);
    if (!slot) return false;
    DWORD old = 0;
    if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old)) {
        *error = "could not unprotect dxgi's vtable";
        return false;
    }
    g_original = reinterpret_cast<PresentFn>(*slot);
    *slot = reinterpret_cast<void*>(&HookPresent);
    VirtualProtect(slot, sizeof(void*), old, &old);
    g_done = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    Log("frame: Present hooked at %p (original %p)", slot, reinterpret_cast<void*>(g_original));
    return true;
}

}  // namespace

bool CaptureFrame(const std::string& path, unsigned timeoutMs, std::string* error) {
    if (!Install(error)) return false;
    {
        std::lock_guard<std::mutex> lock(g_requestMutex);
        g_path = path;
        g_error.clear();
        ResetEvent(g_done);
    }
    g_pending = true;
    if (WaitForSingleObject(g_done, timeoutMs) != WAIT_OBJECT_0) {
        g_pending = false;
        *error = "no frame was presented in time";
        return false;
    }
    std::lock_guard<std::mutex> lock(g_requestMutex);
    *error = g_error;
    return g_error.empty();
}

bool StartFilm(const std::string& command, std::uintptr_t camera, std::vector<FilmPose> poses, unsigned warmup,
               std::string* error) {
    if (poses.empty() || !camera) {
        *error = "a film needs a camera address and poses";
        return false;
    }
    if (!Install(error)) return false;
    std::lock_guard<std::mutex> lock(g_filmMutex);
    if (g_film) {
        *error = "a film is already running";
        return false;
    }
    SECURITY_ATTRIBUTES inherit = {sizeof(inherit), nullptr, TRUE};
    HANDLE read = nullptr, write = nullptr;
    if (!CreatePipe(&read, &write, &inherit, 1 << 24)) {
        *error = "could not create the encoder's pipe";
        return false;
    }
    SetHandleInformation(write, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOA si = {sizeof(si)};
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = read;
    PROCESS_INFORMATION pi = {};
    std::string line = command;
    const BOOL ran =
        CreateProcessA(nullptr, &line[0], nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    CloseHandle(read);
    if (!ran) {
        CloseHandle(write);
        *error = "could not start the encoder";
        return false;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    g_filmError.clear();
    g_film = std::make_unique<Film>();
    g_film->input = write;
    g_film->camera = camera;
    g_film->poses = std::move(poses);
    g_film->warmup = warmup;
    g_film->writer = std::thread(WriteFrames, g_film.get());
    std::memcpy(reinterpret_cast<void*>(camera), g_film->poses[0].v, sizeof(FilmPose));
    return true;
}

unsigned FilmLeft(double* slowest, std::string* error) {
    std::lock_guard<std::mutex> lock(g_filmMutex);
    *error = g_filmError;
    *slowest = g_film ? g_film->slowest : g_filmSlowest;
    return g_film ? static_cast<unsigned>(g_film->poses.size() - g_film->next) : 0;
}

}  // namespace bridge
