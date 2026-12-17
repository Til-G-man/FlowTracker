"""Auswertung des Fenster-Trackers: Wie viel der Lernzeit war man wirklich in Lern-Programmen?

Jeder Eintrag in fenster.csv (Programm + Fenstertitel + Sekunden) wird über Stichwörter einer
Kategorie zugeordnet: Lernen, Ablenkung oder Neutral. Die Stichwörter stehen in zwei Textdateien
(eine pro Zeile) und lassen sich in den Einstellungen bearbeiten.

Zuordnung: Zuerst wird der Fenstertitel geprüft, nur ohne Treffer dort der Programmname.
Innerhalb davon gewinnt das längste passende Stichwort (es ist das genauere). So kann z.B.
"YouTube" Ablenkung sein, "Statistik Vorlesung" aber Lernen, auch wenn beides im selben
Fenstertitel steht. Bei gleich langen Treffern gewinnt Ablenkung.
"""
import os
import csv
from datetime import datetime

LERNEN = "Learning"
ABLENKUNG = "Distraction"
NEUTRAL = "Neutral"
KATEGORIEN = [LERNEN, ABLENKUNG, NEUTRAL]
FARBEN = {LERNEN: "#2EAA4A", ABLENKUNG: "#E02424", NEUTRAL: "#B0B0B0"}

# Startwerte (werden beim ersten Start in die Textdateien geschrieben und sind danach frei änderbar)
STANDARD_LERNEN = [
    "WINWORD.EXE", "EXCEL.EXE", "POWERPNT.EXE", "ONENOTE.EXE", "Acrobat", "AcroRd32", "SumatraPDF",
    "Notion", "Obsidian", "Anki", "Code.exe", "pycharm", "MATLAB", "GoodNotes", "Xodo", "Zotero",
    "Moodle", "ILIAS", "Wikipedia", "ChatGPT", "Claude", "Overleaf", "Google Docs", ".pdf",
]
STANDARD_ABLENKUNG = [
    "YouTube", "Netflix", "Instagram", "TikTok", "Facebook", "Reddit", "Twitch", "Discord",
    "WhatsApp", "Telegram", "Spotify", "Steam", "Prime Video", "Disney+", "9GAG", "Twitter",
]


def lade_stichwoerter(datei):
    if not os.path.exists(datei):
        return []
    with open(datei, "r", encoding="utf-8") as f:
        return [z.strip() for z in f if z.strip()]


def _bester_treffer(text, lern_woerter, ablenk_woerter):
    """Längstes passendes Stichwort gewinnt, bei Gleichstand Ablenkung. None = kein Treffer."""
    text = text.lower()
    bester, laenge = None, 0
    for kat, woerter in ((ABLENKUNG, ablenk_woerter), (LERNEN, lern_woerter)):
        for w in woerter:
            if w.lower() in text and len(w) > laenge:
                bester, laenge = kat, len(w)
    return bester


def kategorie(programm, titel, lern_woerter, ablenk_woerter):
    """Ordnet ein Fenster einer Kategorie zu. Der Fenstertitel geht vor dem Programmnamen:
    Ist z.B. chrome.exe als Lernen markiert, bleibt ein YouTube-Tab trotzdem Ablenkung."""
    return (_bester_treffer(titel, lern_woerter, ablenk_woerter)
            or _bester_treffer(programm, lern_woerter, ablenk_woerter)
            or NEUTRAL)


