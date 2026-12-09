# Veroeffentlicht den aktuellen Stand als neue FlowTracker-Version.
#
# Ablauf: Aenderungen committen -> auf GitHub (main) hochladen -> neue Versionsnummer (Tag) setzen.
# GitHub baut daraus automatisch FlowTracker-Setup.exe, und alle installierten Apps bieten das Update an.
# Starten per Doppelklick auf release.bat oder in VS Code: Terminal > Run Task > "Neue Version veroeffentlichen".

# Fehler von git werden ueber $LASTEXITCODE geprueft
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Abbruch($text) { Write-Host ""; Write-Host "ABGEBROCHEN: $text" -ForegroundColor Red; exit 1 }
function Run-Git { & git @args; if ($LASTEXITCODE -ne 0) { Abbruch "git $($args -join ' ') ist fehlgeschlagen." } }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Abbruch "Git ist nicht installiert (https://git-scm.com/download/win)." }

Write-Host "=== FlowTracker: neue Version veroeffentlichen ===" -ForegroundColor Cyan

# 1) Nur vom Hauptzweig aus veroeffentlichen
$zweig = (& git rev-parse --abbrev-ref HEAD).Trim()
if ($zweig -ne "main") {
    Abbruch "Du bist auf dem Zweig '$zweig'. Veroeffentlicht wird nur von 'main' (git checkout main)."
}

# 2) Offene Aenderungen committen
$offen = & git status --porcelain
if ($offen) {
    Write-Host ""
    Write-Host "Geaenderte Dateien:" -ForegroundColor Yellow
    & git status --short
    Write-Host ""
    $nachricht = Read-Host "Was hast du geaendert? (kurze Beschreibung)"
    if (-not $nachricht.Trim()) { Abbruch "Keine Beschreibung eingegeben." }
    Run-Git add -A
    Run-Git commit -q -m $nachricht
}

# 3) Neuesten Stand von GitHub holen (falls dort inzwischen etwas dazugekommen ist)
Write-Host "Hole neuesten Stand von GitHub ..."
Run-Git fetch -q --tags origin
& git pull -q --rebase origin main
if ($LASTEXITCODE -ne 0) {
    try { & git rebase --abort *> $null } catch { }
    Abbruch "Deine Aenderungen passen nicht automatisch zum Stand auf GitHub. Bitte melde dich, dann loesen wir das zusammen."
}

# 4) Naechste Versionsnummer bestimmen
$versionen = & git tag --list "v*" | Where-Object { $_ -match '^v\d+\.\d+\.\d+$' } |
    ForEach-Object { [version]($_.Substring(1)) } | Sort-Object
$letzte = if ($versionen) { @($versionen)[-1] } else { [version]"1.0.0" }
$neuFunktion = "v{0}.{1}.0" -f $letzte.Major, ($letzte.Minor + 1)
$neuFix = "v{0}.{1}.{2}" -f $letzte.Major, $letzte.Minor, ($letzte.Build + 1)

Write-Host ""
Write-Host "Aktuelle Version: v$letzte"
Write-Host "  [1] Neue Funktion  -> $neuFunktion"
Write-Host "  [2] Nur Fehler behoben -> $neuFix"
$wahl = Read-Host "Auswahl (1/2, Enter = 1)"
$tag = if ($wahl -eq "2") { $neuFix } else { $neuFunktion }

Write-Host ""
Write-Host "Diese Commits gehen mit $tag raus:" -ForegroundColor Yellow
$seit = if ($versionen) { "v$letzte..HEAD" } else { "HEAD" }
& git log --oneline $seit
Write-Host ""
$ok = Read-Host "Jetzt als $tag veroeffentlichen? (j/n)"
if ($ok -notmatch '^[jJyY]') { Abbruch "Nichts veroeffentlicht. Deine Commits sind lokal gespeichert." }

# 5) Hochladen und Version setzen
Run-Git push -q origin main
Run-Git tag $tag
Run-Git push -q origin $tag

$url = (& git remote get-url origin) -replace '\.git$', '' -replace '^git@github\.com:', 'https://github.com/'
Write-Host ""
Write-Host "Fertig! $tag ist hochgeladen." -ForegroundColor Green
Write-Host "GitHub baut jetzt den Installer (ca. 5-10 Minuten): $url/actions"
Write-Host "Danach bieten alle installierten FlowTracker das Update an."
