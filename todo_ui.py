"""
Oberfläche der Todo-Liste.

Wird als Mixin in FlowTrackerApp eingebunden (class FlowTrackerApp(TodoUIMixin): ...),
damit app.py übersichtlich bleibt. Die Methoden greifen auf self.root, self.wechsle_akt usw. zu.
"""
import os
import re
import time
import webbrowser
from datetime import date, datetime, timedelta
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import config_manager as cm
import utils
import plattform
import todo_manager as tm

FARBE_AKTIV = "#dbe9ff"
FARBE_UEBERFAELLIG = "#c62828"
FARBE_GRAU = "#777777"


def enter_loest_aus(fenster, funktion):
    """Enter (auch auf dem Ziffernblock) löst in einem Dialogfenster 'funktion' aus,
    z. B. Speichern. In mehrzeiligen Textfeldern bleibt Enter ein Zeilenumbruch."""
    def handler(event):
        if isinstance(event.widget, tk.Text):
            return None
        funktion()
        return "break"
    fenster.bind("<Return>", handler)
    fenster.bind("<KP_Enter>", handler)


def parse_dauer(text):
    """Dauer in ganzen Minuten. Leer -> None."""
    text = (text or "").strip()
    if not text:
        return None
    minuten = int(text)
    if minuten < 0:
        raise ValueError
    return minuten


def dauer_anzeige(minuten):
    if minuten is None or minuten == "":
        return ""
    return f"{int(round(float(minuten)))} min"


def oeffne_link(link):
    link = (link or "").strip()
    if not link:
        return
    try:
        if re.match(r"^[a-z]+://", link, re.I) or link.lower().startswith("www."):
            webbrowser.open(link if "://" in link else "https://" + link)
        elif os.path.exists(link):
            plattform.oeffne_datei(link)  # Datei/Ordner mit Standardprogramm öffnen
        else:
            messagebox.showwarning("Link", f"File or folder not found:\n{link}")
    except Exception as e:
        messagebox.showerror("Link", f"Could not open:\n{link}\n\n{e}")


MONATE = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


class Kalender(tk.Toplevel):
    """Kleines Kalender-Fenster zum Anklicken eines Datums (ohne Zusatzpakete)."""

    def __init__(self, master, anker, datum, callback):
        super().__init__(master)
        self.title("Select date")
        self.resizable(False, False)
        self.transient(master)
        self.callback = callback
        self.master_dialog = master
        self.auswahl = datum
        start = datum or date.today()
        self.jahr, self.monat = start.year, start.month

        kopf = tk.Frame(self, padx=6, pady=6)
        kopf.pack(fill=tk.X)
        tk.Button(kopf, text="‹", width=3, command=lambda: self._blaettern(-1)).pack(side=tk.LEFT)
        self.lbl_monat = tk.Label(kopf, font=("Helvetica", 10, "bold"), width=16)
        self.lbl_monat.pack(side=tk.LEFT, expand=True)
        tk.Button(kopf, text="›", width=3, command=lambda: self._blaettern(1)).pack(side=tk.RIGHT)

        self.raster = tk.Frame(self, padx=6)
        self.raster.pack()
        fuss = tk.Frame(self, padx=6, pady=6)
        fuss.pack(fill=tk.X)
        tk.Button(fuss, text="Today", command=lambda: self._waehle(date.today())).pack(side=tk.LEFT)
        tk.Button(fuss, text="Cancel", command=self._schliessen).pack(side=tk.RIGHT)

        self.protocol("WM_DELETE_WINDOW", self._schliessen)
        self._zeichne()
        # unter dem Knopf öffnen
        self.update_idletasks()
        self.geometry(f"+{anker.winfo_rootx()}+{anker.winfo_rooty() + anker.winfo_height()}")
        self.grab_set()
        self.focus_set()

    def _blaettern(self, schritt):
        m = self.monat - 1 + schritt
        self.jahr, self.monat = self.jahr + m // 12, m % 12 + 1
        self._zeichne()

    def _zeichne(self):
        from calendar import monthcalendar
        for w in self.raster.winfo_children():
            w.destroy()
        self.lbl_monat.config(text=f"{MONATE[self.monat - 1]} {self.jahr}")
        for i, name in enumerate(tm.WOCHENTAGE):
            tk.Label(self.raster, text=name[:2], width=4, fg="#c62828" if i >= 5 else FARBE_GRAU,
                     font=("Helvetica", 8, "bold")).grid(row=0, column=i)
        heute = date.today()
        for r, woche in enumerate(monthcalendar(self.jahr, self.monat), start=1):
            for c, tag in enumerate(woche):
                if not tag:
                    continue
                d = date(self.jahr, self.monat, tag)
                bg, fg, schrift = "white", "black", ("Helvetica", 9)
                if d == heute:
                    bg, schrift = "#fff3c4", ("Helvetica", 9, "bold")
                if d == self.auswahl:
                    bg, fg = "#1E6FD9", "white"
                tk.Button(self.raster, text=str(tag), width=3, bg=bg, fg=fg, font=schrift, relief=tk.GROOVE,
                          command=lambda d=d: self._waehle(d)).grid(row=r, column=c, padx=1, pady=1)

    def _waehle(self, d):
        self.callback(d)
        self._schliessen()

    def _schliessen(self):
        self.grab_release()
        self.destroy()
        try:  # Eingaben wieder an das Todo-Fenster geben
            self.master_dialog.grab_set()
            self.master_dialog.focus_set()
        except Exception:
            pass


def datum_feld(parent, dialog, ent):
    """Kalender-Knopf für ein Datumsfeld."""
    def oeffnen():
        try:
            aktuell = tm.parse_datum(ent.get())
        except ValueError:
            aktuell = None

        def setzen(d):
            ent.delete(0, tk.END)
            ent.insert(0, d.strftime("%d.%m.%Y"))

        Kalender(dialog, knopf, aktuell, setzen)

    knopf = tk.Button(parent, text="📅", font=("Helvetica", 9), command=oeffnen)
    return knopf


# ---------------------------------------------------------------- Notizen

NOTIZ_FARBEN = ["#ffd54f", "#ffb74d", "#e57373", "#f06292", "#ba68c8",
                "#64b5f6", "#4db6ac", "#81c784", "#a1887f", "#90a4ae"]
NOTIZ_STANDARD = NOTIZ_FARBEN[0]
_ICON_CACHE = {}


