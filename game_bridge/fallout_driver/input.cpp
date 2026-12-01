// The keyboard and mouse the game sees: no real device is ever opened, so a hidden desktop has input and
// the player's own typing never reaches the game. Both games poll: 256 key bytes, a 20-byte DIMOUSESTATE2.
#define DIRECTINPUT_VERSION 0x0800
#include "driver.h"

#include <dinput.h>

#include <cstring>
#include <mutex>

namespace driver {
namespace {

std::mutex g_lock;
BYTE g_keys[256] = {};
DIMOUSESTATE2 g_mouse = {};

class Device final : public IDirectInputDevice8A {
  public:
    explicit Device(bool mouse) : mouse_(mouse) {}

    STDMETHOD(QueryInterface)(REFIID, LPVOID*) override { return E_NOINTERFACE; }
    STDMETHOD_(ULONG, AddRef)() override { return ++refs_; }
    STDMETHOD_(ULONG, Release)() override {
        const ULONG left = --refs_;
        if (!left) delete this;
        return left;
    }
    STDMETHOD(GetCapabilities)(LPDIDEVCAPS caps) override {
        const DWORD size = caps->dwSize;
        std::memset(caps, 0, size);
        caps->dwSize = size;
        caps->dwFlags = DIDC_ATTACHED;
        caps->dwDevType = mouse_ ? DI8DEVTYPE_MOUSE : DI8DEVTYPE_KEYBOARD;
        caps->dwAxes = mouse_ ? 3 : 0;
        caps->dwButtons = mouse_ ? 8 : 256;
        return DI_OK;
    }
    STDMETHOD(GetDeviceState)(DWORD size, LPVOID out) override {
        std::lock_guard<std::mutex> hold(g_lock);
        std::memset(out, 0, size);
        if (!mouse_) {
            std::memcpy(out, g_keys, size < sizeof g_keys ? size : sizeof g_keys);
            return DI_OK;
        }
        std::memcpy(out, &g_mouse, size < sizeof g_mouse ? size : sizeof g_mouse);
        g_mouse.lX = g_mouse.lY = g_mouse.lZ = 0;  // relative motion is delivered once
        return DI_OK;
    }
    STDMETHOD(GetDeviceData)(DWORD, LPDIDEVICEOBJECTDATA, LPDWORD count, DWORD) override {
        *count = 0;
        return DI_OK;
    }
    STDMETHOD(EnumObjects)(LPDIENUMDEVICEOBJECTSCALLBACKA, LPVOID, DWORD) override { return DI_OK; }
    STDMETHOD(GetProperty)(REFGUID, LPDIPROPHEADER) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(SetProperty)(REFGUID, LPCDIPROPHEADER) override { return DI_OK; }
    STDMETHOD(Acquire)() override { return DI_OK; }
    STDMETHOD(Unacquire)() override { return DI_OK; }
    STDMETHOD(SetDataFormat)(LPCDIDATAFORMAT) override { return DI_OK; }
    STDMETHOD(SetEventNotification)(HANDLE) override { return DI_OK; }
    STDMETHOD(SetCooperativeLevel)(HWND, DWORD) override { return DI_OK; }
    STDMETHOD(GetObjectInfo)(LPDIDEVICEOBJECTINSTANCEA, DWORD, DWORD) override { return DIERR_OBJECTNOTFOUND; }
    STDMETHOD(GetDeviceInfo)(LPDIDEVICEINSTANCEA info) override {
        info->dwDevType = mouse_ ? DI8DEVTYPE_MOUSE : DI8DEVTYPE_KEYBOARD;
        info->guidInstance = info->guidProduct = mouse_ ? GUID_SysMouse : GUID_SysKeyboard;
        return DI_OK;
    }
    STDMETHOD(RunControlPanel)(HWND, DWORD) override { return DI_OK; }
    STDMETHOD(Initialize)(HINSTANCE, DWORD, REFGUID) override { return DI_OK; }
    STDMETHOD(CreateEffect)(REFGUID, LPCDIEFFECT, LPDIRECTINPUTEFFECT*, LPUNKNOWN) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(EnumEffects)(LPDIENUMEFFECTSCALLBACKA, LPVOID, DWORD) override { return DI_OK; }
    STDMETHOD(GetEffectInfo)(LPDIEFFECTINFOA, REFGUID) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(GetForceFeedbackState)(LPDWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(SendForceFeedbackCommand)(DWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(EnumCreatedEffectObjects)(LPDIENUMCREATEDEFFECTOBJECTSCALLBACK, LPVOID, DWORD) override { return DI_OK; }
    STDMETHOD(Escape)(LPDIEFFESCAPE) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(Poll)() override { return DI_OK; }
    STDMETHOD(SendDeviceData)(DWORD, LPCDIDEVICEOBJECTDATA, LPDWORD, DWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(EnumEffectsInFile)(LPCSTR, LPDIENUMEFFECTSINFILECALLBACK, LPVOID, DWORD) override { return DI_OK; }
    STDMETHOD(WriteEffectToFile)(LPCSTR, DWORD, LPDIFILEEFFECT, DWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(BuildActionMap)(LPDIACTIONFORMATA, LPCSTR, DWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(SetActionMap)(LPDIACTIONFORMATA, LPCSTR, DWORD) override { return DIERR_UNSUPPORTED; }
    STDMETHOD(GetImageInfo)(LPDIDEVICEIMAGEINFOHEADERA) override { return DIERR_UNSUPPORTED; }

  private:
    ULONG refs_ = 1;
    bool mouse_;
};

class Input final : public IDirectInput8A {
  public:
    STDMETHOD(QueryInterface)(REFIID, LPVOID*) override { return E_NOINTERFACE; }
    STDMETHOD_(ULONG, AddRef)() override { return ++refs_; }
    STDMETHOD_(ULONG, Release)() override {
        const ULONG left = --refs_;
        if (!left) delete this;
        return left;
    }
    STDMETHOD(CreateDevice)(REFGUID guid, LPDIRECTINPUTDEVICE8A* out, LPUNKNOWN) override {
        const bool mouse = IsEqualGUID(guid, GUID_SysMouse) || IsEqualGUID(guid, GUID_SysMouseEm);
        if (!mouse && !IsEqualGUID(guid, GUID_SysKeyboard)) return DIERR_DEVICENOTREG;
        Log("input: %s", mouse ? "mouse" : "keyboard");
        *out = new Device(mouse);
        return DI_OK;
    }
    STDMETHOD(EnumDevices)(DWORD, LPDIENUMDEVICESCALLBACKA, LPVOID, DWORD) override { return DI_OK; }
    STDMETHOD(GetDeviceStatus)(REFGUID) override { return DI_OK; }
    STDMETHOD(RunControlPanel)(HWND, DWORD) override { return DI_OK; }
    STDMETHOD(Initialize)(HINSTANCE, DWORD) override { return DI_OK; }
    STDMETHOD(FindDevice)(REFGUID, LPCSTR, LPGUID) override { return DIERR_DEVICENOTREG; }
    STDMETHOD(EnumDevicesBySemantics)(LPCSTR, LPDIACTIONFORMATA, LPDIENUMDEVICESBYSEMANTICSCBA, LPVOID, DWORD) override {
        return DI_OK;
    }
    STDMETHOD(ConfigureDevices)(LPDICONFIGUREDEVICESCALLBACK, LPDICONFIGUREDEVICESPARAMSA, DWORD, LPVOID) override {
        return DIERR_UNSUPPORTED;
    }

  private:
    ULONG refs_ = 1;
};

}  // namespace

void InputKey(unsigned scancode, bool down) {
    std::lock_guard<std::mutex> hold(g_lock);
    if (scancode < sizeof g_keys) g_keys[scancode] = down ? 0x80 : 0;
}

void InputButton(unsigned button, bool down) {
    std::lock_guard<std::mutex> hold(g_lock);
    if (button < sizeof g_mouse.rgbButtons) g_mouse.rgbButtons[button] = down ? 0x80 : 0;
}

void InputLook(long dx, long dy, long wheel) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_mouse.lX += dx;
    g_mouse.lY += dy;
    g_mouse.lZ += wheel;
}

void InputReset() {
    std::lock_guard<std::mutex> hold(g_lock);
    std::memset(g_keys, 0, sizeof g_keys);
    std::memset(&g_mouse, 0, sizeof g_mouse);
}

}  // namespace driver

// The exe's import. Without a driven game, the system's own DirectInput.
extern "C" HRESULT WINAPI DriverDirectInput8Create(HINSTANCE instance, DWORD version, REFIID iid, LPVOID* out,
                                                   LPUNKNOWN outer) {
    if (GetEnvironmentVariableA("TES_FALLOUT_PIPE", nullptr, 0)) {
        *out = static_cast<IDirectInput8A*>(new driver::Input);
        return DI_OK;
    }
    char path[MAX_PATH];
    GetSystemDirectoryA(path, MAX_PATH);
    strcat_s(path, "\\dinput8.dll");
    using Create = HRESULT(WINAPI*)(HINSTANCE, DWORD, REFIID, LPVOID*, LPUNKNOWN);
    const auto real = reinterpret_cast<Create>(GetProcAddress(LoadLibraryA(path), "DirectInput8Create"));
    return real ? real(instance, version, iid, out, outer) : DIERR_GENERIC;
}
