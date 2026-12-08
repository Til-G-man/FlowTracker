# FlowTracker

Track your focus sessions, breaks and productivity on Windows. All data stays on your computer
(`%APPDATA%\FlowTracker`).

## Download

**[⬇ Download FlowTracker for Windows](https://github.com/Til-G-man/FlowTracker/releases/latest/download/FlowTracker-Setup.exe)**

If Windows shows "Windows protected your PC", click **More info → Run anyway**
(the app is free and has no paid code-signing certificate).

Updates: FlowTracker shows an **Update** button on its home screen when a new version is available.

## Website

The public website lives in `docs/` (German: download, Anleitung, Wissen) and is served by GitHub Pages:
**Settings → Pages → Source: Deploy from a branch → `main` / `/docs`**.
The download button always points to the newest release's `FlowTracker-Setup.exe`.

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
