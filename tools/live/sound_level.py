"""How loud a running game is, read from Windows' own peak meter of its audio session.

A test instance is muted, but the meter reads what the program sends before its mute, so a sound can be
proven without anybody hearing it.

    python -m tools.live.sound_level <pid> [--seconds 5]

See: docs/commentary/headless_testing.md#sound-level
"""

import argparse
import time
from ctypes import HRESULT, POINTER, c_float, c_int, c_uint32, c_void_p, c_wchar_p

import comtypes
from comtypes import COMMETHOD, GUID, IUnknown

_CLSCTX_ALL = 23
_RENDER, _MULTIMEDIA = 0, 1


class IAudioMeterInformation(IUnknown):
    """The peak meter of an endpoint or a session."""

    _iid_ = GUID('{C02216F6-8C67-4B5B-9D00-D008E73E0064}')
    _methods_ = (COMMETHOD([], HRESULT, 'GetPeakValue', (['out'], POINTER(c_float), 'peak')),)


class IAudioSessionControl2(IUnknown):
    """One program's audio session; the methods before GetProcessId keep only their place."""

    _iid_ = GUID('{bfb7ff88-7239-4fc9-8fa2-07c950be9c6d}')
    _methods_ = (*(COMMETHOD([], HRESULT, f'skipped{i}') for i in range(11)),
                 COMMETHOD([], HRESULT, 'GetProcessId', (['out'], POINTER(c_uint32), 'pid')))


class IAudioSessionEnumerator(IUnknown):
    """The sessions of one endpoint."""

    _iid_ = GUID('{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}')
    _methods_ = (COMMETHOD([], HRESULT, 'GetCount', (['out'], POINTER(c_int), 'count')),
                 COMMETHOD([], HRESULT, 'GetSession', (['in'], c_int, 'index'),
                           (['out'], POINTER(POINTER(IUnknown)), 'session')))


class IAudioSessionManager2(IUnknown):
    """An endpoint's session list."""

    _iid_ = GUID('{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}')
    _methods_ = (COMMETHOD([], HRESULT, 'GetAudioSessionControl'), COMMETHOD([], HRESULT, 'GetSimpleAudioVolume'),
                 COMMETHOD([], HRESULT, 'GetSessionEnumerator',
                           (['out'], POINTER(POINTER(IAudioSessionEnumerator)), 'sessions')))


class IMMDevice(IUnknown):
    """An audio endpoint."""

    _iid_ = GUID('{D666063F-1587-4E43-81F1-B948E807363F}')
    _methods_ = (COMMETHOD([], HRESULT, 'Activate', (['in'], POINTER(GUID), 'iid'), (['in'], c_uint32, 'context'),
                           (['in'], c_void_p, 'params'), (['out'], POINTER(POINTER(IUnknown)), 'made')),)


class IMMDeviceEnumerator(IUnknown):
    """The machine's audio endpoints."""

    _iid_ = GUID('{A95664D2-9614-4F35-A746-DE8DB63617E6}')
    _methods_ = (COMMETHOD([], HRESULT, 'EnumAudioEndpoints'),
                 COMMETHOD([], HRESULT, 'GetDefaultAudioEndpoint', (['in'], c_int, 'flow'), (['in'], c_int, 'role'),
                           (['out'], POINTER(POINTER(IMMDevice)), 'device')),
                 COMMETHOD([], HRESULT, 'GetDevice', (['in'], c_wchar_p, 'id'),
                           (['out'], POINTER(POINTER(IMMDevice)), 'device')))


def meters(pid: int) -> list:
    """The peak meters of every audio session of process `pid` on the default output."""
    comtypes.CoInitialize()
    devices = comtypes.CoCreateInstance(GUID('{BCDE0395-E52F-467C-8E3D-C4579291692E}'), IMMDeviceEnumerator,
                                        _CLSCTX_ALL)
    device = devices.GetDefaultAudioEndpoint(_RENDER, _MULTIMEDIA)
    made = device.Activate(IAudioSessionManager2._iid_, _CLSCTX_ALL, None)
    sessions = made.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
    found = [sessions.GetSession(i).QueryInterface(IAudioSessionControl2) for i in range(sessions.GetCount())]
    return [one.QueryInterface(IAudioMeterInformation) for one in found if one.GetProcessId() == pid]


def level(held: list, seconds: float) -> float:
    """The loudest peak, 0 to 1, over `seconds` of the meters `held`."""
    loudest, end = 0.0, time.time() + seconds
    while time.time() < end:
        loudest = max([loudest, *(meter.GetPeakValue() for meter in held)])
        time.sleep(0.01)
    return loudest


def main() -> None:
    """Print the level each second."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('pid', type=int)
    parser.add_argument('--seconds', type=int, default=5)
    args = parser.parse_args()
    held = meters(args.pid)
    print(f'{len(held)} audio session(s)')
    for second in range(args.seconds):
        print(f'{second:3d} s  {level(held, 1.0):.4f}')


if __name__ == '__main__':
    main()