def _datum_aus_session(s_id):
    try:
        return datetime.strptime(s_id[:8], "%Y%m%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def lese_fenster_daten(datei_fenster, start_date="", end_date=""):
    """Liest fenster.csv: nur Productivity-Phasen im Zeitraum. Liefert Liste von (session, programm, titel, sekunden)."""
    zeilen = []
    if not os.path.exists(datei_fenster):
        return zeilen
    with open(datei_fenster, "r", encoding="utf-8", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 5 or "productivity" not in row[1].lower():
                continue
            try:
                sek = float(row[4])
            except ValueError:
                continue  # z.B. Kopfzeile
            datum = _datum_aus_session(row[0])
            if start_date and datum and datum < start_date:
                continue
            if end_date and datum and datum > end_date:
                continue
            zeilen.append((row[0], row[2], row[3], sek))
    return zeilen


def analysiere_fokus(datei_fenster, lern_woerter, ablenk_woerter, start_date="", end_date=""):
    """Rechnet Fokus-Anteil gesamt und pro Session sowie die Top-Programme und -Fenster aus."""
    gesamt = {k: 0.0 for k in KATEGORIEN}
    pro_session = {}
    programme = {}  # programm -> {"sek": .., "kat": {kategorie: sek}}
    ablenk_fenster = {}  # (programm, titel) -> sek

    for s_id, prog, titel, sek in lese_fenster_daten(datei_fenster, start_date, end_date):
        kat = kategorie(prog, titel, lern_woerter, ablenk_woerter)
        gesamt[kat] += sek
        sess = pro_session.setdefault(s_id, {k: 0.0 for k in KATEGORIEN})
        sess[kat] += sek
        p = programme.setdefault(prog, {"sek": 0.0, "kat": {}})
        p["sek"] += sek
        p["kat"][kat] = p["kat"].get(kat, 0.0) + sek
        if kat == ABLENKUNG:
            ablenk_fenster[(prog, titel)] = ablenk_fenster.get((prog, titel), 0.0) + sek

    def anteil(werte):
        summe = sum(werte.values())
        return (werte[LERNEN] / summe * 100) if summe else 0.0

    top_programme = []
    for prog, p in sorted(programme.items(), key=lambda x: -x[1]["sek"]):
        # Ein Browser kann gemischt sein: dann wird die Kategorie mit der meisten Zeit angezeigt
        haupt = max(p["kat"].items(), key=lambda x: x[1])[0]
        gemischt = len(p["kat"]) > 1
        top_programme.append({"programm": prog, "minuten": p["sek"] / 60, "kategorie": haupt, "gemischt": gemischt})

    top_ablenkung = [{"programm": p, "titel": t, "minuten": s / 60}
                     for (p, t), s in sorted(ablenk_fenster.items(), key=lambda x: -x[1])]

    sessions = [{"session": s, "datum": _datum_aus_session(s), "minuten": {k: v / 60 for k, v in w.items()},
                 "fokus": anteil(w)} for s, w in sorted(pro_session.items())]

    return {
        "minuten": {k: v / 60 for k, v in gesamt.items()},
        "fokus": anteil(gesamt),
        "sessions": sessions,
        "top_programme": top_programme,
        "top_ablenkung": top_ablenkung,
    }


def erstelle_fokus_chart(ergebnis, max_sessions=15):
    """Gestapelte Balken: Minuten pro Kategorie für die letzten Sessions, mit Fokus-Anteil darüber."""
    from matplotlib.figure import Figure

    sessions = ergebnis["sessions"][-max_sessions:]
    fig = Figure(figsize=(6, 2.9), dpi=100)
    ax = fig.add_subplot(111)
    if not sessions:
        ax.text(0.5, 0.5, "No window data in this period", ha="center", va="center", color="gray")
        ax.set_axis_off()
        return fig

    x = range(len(sessions))
    unten = [0.0] * len(sessions)
    for kat in KATEGORIEN:
        werte = [s["minuten"][kat] for s in sessions]
        ax.bar(x, werte, bottom=unten, color=FARBEN[kat], label=kat, width=0.7)
        unten = [u + w for u, w in zip(unten, werte)]
    for i, s in enumerate(sessions):
        ax.text(i, unten[i], f"{s['fokus']:.0f}%", ha="center", va="bottom", fontsize=7)

    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{s['session'][6:8]}.{s['session'][4:6]}.\n{s['session'][9:11]}:{s['session'][11:13]}"
                        for s in sessions], fontsize=7)
    ax.set_ylabel("Minutes", fontsize=8)
    ax.set_title("Focus share per session (time in learning apps)", fontsize=9)
    ax.tick_params(axis="y", labelsize=7)
    ax.set_ylim(0, max(unten) * 1.3 or 1)
    ax.legend(fontsize=7, loc="upper left", frameon=False, ncol=3)
    for seite in ("top", "right"):
        ax.spines[seite].set_visible(False)
    fig.tight_layout()
    return fig
