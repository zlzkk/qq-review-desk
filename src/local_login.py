"""Optional Windows DPAPI storage. Only the account and authorization code."""
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import tempfile


class Blob(ct.Structure):
    _fields_ = (("size",wt.DWORD),("ptr",ct.POINTER(ct.c_ubyte)))


def transform(data,protect):
    if os.name!="nt" or not data:
        raise OSError("Windows DPAPI required")
    crypt = ct.WinDLL("crypt32",use_last_error=True)
    free = ct.WinDLL("kernel32",use_last_error=True).LocalFree
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ct.POINTER(Blob),ct.c_void_p,ct.c_void_p,ct.c_void_p,ct.c_void_p,wt.DWORD,ct.POINTER(Blob)]
    fn.restype = wt.BOOL
    raw = (ct.c_ubyte*len(data)).from_buffer_copy(data)
    incoming = Blob(len(raw),raw)
    output = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. Do not use the machine-wide flag.
        if not fn(ct.byref(incoming),None,None,None,None,1,ct.byref(output)):
            raise ct.WinError(ct.get_last_error())
        return ct.string_at(output.ptr,output.size)
    finally:
        ct.memset(ct.addressof(raw),0,len(raw))
        if output.ptr:
            ct.memset(output.ptr,0,output.size)
            free(output.ptr)


class LoginStore:
    def __init__(self,folder=None):
        self.file = (Path(folder) if folder else Path(os.environ["LOCALAPPDATA"])/"ReviewDeskQQ")/"account.dpapi"

    def read(self):
        if not self.file.exists():
            return None
        if self.file.stat().st_size>16384:
            raise ValueError("Unexpected data")
        result = json.loads(transform(self.file.read_bytes(),False))
        return result["address"],result["code"]

    def save(self,address,code):
        encrypted = transform(json.dumps({"address":address,"code":code}).encode(),True)
        self.file.parent.mkdir(exist_ok=True,parents=True)
        with tempfile.NamedTemporaryFile(dir=self.file.parent,delete=False) as output:
            tmp = Path(output.name)
            output.write(encrypted)
        try:
            os.replace(tmp,self.file)
        finally:
            tmp.unlink(missing_ok=True)

    def clear(self):
        self.file.unlink(missing_ok=True)
