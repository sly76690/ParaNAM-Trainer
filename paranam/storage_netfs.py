"""Silent native macOS SMB mounting."""

import ctypes as C
import sys

from .storage_network import validate_network_url


def mount_smb(address):

    validate_network_url(address)

    if sys.platform != "darwin":
        raise RuntimeError("NetFS requires macOS.")

    cf = C.CDLL(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    )

    netfs = C.CDLL(
        "/System/Library/Frameworks/NetFS.framework/NetFS"
    )

    P = C.c_void_p

    cf.CFStringCreateWithCString.argtypes = [
        P, C.c_char_p, C.c_uint32
    ]
    cf.CFStringCreateWithCString.restype = P

    cf.CFURLCreateWithString.argtypes = [P, P, P]
    cf.CFURLCreateWithString.restype = P

    cf.CFDictionaryCreateMutable.argtypes = [
        P, C.c_long, P, P
    ]
    cf.CFDictionaryCreateMutable.restype = P

    cf.CFDictionarySetValue.argtypes = [P, P, P]
    cf.CFDictionarySetValue.restype = None

    cf.CFRelease.argtypes = [P]
    cf.CFRelease.restype = None

    netfs.NetFSMountURLSync.argtypes = [
        P, P, P, P, P, P, C.POINTER(P)
    ]

    netfs.NetFSMountURLSync.restype = C.c_int

    objects = []

    def keep(obj):

        if not obj:
            raise RuntimeError(
                "CoreFoundation allocation failed."
            )

        objects.append(obj)
        return obj

    def string(value):

        return keep(
            cf.CFStringCreateWithCString(
                None,
                value.encode("utf-8"),
                0x08000100,
            )
        )

    try:

        url = keep(
            cf.CFURLCreateWithString(
                None, string(address), None
            )
        )

        key_callbacks = C.addressof(
            C.c_byte.in_dll(
                cf, "kCFTypeDictionaryKeyCallBacks"
            )
        )

        value_callbacks = C.addressof(
            C.c_byte.in_dll(
                cf, "kCFTypeDictionaryValueCallBacks"
            )
        )

        options = keep(
            cf.CFDictionaryCreateMutable(
                None, 0,
                key_callbacks,
                value_callbacks,
            )
        )

        cf.CFDictionarySetValue(
            options,
            string("UIOption"),
            string("NoUI"),
        )

        mounted_paths = P()

        result = netfs.NetFSMountURLSync(
            url,
            None,
            None,
            None,
            options,
            None,
            C.byref(mounted_paths),
        )

        if mounted_paths.value:
            keep(mounted_paths.value)

        if result != 0:
            raise OSError(
                f"Native SMB connection failed: NetFS {result}"
            )

    finally:

        for obj in reversed(objects):
            cf.CFRelease(obj)


if __name__ == "__main__":

    try:
        mount_smb(sys.argv[1])
    except Exception as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
