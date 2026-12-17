import os
import sys
import json
import shutil
import fokus_analyse

lern_erinnerung_minuten = 25
pausenbenachrichtigung = True
aktivitaetentracker = False


def _daten_ordner():
    """Üblicher Ordner für App-Daten des jeweiligen Systems (unabhängig davon, wo die .exe liegt)."""
    if sys.platform == "win32":
        basis = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    elif sys.platform == "darwin":
        basis = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        basis = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(basis, "FlowTracker")


# Windows: C:\Users\Name\AppData\Roaming\FlowTracker
# Zum Testen kann ein eigener Ordner gesetzt werden (siehe dev.bat / VS Code "Testdaten"),
# dann bleiben die echten Daten unberührt.
TESTORDNER = os.environ.get("FLOWTRACKER_DATEN", "").strip()
BASE_DIR = TESTORDNER or _daten_ordner()
# Hier lagen die Daten bis v1.1.0 – wird beim Start einmalig nach BASE_DIR verschoben
ALTER_ORDNER = os.path.join(os.path.expanduser("~"), "FlowTrackerData")

# Alle Dateien werden fest mit diesem Ordner verknüpft
DATEI_EINSTELLUNGEN = os.path.join(BASE_DIR, "einstellungen.json")
DATEI_KOMMENTARE = os.path.join(BASE_DIR, "kommentare.csv")
DATEI_AKTIVITAETEN = os.path.join(BASE_DIR, "aktivitaeten.csv")
DATEI_FENSTER = os.path.join(BASE_DIR, "fenster.csv")
DATEI_AKT_LISTE = os.path.join(BASE_DIR, "aktivitaeten_liste.txt")
DATEI_VORLAGEN = os.path.join(BASE_DIR, "vorlagen.txt")
DATEI_FAECHER = os.path.join(BASE_DIR, "faecher.txt")
DATEI_EVENTS = os.path.join(BASE_DIR, "events.txt")
DATEI_EVENT_LOGS = os.path.join(BASE_DIR, "event_logs.csv")
DATEI_TODOS = os.path.join(BASE_DIR, "todos.json")
DATEI_TODOS_ERLEDIGT = os.path.join(BASE_DIR, "todos_erledigt.json")
DATEI_TODO_TAGS = os.path.join(BASE_DIR, "todo_tags.txt")
# Stichwörter für die Fokus-Auswertung des Fenster-Trackers (eins pro Zeile)
DATEI_KAT_LERNEN = os.path.join(BASE_DIR, "fenster_lernen.txt")
DATEI_KAT_ABLENKUNG = os.path.join(BASE_DIR, "fenster_ablenkung.txt")

def _uebernehme_alte_daten():
    """Verschiebt die Daten aus dem alten Ordner (~/FlowTrackerData) einmalig nach BASE_DIR.

    Passiert nur, wenn am neuen Ort noch keine Einstellungen liegen. So wird nie etwas überschrieben.
    """
    if TESTORDNER or not os.path.isdir(ALTER_ORDNER) or os.path.exists(os.path.join(BASE_DIR, "einstellungen.json")):
        return
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        for name in os.listdir(ALTER_ORDNER):
            ziel = os.path.join(BASE_DIR, name)
            if not os.path.exists(ziel):
                shutil.move(os.path.join(ALTER_ORDNER, name), ziel)
        # Alten Ordner nur entfernen, wenn er jetzt leer ist
        if not os.listdir(ALTER_ORDNER):
            os.rmdir(ALTER_ORDNER)
    except Exception as e:
        print(f"Konnte alte Daten nicht übernehmen: {e}")


def _lege_testordner_an():
    """Testmodus: beim ersten Start eine Kopie der echten Daten anlegen, damit man mit
    realistischen Daten testen kann. Die echten Daten werden dabei nie verändert.
    Zum Zurücksetzen den Testordner einfach löschen."""
    if not TESTORDNER or os.path.exists(TESTORDNER):
        return
    echt = _daten_ordner()
    try:
        if os.path.isdir(echt) and os.path.abspath(echt) != os.path.abspath(TESTORDNER):
            shutil.copytree(echt, TESTORDNER)
    except Exception as e:
        print(f"Konnte echte Daten nicht in den Testordner kopieren: {e}")


def init_projekt():
    # 0. Testmodus vorbereiten bzw. Daten aus dem alten Speicherort übernehmen (einmalig)
    _lege_testordner_an()
    _uebernehme_alte_daten()

    # 1. Prüfen und Erstellen des Hauptordners, falls er nicht existiert
    if not os.path.exists(BASE_DIR):
        os.makedirs(BASE_DIR)

    # 2. Standard-Textdateien mit Startwerten füllen, falls sie neu sind
    standard_aktivitaeten = "Productivity\nBreak\nLunch\n"
    standard_vorlagen = "Deep Work\nCoding Session\nExam Prep\n"
    standard_faecher = "vocabulary\nBiology\nMaterials\nFEA"
    standard_events = "Cofein\nstretch\nWalk\n"

    dateien_standards = [
        (DATEI_AKT_LISTE, standard_aktivitaeten),
        (DATEI_VORLAGEN, standard_vorlagen),
        (DATEI_FAECHER, standard_faecher),
        (DATEI_EVENTS, standard_events)
    ]

    dateien_standards += [
        (DATEI_KAT_LERNEN, "\n".join(fokus_analyse.STANDARD_LERNEN) + "\n"),
        (DATEI_KAT_ABLENKUNG, "\n".join(fokus_analyse.STANDARD_ABLENKUNG) + "\n"),
    ]

    for dateipfad, inhalt in dateien_standards:
        if not os.path.exists(dateipfad):
            with open(dateipfad, "w", encoding="utf-8") as f:
                f.write(inhalt)

    # 3. Einstellungen initialisieren, falls nicht vorhanden
    if not os.path.exists(DATEI_EINSTELLUNGEN):
        standard_einstellungen = {
            "lern_erinnerung_minuten": lern_erinnerung_minuten,
            "pausenbenachrichtigung": pausenbenachrichtigung,
            "aktivitaetentracker": aktivitaetentracker
        }
        speichere_einstellungen(standard_einstellungen)

def lade_einstellungen():
    if os.path.exists(DATEI_EINSTELLUNGEN):
        try:
            with open(DATEI_EINSTELLUNGEN, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {
        "lern_erinnerung_minuten": lern_erinnerung_minuten,
        "pausenbenachrichtigung": pausenbenachrichtigung,
        "aktivitaetentracker": aktivitaetentracker
    }

def speichere_einstellungen(einstellungen):
    with open(DATEI_EINSTELLUNGEN, "w", encoding="utf-8") as f:
        json.dump(einstellungen, f, indent=4)