"""
Datenlogik für die Todo-Liste (ohne Oberfläche).

Dateien (alle im Datenordner, siehe config_manager.BASE_DIR):
- todos.json            -> alle offenen Todos
- todos_erledigt.json   -> alle abgehakten Todos (werden nicht mehr angezeigt)
- todo_tags.txt         -> selbst erstellte Tags
- todo_tag_reihenfolge.txt -> Reihenfolge aller Tags (per Maus sortierbar)

Aufbau eines Todos:
{
    "id": "a1b2c3...",
    "text": "Übungsblatt 3",
    "tags": ["Biology", "Uni"],
    "faellig": "2026-11-20" oder None,      # Stichtag
    "vorlauf_tage": 2,                       # so viele Tage vor dem Stichtag schon in der Session zeigen
    "wiederholung": None oder z. B.
        {"art": "daily"}                                   täglich
        {"art": "weekly"}                                  wöchentlich
        {"art": "monthly"}                                 monatlich
        {"art": "weekdays", "wochentage": [0, 3]}          an bestimmten Wochentagen (0 = Montag)
        {"art": "custom", "intervall": 2, "periode": "weeks"}  alle N Tage/Wochen/Monate/Jahre
        jeweils optional mit "bis": "2026-12-31" (letzter möglicher Termin)
    "link": "https://..." oder "C:\\Pfad\\Datei.pdf" oder "",
    "dauer_min": 60 oder None,               # geschätzte Dauer
    "zeit_getrackt_min": 12.5,               # bisher im Fokus verbrachte Zeit
    "notiz": "freier Text",                  # Notiz zum Todo
    "notiz_farbe": "#ffd54f" oder "",        # Farbe des Notiz-Symbols
    "erstellt": "2026-11-18 21:40:00"
}
"""
import json
import os
import shutil
import uuid
from calendar import monthrange
from datetime import date, datetime, timedelta

import config_manager as cm
import utils

PERIODEN = ["days", "weeks", "months", "years"]
WOCHENTAGE = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WIEDERHOLUNGS_ARTEN = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly",
                       "weekdays": "On weekdays", "custom": "Custom"}


# ---------------------------------------------------------------- Dateien

def _lade_json(pfad):
    if not os.path.exists(pfad):
        return []
    try:
        with open(pfad, "r", encoding="utf-8") as f:
            daten = json.load(f)
        return daten if isinstance(daten, list) else []
    except Exception:
        # Kaputte Datei nicht überschreiben, sondern sichern
        sicherung = pfad.replace(".json", f"_defekt_{datetime.now():%Y%m%d_%H%M%S}.json")
        try:
            shutil.copy(pfad, sicherung)
        except Exception:
            pass
        return []


def _speichere_json(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=2, ensure_ascii=False)
    os.replace(tmp, pfad)  # erst schreiben, dann ersetzen -> keine halben Dateien


def lade_todos():
    return _lade_json(cm.DATEI_TODOS)


def speichere_todos(todos):
    _speichere_json(cm.DATEI_TODOS, todos)


def lade_erledigte():
    return _lade_json(cm.DATEI_TODOS_ERLEDIGT)


def hole_todo(todo_id):
    for t in lade_todos():
        if t["id"] == todo_id:
            return t
    return None


# ---------------------------------------------------------------- Tags

def eigene_tags():
    return utils.lese_textdatei(cm.DATEI_TODO_TAGS)


def automatische_tags():
    """Subjects und Aktivitäten werden automatisch als Tags angeboten."""
    return utils.lese_textdatei(cm.DATEI_FAECHER) + utils.lese_textdatei(cm.DATEI_AKT_LISTE)


def _datei_reihenfolge():
    return os.path.join(cm.BASE_DIR, "todo_tag_reihenfolge.txt")


def alle_tags():
    """Alle Tags (eigene + Subjects + Aktivitäten) in der vom Nutzer sortierten Reihenfolge."""
    basis, gesehen = [], set()
    for tag in eigene_tags() + automatische_tags():
        if tag.lower() not in gesehen:
            gesehen.add(tag.lower())
            basis.append(tag)

    nach_name = {t.lower(): t for t in basis}
    ergebnis, benutzt = [], set()
    for tag in utils.lese_textdatei(_datei_reihenfolge()):
        key = tag.lower()
        if key in nach_name and key not in benutzt:
            ergebnis.append(nach_name[key])
            benutzt.add(key)
    # Neue Tags (noch nicht sortiert) hinten anhängen
    ergebnis += [t for t in basis if t.lower() not in benutzt]
    return ergebnis


def speichere_tag_reihenfolge(tags):
    utils.schreibe_textdatei(_datei_reihenfolge(), list(tags))


def tag_hinzufuegen(tag):
    """Speichert einen neuen Tag, falls es ihn (auch automatisch) noch nicht gibt."""
    tag = tag.strip()
    if not tag:
        return
    if tag.lower() in (t.lower() for t in alle_tags()):
        return
    utils.schreibe_textdatei(cm.DATEI_TODO_TAGS, eigene_tags() + [tag])


