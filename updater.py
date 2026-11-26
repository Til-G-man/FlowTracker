"""Update-Pruefung und automatische Installation fuer FlowTracker.

Neue Versionen werden als GitHub-Release veroeffentlicht (git tag vX.Y.Z + push).
Unter Windows laedt die installierte App den neuen Installer herunter, prueft die
SHA-256-Pruefsumme und installiert ihn still. Danach startet die App neu.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

GITHUB_REPO = "Til-G-man/FlowTracker"
SETUP_NAME = "FlowTracker-Setup.exe"
USER_AGENT = "FlowTracker-Updater"

try:
    from version import __version__ as AKTUELLE_VERSION
except Exception:
    AKTUELLE_VERSION = "dev"


def _parse(version):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", (version or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def ist_neuer(remote, lokal=AKTUELLE_VERSION):
    """True, wenn remote (z.B. 'v1.2.0') neuer ist als die laufende Version."""
    r, l = _parse(remote), _parse(lokal)
    if l == (0, 0, 0):
        return False  # Testbuild aus Actions: keine Update-Hinweise
    return bool(r and l and r > l)


def _oeffne(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=timeout)


def pruefe_auf_update():
    """Gibt Infos zur neuesten Version zurueck, wenn sie neuer ist - sonst None."""
    with _oeffne(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest", 5) as r:
        data = json.loads(r.read().decode("utf-8"))
    tag = data.get("tag_name", "")
    if not ist_neuer(tag):
        return None
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets", [])}
    return {
        "tag": tag,
        "seite": data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases/latest",
        "setup_url": assets.get(SETUP_NAME),
        "sha_url": assets.get(SETUP_NAME + ".sha256"),
    }


def kann_selbst_installieren(info):
    """Automatisches Update geht nur in der installierten Windows-Version."""
    return bool(
        info and info.get("setup_url") and info.get("sha_url")
        and sys.platform == "win32" and getattr(sys, "frozen", False)
    )


def lade_und_starte_installer(info, fortschritt=None):
    """Laedt den Installer, prueft die Pruefsumme und startet ihn still.

    fortschritt: optionale Funktion, die einen Wert zwischen 0 und 1 bekommt.
    Wirft eine Exception, wenn etwas schiefgeht.
    """
    with _oeffne(info["sha_url"], 15) as r:
        erwartet = r.read().decode("utf-8").split()[0].strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", erwartet):
        raise ValueError("Invalid checksum file")

    ziel = os.path.join(tempfile.mkdtemp(prefix="FlowTrackerUpdate_"), SETUP_NAME)
    h = hashlib.sha256()
    with _oeffne(info["setup_url"], 30) as r, open(ziel, "wb") as f:
        gesamt = int(r.headers.get("Content-Length") or 0)
        geladen = 0
        while True:
            block = r.read(256 * 1024)
            if not block:
                break
            f.write(block)
            h.update(block)
            geladen += len(block)
            if fortschritt and gesamt:
                fortschritt(geladen / gesamt)

    if h.hexdigest() != erwartet:
        os.remove(ziel)
        raise ValueError("Checksum mismatch - the download is damaged")

    # Installer laeuft unabhaengig weiter, schliesst die App und startet sie danach neu.
    subprocess.Popen(
        [ziel, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
        close_fds=True,
    )
