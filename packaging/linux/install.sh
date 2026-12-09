#!/bin/sh
# Legt FlowTracker im Startmenü an (und auf Wunsch im Autostart).
#   ./install.sh              -> Eintrag im Startmenü
#   ./install.sh --autostart  -> zusätzlich beim Anmelden automatisch starten
#   ./install.sh --remove     -> beide Einträge wieder entfernen
set -e
ORDNER="$(cd "$(dirname "$0")" && pwd)"
MENU="${XDG_DATA_HOME:-$HOME/.local/share}/applications/flowtracker.desktop"
AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/flowtracker.desktop"

if [ "$1" = "--remove" ]; then
    rm -f "$MENU" "$AUTO"
    echo "FlowTracker-Einträge entfernt. Deine Daten liegen weiter in ~/.local/share/FlowTracker."
    exit 0
fi

mkdir -p "$(dirname "$MENU")"
cat > "$MENU" <<EOT
[Desktop Entry]
Type=Application
Name=FlowTracker
Comment=Track focus sessions and todos
Exec="$ORDNER/FlowTracker"
Path=$ORDNER
Terminal=false
Categories=Utility;Office;
EOT
chmod +x "$MENU"
echo "FlowTracker ist jetzt im Startmenü."

if [ "$1" = "--autostart" ]; then
    mkdir -p "$(dirname "$AUTO")"
    cp "$MENU" "$AUTO"
    echo "FlowTracker startet ab jetzt automatisch beim Anmelden."
fi
