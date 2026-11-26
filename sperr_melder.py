"""
Lässt sich von Windows benachrichtigen, sobald der Bildschirm gesperrt oder entsperrt wird.

Windows schickt die Nachricht WM_WTSSESSION_CHANGE genau im Moment des Sperrens (Win+L,
Deckel zu, automatische Sperre). Das ist zuverlässiger als regelmäßiges Abfragen, weil die
App die Sperre so auch dann mitbekommt, wenn der Laptop kurz danach in den Standby geht.

Läuft in einem eigenen Hintergrund-Thread mit einem unsichtbaren Fenster. Die Oberfläche
(tkinter) holt die Ereignisse über abholen() ab.
"""
import queue
import sys
import threading
import time

WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0


class SperrMelder:
    def __init__(self):
        self._ereignisse = queue.Queue()
        self.aktiv = False        # True, sobald Windows-Benachrichtigungen ankommen können
        self.gesperrt = False     # aktueller Zustand laut Windows
        self.fehler = ""
        if sys.platform == "win32":
            threading.Thread(target=self._lauf, daemon=True, name="SperrMelder").start()

    def abholen(self):
        """Alle neuen Ereignisse als Liste [("lock"|"unlock", zeitpunkt), ...]."""
        liste = []
        while True:
            try:
                liste.append(self._ereignisse.get_nowait())
            except queue.Empty:
                return liste

    def _lauf(self):
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)

            LRESULT = ctypes.c_ssize_t
            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.DefWindowProcW.restype = LRESULT
            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                               wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
            user32.CreateWindowExW.restype = wintypes.HWND
            wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
            wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = wintypes.BOOL

            def fensterfunktion(hwnd, msg, wparam, lparam):
                if msg == WM_WTSSESSION_CHANGE:
                    if wparam == WTS_SESSION_LOCK:
                        self.gesperrt = True
                        self._ereignisse.put(("lock", time.time()))
                    elif wparam == WTS_SESSION_UNLOCK:
                        self.gesperrt = False
                        self._ereignisse.put(("unlock", time.time()))
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            self._wndproc = WNDPROC(fensterfunktion)  # Referenz halten, sonst räumt Python sie weg

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                            ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                            ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                            ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

            hinstance = kernel32.GetModuleHandleW(None)
            klasse = WNDCLASSW()
            klasse.lpfnWndProc = self._wndproc
            klasse.hInstance = hinstance
            klasse.lpszClassName = "FlowTrackerSperrMelder"
            user32.RegisterClassW(ctypes.byref(klasse))

            # Unsichtbares Fenster (wird nie angezeigt), nur um Nachrichten zu empfangen
            hwnd = user32.CreateWindowExW(0, "FlowTrackerSperrMelder", "FlowTracker Sperr-Melder", 0,
                                          0, 0, 0, 0, None, None, hinstance, None)
            if not hwnd:
                self.fehler = f"CreateWindowEx fehlgeschlagen ({ctypes.get_last_error()})"
                return
            if not wtsapi32.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION):
                self.fehler = f"WTSRegisterSessionNotification fehlgeschlagen ({ctypes.get_last_error()})"
                return

            self.aktiv = True
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            self.fehler = str(e)
            self.aktiv = False
