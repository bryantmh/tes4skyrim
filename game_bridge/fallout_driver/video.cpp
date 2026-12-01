// Frames as the game presents them: IDirect3DDevice9::Present is hooked and a queued shot copies the back
// buffer to a .bmp first, so a shot is one exact frame and needs no window capture.
#include "driver.h"

#include <d3d9.h>

#include <cstdio>
#include <mutex>
#include <vector>

namespace driver {

unsigned g_presents = 0, g_otherPresents = 0;

namespace {

constexpr int kCreateDevice = 16, kPresent = 17;  // vtable slots of IDirect3D9, IDirect3DDevice9

using Create9 = IDirect3D9*(WINAPI*)(UINT);
using CreateDevice = HRESULT(STDMETHODCALLTYPE*)(IDirect3D9*, UINT, D3DDEVTYPE, HWND, DWORD, D3DPRESENT_PARAMETERS*,
                                                 IDirect3DDevice9**);
using Present = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, const RECT*, const RECT*, HWND, const RGNDATA*);

Create9 g_create9 = nullptr;
CreateDevice g_createDevice = nullptr;
Present g_present = nullptr;
std::mutex g_lock;
std::vector<std::string> g_shots;

template <class T>
struct Com {
    T* p = nullptr;
    ~Com() {
        if (p) p->Release();
    }
};

bool WriteBmp(const std::string& path, const D3DSURFACE_DESC& desc, const D3DLOCKED_RECT& bits) {
    BITMAPFILEHEADER file = {};
    BITMAPINFOHEADER info = {};
    info.biSize = sizeof info;
    info.biWidth = desc.Width;
    info.biHeight = -static_cast<LONG>(desc.Height);  // top row first
    info.biPlanes = 1;
    info.biBitCount = 32;
    file.bfType = 0x4D42;
    file.bfOffBits = sizeof file + sizeof info;
    file.bfSize = file.bfOffBits + desc.Width * desc.Height * 4;
    FILE* f = nullptr;
    if (fopen_s(&f, path.c_str(), "wb") != 0) return false;
    std::fwrite(&file, sizeof file, 1, f);
    std::fwrite(&info, sizeof info, 1, f);
    for (UINT y = 0; y < desc.Height; ++y) {
        std::fwrite(static_cast<const char*>(bits.pBits) + y * bits.Pitch, 4, desc.Width, f);
    }
    return std::fclose(f) == 0;
}

HRESULT Save(IDirect3DDevice9* device, const std::string& path) {
    Com<IDirect3DSurface9> back, flat, memory;
    D3DSURFACE_DESC desc;
    HRESULT hr = device->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back.p);
    if (FAILED(hr) || FAILED(hr = back.p->GetDesc(&desc))) return hr;
    // A multisampled or non-32-bit back buffer is resolved into a plain one first.
    hr = device->CreateRenderTarget(desc.Width, desc.Height, D3DFMT_X8R8G8B8, D3DMULTISAMPLE_NONE, 0, FALSE, &flat.p,
                                    nullptr);
    if (SUCCEEDED(hr)) hr = device->StretchRect(back.p, nullptr, flat.p, nullptr, D3DTEXF_NONE);
    if (SUCCEEDED(hr)) {
        hr = device->CreateOffscreenPlainSurface(desc.Width, desc.Height, D3DFMT_X8R8G8B8, D3DPOOL_SYSTEMMEM, &memory.p,
                                                 nullptr);
    }
    if (SUCCEEDED(hr)) hr = device->GetRenderTargetData(flat.p, memory.p);
    D3DLOCKED_RECT bits;
    if (SUCCEEDED(hr)) hr = memory.p->LockRect(&bits, nullptr, D3DLOCK_READONLY);
    if (FAILED(hr)) return hr;
    const bool written = WriteBmp(path, desc, bits);
    memory.p->UnlockRect();
    return written ? S_OK : E_FAIL;
}

HRESULT STDMETHODCALLTYPE HookPresent(IDirect3DDevice9* device, const RECT* src, const RECT* dst, HWND window,
                                      const RGNDATA* dirty) {
    ++(GetCurrentThreadId() == g_mainThread ? g_presents : g_otherPresents);
    if (GetCurrentThreadId() == g_mainThread) {  // not a loading screen's own thread
        std::lock_guard<std::mutex> hold(g_lock);
        for (const std::string& path : g_shots) {
            const HRESULT hr = Save(device, path);
            if (FAILED(hr)) Log("shot %s failed: 0x%08lX", path.c_str(), static_cast<unsigned long>(hr));
        }
        g_shots.clear();
    }
    return g_present(device, src, dst, window, dirty);
}

// Swaps slot `index` of `object`'s vtable for `hook`, once; the function it held.
template <class F>
void HookSlot(void* object, int index, F hook, F* real) {
    void** slot = *static_cast<void***>(object) + index;
    if (*slot == reinterpret_cast<void*>(hook)) return;
    DWORD old = 0;
    VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old);
    *real = reinterpret_cast<F>(*slot);
    *slot = reinterpret_cast<void*>(hook);
    VirtualProtect(slot, sizeof(void*), old, &old);
}

HRESULT STDMETHODCALLTYPE HookCreateDevice(IDirect3D9* d3d, UINT adapter, D3DDEVTYPE type, HWND focus, DWORD flags,
                                           D3DPRESENT_PARAMETERS* params, IDirect3DDevice9** out) {
    const HRESULT hr = g_createDevice(d3d, adapter, type, focus, flags, params, out);
    Log("CreateDevice %ux%u windowed %d: 0x%08lX", params->BackBufferWidth, params->BackBufferHeight, params->Windowed,
        static_cast<unsigned long>(hr));
    if (SUCCEEDED(hr)) {
        g_window = focus;
        HookSlot<Present>(*out, kPresent, &HookPresent, &g_present);
    }
    return hr;
}

IDirect3D9* WINAPI HookCreate9(UINT version) {
    IDirect3D9* d3d = g_create9(version);
    if (d3d) HookSlot<CreateDevice>(d3d, kCreateDevice, &HookCreateDevice, &g_createDevice);
    else Log("Direct3DCreate9 returned null");
    return d3d;
}

}  // namespace

void* HookDirect3DCreate9(void* real) {
    g_create9 = reinterpret_cast<Create9>(real);
    return reinterpret_cast<void*>(&HookCreate9);
}

void VideoQueueShot(const std::string& path) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_shots.push_back(path);
}

void VideoDropShots() {
    std::lock_guard<std::mutex> hold(g_lock);
    g_shots.clear();
}

bool VideoShotsPending() {
    std::lock_guard<std::mutex> hold(g_lock);
    return !g_shots.empty();
}

}  // namespace driver