def tags_aus_text(text):
    """'Uni, Biology' -> ['Uni', 'Biology']"""
    return [t.strip() for t in (text or "").split(",") if t.strip()]


# ---------------------------------------------------------------- Datum

def parse_datum(text):
    """Akzeptiert 20.11.2026, 20.11., 2026-11-20, today/heute, tomorrow/morgen. Leer -> None."""
    text = (text or "").strip().lower()
    if not text:
        return None
    heute = date.today()
    if text in ("today", "heute"):
        return heute
    if text in ("tomorrow", "morgen"):
        return heute + timedelta(days=1)
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    try:
        d = datetime.strptime(text.rstrip(".") + f".{heute.year}", "%d.%m.%Y").date()
        return d
    except ValueError:
        pass
    raise ValueError(f"Unknown date: {text}")


def datum_anzeige(iso):
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return d.strftime("%d.%m.%Y")


def _addiere_periode(d, intervall, periode):
    if periode == "days":
        return d + timedelta(days=intervall)
    if periode == "weeks":
        return d + timedelta(weeks=intervall)
    if periode in ("months", "years"):
        monate = intervall * (12 if periode == "years" else 1)
        m = d.month - 1 + monate
        jahr, monat = d.year + m // 12, m % 12 + 1
        return date(jahr, monat, min(d.day, monthrange(jahr, monat)[1]))
    raise ValueError(periode)


def _art(w):
    # Ältere Todos haben nur intervall/periode -> "custom"
    return w.get("art") or "custom"


def _schritt(w):
    art = _art(w)
    if art == "daily":
        return 1, "days"
    if art == "weekly":
        return 1, "weeks"
    if art == "monthly":
        return 1, "months"
    return max(int(w.get("intervall", 1)), 1), w.get("periode", "days")


def _naechster_wochentag(ab, wochentage):
    """Erster Tag >= ab, dessen Wochentag in der Liste ist."""
    for i in range(7):
        d = ab + timedelta(days=i)
        if d.weekday() in wochentage:
            return d
    return None


def erster_termin(wiederholung, heute=None):
    """Startdatum, wenn ein wiederkehrendes Todo ohne Stichtag angelegt wird."""
    heute = heute or date.today()
    if _art(wiederholung) == "weekdays" and wiederholung.get("wochentage"):
        return _naechster_wochentag(heute, wiederholung["wochentage"]).isoformat()
    return heute.isoformat()


def naechster_termin(faellig_iso, wiederholung, heute=None):
    """Nächster Stichtag einer Wiederholung (immer nach heute). None, wenn das Enddatum überschritten ist."""
    heute = heute or date.today()
    basis = date.fromisoformat(faellig_iso) if faellig_iso else heute

    if _art(wiederholung) == "weekdays":
        tage = wiederholung.get("wochentage") or [basis.weekday()]
        neu = _naechster_wochentag(max(basis, heute) + timedelta(days=1), tage)
    else:
        intervall, periode = _schritt(wiederholung)
        neu = _addiere_periode(basis, intervall, periode)
        while neu <= heute:
            neu = _addiere_periode(neu, intervall, periode)

    bis = wiederholung.get("bis")
    if bis and neu > date.fromisoformat(bis):
        return None
    return neu.isoformat()


# ---------------------------------------------------------------- Anzeige-Regeln

def ist_ueberfaellig(todo, heute=None):
    heute = heute or date.today()
    return bool(todo.get("faellig")) and date.fromisoformat(todo["faellig"]) < heute


def ist_heute_sichtbar(todo, heute=None):
    """Ohne Stichtag: immer. Mit Stichtag: ab (Stichtag - Vorlauf) bis zum Stichtag."""
    heute = heute or date.today()
    if not todo.get("faellig"):
        return True
    faellig = date.fromisoformat(todo["faellig"])
    vorlauf = int(todo.get("vorlauf_tage") or 0)
    return faellig - timedelta(days=vorlauf) <= heute <= faellig


def _sortierschluessel(todo):
    return (todo.get("faellig") or "9999-99-99", todo.get("erstellt", ""))


def todos_fuer_session(heute=None):
    todos = lade_todos()
    return sorted([t for t in todos if ist_heute_sichtbar(t, heute)], key=_sortierschluessel)


def ueberfaellige_todos(heute=None):
    todos = lade_todos()
    return sorted([t for t in todos if ist_ueberfaellig(t, heute)], key=_sortierschluessel)


def alle_offenen_sortiert():
    return sorted(lade_todos(), key=_sortierschluessel)


# ---------------------------------------------------------------- Ändern

