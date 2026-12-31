"""Credencial opcional de Biohub en el almacén de la cuenta de Windows."""

import sys

win32cred = None
if sys.platform == "win32":
    try:
        from win32ctypes.pywin32 import win32cred
        from win32ctypes.pywin32.pywintypes import error as WindowsCredentialError
    except ImportError:
        win32cred = None

TARGET = "Docking Matrix/Biohub API"


def available():
    return win32cred is not None


def read_key():
    if not available():
        return ""
    try:
        entry = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
        return entry["CredentialBlob"].decode("utf-16-le") if entry else ""
    except WindowsCredentialError as exc:
        if exc.winerror == 1168:  # Windows no encontró esta entrada.
            return ""
        raise OSError("Windows no pudo leer la clave guardada de Biohub.") from None
    except (KeyError, UnicodeError):
        raise OSError("La entrada de Biohub no es válida. Vuelve a introducir la clave.") from None


def save_key(value):
    if not available():
        raise OSError("El Administrador de credenciales de Windows no está disponible.")
    try:
        win32cred.CredWrite({
            "Type": win32cred.CRED_TYPE_GENERIC,
            "TargetName": TARGET,
            "UserName": "Biohub",
            "CredentialBlob": value,
            "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        })
    except WindowsCredentialError:
        raise OSError("Windows no pudo guardar la clave de Biohub.") from None


def forget_key():
    if not available():
        raise OSError("El Administrador de credenciales de Windows no está disponible.")
    try:
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC)
    except WindowsCredentialError as exc:
        if exc.winerror != 1168:
            raise OSError("Windows no pudo quitar la clave guardada de Biohub.") from None