def _dunkler(farbe, faktor=0.6):
    farbe = farbe.lstrip("#")
    r, g, b = (int(farbe[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * faktor), int(g * faktor), int(b * faktor))


def notiz_icon(todo):
    """Kleines Notizblatt: in der gewählten Farbe, mit Linien wenn Text vorhanden, sonst blass grau."""
    farbe = todo.get("notiz_farbe") or ""
    mit_text = bool((todo.get("notiz") or "").strip())
    key = (farbe, mit_text)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    img = tk.PhotoImage(width=16, height=16)
    if farbe or mit_text:
        f = farbe or NOTIZ_STANDARD
        img.put(_dunkler(f, 0.7), to=(1, 1, 15, 15))
        img.put(f, to=(2, 2, 14, 14))
        linie = _dunkler(f, 0.45)
    else:
        img.put("#b5b5b5", to=(1, 1, 15, 15))
        img.put("#f6f6f6", to=(2, 2, 14, 14))
        linie = "#d0d0d0"
    if mit_text or not farbe:
        for y in (5, 8, 11):
            img.put(linie, to=(4, y, 12, y + 1))
    _ICON_CACHE[key] = img
    return img


def tooltip(widget, text_funktion):
    """Zeigt beim Drüberfahren einen kleinen gelben Hinweis (z. B. den Notiztext)."""
    zustand = {"fenster": None}

    def zeigen(e):
        text = text_funktion()
        if not text or zustand["fenster"] is not None:
            return
        w = tk.Toplevel(widget)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        tk.Label(w, text=text, bg="#ffffe0", relief=tk.SOLID, bd=1, justify="left",
                 wraplength=300, padx=6, pady=4, font=("Helvetica", 9)).pack()
        w.geometry(f"+{e.x_root + 14}+{e.y_root + 12}")
        zustand["fenster"] = w

    def weg(e=None):
        if zustand["fenster"] is not None:
            try:
                zustand["fenster"].destroy()
            except Exception:
                pass
            zustand["fenster"] = None

    widget.bind("<Enter>", zeigen, add="+")
    widget.bind("<Leave>", weg, add="+")
    widget.bind("<ButtonPress>", weg, add="+")
    widget.bind("<Destroy>", weg, add="+")


class NotizFarbwahl(tk.Frame):
    """Reihe von Farbfeldern zum Auswählen der Notizfarbe ("–" = keine Farbe)."""

    def __init__(self, parent, farbe=""):
        super().__init__(parent)
        self.farbe = farbe or ""
        tk.Label(self, text="Color:").pack(side=tk.LEFT, padx=(0, 4))
        self.felder = {}
        for f in [""] + NOTIZ_FARBEN:
            feld = tk.Label(self, width=2, bg=f or "white", text="" if f else "–", cursor="hand2",
                            relief=tk.SOLID, bd=1)
            feld.pack(side=tk.LEFT, padx=1)
            feld.bind("<Button-1>", lambda e, f=f: self.waehle(f))
            self.felder[f] = feld
        self._zeichne()

    def waehle(self, farbe):
        self.farbe = farbe
        self._zeichne()

    def _zeichne(self):
        for f, feld in self.felder.items():
            gewaehlt = f == self.farbe
            feld.config(relief=tk.SUNKEN if gewaehlt else tk.SOLID, bd=3 if gewaehlt else 1)


FARBE_TAG_AN = "#1E6FD9"
FARBE_TAG_AUS = "#ececec"


class TagFelder(tk.Frame):
    """Alle Tags als Felder nebeneinander.
    Klick = Tag an/aus, mit gedrückter Maus ziehen = Reihenfolge ändern."""

    ABSTAND = 4

    def __init__(self, parent, tags, ausgewaehlt=(), bei_neuer_reihenfolge=None):
        super().__init__(parent, height=28)
        self.reihenfolge = list(tags)
        self.ausgewaehlt = {t.lower() for t in ausgewaehlt}
        self.bei_neuer_reihenfolge = bei_neuer_reihenfolge
        self.felder = {}
        self._pos = {}
        self._drag = None
        for t in self.reihenfolge:
            self._erstelle_feld(t)
        self.bind("<Configure>", lambda e: self._anordnen())

    # --- Aufbau
    def _erstelle_feld(self, tag):
        f = tk.Label(self, text=tag, padx=8, pady=3, cursor="hand2", font=("Helvetica", 9),
                     bd=1, relief=tk.SOLID)
        f.bind("<ButtonPress-1>", lambda e, t=tag: self._druck(e, t))
        f.bind("<B1-Motion>", self._ziehen)
        f.bind("<ButtonRelease-1>", self._loslassen)
        self.felder[tag] = f
        self._faerben(tag)

    def _faerben(self, tag):
        an = tag.lower() in self.ausgewaehlt
        self.felder[tag].config(bg=FARBE_TAG_AN if an else FARBE_TAG_AUS, fg="white" if an else "black")

    def _positionen(self):
        """(x, y, breite, hoehe) je Feld, mit Zeilenumbruch."""
        breite = max(self.winfo_width(), 60)
        x = y = zeilenhoehe = 0
        pos = {}
        for t in self.reihenfolge:
            w, h = self.felder[t].winfo_reqwidth(), self.felder[t].winfo_reqheight()
            if x > 0 and x + w > breite:
                x, y, zeilenhoehe = 0, y + zeilenhoehe + self.ABSTAND, 0
            pos[t] = (x, y, w, h)
            x += w + self.ABSTAND
            zeilenhoehe = max(zeilenhoehe, h)
        return pos, y + zeilenhoehe

    def _anordnen(self, ausser=None):
        pos, hoehe = self._positionen()
        for t, (x, y, w, h) in pos.items():
            if t != ausser:
                self.felder[t].place(x=x, y=y)
        self._pos = pos
        hoehe = max(hoehe, 1)
        if int(self.cget("height")) != hoehe:
            self.config(height=hoehe)

    # --- Maus
    def _druck(self, e, tag):
        self._drag = {"tag": tag, "x0": e.x_root, "y0": e.y_root, "dx": e.x, "dy": e.y, "bewegt": False}

    def _ziehen(self, e):
        d = self._drag
        if not d:
            return
        if not d["bewegt"]:
            if abs(e.x_root - d["x0"]) + abs(e.y_root - d["y0"]) < 6:
                return  # noch ein Klick, kein Ziehen
            d["bewegt"] = True
            self.felder[d["tag"]].lift()
            self.felder[d["tag"]].config(cursor="fleur", relief=tk.RAISED)
        x, y = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()
        self.felder[d["tag"]].place(x=x - d["dx"], y=y - d["dy"])
        # Feld unter dem Mauszeiger -> dorthin einsortieren
        for t, (tx, ty, w, h) in self._pos.items():
            if t != d["tag"] and tx <= x <= tx + w and ty <= y <= ty + h:
                ziel_index = self.reihenfolge.index(t)
                self.reihenfolge.remove(d["tag"])
                # nach rechts gezogen -> hinter das Ziel, nach links -> davor
                self.reihenfolge.insert(ziel_index, d["tag"])
                self._anordnen(ausser=d["tag"])
                break

    def _loslassen(self, e):
        d, self._drag = self._drag, None
        if not d:
            return
        self.felder[d["tag"]].config(cursor="hand2", relief=tk.SOLID)
        if d["bewegt"]:
            self._anordnen()
            if self.bei_neuer_reihenfolge:
                self.bei_neuer_reihenfolge(list(self.reihenfolge))
        else:
            key = d["tag"].lower()
            if key in self.ausgewaehlt:
                self.ausgewaehlt.discard(key)
            else:
                self.ausgewaehlt.add(key)
            self._faerben(d["tag"])

    # --- Von außen
    def auswahl(self):
        return [t for t in self.reihenfolge if t.lower() in self.ausgewaehlt]

    def hinzufuegen(self, tag, an=True):
        vorhanden = {t.lower(): t for t in self.reihenfolge}
        if tag.lower() not in vorhanden:
            self.reihenfolge.append(tag)
            self._erstelle_feld(tag)
        else:
            tag = vorhanden[tag.lower()]
        if an:
            self.ausgewaehlt.add(tag.lower())
            self._faerben(tag)
        self._anordnen()


class TagDropdown(tk.Button):
    """Knopf mit aufklappbarer Liste zum An-/Abwählen mehrerer Tags (Session)."""

    _aktiv = None          # gerade offenes Dropdown
    _klick_gebunden = False

    def __init__(self, parent, breite=14):
        super().__init__(parent, width=breite, anchor="w", relief=tk.GROOVE, bg="white",
                         command=self.umschalten)
        self.ausgewaehlt = []
        self.popup = None
        self._beschriften()
        if not TagDropdown._klick_gebunden:
            # Klick irgendwo anders schließt das offene Dropdown
            self.winfo_toplevel().bind_all("<Button-1>", TagDropdown._klick_irgendwo, add="+")
            TagDropdown._klick_gebunden = True

    def auswahl(self):
        reihenfolge = [t.lower() for t in tm.alle_tags()]
        return sorted(self.ausgewaehlt, key=lambda t: reihenfolge.index(t.lower()) if t.lower() in reihenfolge else 999)

    def zuruecksetzen(self):
        self.ausgewaehlt = []
        self._beschriften()

    def _beschriften(self):
        text = ", ".join(self.auswahl()) or "Tags"
        if len(text) > 13:
            text = text[:12] + "…"
        self.config(text=text + " ▾", fg="black" if self.ausgewaehlt else FARBE_GRAU)

    def umschalten(self):
        if self.popup is not None and self.popup.winfo_exists():
            self.schliessen()
        else:
            self.oeffnen()

    def oeffnen(self):
        self.schliessen()
        p = tk.Toplevel(self)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        self.popup = p
        TagDropdown._aktiv = self
        rahmen = tk.Frame(p, bd=1, relief=tk.SOLID, bg="white", padx=4, pady=4)
        rahmen.pack(fill=tk.BOTH, expand=True)

        gewaehlt = {t.lower() for t in self.ausgewaehlt}
        tags = tm.alle_tags()
        pro_spalte = 10
        for i, tag in enumerate(tags):
            var = tk.BooleanVar(value=tag.lower() in gewaehlt)
            tk.Checkbutton(rahmen, text=tag, variable=var, bg="white", anchor="w",
                           activebackground="#e8f0ff",
                           command=lambda t=tag, v=var: self._umschalten_tag(t, v.get())
                           ).grid(row=i % pro_spalte, column=i // pro_spalte, sticky="w", padx=(0, 6))
        if not tags:
            tk.Label(rahmen, text="No tags yet", bg="white", fg=FARBE_GRAU).grid(row=0, column=0)

        neu = tk.Frame(rahmen, bg="white")
        neu.grid(row=pro_spalte + 1, column=0, columnspan=max(1, (len(tags) - 1) // pro_spalte + 1),
                 sticky="ew", pady=(6, 0))
        ent = tk.Entry(neu, width=14)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ent.bind("<Button-1>", lambda e: ent.focus_force())

        def neuer_tag(event=None):
            for name in tm.tags_aus_text(ent.get()):
                tm.tag_hinzufuegen(name)
                if name.lower() not in {t.lower() for t in self.ausgewaehlt}:
                    self.ausgewaehlt.append(name)
            self._beschriften()
            self.oeffnen()  # neu aufbauen

        ent.bind("<Return>", neuer_tag)
        tk.Button(neu, text="+ New", font=("Helvetica", 8), command=neuer_tag).pack(side=tk.LEFT, padx=(3, 0))
        p.bind("<Escape>", lambda e: self.schliessen())

        # unter dem Knopf öffnen, bei Platzmangel darüber
        p.update_idletasks()
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height()
        if y + p.winfo_reqheight() > self.winfo_screenheight() - 50:
            y = self.winfo_rooty() - p.winfo_reqheight()
        x = min(x, self.winfo_screenwidth() - p.winfo_reqwidth())
        p.geometry(f"+{x}+{max(y, 0)}")

    def _umschalten_tag(self, tag, an):
        if an and tag.lower() not in {t.lower() for t in self.ausgewaehlt}:
            self.ausgewaehlt.append(tag)
        elif not an:
            self.ausgewaehlt = [t for t in self.ausgewaehlt if t.lower() != tag.lower()]
        self._beschriften()

    def schliessen(self):
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None
        if TagDropdown._aktiv is self:
            TagDropdown._aktiv = None

    @staticmethod
    def _klick_irgendwo(event):
        dd = TagDropdown._aktiv
        if dd is None or dd.popup is None:
            return
        try:
            if not dd.popup.winfo_exists() or not dd.winfo_exists():
                TagDropdown._aktiv = None
                return
            pfad = str(event.widget)
        except Exception:
            return
        if pfad.startswith(str(dd.popup)) or pfad == str(dd):
            return
        dd.schliessen()


class TodoUIMixin:

    # ================================================================ Gemeinsames

    def _productivity_name(self):
        for akt in utils.lese_textdatei(cm.DATEI_AKT_LISTE):
            if "productivity" in akt.lower():
                return akt
        return "Productivity"

    def _todos_geaendert(self):
        """Nach jeder Änderung: alle sichtbaren Todo-Ansichten neu zeichnen.
        Fehler werden abgefangen, damit Timer und Tracking immer weiterlaufen."""
        import traceback
        for name, methode in [("todo_tree", self.aktualisiere_todo_seite),
                              ("session_todo_frame", self.aktualisiere_session_todos),
                              ("todo_tags_listbox", self._fuelle_tag_settings)]:
            widget = getattr(self, name, None)
            try:
                if widget is not None and widget.winfo_exists():
                    methode()
            except Exception:
                traceback.print_exc()

    def _klappbereich(self, parent, titel, offen=True, titel_farbe=None, ausdehnen=False):
        """Ein- und ausklappbarer Bereich. Gibt (Rahmen, Inhalt, Titel-Setter) zurück."""
        rahmen = tk.Frame(parent, bd=1, relief=tk.SOLID)
        kopf = tk.Button(rahmen, anchor="w", relief=tk.FLAT, bg="#e8e8e8",
                         font=("Helvetica", 10, "bold"), padx=8, pady=4,
                         fg=titel_farbe or "black", activebackground="#dcdcdc")
        kopf.pack(fill=tk.X)
        inhalt = tk.Frame(rahmen)
        zustand = {"offen": offen, "titel": titel}

        def zeige_inhalt():
            if ausdehnen:
                inhalt.pack(fill=tk.BOTH, expand=True)
            else:
                inhalt.pack(fill=tk.X)

        def zeichne():
            kopf.config(text=("▼  " if zustand["offen"] else "▶  ") + zustand["titel"])

        def umschalten():
            zustand["offen"] = not zustand["offen"]
            if zustand["offen"]:
                zeige_inhalt()
            else:
                inhalt.pack_forget()
            zeichne()

        def setze_titel(t):
            zustand["titel"] = t
            zeichne()

        kopf.config(command=umschalten)
        if offen:
            zeige_inhalt()
        zeichne()
        return rahmen, inhalt, setze_titel

    # ================================================================ Notiz-Fenster

    def oeffne_notiz(self, todo_id, x=None, y=None):
        todo = tm.hole_todo(todo_id)
        if not todo:
            return
        top = tk.Toplevel(self.root)
        top.title("Note")
        top.transient(self.root)
        top.resizable(False, False)

        tk.Label(top, text=todo["text"], font=("Helvetica", 10, "bold"), wraplength=300,
                 justify="left").pack(anchor="w", padx=10, pady=(8, 4))
        txt = tk.Text(top, width=40, height=7, wrap="word", font=("Helvetica", 10))
        txt.pack(padx=10)
        txt.insert("1.0", todo.get("notiz", ""))
        farbwahl = NotizFarbwahl(top, todo.get("notiz_farbe", ""))
        farbwahl.pack(anchor="w", padx=10, pady=8)

        def speichern(event=None):
            tm.setze_notiz(todo_id, txt.get("1.0", "end-1c").strip(), farbwahl.farbe)
            top.destroy()
            self._todos_geaendert()
            return "break"

        knoepfe = tk.Frame(top)
        knoepfe.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(knoepfe, text="💾 Save", bg="lightgreen", width=10, command=speichern).pack(side=tk.RIGHT)
        tk.Button(knoepfe, text="Cancel", width=8, command=top.destroy).pack(side=tk.RIGHT, padx=5)
        tk.Label(knoepfe, text=plattform.SPEICHERN_TEXT, fg=FARBE_GRAU, font=("Helvetica", 8)).pack(side=tk.LEFT)
        for kuerzel in plattform.SPEICHERN_KUERZEL:
            txt.bind(kuerzel, speichern)
        top.bind("<Escape>", lambda e: top.destroy())

        # neben dem Mauszeiger öffnen, aber auf dem Bildschirm bleiben
        top.update_idletasks()
        if x is None:
            x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        x = min(max(x - 20, 0), top.winfo_screenwidth() - top.winfo_reqwidth() - 10)
        y = min(max(y + 10, 0), top.winfo_screenheight() - top.winfo_reqheight() - 60)
        top.geometry(f"+{x}+{y}")
        top.grab_set()
        txt.focus_set()
        txt.mark_set("insert", "end")

    # ================================================================ Todo-Fenster (Neu / Bearbeiten)

    def oeffne_todo_dialog(self, todo=None):
        neu = todo is None
        todo = dict(todo or {})
        top = tk.Toplevel(self.root)
        top.title("New Todo" if neu else "Edit Todo")
        # Größe an die freie Bildschirmfläche anpassen (oben bündig, Taskleiste frei lassen)
        links, oben, breite, hoehe_frei = self._arbeitsbereich()
        hoehe = max(300, min(560, hoehe_frei - 45))
        x = min(max(self.root.winfo_x() + 30, links), links + breite - 490)
        top.geometry(f"480x{hoehe}+{x}+{oben}")
        top.minsize(420, 300)
        top.transient(self.root)
        top.grab_set()

        # Knöpfe zuerst unten anheften -> bleiben immer sichtbar
        knopf_rahmen = tk.Frame(top, pady=8, bd=1, relief=tk.GROOVE)
        knopf_rahmen.pack(side=tk.BOTTOM, fill=tk.X)

        # Darüber scrollbarer Inhalt
        scroll_wrapper = tk.Frame(top)
        scroll_wrapper.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        canvas = tk.Canvas(scroll_wrapper, highlightthickness=0)
        sb_dialog = tk.Scrollbar(scroll_wrapper, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb_dialog.set)
        sb_dialog.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        rahmen = tk.Frame(canvas, padx=15, pady=10)
        fenster_id = canvas.create_window((0, 0), window=rahmen, anchor="nw")
        rahmen.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(fenster_id, width=e.width))
        rahmen.columnconfigure(1, weight=1)
        zeile = 0

        def label(text, hinweis=None):
            nonlocal zeile
            tk.Label(rahmen, text=text, font=("Helvetica", 9, "bold")).grid(row=zeile, column=0, sticky="nw", pady=(8, 2))
            if hinweis:
                tk.Label(rahmen, text=hinweis, font=("Helvetica", 8), fg=FARBE_GRAU).grid(row=zeile, column=1, sticky="w", pady=(8, 2))
            zeile += 1

        # --- Text
        label("Todo")
        ent_text = tk.Entry(rahmen, font=("Helvetica", 11))
        ent_text.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1
        ent_text.insert(0, todo.get("text", ""))
        ent_text.focus_set()

        # --- Notiz
        label("Note", "optional")
        txt_notiz = tk.Text(rahmen, height=3, wrap="word", font=("Helvetica", 10))
        txt_notiz.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1
        txt_notiz.insert("1.0", todo.get("notiz", ""))
        notiz_farbwahl = NotizFarbwahl(rahmen, todo.get("notiz_farbe", ""))
        notiz_farbwahl.grid(row=zeile, column=0, columnspan=2, sticky="w", pady=(4, 0)); zeile += 1

        # --- Tags
        label("Tags", "Click = select · drag = change order")
        alle = tm.alle_tags()
        for t in todo.get("tags", []):
            if t.lower() not in (x.lower() for x in alle):
                alle.append(t)
        tag_felder = TagFelder(rahmen, alle, ausgewaehlt=todo.get("tags", []),
                               bei_neuer_reihenfolge=tm.speichere_tag_reihenfolge)
        tag_felder.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1

        neu_tag_rahmen = tk.Frame(rahmen)
        neu_tag_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="ew", pady=(5, 0)); zeile += 1
        ent_neu_tag = tk.Entry(neu_tag_rahmen)
        ent_neu_tag.pack(side=tk.LEFT, fill=tk.X, expand=True)

        def tag_neu(event=None):
            for name in tm.tags_aus_text(ent_neu_tag.get()):
                tm.tag_hinzufuegen(name)  # sofort in die Tag-Liste speichern
                tag_felder.hinzufuegen(name, an=True)
            ent_neu_tag.delete(0, tk.END)
            return "break"  # Enter hier fügt nur den Tag hinzu und speichert nicht das Todo

        ent_neu_tag.bind("<Return>", tag_neu)
        ent_neu_tag.bind("<KP_Enter>", tag_neu)
        tk.Button(neu_tag_rahmen, text="+ New Tag", command=tag_neu).pack(side=tk.LEFT, padx=(5, 0))

        # --- Stichtag
        label("Due date", "e.g. 24.11.2026 or 24.11. (empty = no deadline)")
        datum_rahmen = tk.Frame(rahmen)
        datum_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1
        ent_datum = tk.Entry(datum_rahmen, width=12)
        ent_datum.pack(side=tk.LEFT)
        ent_datum.insert(0, tm.datum_anzeige(todo.get("faellig")))
        datum_feld(datum_rahmen, top, ent_datum).pack(side=tk.LEFT, padx=(3, 6))

        def setze_datum(d):
            ent_datum.delete(0, tk.END)
            if d:
                ent_datum.insert(0, d.strftime("%d.%m.%Y"))

        for text, tage in [("Today", 0), ("Tomorrow", 1), ("Clear", None)]:
            tk.Button(datum_rahmen, text=text, font=("Helvetica", 8),
                      command=lambda t=tage: setze_datum(None if t is None else date.today() + timedelta(days=t))
                      ).pack(side=tk.LEFT, padx=2)

        in_rahmen = tk.Frame(rahmen)
        in_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="w", pady=(3, 0)); zeile += 1
        tk.Label(in_rahmen, text="or: I have").pack(side=tk.LEFT)
        spn_in_tagen = tk.Spinbox(in_rahmen, from_=0, to=999, width=5)
        spn_in_tagen.pack(side=tk.LEFT, padx=3)
        tk.Label(in_rahmen, text="days").pack(side=tk.LEFT)
        tk.Button(in_rahmen, text="Set date", font=("Helvetica", 8),
                  command=lambda: setze_datum(date.today() + timedelta(days=int(spn_in_tagen.get() or 0)))
                  ).pack(side=tk.LEFT, padx=5)

        # --- Vorlauf
        label("Show in session", "Always on the due date, plus days before:")
        vorlauf_rahmen = tk.Frame(rahmen)
        vorlauf_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="w"); zeile += 1
        spn_vorlauf = tk.Spinbox(vorlauf_rahmen, from_=0, to=365, width=5)
        spn_vorlauf.delete(0, tk.END)
        spn_vorlauf.insert(0, str(todo.get("vorlauf_tage", 0) or 0))
        spn_vorlauf.pack(side=tk.LEFT)
        tk.Label(vorlauf_rahmen, text="days before the due date").pack(side=tk.LEFT, padx=5)

        # --- Wiederholung
        label("Repeat")
        w = todo.get("wiederholung") or {}
        art_jetzt = (w.get("art") or "custom") if w else None
        wdh_rahmen = tk.Frame(rahmen)
        wdh_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1

        art_labels = ["No repeat"] + list(tm.WIEDERHOLUNGS_ARTEN.values())
        label_zu_art = {v: k for k, v in tm.WIEDERHOLUNGS_ARTEN.items()}
        cb_art = ttk.Combobox(wdh_rahmen, values=art_labels, state="readonly", width=14)
        cb_art.set(tm.WIEDERHOLUNGS_ARTEN.get(art_jetzt, "No repeat"))
        cb_art.pack(anchor="w")

        # Wochentage
        tage_rahmen = tk.Frame(wdh_rahmen)
        tage_vars = []
        gewaehlte_tage = set(w.get("wochentage", []))
        for i, name in enumerate(tm.WOCHENTAGE):
            v = tk.BooleanVar(value=i in gewaehlte_tage)
            tage_vars.append(v)
            tk.Checkbutton(tage_rahmen, text=name, variable=v).pack(side=tk.LEFT)

        # Eigenes Intervall
        custom_rahmen = tk.Frame(wdh_rahmen)
        tk.Label(custom_rahmen, text="every").pack(side=tk.LEFT)
        spn_intervall = tk.Spinbox(custom_rahmen, from_=1, to=365, width=5)
        spn_intervall.delete(0, tk.END)
        spn_intervall.insert(0, str(w.get("intervall", 2)))
        spn_intervall.pack(side=tk.LEFT, padx=3)
        cb_periode = ttk.Combobox(custom_rahmen, values=tm.PERIODEN, state="readonly", width=8)
        cb_periode.set(w.get("periode", "weeks"))
        cb_periode.pack(side=tk.LEFT)

        # Ende der Wiederholung
        bis_rahmen = tk.Frame(wdh_rahmen)
        tk.Label(bis_rahmen, text="until").pack(side=tk.LEFT)
        ent_bis = tk.Entry(bis_rahmen, width=12)
        ent_bis.insert(0, tm.datum_anzeige(w.get("bis")))
        ent_bis.pack(side=tk.LEFT, padx=3)
        datum_feld(bis_rahmen, top, ent_bis).pack(side=tk.LEFT)
        tk.Button(bis_rahmen, text="Clear", font=("Helvetica", 8),
                  command=lambda: ent_bis.delete(0, tk.END)).pack(side=tk.LEFT, padx=3)
        tk.Label(bis_rahmen, text="(empty = forever)", font=("Helvetica", 8), fg=FARBE_GRAU).pack(side=tk.LEFT)

        def zeige_wdh_optionen(event=None):
            art = label_zu_art.get(cb_art.get())
            for f in (tage_rahmen, custom_rahmen, bis_rahmen):
                f.pack_forget()
            if art == "weekdays":
                tage_rahmen.pack(anchor="w", pady=(3, 0))
            elif art == "custom":
                custom_rahmen.pack(anchor="w", pady=(3, 0))
            if art:
                bis_rahmen.pack(anchor="w", pady=(3, 0))

        cb_art.bind("<<ComboboxSelected>>", zeige_wdh_optionen)
        zeige_wdh_optionen()

        # --- Link / Datei
        label("Link or file", "URL, file or folder")
        link_rahmen = tk.Frame(rahmen)
        link_rahmen.grid(row=zeile, column=0, columnspan=2, sticky="ew"); zeile += 1
        ent_link = tk.Entry(link_rahmen)
        ent_link.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ent_link.insert(0, todo.get("link", ""))

        def waehle(datei=True):
            pfad = filedialog.askopenfilename(parent=top) if datei else filedialog.askdirectory(parent=top)
            if pfad:
                ent_link.delete(0, tk.END)
                ent_link.insert(0, os.path.normpath(pfad))

        tk.Button(link_rahmen, text="📄 File", font=("Helvetica", 8), command=lambda: waehle(True)).pack(side=tk.LEFT, padx=2)
        tk.Button(link_rahmen, text="📁 Folder", font=("Helvetica", 8), command=lambda: waehle(False)).pack(side=tk.LEFT)

        # --- Dauer
        label("Estimated duration", "in minutes")
        ent_dauer = tk.Entry(rahmen, width=10)
        ent_dauer.grid(row=zeile, column=0, sticky="w"); zeile += 1
        if todo.get("dauer_min"):
            ent_dauer.insert(0, str(todo["dauer_min"]))

        if not neu and todo.get("zeit_getrackt_min"):
            tk.Label(rahmen, text=f"Tracked so far: {dauer_anzeige(todo['zeit_getrackt_min'])}",
                     fg=FARBE_GRAU).grid(row=zeile, column=0, columnspan=2, sticky="w", pady=(8, 0)); zeile += 1

        # --- Speichern
        def speichern(event=None):
            text = ent_text.get().strip()
            if not text:
                messagebox.showwarning("Todo", "Please enter a text.", parent=top)
                return
            try:
                faellig = tm.parse_datum(ent_datum.get())
            except ValueError:
                messagebox.showerror("Todo", "Date not recognised. Use e.g. 24.11.2026", parent=top)
                return
            try:
                dauer = parse_dauer(ent_dauer.get())
                vorlauf = int(spn_vorlauf.get() or 0)
            except ValueError:
                messagebox.showerror("Todo", "Please enter the duration in whole minutes (e.g. 90).", parent=top)
                return

            wiederholung = None
            art = label_zu_art.get(cb_art.get())
            if art:
                wiederholung = {"art": art}
                if art == "weekdays":
                    tage = [i for i, v in enumerate(tage_vars) if v.get()]
                    if not tage:
                        messagebox.showwarning("Todo", "Please select at least one weekday.", parent=top)
                        return
                    wiederholung["wochentage"] = tage
                elif art == "custom":
                    try:
                        wiederholung["intervall"] = max(int(spn_intervall.get()), 1)
                    except ValueError:
                        messagebox.showerror("Todo", "Please enter a number for the repeat interval.", parent=top)
                        return
                    wiederholung["periode"] = cb_periode.get()
                try:
                    bis = tm.parse_datum(ent_bis.get())
                except ValueError:
                    messagebox.showerror("Todo", "End date not recognised. Use e.g. 31.12.2026", parent=top)
                    return
                if bis:
                    wiederholung["bis"] = bis.isoformat()
                if not faellig:
                    # Wiederkehrende Todos brauchen einen ersten Termin
                    faellig = date.fromisoformat(tm.erster_termin(wiederholung))
            tag_neu()  # noch nicht hinzugefügten Tag aus dem Feld übernehmen
            tags = tag_felder.auswahl()

            daten = dict(text=text, tags=tags, faellig=faellig.isoformat() if faellig else None,
                         vorlauf_tage=vorlauf, wiederholung=wiederholung,
                         link=ent_link.get().strip(), dauer_min=dauer,
                         notiz=txt_notiz.get("1.0", "end-1c").strip(), notiz_farbe=notiz_farbwahl.farbe)
            if neu:
                tm.neues_todo(**daten)
            else:
                todo.update(daten)
                tm.aktualisiere_todo(todo)
            top.destroy()
            self._todos_geaendert()

        tk.Button(knopf_rahmen, text="💾 Save", bg="lightgreen", width=14, command=speichern).pack(side=tk.RIGHT, padx=15)
        tk.Button(knopf_rahmen, text="Cancel", width=10, command=top.destroy).pack(side=tk.RIGHT)
        enter_loest_aus(top, speichern)
        if hasattr(self, "_bind_mousewheel"):
            self._bind_mousewheel(rahmen, canvas)

    # ================================================================ Todo-Seite (Home -> Todos)

    def erstelle_todo_seite(self):
        f = self.todo_frame
        for w in f.winfo_children():
            w.destroy()

        kopf = tk.Frame(f)
        kopf.pack(fill=tk.X, pady=(0, 8))
        tk.Button(kopf, text="⬅ Back", command=lambda: self.zeige_frame(self.home_frame),
                  width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(kopf, text="Todos", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        tk.Button(kopf, text="➕ New Todo", bg="lightgreen", command=self.oeffne_todo_dialog).pack(side=tk.RIGHT)

        # Meldungszeile mit Undo (unten, immer sichtbar)
        meldung = tk.Frame(f)
        meldung.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0))
        self.lbl_todo_meldung = tk.Label(meldung, text="", fg="green", font=("Helvetica", 9), anchor="w")
        self.lbl_todo_meldung.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_todo_undo = tk.Button(meldung, text="↩ Undo", bg="#fff3c4", font=("Helvetica", 9))

        self.todo_reiter = ttk.Notebook(f)
        self.todo_reiter.pack(fill=tk.BOTH, expand=True)
        offen_tab = tk.Frame(self.todo_reiter, padx=4, pady=4)
        erledigt_tab = tk.Frame(self.todo_reiter, padx=4, pady=4)
        self.todo_reiter.add(offen_tab, text="  Open  ")
        self.todo_reiter.add(erledigt_tab, text="  Done  ")

        # --- Reiter "Open"
        knoepfe = tk.Frame(offen_tab)
        knoepfe.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        tk.Button(knoepfe, text="✏ Edit", width=9, command=lambda: self._todo_seite_aktion("edit")).pack(side=tk.LEFT, padx=2)
        tk.Button(knoepfe, text="✔ Done", width=9, bg="#d8f5d8", command=lambda: self._todo_seite_aktion("done")).pack(side=tk.LEFT, padx=2)
        tk.Button(knoepfe, text="🔗 Open", width=9, command=lambda: self._todo_seite_aktion("link")).pack(side=tk.LEFT, padx=2)
        tk.Button(knoepfe, text="🗑 Delete", width=9, fg="red", command=lambda: self._todo_seite_aktion("delete")).pack(side=tk.RIGHT, padx=2)
        tk.Label(offen_tab, text="Click ✎ for note · ☐ to check off · Red = overdue · Blue = in today's session · "
                                 "Double-click to edit · Right-click for more",
                 font=("Helvetica", 8), fg=FARBE_GRAU, wraplength=470, justify="left").pack(side=tk.BOTTOM, anchor="w", pady=(4, 0))

        baum_rahmen = tk.Frame(offen_tab)
        baum_rahmen.pack(fill=tk.BOTH, expand=True)
        spalten = ("done", "text", "tags", "due", "repeat", "time")
        self.todo_tree = ttk.Treeview(baum_rahmen, columns=spalten, show="tree headings", selectmode="browse")
        self.todo_tree.heading("#0", text="✎")
        self.todo_tree.column("#0", width=34, minwidth=34, stretch=False, anchor="center")
        for sp, titel, breite in [("done", "✓", 28), ("text", "Todo", 140), ("tags", "Tags", 75), ("due", "Due", 72),
                                  ("repeat", "Repeat", 60), ("time", "Tracked / Est.", 90)]:
            self.todo_tree.heading(sp, text=titel)
            self.todo_tree.column(sp, width=breite, anchor="center" if sp == "done" else "w",
                                  stretch=sp != "done")
        sb = ttk.Scrollbar(baum_rahmen, orient="vertical", command=self.todo_tree.yview)
        self.todo_tree.configure(yscrollcommand=sb.set)
        self.todo_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.todo_tree.tag_configure("ueberfaellig", foreground=FARBE_UEBERFAELLIG)
        self.todo_tree.tag_configure("heute", foreground="#1E6FD9")
        self.todo_tree.bind("<Double-1>", self._todo_seite_doppelklick)
        self.todo_tree.bind("<Button-1>", self._todo_seite_klick)
        plattform.binde_rechtsklick(self.todo_tree, self._todo_seite_rechtsklick)
        self.todo_tree.bind("<Delete>", lambda e: self._todo_seite_aktion("delete"))

        # --- Reiter "Done"
        knoepfe2 = tk.Frame(erledigt_tab)
        knoepfe2.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        tk.Button(knoepfe2, text="↩ Restore (mark as open)", command=self._erledigt_wiederherstellen).pack(side=tk.LEFT, padx=2)
        self.lbl_erledigt_anzahl = tk.Label(knoepfe2, fg=FARBE_GRAU, font=("Helvetica", 8))
        self.lbl_erledigt_anzahl.pack(side=tk.RIGHT)

        baum2 = tk.Frame(erledigt_tab)
        baum2.pack(fill=tk.BOTH, expand=True)
        spalten2 = ("text", "tags", "due", "done", "time")
        self.erledigt_tree = ttk.Treeview(baum2, columns=spalten2, show="headings", selectmode="browse")
        for sp, titel, breite in [("text", "Todo", 140), ("tags", "Tags", 70), ("due", "Due", 72),
                                  ("done", "Done on", 115), ("time", "Tracked", 55)]:
            self.erledigt_tree.heading(sp, text=titel)
            self.erledigt_tree.column(sp, width=breite, anchor="w")
        sb2 = ttk.Scrollbar(baum2, orient="vertical", command=self.erledigt_tree.yview)
        self.erledigt_tree.configure(yscrollcommand=sb2.set)
        self.erledigt_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb2.pack(side=tk.RIGHT, fill=tk.Y)
        self.erledigt_tree.tag_configure("grau", foreground=FARBE_GRAU)

    def aktualisiere_todo_seite(self):
        tree = self.todo_tree
        tree.delete(*tree.get_children())
        for t in tm.alle_offenen_sortiert():
            tag = "ueberfaellig" if tm.ist_ueberfaellig(t) else ("heute" if tm.ist_heute_sichtbar(t) else "")
            zeit = dauer_anzeige(t.get("zeit_getrackt_min") or 0) if t.get("zeit_getrackt_min") else "–"
            if t.get("dauer_min"):
                zeit += f" / {dauer_anzeige(t['dauer_min'])}"
            text = ("🔗 " if t.get("link") else "") + t["text"]
            tree.insert("", tk.END, iid=t["id"], tags=(tag,), image=notiz_icon(t), text="", values=(
                "☐", text, ", ".join(t.get("tags", [])), tm.datum_anzeige(t.get("faellig")) or "–",
                tm.beschreibe_wiederholung(t.get("wiederholung")), zeit))

        # Erledigte
        tree2 = self.erledigt_tree
        tree2.delete(*tree2.get_children())
        erledigte = tm.erledigte_sortiert()
        self._erledigt_zeilen = {}
        for nr, t in enumerate(erledigte):
            am = t.get("erledigt_am", "")
            try:
                am_text = datetime.strptime(am[:16], "%Y-%m-%d %H:%M").strftime("%d.%m.%Y %H:%M")
            except ValueError:
                am_text = am
            zeilen_id = f"z{nr}"
            self._erledigt_zeilen[zeilen_id] = (t["id"], am)
            tree2.insert("", tk.END, iid=zeilen_id, tags=("grau",), values=(
                "✔ " + t["text"], ", ".join(t.get("tags", [])), tm.datum_anzeige(t.get("faellig")) or "–",
                am_text, dauer_anzeige(t.get("zeit_getrackt_min")) if t.get("zeit_getrackt_min") else "–"))
        self.lbl_erledigt_anzahl.config(text=f"{len(erledigte)} done")

    def _erledigt_wiederherstellen(self):
        auswahl = self.erledigt_tree.selection()
        if not auswahl:
            messagebox.showinfo("Todos", "Please select a done todo first.")
            return
        todo_id, erledigt_am = self._erledigt_zeilen[auswahl[0]]
        offen = tm.wiederherstellen(todo_id, erledigt_am)
        if offen:
            self._todo_meldung(f"↩ '{offen['text']}' is open again")
        self._todos_geaendert()

    def _todo_seite_aktion(self, aktion):
        auswahl = self.todo_tree.selection()
        if not auswahl:
            messagebox.showinfo("Todos", "Please select a todo first.")
            return
        todo = tm.hole_todo(auswahl[0])
        if not todo:
            return
        if aktion == "edit":
            self.oeffne_todo_dialog(todo)
        elif aktion == "link":
            if todo.get("link"):
                oeffne_link(todo["link"])
            else:
                messagebox.showinfo("Todos", "This todo has no link or file.")
        elif aktion == "done":
            self.todo_abhaken(todo["id"])
        elif aktion == "delete":
            self.todo_loeschen(todo["id"])

    def _todo_seite_klick(self, event):
        # Klick auf das Notiz-Symbol öffnet die Notiz
        if self.todo_tree.identify_column(event.x) == "#0":
            zeile = self.todo_tree.identify_row(event.y)
            if zeile:
                self.todo_tree.selection_set(zeile)
                self.oeffne_notiz(zeile, event.x_root, event.y_root)
                return "break"
        # Klick in die Häkchen-Spalte hakt das Todo ab
        if self.todo_tree.identify_region(event.x, event.y) == "cell" and self.todo_tree.identify_column(event.x) == "#1":
            zeile = self.todo_tree.identify_row(event.y)
            if zeile:
                self.todo_tree.set(zeile, "done", "☑")
                self.todo_tree.update_idletasks()
                self.todo_abhaken(zeile)
                return "break"

    def _todo_seite_doppelklick(self, event):
        if self.todo_tree.identify_column(event.x) in ("#0", "#1"):
            return "break"
        self._todo_seite_aktion("edit")

    def _todo_seite_rechtsklick(self, event):
        zeile = self.todo_tree.identify_row(event.y)
        if zeile:
            self.todo_tree.selection_set(zeile)
            self._todo_kontextmenue(event, zeile)

    # ================================================================ Gemeinsame Aktionen

    def _todo_kontextmenue(self, event, todo_id):
        todo = tm.hole_todo(todo_id)
        if not todo:
            return
        menue = tk.Menu(self.root, tearoff=0)
        menue.add_command(label="✔  Check off", command=lambda: self.todo_abhaken(todo_id))
        menue.add_command(label="✏  Edit", command=lambda: self.oeffne_todo_dialog(tm.hole_todo(todo_id)))
        menue.add_command(label="✎  Note", command=lambda: self.oeffne_notiz(todo_id, event.x_root, event.y_root))
        if todo.get("link"):
            menue.add_command(label="🔗  Open link", command=lambda: oeffne_link(todo["link"]))
        menue.add_separator()
        menue.add_command(label="🗑  Delete", command=lambda: self.todo_loeschen(todo_id))
        try:
            menue.tk_popup(event.x_root, event.y_root)
        finally:
            menue.grab_release()

    def _todo_meldung(self, text, farbe="green", undo=None):
        """Kurze Rückmeldung in der Session und auf der Todo-Seite, optional mit Undo-Knopf."""
        if getattr(self, "_meldung_timer", None):
            try:
                self.root.after_cancel(self._meldung_timer)
            except Exception:
                pass
        ziele = [("lbl_todo_meldung", "btn_todo_undo"), ("lbl_session_meldung", "btn_session_undo")]
        for lbl_name, btn_name in ziele:
            lbl, btn = getattr(self, lbl_name, None), getattr(self, btn_name, None)
            if lbl is None or not lbl.winfo_exists():
                continue
            lbl.config(text=text, fg=farbe)
            if btn is not None and btn.winfo_exists():
                if undo:
                    btn.config(command=undo)
                    btn.pack(side=tk.RIGHT, padx=4)
                else:
                    btn.pack_forget()
        leiste = getattr(self, "session_meldung_leiste", None)
        if leiste is not None and leiste.winfo_exists():
            leiste.pack(fill=tk.X, before=self.session_schnell_rahmen)
        self._meldung_timer = self.root.after(10000 if undo else 5000, self._meldung_ausblenden)

    def _meldung_ausblenden(self):
        self._meldung_timer = None
        for lbl_name, btn_name in [("lbl_todo_meldung", "btn_todo_undo"), ("lbl_session_meldung", "btn_session_undo")]:
            lbl, btn = getattr(self, lbl_name, None), getattr(self, btn_name, None)
            if lbl is not None and lbl.winfo_exists():
                lbl.config(text="")
            if btn is not None and btn.winfo_exists():
                btn.pack_forget()
        leiste = getattr(self, "session_meldung_leiste", None)
        if leiste is not None and leiste.winfo_exists():
            leiste.pack_forget()

    def _beende_fokus_falls_aktiv(self, todo_id):
        if getattr(self, "aktives_todo_id", None) == todo_id and self.aktuelle_aktivitaet:
            # Laufende Fokuszeit für dieses Todo zuerst abschließen (Score-Abfrage),
            # dann ohne Todo im selben Modus weiterarbeiten.
            self.wechsle_akt(self.aktuelle_aktivitaet, todo_id=None)

    def todo_loeschen(self, todo_id):
        todo = tm.hole_todo(todo_id)
        if not todo:
            return
        if todo.get("wiederholung"):
            naechster = tm.naechster_termin(todo.get("faellig"), todo["wiederholung"])
            naechster_text = f"the next one ({tm.datum_anzeige(naechster)}) stays" if naechster else "there is no further date"
            antwort = messagebox.askyesnocancel(
                "Delete repeating todo",
                f"'{todo['text']}' repeats ({tm.beschreibe_wiederholung(todo['wiederholung'])}).\n\n"
                f"Delete all following repetitions too?\n\n"
                f"Yes  = delete this and all following\n"
                f"No   = delete only this date, {naechster_text}\n"
                f"Cancel = keep")
            if antwort is None:
                return
            self._beende_fokus_falls_aktiv(todo_id)
            if antwort:
                tm.loesche_todo(todo_id)
                self._todo_meldung(f"🗑 '{todo['text']}' and all repetitions deleted", "red")
            else:
                rest = tm.ueberspringe_termin(todo_id)
                self._todo_meldung(f"🗑 This date deleted" + (f" – next: {tm.datum_anzeige(rest['faellig'])}" if rest else ""), "red")
        else:
            if not messagebox.askyesno("Delete", f"Delete '{todo['text']}'?\n\n(To mark it as done, check it off instead.)"):
                return
            self._beende_fokus_falls_aktiv(todo_id)
            tm.loesche_todo(todo_id)
            self._todo_meldung(f"🗑 '{todo['text']}' deleted", "red")
        self._todos_geaendert()

    # ================================================================ Settings: Tags

    def baue_todo_tags_settings(self, parent):
        tk.Label(parent, text="Your own tags:", bg="white", font=("Helvetica", 9, "bold")).pack(anchor="w")
        self.todo_tags_listbox = tk.Listbox(parent, height=6, selectmode=tk.EXTENDED)
        self.todo_tags_listbox.pack(fill=tk.BOTH, expand=True, pady=5)
        ent = tk.Entry(parent)
        ent.pack(fill=tk.X, pady=2)

        def add(event=None):
            for name in tm.tags_aus_text(ent.get()):
                tm.tag_hinzufuegen(name)
            ent.delete(0, tk.END)
            self._fuelle_tag_settings()

        def delete():
            lb = self.todo_tags_listbox
            weg = {lb.get(i) for i in lb.curselection()}
            utils.schreibe_textdatei(cm.DATEI_TODO_TAGS, [t for t in tm.eigene_tags() if t not in weg])
            self._fuelle_tag_settings()

        ent.bind("<Return>", add)
        knoepfe = tk.Frame(parent, bg="white")
        knoepfe.pack(fill=tk.X, pady=5)
        tk.Button(knoepfe, text="Add", command=add, width=10).pack(side=tk.LEFT, padx=2)
        tk.Button(knoepfe, text="Delete", fg="red", command=delete, width=10).pack(side=tk.LEFT, padx=2)

        self.lbl_auto_tags = tk.Label(parent, bg="white", fg=FARBE_GRAU, font=("Helvetica", 8),
                                      justify="left", wraplength=420)
        self.lbl_auto_tags.pack(anchor="w", pady=(5, 0))
        self._fuelle_tag_settings()

    def _fuelle_tag_settings(self):
        lb = self.todo_tags_listbox
        lb.delete(0, tk.END)
        for t in tm.eigene_tags():
            lb.insert(tk.END, t)
        self.lbl_auto_tags.config(
            text="Also available automatically (Subjects & Activities):\n" + ", ".join(tm.automatische_tags()))

    # ================================================================ Session: Todo-Liste

    def baue_session_todos(self, parent):
        self.session_todo_frame = tk.Frame(parent)
        self.session_todo_frame.pack(fill=tk.BOTH, expand=True, pady=(5, 0))

        # Überfällige oben (meist eingeklappt), "Heute" füllt den restlichen Platz
        r2, self.session_alt_inhalt, self.setze_titel_alt = self._klappbereich(
            self.session_todo_frame, "Overdue", offen=False, titel_farbe=FARBE_UEBERFAELLIG)
        self.session_alt_rahmen = r2

        r1, inhalt, self.setze_titel_heute = self._klappbereich(
            self.session_todo_frame, "Today's Todos", offen=True, ausdehnen=True)
        r1.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=True)
        self.session_heute_inhalt = inhalt

        # Rückmeldung + Undo (nur sichtbar, wenn etwas passiert ist)
        self.session_meldung_leiste = tk.Frame(inhalt, bg="#fff8dc", padx=4, pady=2)
        self.lbl_session_meldung = tk.Label(self.session_meldung_leiste, bg="#fff8dc", anchor="w",
                                            font=("Helvetica", 9), wraplength=330, justify="left")
        self.lbl_session_meldung.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_session_undo = tk.Button(self.session_meldung_leiste, text="↩ Undo", bg="#ffe08a",
                                          font=("Helvetica", 9, "bold"))

        # Schnell-Eingabe direkt unter der Überschrift -> immer sichtbar
        self.session_schnell_rahmen = tk.Frame(inhalt, pady=4, padx=4)
        self.session_schnell_rahmen.pack(fill=tk.X)
        self.ent_schnell_todo = tk.Entry(self.session_schnell_rahmen)
        self.ent_schnell_todo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.tag_dropdown = TagDropdown(self.session_schnell_rahmen)
        self.tag_dropdown.pack(side=tk.LEFT, padx=3)
        tk.Button(self.session_schnell_rahmen, text="➕", command=self._schnell_todo, width=3).pack(side=tk.LEFT)
        self.ent_schnell_todo.bind("<Return>", self._schnell_todo)
        tk.Label(inhalt, text="New todo for today: text + tags (optional) · Right-click a todo to edit or delete",
                 font=("Helvetica", 7), fg=FARBE_GRAU).pack(anchor="w", padx=4)

        # Liste mit Scrollbar, füllt den restlichen Platz
        listen_rahmen = tk.Frame(inhalt)
        listen_rahmen.pack(fill=tk.BOTH, expand=True)
        self.session_heute_canvas = tk.Canvas(listen_rahmen, highlightthickness=0, height=40)
        self._session_heute_sb = tk.Scrollbar(listen_rahmen, orient="vertical", command=self.session_heute_canvas.yview)
        self.session_heute_canvas.configure(yscrollcommand=self._session_heute_sb.set)
        self.session_heute_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.session_heute_liste = tk.Frame(self.session_heute_canvas)
        fenster_id = self.session_heute_canvas.create_window((0, 0), window=self.session_heute_liste, anchor="nw")

        def canvas_groesse(e):
            self.session_heute_canvas.itemconfigure(fenster_id, width=e.width)
            self._pruefe_session_scrollbar()

        def liste_groesse(e):
            self.session_heute_canvas.configure(scrollregion=(0, 0, 0, self.session_heute_liste.winfo_reqheight()))
            self._pruefe_session_scrollbar()

        self.session_heute_canvas.bind("<Configure>", canvas_groesse)
        self.session_heute_liste.bind("<Configure>", liste_groesse)

        self.aktualisiere_session_todos()

    def _pruefe_session_scrollbar(self):
        """Scrollbalken nur zeigen, wenn die Liste nicht ganz hineinpasst."""
        noetig = self.session_heute_liste.winfo_reqheight() > self.session_heute_canvas.winfo_height() + 2
        if noetig and not self._session_heute_sb.winfo_ismapped():
            self._session_heute_sb.pack(side=tk.RIGHT, fill=tk.Y, before=self.session_heute_canvas)
        elif not noetig and self._session_heute_sb.winfo_ismapped():
            self._session_heute_sb.pack_forget()
            self.session_heute_canvas.yview_moveto(0)

    def _schnell_todo(self, event=None):
        text = self.ent_schnell_todo.get().strip()
        if not text:
            return
        tm.neues_todo(text, tags=self.tag_dropdown.auswahl(), faellig=date.today())
        self.ent_schnell_todo.delete(0, tk.END)
        self.tag_dropdown.zuruecksetzen()
        self.tag_dropdown.schliessen()
        self._todos_geaendert()
        self.ent_schnell_todo.focus_set()

    def aktualisiere_session_todos(self):
        heute = tm.todos_fuer_session()
        alt = tm.ueberfaellige_todos()

        for w in self.session_heute_liste.winfo_children():
            w.destroy()
        if heute:
            for t in heute:
                self._session_todo_zeile(self.session_heute_liste, t)
        else:
            tk.Label(self.session_heute_liste, text="Nothing due today 🎉", fg=FARBE_GRAU).pack(anchor="w", padx=6, pady=4)
        self.setze_titel_heute(f"Today's Todos ({len(heute)})")
        self.session_heute_liste.update_idletasks()
        self.session_heute_canvas.configure(scrollregion=(0, 0, 0, self.session_heute_liste.winfo_reqheight()))
        self._pruefe_session_scrollbar()
        if hasattr(self, "_bind_mousewheel"):
            self._bind_mousewheel(self.session_heute_liste, self.session_heute_canvas)
            self._bind_mousewheel(self.session_heute_canvas, self.session_heute_canvas)

        # Überfällige
        for w in self.session_alt_inhalt.winfo_children():
            w.destroy()
        for t in alt:
            self._session_todo_zeile(self.session_alt_inhalt, t, ueberfaellig=True)
        self.setze_titel_alt(f"Overdue ({len(alt)})")
        if alt:
            self.session_alt_rahmen.pack(side=tk.TOP, fill=tk.X, pady=(0, 5))
        else:
            self.session_alt_rahmen.pack_forget()


    def _session_todo_zeile(self, parent, todo, ueberfaellig=False):
        aktiv = getattr(self, "aktives_todo_id", None) == todo["id"]
        bg = FARBE_AKTIV if aktiv else parent.cget("bg")
        zeile = tk.Frame(parent, bg=bg, padx=2, pady=1)
        zeile.pack(fill=tk.X)

        # Eigene Variable pro Häkchen, sonst teilen sich die Checkbuttons unter Windows den Zustand
        var = tk.BooleanVar(value=False)
        zeile._var = var
        tk.Checkbutton(zeile, bg=bg, activebackground=bg, variable=var,
                       command=lambda: self.todo_abhaken(todo["id"])).pack(side=tk.LEFT)

        if aktiv:
            tk.Label(zeile, text="⏱", bg=bg, width=2, font=("Helvetica", 11)).pack(side=tk.LEFT, padx=(0, 3))
        else:
            tk.Button(zeile, text="▶", width=2, bg="#cfe3ff", relief=tk.GROOVE, font=("Helvetica", 8),
                      command=lambda: self.starte_todo_fokus(todo["id"])).pack(side=tk.LEFT, padx=(0, 3))

        notiz = tk.Label(zeile, image=notiz_icon(todo), bg=bg, cursor="hand2", padx=2)
        notiz.pack(side=tk.LEFT, padx=(0, 3))
        notiz.bind("<Button-1>", lambda e: self.oeffne_notiz(todo["id"], e.x_root, e.y_root))
        tooltip(notiz, lambda: (todo.get("notiz") or "").strip())

        if todo.get("link"):
            tk.Button(zeile, text="🔗", width=2, bg="#fff3c4", relief=tk.GROOVE, font=("Helvetica", 8),
                      command=lambda: oeffne_link(todo["link"])).pack(side=tk.LEFT, padx=(0, 3))

        text = todo["text"]
        if ueberfaellig:
            text += f"  (due {tm.datum_anzeige(todo['faellig'])[:6]})"
        elif todo.get("faellig") and todo["faellig"] != date.today().isoformat():
            text += f"  (due {tm.datum_anzeige(todo['faellig'])[:6]})"
        lbl = tk.Label(zeile, text=text, bg=bg, anchor="w", justify="left", wraplength=250,
                       fg=FARBE_UEBERFAELLIG if ueberfaellig else "black",
                       font=("Helvetica", 9, "bold" if aktiv else "normal"))
        lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        lbl.bind("<Double-1>", lambda e: self.oeffne_todo_dialog(tm.hole_todo(todo["id"])))

        for w in (zeile, lbl):
            plattform.binde_rechtsklick(w, lambda e: self._todo_kontextmenue(e, todo["id"]))
        infos = []
        if todo.get("tags"):
            infos.append(", ".join(todo["tags"]))
        if todo.get("dauer_min") or todo.get("zeit_getrackt_min"):
            infos.append(f"{dauer_anzeige(todo.get('zeit_getrackt_min') or 0)}"
                         + (f"/{dauer_anzeige(todo['dauer_min'])}" if todo.get("dauer_min") else ""))
        if infos:
            tk.Label(zeile, text=" · ".join(infos), bg=bg, fg=FARBE_GRAU,
                     font=("Helvetica", 8)).pack(side=tk.RIGHT, padx=3)

    # ================================================================ Aktionen

    def starte_todo_fokus(self, todo_id):
        """▶ neben einem Todo: Fokuszeit (Productivity) für dieses Todo starten."""
        if not getattr(self, "session_id", ""):
            return
        self.wechsle_akt(self._productivity_name(), todo_id=todo_id)

    def todo_abhaken(self, todo_id):
        # Doppelklick schützen: dasselbe Todo nicht zweimal innerhalb einer Sekunde abhaken
        jetzt = time.time()
        letzt_id, letzt_zeit = getattr(self, "_letztes_abhaken", (None, 0))
        if letzt_id == todo_id and jetzt - letzt_zeit < 1.0:
            return
        self._letztes_abhaken = (todo_id, jetzt)
        self._beende_fokus_falls_aktiv(todo_id)
        eintrag = tm.abhaken(todo_id)
        if not eintrag:
            self._todos_geaendert()
            return
        noch_offen = tm.hole_todo(todo_id)
        text = f"✔ '{eintrag['text']}' done"
        if noch_offen and eintrag.get("wiederholung"):
            text += f" – next: {tm.datum_anzeige(noch_offen['faellig'])}"

        def rueckgaengig():
            tm.wiederherstellen(todo_id, eintrag["erledigt_am"])
            self._meldung_ausblenden()
            self._todos_geaendert()

        self._todos_geaendert()
        self._todo_meldung(text, undo=rueckgaengig)
