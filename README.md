# FlowTracker

Track your focus sessions, breaks and productivity on Windows, macOS and Linux. All data stays on your computer
(`%APPDATA%\FlowTracker`).

## Download

**[⬇ Download FlowTracker for Windows](https://github.com/Til-G-man/FlowTracker/releases/latest/download/FlowTracker-Setup.exe)**

If Windows shows "Windows protected your PC", click **More info → Run anyway**
(the app is free and has no paid code-signing certificate).

Updates: FlowTracker shows an **Update** button on its home screen when a new version is available.

### macOS and Linux (beta)

- **Mac with Apple chip (M1–M4):** [FlowTracker-macOS-apple-silicon.zip](https://github.com/Til-G-man/FlowTracker/releases/latest/download/FlowTracker-macOS-apple-silicon.zip)
- **Mac with Intel chip:** [FlowTracker-macOS-intel.zip](https://github.com/Til-G-man/FlowTracker/releases/latest/download/FlowTracker-macOS-intel.zip)
- **Linux (64-bit):** [FlowTracker-Linux.tar.gz](https://github.com/Til-G-man/FlowTracker/releases/latest/download/FlowTracker-Linux.tar.gz)

**Mac:** unzip, drag `FlowTracker.app` into *Applications* and open it. Because the app is not signed
by Apple, macOS blocks it the first time: open **System Settings → Privacy & Security**, scroll down and
click **Open Anyway** (or run `xattr -cr /Applications/FlowTracker.app` in Terminal once).
Data is stored in `~/Library/Application Support/FlowTracker`.

**Linux:** `tar -xzf FlowTracker-Linux.tar.gz`, then start `FlowTracker/FlowTracker`.
`FlowTracker/install.sh` adds a start menu entry (`--autostart` also starts it at login).
Data is stored in `~/.local/share/FlowTracker`.

Not available on macOS/Linux yet: the "Window Activity" tracker, automatic updates (the Update
button opens the download page instead) and the installer's autostart option on Mac
(add it via *System Settings → General → Login Items*).

## Website

The public website lives in `docs/` (German: download, Anleitung, Wissen) and is served by GitHub Pages:
**Settings → Pages → Source: Deploy from a branch → `main` / `/docs`**.
The download buttons always point to the newest release (Windows, Mac Apple chip/Intel, Linux). The big button picks the visitor's system; platforms missing from the newest release show "bald verfügbar".

## Weiterentwickeln (lokal testen, dann veröffentlichen)

**Einmalig einrichten**

1. [Git](https://git-scm.com/download/win), [Python](https://www.python.org/downloads/) und
   [VS Code](https://code.visualstudio.com/) mit der Erweiterung *Python* installieren.
2. Das Repo in einen normalen Ordner klonen (nicht in Google Drive, das verträgt sich schlecht mit Git):
   `git clone https://github.com/Til-G-man/FlowTracker.git`
3. Den Ordner in VS Code öffnen, dann *Terminal → Run Task → Pakete installieren*.

**Testen**

- In VS Code links auf *Run and Debug*, oben **FlowTracker (Testdaten)** wählen und ▶ drücken
  (oder `dev.bat` doppelklicken).
- Der Testmodus nutzt einen eigenen Ordner `%APPDATA%\FlowTracker-Test`. Beim ersten Start wird
  eine **Kopie** deiner echten Daten angelegt, die echten Daten bleiben unberührt. Zum Zurücksetzen
  den Testordner löschen. Im Fenstertitel steht dann `[TEST – Testdaten]`.
- **FlowTracker (echte Daten)** startet die App mit deinen echten Daten.

**Veröffentlichen**

Wenn alles passt: *Terminal → Run Task → Neue Version veröffentlichen* (oder `release.bat`
doppelklicken). Das Skript fragt nach einer kurzen Beschreibung, lädt die Änderungen auf GitHub
hoch und setzt die nächste Versionsnummer. GitHub baut daraus `FlowTracker-Setup.exe`, und alle
installierten Apps bieten das Update an.

## Run from source

```bash
pip install -r requirements.txt
python main.py
```

## Publishing a new version (for maintainers)

```bash
git tag v1.1.0
git push --tags
```

GitHub Actions then builds `FlowTracker-Setup.exe`, publishes it as the latest release, and all
installed copies offer the update automatically. The version number comes only from the tag –
`version.py` stays at `"dev"` in the repository.
