"""Kleine Helfer für alles, was sich zwischen Windows, macOS und Linux unterscheidet.

Alles hier ist bewusst fehlertolerant: Wenn etwas auf einem System nicht geht,
läuft die App trotzdem weiter (dann eben ohne diese eine Funktion).
"""
import os
import shutil
import subprocess
import sys

IST_WINDOWS = sys.platform == "win32"
IST_MAC = sys.platform == "darwin"
IST_LINUX = sys.platform.startswith("linux")

# Rechtsklick: Auf dem Mac meldet Tk ihn als Button-2, sonst als Button-3
RECHTSKLICK = ("<Button-2>", "<Control-Button-1>") if IST_MAC else ("<Button-3>",)
# Speichern-Kürzel in Textfeldern
SPEICHERN_KUERZEL = ("<Command-Return>", "<Control-Return>") if IST_MAC else ("<Control-Return>",)
SPEICHERN_TEXT = "⌘+Enter = save" if IST_MAC else "Ctrl+Enter = save"


def binde_rechtsklick(widget, funktion, add=None):
    for ereignis in RECHTSKLICK:
        widget.bind(ereignis, funktion, add=add)


def oeffne_datei(pfad):
    """Datei oder Ordner mit dem Standardprogramm des Systems öffnen."""
    if IST_WINDOWS:
        os.startfile(pfad)
    elif IST_MAC:
        subprocess.Popen(["open", pfad])
    else:
        subprocess.Popen(["xdg-open", pfad])


def _ausgabe(befehl, timeout=2):
    return subprocess.run(befehl, capture_output=True, text=True, timeout=timeout).stdout


_mac_cg = None


def _mac_gesperrt():
    """Fragt bei macOS die aktuelle Sitzung ab (CGSSessionScreenIsLocked)."""
    global _mac_cg
    import ctypes
    if _mac_cg is None:
        cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFDictionaryGetValue.restype = ctypes.c_void_p
        cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFBooleanGetValue.restype = ctypes.c_bool
        cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        schluessel = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)  # UTF-8
        _mac_cg = (cg, cf, schluessel)
    cg, cf, schluessel = _mac_cg
    sitzung = cg.CGSessionCopyCurrentDictionary()
    if not sitzung:
        return False
    try:
        wert = cf.CFDictionaryGetValue(sitzung, schluessel)
        return bool(wert) and cf.CFBooleanGetValue(wert)
    finally:
        cf.CFRelease(sitzung)


def bildschirm_gesperrt():
    """True, wenn der Bildschirm gerade gesperrt ist. Unbekannt -> False.

    Windows wird in app.py direkt behandelt; hier geht es um macOS und Linux.
    """
    try:
        if IST_MAC:
            return _mac_gesperrt()
        if IST_LINUX and shutil.which("loginctl"):
            # Funktioniert mit GNOME, KDE und den meisten anderen systemd-Desktops
            sitzung = os.environ.get("XDG_SESSION_ID") or "auto"
            befehl = ["loginctl", "show-session", sitzung, "-p", "LockedHint", "--value"]
            return _ausgabe(befehl).strip().lower() == "yes"
    except Exception:
        pass
    return False


def benachrichtigung(titel, text):
    """Systemhinweis anzeigen. Gibt True zurück, wenn es geklappt hat."""
    try:
        if IST_MAC:
            skript = f'display notification "{text}" with title "{titel}"'
            subprocess.Popen(["osascript", "-e", skript])
            return True
        if IST_LINUX and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", "FlowTracker", titel, text])
            return True
        from plyer import notification
        notification.notify(title=titel, message=text, timeout=10)
        return True
    except Exception:
        return False
