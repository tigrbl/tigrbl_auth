"""Use a protected owner-only DACL at creation, before writing key material."""

import ctypes as ct
import msvcrt
import os
from ctypes import wintypes as wt
from pathlib import Path
from secrets import token_hex

_advapi = ct.WinDLL("advapi32", use_last_error=True)
_kernel = ct.WinDLL("kernel32", use_last_error=True)
_kernel.CreateFileW.restype = wt.HANDLE
_OWNER_ONLY = "D:P(A;;FA;;;OW)"
_DACL_SECURITY_INFORMATION = 4
_SE_FILE_OBJECT = 1


class _SecurityAttributes(ct.Structure):
    _fields_ = [
        ("length", wt.DWORD),
        ("descriptor", wt.LPVOID),
        ("inherit", wt.BOOL),
    ]


def private_tempfile(path: Path) -> tuple[int, str]:
    name = str(path.with_name(f".{path.name}.{token_hex(16)}.tmp"))
    sd = wt.LPVOID()
    if not _advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        _OWNER_ONLY, 1, ct.byref(sd), None
    ):
        raise ct.WinError(ct.get_last_error())
    try:
        security = _SecurityAttributes(ct.sizeof(_SecurityAttributes), sd, False)
        # GENERIC_WRITE, no sharing, CREATE_NEW, FILE_ATTRIBUTE_NORMAL
        raw = _kernel.CreateFileW(name, 0x40000000, 0, ct.byref(security), 1, 0x80, None)
        if raw == wt.HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        try:
            return msvcrt.open_osfhandle(raw, os.O_WRONLY | os.O_BINARY), name
        except BaseException:
            _kernel.CloseHandle(wt.HANDLE(raw))
            os.unlink(name)
            raise
    finally:
        _kernel.LocalFree(sd)


def require_private_acl(fd: int) -> None:
    sd = wt.LPVOID()
    error = _advapi.GetSecurityInfo(
        wt.HANDLE(msvcrt.get_osfhandle(fd)), _SE_FILE_OBJECT,
        _DACL_SECURITY_INFORMATION, None, None, None, None, ct.byref(sd),
    )
    if error:
        raise ct.WinError(error)
    try:
        text = wt.LPWSTR()
        if not _advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            sd, 1, _DACL_SECURITY_INFORMATION, ct.byref(text), None
        ):
            raise ct.WinError(ct.get_last_error())
        try:
            if text.value != _OWNER_ONLY:
                raise PermissionError("PQC private key must have an owner-only DACL")
        finally:
            _kernel.LocalFree(text)
    finally:
        _kernel.LocalFree(sd)