def neues_todo(text, tags=None, faellig=None, vorlauf_tage=0, wiederholung=None,
               link="", dauer_min=None, notiz="", notiz_farbe=""):
    todo = {
        "id": uuid.uuid4().hex[:12],
        "text": text.strip(),
        "tags": list(tags or []),
        "faellig": faellig.isoformat() if isinstance(faellig, date) else faellig,
        "vorlauf_tage": int(vorlauf_tage or 0),
        "wiederholung": wiederholung,
        "link": link or "",
        "dauer_min": dauer_min,
        "zeit_getrackt_min": 0,
        "notiz": notiz or "",
        "notiz_farbe": notiz_farbe or "",
        "erstellt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    for tag in todo["tags"]:
        tag_hinzufuegen(tag)
    todos = lade_todos()
    todos.append(todo)
    speichere_todos(todos)
    return todo


def aktualisiere_todo(todo):
    for tag in todo.get("tags", []):
        tag_hinzufuegen(tag)
    todos = lade_todos()
    for i, t in enumerate(todos):
        if t["id"] == todo["id"]:
            todos[i] = todo
            break
    else:
        todos.append(todo)
    speichere_todos(todos)


def loesche_todo(todo_id):
    speichere_todos([t for t in lade_todos() if t["id"] != todo_id])


def setze_notiz(todo_id, notiz, farbe):
    todos = lade_todos()
    for t in todos:
        if t["id"] == todo_id:
            t["notiz"] = notiz
            t["notiz_farbe"] = farbe
            speichere_todos(todos)
            return t
    return None


def addiere_zeit(todo_id, minuten):
    todos = lade_todos()
    for t in todos:
        if t["id"] == todo_id:
            t["zeit_getrackt_min"] = round(float(t.get("zeit_getrackt_min") or 0) + float(minuten), 2)
            speichere_todos(todos)
            return


def abhaken(todo_id, heute=None):
    """Verschiebt das Todo in die Erledigt-Datei. Wiederkehrende Todos bekommen den nächsten Termin."""
    todos = lade_todos()
    todo = next((t for t in todos if t["id"] == todo_id), None)
    if not todo:
        return None

    erledigt = dict(todo)
    erledigt["erledigt_am"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
    erledigte = lade_erledigte()
    erledigte.append(erledigt)
    _speichere_json(cm.DATEI_TODOS_ERLEDIGT, erledigte)

    naechster = naechster_termin(todo.get("faellig"), todo["wiederholung"], heute) if todo.get("wiederholung") else None
    if naechster:
        todo["faellig"] = naechster
        todo["zeit_getrackt_min"] = 0
    else:  # einmaliges Todo oder Wiederholung beendet
        todos = [t for t in todos if t["id"] != todo_id]
    speichere_todos(todos)
    return erledigt  # enthält "erledigt_am" -> damit lässt sich das Abhaken rückgängig machen


def erledigte_sortiert():
    """Abgehakte Todos, das zuletzt erledigte zuerst."""
    return sorted(lade_erledigte(), key=lambda t: t.get("erledigt_am", ""), reverse=True)


def wiederherstellen(todo_id, erledigt_am):
    """Macht ein Abhaken rückgängig: Eintrag aus der Erledigt-Datei holen und wieder als offen speichern.
    Bei wiederkehrenden Todos wird der alte Termin wiederhergestellt."""
    erledigte = lade_erledigte()
    eintrag = next((t for t in erledigte if t["id"] == todo_id and t.get("erledigt_am") == erledigt_am), None)
    if not eintrag:
        return None
    _speichere_json(cm.DATEI_TODOS_ERLEDIGT, [t for t in erledigte if t is not eintrag])

    offen = dict(eintrag)
    offen.pop("erledigt_am", None)
    todos = lade_todos()
    for i, t in enumerate(todos):
        if t["id"] == todo_id:
            todos[i] = offen
            break
    else:
        todos.append(offen)
    speichere_todos(todos)
    return offen


def ueberspringe_termin(todo_id, heute=None):
    """Löscht nur den aktuellen Termin eines wiederkehrenden Todos (ohne ihn als erledigt zu speichern).
    Gibt das Todo mit neuem Termin zurück oder None, wenn es keinen weiteren Termin gibt (dann gelöscht)."""
    todos = lade_todos()
    todo = next((t for t in todos if t["id"] == todo_id), None)
    if not todo:
        return None
    naechster = naechster_termin(todo.get("faellig"), todo["wiederholung"], heute) if todo.get("wiederholung") else None
    if naechster:
        todo["faellig"] = naechster
        todo["zeit_getrackt_min"] = 0
        speichere_todos(todos)
        return todo
    speichere_todos([t for t in todos if t["id"] != todo_id])
    return None


def beschreibe_wiederholung(w):
    if not w:
        return ""
    art = _art(w)
    if art == "weekdays":
        text = ", ".join(WOCHENTAGE[i] for i in sorted(w.get("wochentage", [])))
    elif art == "custom":
        n, p = _schritt(w)
        text = {"days": "daily", "weeks": "weekly", "months": "monthly", "years": "yearly"}.get(p, p) if n == 1 else f"every {n} {p}"
    else:
        text = art
    if w.get("bis"):
        text += f" until {datum_anzeige(w['bis'])[:6]}"
    return text
