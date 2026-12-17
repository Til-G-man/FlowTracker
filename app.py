import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import time, csv, os
from datetime import datetime, timedelta
import config_manager as cm
import utils
import analytics
import updater
import plattform
import webbrowser
from tkinter import colorchooser
import todo_manager as tm
from sperr_melder import SperrMelder
from todo_ui import TodoUIMixin, Kalender, enter_loest_aus

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


SCORE_MIN = 1
SCORE_MAX = 5
GESCHUETZTE_AKTIVITAETEN = ["Productivity", "Break", "Lunch"]
AKTUELLE_VERSION = updater.AKTUELLE_VERSION  # kommt aus version.py
GITHUB_REPO = updater.GITHUB_REPO

# Farben für das Taskleisten-Icon
ICON_FARBE_PRODUKTIV = "#1E6FD9"  # blau
ICON_FARBE_PAUSE = "#2EAA4A"      # grün
ICON_FARBE_ALARM = "#E02424"      # rot (Standardfarbe der Pausenerinnerung)
ICON_FARBE_NEUTRAL = "#7A7A7A"    # grau (keine Session / andere Aktivität)
PAUSEN_AKTIVITAETEN = ["break", "lunch"]

KONTAKT_EMAIL = "ft@tilmangluecklich.de"

# Student Project House der ETH Zürich (Makerspace, bei dem FlowTracker angemeldet ist)
SPH_URL = "https://sph.ethz.ch/"
SPH_FARBE = "#1F407A"  # ETH-Blau

# Grenzen für die Pausenerinnerung (Minuten), die in der Session eingestellt werden kann
PAUSE_MIN_MINUTEN = 1
PAUSE_MAX_MINUTEN = 240

# Was das Taskleisten-Icon tut, wenn es Zeit für eine Pause ist
PAUSEN_ALARM_MODI = {"none": "Nothing", "blink": "Blink", "color": "Solid color"}

# Maus-, Tastatur- und Eyetracker wurden (vorerst) entfernt. Ihre alten Einstellungen
# werden ignoriert; bereits gesammelte Daten (tastatur_stats.csv usw.) bleiben unberührt.
ENTFERNTE_EINSTELLUNGEN = ["tastatur_tracker", "mousetracker", "eyetracker", "eyetracker_energysparmodus"]

try:
    # Sorgt dafür, dass Windows die App in der Taskleiste als eigene App mit eigenem Icon zeigt
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FlowTracker.App")
except Exception:
    pass

class FlowTrackerApp(TodoUIMixin):
    def __init__(self, root):
        self.root = root
        self.root.title("Flow Tracker" + ("  [TEST – Testdaten]" if cm.TESTORDNER else ""))
        
        # Fenster oben bündig und nur so hoch wie die freie Bildschirmfläche (ohne Taskleiste)
        self.root.update_idletasks()
        links, oben, breite, hoehe = self._arbeitsbereich()
        window_width = 550
        window_height = min(840, hoehe - 40)  # ca. 40 px für die Titelleiste
        x = links + (breite - window_width) // 2
        self.root.geometry(f"{window_width}x{window_height}+{x}+{oben}")
        
        cm.init_projekt()
        self.einstellungen = cm.lade_einstellungen()
        
        if "pausenbenachrichtigung" not in self.einstellungen:
            self.einstellungen["pausenbenachrichtigung"] = True
        if "aktivitaetentracker" not in self.einstellungen:
            self.einstellungen["aktivitaetentracker"] = True
        if self.einstellungen.get("pausen_alarm") not in PAUSEN_ALARM_MODI:
            self.einstellungen["pausen_alarm"] = "blink"
        if not self._ist_farbe(self.einstellungen.get("pausen_alarm_farbe")):
            self.einstellungen["pausen_alarm_farbe"] = ICON_FARBE_ALARM
        for k in ENTFERNTE_EINSTELLUNGEN:
            self.einstellungen.pop(k, None)
        
        self.session_id = ""
        self.aktuelle_aktivitaet = None
        self.aktivitaet_startzeit = 0
        self.timer_laeuft = False
        self.erinnerung_gesendet = False
        self.fenster_zeiten = {}
        self.letztes_fach = ""
        
        # Sperr-Status Variablen
        self.ist_gesperrt = False
        self.lock_zeitpunkt = 0
        self.ausstehende_phase = None  # Phase, die beim Sperren unterbrochen wurde
        self.letzter_check_zeit = 0          # Zeitpunkt der letzten Sperr-Prüfung
        self.zuletzt_entsperrt_gesehen = 0   # Letzter Zeitpunkt, an dem der Laptop sicher entsperrt war
        self.dialog_offen = False
        self.sperr_melder = SperrMelder()     # Windows meldet Sperren/Entsperren direkt
        self._wartende_sperr_ereignisse = []  # Ereignisse, die während eines offenen Dialogs kamen
        
        self.home_frame = tk.Frame(self.root)
        self.settings_frame = tk.Frame(self.root)
        self.kommentar_frame = tk.Frame(self.root)
        self.haupt_frame = tk.Frame(self.root)
        self.analysis_frame = tk.Frame(self.root)
        self.todo_frame = tk.Frame(self.root)
        self.aktives_todo_id = None  # Todo, an dem gerade im Fokus gearbeitet wird
        
        self.current_subject_details = {}
        
        self.erstelle_home_ui()
        self.erstelle_settings_ui()
        self.erstelle_kommentar_ui()
        self.erstelle_analysis_ui()
        self.erstelle_todo_seite()
        
        self.zeige_frame(self.home_frame)
        self.root.protocol("WM_DELETE_WINDOW", self.beim_schliessen)

        # Taskleisten-Icon
        self.icons = {
            name: self._erstelle_quadrat_icon(farbe)
            for name, farbe in [("produktiv", ICON_FARBE_PRODUKTIV), ("pause", ICON_FARBE_PAUSE),
                                ("alarm", self.einstellungen["pausen_alarm_farbe"]), ("neutral", ICON_FARBE_NEUTRAL)]
        }
        self.blinkt = False
        self.blink_an = False
        self.aktualisiere_icon()
        
        # Startet den kontinuierlichen Hintergrund-Check für Bildschirmsperren
        self.ueberprufe_bildschirmsperre_loop()

    def _arbeitsbereich(self):
        """Freie Bildschirmfläche ohne Taskleiste: (links, oben, breite, hoehe)."""
        try:
            if not plattform.IST_WINDOWS:
                raise OSError
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
        except Exception:
            pass
        # macOS: oben Menüleiste (~25 px), unten evtl. Dock; Linux: Panels
        oben = 25 if plattform.IST_MAC else 0
        return 0, oben, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - oben - 80

    def _pruefe_bildschirmsperre(self):
        if not plattform.IST_WINDOWS:
            return plattform.bildschirm_gesperrt()
        try:
            import ctypes
            h_desktop = ctypes.windll.user32.OpenInputDesktop(0, False, 0x0100)
            if h_desktop == 0:
                return True
            else:
                ctypes.windll.user32.CloseDesktop(h_desktop)
                return False
        except Exception:
            return False

    # Ab dieser Lücke (Sekunden) zwischen zwei Prüfungen gehen wir davon aus,
    # dass der Laptop im Standby war (dann lief die App nicht weiter).
    STANDBY_LUECKE_SEK = 15

    def _sperr_log(self, text):
        """Kleines Protokoll (Datenordner/sperr_log.txt), um Probleme mit der Sperr-Erkennung zu finden."""
        try:
            with open(os.path.join(cm.BASE_DIR, "sperr_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")
        except Exception:
            pass

    def _ist_gesperrt_jetzt(self):
        # Windows-Benachrichtigung ist zuverlässig; die Abfrage nur als Reserve
        if self.sperr_melder.aktiv:
            return self.sperr_melder.gesperrt
        return self._pruefe_bildschirmsperre()

    def ueberprufe_bildschirmsperre_loop(self):
        jetzt = time.time()
        luecke = jetzt - self.letzter_check_zeit if self.letzter_check_zeit else 0
        try:
            if not getattr(self, "_sperr_melder_geloggt", False) and (self.sperr_melder.aktiv or self.sperr_melder.fehler or luecke):
                self._sperr_melder_geloggt = True
                self._sperr_log("Start: Windows-Benachrichtigung " + ("aktiv" if self.sperr_melder.aktiv
                                else f"NICHT aktiv ({self.sperr_melder.fehler or 'kein Windows'}) -> Abfrage-Modus"))

            session_aktiv = self.timer_laeuft and self.aktuelle_aktivitaet
            ereignisse = self._wartende_sperr_ereignisse + self.sperr_melder.abholen()
            self._wartende_sperr_ereignisse = []

            if self.dialog_offen:
                # Während ein Dialog offen ist, nichts umschalten – Ereignisse aufheben
                self._wartende_sperr_ereignisse = ereignisse
                if not self._ist_gesperrt_jetzt():
                    self.zuletzt_entsperrt_gesehen = jetzt

            elif ereignisse:
                # 1) Direkte Meldungen von Windows, in der richtigen Reihenfolge
                for art, zeitpunkt in ereignisse:
                    self._sperr_log(f"Windows meldet: {art} ({datetime.fromtimestamp(zeitpunkt):%H:%M:%S})")
                    if art == "lock":
                        if self.timer_laeuft and self.aktuelle_aktivitaet and not self.ist_gesperrt:
                            # Falls die App eingefroren war, gilt der letzte sicher entsperrte Moment
                            sperrzeit = zeitpunkt
                            if self.zuletzt_entsperrt_gesehen:
                                sperrzeit = min(sperrzeit, self.zuletzt_entsperrt_gesehen + 2)
                            self.bei_sperre(max(sperrzeit, self.aktivitaet_startzeit))
                            self._sperr_log(f"  -> Sperrzeit {datetime.fromtimestamp(self.lock_zeitpunkt):%H:%M:%S}, jetzt: {self.aktuelle_aktivitaet}")
                    elif art == "unlock" and self.ist_gesperrt:
                        self.bei_entsperren()
                if not self._ist_gesperrt_jetzt():
                    self.zuletzt_entsperrt_gesehen = time.time()

            elif self._ist_gesperrt_jetzt():
                # 2) Reserve: Abfrage erkennt Sperre
                if session_aktiv and not self.ist_gesperrt:
                    self.bei_sperre(self._geschaetzte_sperrzeit(jetzt))
                    self._sperr_log(f"Sperre per Abfrage erkannt, Sperrzeit {datetime.fromtimestamp(self.lock_zeitpunkt):%H:%M:%S}")
            else:
                if session_aktiv and not self.ist_gesperrt and luecke > self.STANDBY_LUECKE_SEK:
                    # Laptop war im Standby und wurde direkt wieder entsperrt
                    # (z. B. Windows Hello), bevor die App die Sperre sehen konnte.
                    self.bei_sperre(self._geschaetzte_sperrzeit(jetzt))
                    self._sperr_log(f"Standby-Lücke von {luecke:.0f}s erkannt, Sperrzeit {datetime.fromtimestamp(self.lock_zeitpunkt):%H:%M:%S}")
                if self.ist_gesperrt:
                    self.bei_entsperren()
                    self._sperr_log("Entsperrt (Abfrage)")
                self.zuletzt_entsperrt_gesehen = time.time()
        except Exception as e:
            print(f"Fehler im Sperr-Check: {e}")
            self._sperr_log(f"Fehler im Sperr-Check: {e}")

        # time.time() erneut, damit ein offener Dialog nicht als Standby-Lücke zählt
        self.letzter_check_zeit = time.time()
        self.root.after(1000, self.ueberprufe_bildschirmsperre_loop)

    def _geschaetzte_sperrzeit(self, jetzt):
        sperrzeit = self.zuletzt_entsperrt_gesehen or jetzt
        return max(min(sperrzeit, jetzt), self.aktivitaet_startzeit)

    def _break_name(self):
        """Liefert den Namen der Break-Aktivität aus der Aktivitätenliste."""
        for akt in utils.lese_textdatei(cm.DATEI_AKT_LISTE):
            if akt.strip().lower() == "break":
                return akt
        return "Break"

    def _erstelle_snapshot(self, endzeit):
        """Hält alle Daten der aktuellen Aktivität bis zum Zeitpunkt 'endzeit' fest."""
        return {
            "aktivitaet": self.aktuelle_aktivitaet,
            "todo_id": self.aktives_todo_id,
            "todo_text": self._todo_text(self.aktives_todo_id),
            "dauer": max(round((endzeit - self.aktivitaet_startzeit) / 60, 2), 0),
            "endzeit": datetime.fromtimestamp(endzeit),
            "fenster_zeiten": dict(self.fenster_zeiten),
        }

    def _todo_text(self, todo_id):
        if not todo_id:
            return ""
        todo = tm.hole_todo(todo_id)
        return todo["text"] if todo else ""

    def _schliesse_phase_ab(self, snap, nachfragen=True, info_text=None):
        """Fragt bei Productivity nach Score (und Subject), schreibt die CSVs und bucht die Zeit aufs Todo."""
        score, fach = "", ""
        if nachfragen and snap["aktivitaet"] and "productivity" in snap["aktivitaet"].lower():
            details = self.abfrage_lern_details(info_text=info_text, fest_fach=snap.get("todo_text") or None)
            score, fach = details["score"], details["fach"]
        elif snap.get("todo_text"):
            fach = snap["todo_text"]
        self._schreibe_snapshot(snap, score, fach)
        if snap.get("todo_id"):
            tm.addiere_zeit(snap["todo_id"], snap["dauer"])

    def _schreibe_snapshot(self, snap, score="", fach=""):
        """Schreibt eine abgeschlossene Aktivität in die CSV-Dateien."""
        akt = snap["aktivitaet"]

        with open(cm.DATEI_AKTIVITAETEN, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([self.session_id, akt, snap["endzeit"].strftime("%H:%M:%S"), snap["dauer"], score, fach])

        if self.einstellungen.get("aktivitaetentracker", True):
            with open(cm.DATEI_FENSTER, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for (p, t), s in snap["fenster_zeiten"].items():
                    writer.writerow([self.session_id, akt, p, t, s])

    def _setze_zaehler_zurueck(self):
        self.fenster_zeiten = {}

    def bei_sperre(self, sperrzeit=None):
        """Laptop wurde gesperrt: aktuelle Phase einfrieren und automatisch auf Break wechseln."""
        self.ist_gesperrt = True
        self.lock_zeitpunkt = sperrzeit or time.time()

        # Nur aus Productivity (Fokus) wird automatisch auf Break gewechselt.
        # Lunch, Break und alle anderen Aktivitäten laufen beim Sperren einfach weiter.
        if "productivity" not in self.aktuelle_aktivitaet.lower():
            return
        break_name = self._break_name()

        # Phase bis zum Sperrzeitpunkt merken, Abfrage kommt beim Entsperren
        self.ausstehende_phase = self._erstelle_snapshot(self.lock_zeitpunkt)
        self.aktives_todo_id = None

        # Auf Break umschalten, Timer läuft weiter
        self.aktuelle_aktivitaet = break_name
        self.aktivitaet_startzeit = self.lock_zeitpunkt
        self.erinnerung_gesendet = False
        self._setze_zaehler_zurueck()
        if hasattr(self, 'lbl_status') and self.lbl_status.winfo_exists():
            self.lbl_status.config(text=f"Current: {break_name} (Screen Locked)")
        self.stoppe_pausen_alarm()
        if hasattr(self, 'lbl_msg') and self.lbl_msg.winfo_exists():
            self.lbl_msg.config(text="")

    def bei_entsperren(self):
        """Laptop wurde entsperrt: nach der letzten Phase fragen, Break läuft weiter."""
        self.ist_gesperrt = False
        if hasattr(self, 'lbl_status') and self.lbl_status.winfo_exists() and self.aktuelle_aktivitaet:
            self.lbl_status.config(text=f"Current: {self.aktuelle_aktivitaet}")

        if self.ausstehende_phase:
            self.verarbeite_gesperrte_phase()

    def verarbeite_gesperrte_phase(self, nachfragen=True):
        """Speichert die beim Sperren unterbrochene Phase (ggf. mit Abfrage von Score/Fach)."""
        snap = self.ausstehende_phase
        self.ausstehende_phase = None
        if not snap:
            return

        info = None
        if nachfragen and "productivity" in snap["aktivitaet"].lower():
            # Fenster nach vorne holen, damit die Abfrage sichtbar ist
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except Exception:
                pass
            phase = snap["aktivitaet"] + (f" ({snap['todo_text']})" if snap.get("todo_text") else "")
            info = (f"Welcome back! Your last {phase} phase lasted "
                    f"{snap['dauer']:.1f} min (until {snap['endzeit'].strftime('%H:%M')}).\n"
                    f"You are now on Break.")
        self._schliesse_phase_ab(snap, nachfragen=nachfragen, info_text=info)
        self._todos_geaendert()

    # ---------- Taskleisten-Icon ----------

    def _erstelle_quadrat_icon(self, farbe, groesse=32, rand=2):
        img = tk.PhotoImage(width=groesse, height=groesse)
        img.put(farbe, to=(rand, rand, groesse - rand, groesse - rand))
        return img

    def _setze_icon(self, name):
        try:
            self.root.iconphoto(True, self.icons[name])
        except Exception:
            pass

    def _icon_fuer_aktivitaet(self):
        akt = (self.aktuelle_aktivitaet or "").strip().lower()
        if not akt:
            return "neutral"
        if "productivity" in akt:
            return "produktiv"
        if akt in PAUSEN_AKTIVITAETEN:
            return "pause"
        return "neutral"

    def aktualisiere_icon(self):
        """Setzt das Icon passend zur aktuellen Aktivität (außer während der Pausen-Alarm blinkt)."""
        if not self.blinkt:
            self._setze_icon(self._icon_fuer_aktivitaet())

    @staticmethod
    def _ist_farbe(wert):
        return isinstance(wert, str) and len(wert) == 7 and wert.startswith("#") and \
            all(c in "0123456789abcdefABCDEF" for c in wert[1:])

    def _setze_alarm_farbe(self, farbe):
        self.icons["alarm"] = self._erstelle_quadrat_icon(farbe)

    def starte_pausen_alarm(self):
        """Je nach Einstellung: Icon blinkt, wird dauerhaft eingefärbt oder bleibt unverändert,
        bis die Aktivität gewechselt wird."""
        if self.blinkt:
            return
        modus = self.einstellungen.get("pausen_alarm", "blink")
        if modus == "none":
            return
        self.blinkt = True
        self.blink_an = False
        if modus == "color":
            self._setze_icon("alarm")
        else:
            self._blink_schritt()

    def _blink_schritt(self):
        if not self.blinkt or self.einstellungen.get("pausen_alarm", "blink") != "blink":
            return
        self.blink_an = not self.blink_an
        self._setze_icon("alarm" if self.blink_an else self._icon_fuer_aktivitaet())
        self.root.after(600, self._blink_schritt)

    def stoppe_pausen_alarm(self):
        self.blinkt = False
        self.aktualisiere_icon()

    def zeige_frame(self, frame_anzeigen):
        for frame in [self.home_frame, self.settings_frame, self.kommentar_frame, self.haupt_frame, self.analysis_frame, self.todo_frame]:
            frame.pack_forget()
        frame_anzeigen.pack(expand=True, fill=tk.BOTH, padx=20, pady=20)
        
        if frame_anzeigen == self.kommentar_frame:
            self.entry_kommentar['values'] = utils.lese_textdatei(cm.DATEI_VORLAGEN)
        elif frame_anzeigen == self.analysis_frame:
            self.aktualisiere_analysen_anzeige()
        elif frame_anzeigen == self.todo_frame:
            self.aktualisiere_todo_seite()

    def starte_update_pruefung(self):
        import threading
        threading.Thread(target=self._check_github_for_updates, daemon=True).start()

    def _check_github_for_updates(self):
        try:
            info = updater.pruefe_auf_update()
            if info:
                self.update_info = info
                self.latest_release_url = info["seite"]
                self.root.after(0, lambda: self.zeige_update_button(info["tag"]))
        except Exception:
            pass

    def zeige_update_button(self, new_version):
        if hasattr(self, 'btn_update') and self.btn_update.winfo_exists():
            self.btn_update.config(text=f"🚀 Update verfügbar ({new_version})!")
            self.btn_update.pack(before=self.home_buttons_frame, pady=5)

    def update_starten(self):
        import webbrowser
        import threading
        info = getattr(self, 'update_info', None)
        if not updater.kann_selbst_installieren(info):
            # z.B. beim Start mit "python main.py": nur die Download-Seite oeffnen
            webbrowser.open(getattr(self, 'latest_release_url', f'https://github.com/{GITHUB_REPO}/releases/latest'))
            return
        if self.aktuelle_aktivitaet or self.timer_laeuft:
            messagebox.showinfo("Update", "Please end your current session before updating.")
            return
        if not messagebox.askyesno("Update", f"Install FlowTracker {info['tag']} now?\n\n"
                                   "The app closes briefly and restarts by itself. Your data is kept."):
            return
        self.btn_update.config(state="disabled", text="⏳ Downloading update…")

        def fortschritt(anteil):
            self.root.after(0, lambda: self.btn_update.config(text=f"⏳ Downloading update… {int(anteil * 100)} %"))

        def arbeit():
            try:
                updater.lade_und_starte_installer(info, fortschritt)
                self.root.after(0, self.root.destroy)
            except Exception as e:
                fehler_text = str(e)
                def fehler():
                    self.btn_update.config(state="normal", text=f"🚀 Update verfügbar ({info['tag']})!")
                    if messagebox.askyesno("Update failed", f"The automatic update failed:\n{fehler_text}\n\n"
                                           "Open the download page instead?"):
                        webbrowser.open(info["seite"])
                self.root.after(0, fehler)

        threading.Thread(target=arbeit, daemon=True).start()

    def erstelle_home_ui(self):
        tk.Label(self.home_frame, text="🧠 Flow Tracker", font=("Helvetica", 28, "bold")).pack(pady=20)
        if cm.TESTORDNER:
            tk.Label(self.home_frame, text=f"TEST MODE – uses test data:\n{cm.BASE_DIR}", fg="#c62828",
                     font=("Helvetica", 9, "bold")).pack(pady=(0, 5))
        
        self.home_buttons_frame = tk.Frame(self.home_frame)
        self.home_buttons_frame.pack(pady=10)
        
        tk.Button(self.home_buttons_frame, text="▶ Start Session", font=("Helvetica", 14), bg="lightgreen", width=20, height=2,
                  command=lambda: self.zeige_frame(self.kommentar_frame)).pack(pady=10)
        
        tk.Button(self.home_buttons_frame, text="📝 Todos", font=("Helvetica", 14), bg="#fff3c4", width=20, height=2,
                  command=lambda: self.zeige_frame(self.todo_frame)).pack(pady=10)

        tk.Button(self.home_buttons_frame, text="📊 Data Analysis", font=("Helvetica", 14), bg="lightblue", width=20, height=2,
                  command=lambda: self.zeige_frame(self.analysis_frame)).pack(pady=10)
                  
        tk.Button(self.home_buttons_frame, text="⚙️ Settings", font=("Helvetica", 14), bg="lightgray", width=20, height=2,
                  command=lambda: self.zeige_frame(self.settings_frame)).pack(pady=10)

        # Student Project House (ETH Zürich): kleines Abzeichen, Klick öffnet die SPH-Webseite
        self.baue_sph_abzeichen(self.home_frame).pack(side=tk.BOTTOM, pady=(6, 0))

        # Kontakt für Feedback und Fragen (Klick öffnet das E-Mail-Programm)
        kontakt = tk.Frame(self.home_frame)
        kontakt.pack(side=tk.BOTTOM, pady=(10, 0))
        tk.Label(kontakt, text="Feedback & questions:", font=("Helvetica", 10), fg="#555").pack(side=tk.LEFT)
        lbl_mail = tk.Label(kontakt, text=KONTAKT_EMAIL, font=("Helvetica", 10, "underline"), fg="#1E6FD9", cursor="hand2")
        lbl_mail.pack(side=tk.LEFT, padx=(4, 0))
        lbl_mail.bind("<Button-1>", lambda e: webbrowser.open(f"mailto:{KONTAKT_EMAIL}?subject=FlowTracker%20Feedback"))

        self.btn_update = tk.Button(
            self.home_frame, 
            text="", 
            font=("Helvetica", 12, "bold"), 
            bg="#ffcc00", 
            fg="#333", 
            width=25, 
            height=2,
            command=self.update_starten
        )
        self.starte_update_pruefung()

    def baue_sph_abzeichen(self, eltern):
        """Kleines, klickbares Abzeichen 'Student Project House · ETH Zürich'."""
        rahmen = tk.Frame(eltern, bg=SPH_FARBE, padx=1, pady=1, cursor="hand2")
        innen = tk.Frame(rahmen, bg="white", padx=8, pady=3, cursor="hand2")
        innen.pack()
        tk.Label(innen, text="Supported by", font=("Helvetica", 8), fg="#666", bg="white",
                 cursor="hand2").pack(side=tk.LEFT)
        tk.Label(innen, text="Student Project House", font=("Helvetica", 9, "bold"), fg=SPH_FARBE, bg="white",
                 cursor="hand2").pack(side=tk.LEFT, padx=(4, 0))
        tk.Label(innen, text="· ETH Zürich", font=("Helvetica", 8), fg="#666", bg="white",
                 cursor="hand2").pack(side=tk.LEFT, padx=(3, 0))

        def oeffnen(event=None):
            webbrowser.open(SPH_URL)

        for w in [rahmen, innen] + list(innen.winfo_children()):
            w.bind("<Button-1>", oeffnen)
        return rahmen

    def erstelle_settings_ui(self):
        for w in self.settings_frame.winfo_children(): w.destroy()
        
        top_header = tk.Frame(self.settings_frame)
        top_header.pack(fill=tk.X, pady=(0, 5))
        
        tk.Button(top_header, text="⬅ Back", command=lambda: self.zeige_frame(self.home_frame), width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(top_header, text="Settings", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        
        settings_canvas_wrapper = tk.Frame(self.settings_frame)
        settings_canvas_wrapper.pack(expand=True, fill=tk.BOTH, pady=5)
        
        canvas = tk.Canvas(settings_canvas_wrapper, highlightthickness=0)
        scrollbar = tk.Scrollbar(settings_canvas_wrapper, orient="vertical", command=canvas.yview)
        
        container = tk.Frame(canvas)
        container.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=container, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self._bind_mousewheel(settings_canvas_wrapper, canvas)
        
        def create_accordion_section(title, builder_func):
            section_frame = tk.Frame(container, bd=1, relief=tk.SOLID, bg="#f0f0f0")
            section_frame.pack(fill=tk.X, padx=5, pady=5)
            
            header_btn = tk.Button(
                section_frame, 
                text=f"▶  {title}", 
                font=("Helvetica", 10, "bold"), 
                anchor="w", 
                bg="#e0e0e0", 
                relief=tk.FLAT,
                padx=10, pady=8
            )
            header_btn.pack(fill=tk.X)
            
            content_frame = tk.Frame(section_frame, padx=10, pady=10, bg="white")
            is_open = [False]
            
            def toggle():
                if is_open[0]:
                    content_frame.pack_forget()
                    header_btn.config(text=f"▶  {title}")
                    is_open[0] = False
                else:
                    content_frame.pack(fill=tk.BOTH, expand=True)
                    header_btn.config(text=f"▼  {title}")
                    is_open[0] = True
                canvas.configure(scrollregion=canvas.bbox("all"))
                
            header_btn.config(command=toggle)
            builder_func(content_frame)

        def build_general(parent):
            self.setting_widgets = {}
            setting_labels = {
                "lern_erinnerung_minuten": "Break Reminder Minutes",
                "pausenbenachrichtigung": "Break Notification",
                "pausen_alarm": "Taskbar Icon at Break Time",
                "pausen_alarm_farbe": "Taskbar Alert Color",
                "aktivitaetentracker": "Window Activity",
            }
            hinweise = {
                "aktivitaetentracker": "Tracks active windows & application titles"
                                       + ("" if plattform.IST_WINDOWS else " (Windows only)"),
                "pausen_alarm": "What the taskbar icon does when it is time for a break",
            }

            def hinweis(rahmen, k):
                if k in hinweise:
                    tk.Label(rahmen, text=hinweise[k], font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))

            zeile = 0
            for k, v in self.einstellungen.items():
                if k == "pausen_alarm_farbe":
                    continue  # wird direkt unter "pausen_alarm" angezeigt
                display_name = setting_labels.get(k, k.replace("_", " ").title())
                tk.Label(parent, text=display_name+":", bg="white", font=("Helvetica", 9)).grid(row=zeile, column=0, sticky="nw", padx=5, pady=5)

                right_frame = tk.Frame(parent, bg="white")
                right_frame.grid(row=zeile, column=1, sticky="w", padx=5, pady=5)
                zeile += 1

                if k == "pausen_alarm":
                    cb = ttk.Combobox(right_frame, values=list(PAUSEN_ALARM_MODI.values()), state="readonly", width=12)
                    cb.set(PAUSEN_ALARM_MODI.get(v, PAUSEN_ALARM_MODI["blink"]))
                    cb.pack(side=tk.TOP, anchor="w")
                    self.setting_widgets[k] = cb
                    hinweis(right_frame, k)

                    # Farbwahl (gilt für "Blink" und "Solid color")
                    tk.Label(parent, text=setting_labels["pausen_alarm_farbe"] + ":", bg="white", font=("Helvetica", 9)).grid(row=zeile, column=0, sticky="nw", padx=5, pady=5)
                    farb_rahmen = tk.Frame(parent, bg="white")
                    farb_rahmen.grid(row=zeile, column=1, sticky="w", padx=5, pady=5)
                    zeile += 1
                    farbe = {"wert": self.einstellungen.get("pausen_alarm_farbe", ICON_FARBE_ALARM)}
                    vorschau = tk.Label(farb_rahmen, width=3, bg=farbe["wert"], relief=tk.SOLID, bd=1)
                    vorschau.pack(side=tk.LEFT)

                    def farbe_waehlen(farbe=farbe, vorschau=vorschau):
                        _, neu = colorchooser.askcolor(color=farbe["wert"], title="Taskbar alert color", parent=self.root)
                        if neu:
                            farbe["wert"] = neu
                            vorschau.config(bg=neu)

                    tk.Button(farb_rahmen, text="Choose color…", font=("Helvetica", 8), command=farbe_waehlen).pack(side=tk.LEFT, padx=5)
                    self.setting_widgets["pausen_alarm_farbe"] = farbe
                    vorschau.bind("<Button-1>", lambda e, f=farbe_waehlen: f())
                elif isinstance(v, bool):
                    cb = ttk.Combobox(right_frame, values=["True", "False"], state="readonly", width=12)
                    cb.set(str(v))
                    cb.pack(side=tk.TOP, anchor="w")
                    self.setting_widgets[k] = cb
                    hinweis(right_frame, k)
                else:
                    ent = tk.Entry(right_frame)
                    ent.insert(0, str(v))
                    ent.pack(side=tk.TOP, anchor="w")
                    self.setting_widgets[k] = ent
                    hinweis(right_frame, k)

            tk.Button(parent, text="💾 Save", command=self.speichere_vars, bg="lightgreen", font=("Helvetica", 9)).grid(row=zeile, columnspan=2, pady=10)
            tk.Label(parent, text="Enter = save", fg="gray", bg="white", font=("Helvetica", 8)).grid(row=zeile + 1, columnspan=2)

            # Enter in einem der Felder speichert
            for w in self.setting_widgets.values():
                if isinstance(w, tk.Widget):
                    w.bind("<Return>", lambda e: self.speichere_vars())
                    w.bind("<KP_Enter>", lambda e: self.speichere_vars())

        create_accordion_section("General Settings", build_general)
        
        def build_activities(parent):
            self.baue_listen_manager(parent, cm.DATEI_AKT_LISTE, is_activities=True)
        create_accordion_section("Activities Manager", build_activities)
        
        def build_templates(parent):
            self.baue_listen_manager(parent, cm.DATEI_VORLAGEN)
        create_accordion_section("Templates Manager", build_templates)
        
        def build_subjects(parent):
            self.baue_listen_manager(parent, cm.DATEI_FAECHER)
        create_accordion_section("Subjects Manager", build_subjects)
        
        def build_events(parent):
            self.baue_listen_manager(parent, cm.DATEI_EVENTS)
        create_accordion_section("Events Manager", build_events)

        create_accordion_section("Todo Tags", self.baue_todo_tags_settings)

    def speichere_vars(self):
        neue_einstellungen = dict(self.einstellungen)
        modus_nach_text = {text: modus for modus, text in PAUSEN_ALARM_MODI.items()}
        for k, widget in self.setting_widgets.items():
            val = widget["wert"] if isinstance(widget, dict) else widget.get()
            try:
                if k == "pausen_alarm":
                    neue_einstellungen[k] = modus_nach_text[val]
                    continue
                if k == "pausen_alarm_farbe":
                    if not self._ist_farbe(val):
                        raise ValueError
                    neue_einstellungen[k] = val
                    continue
                old_val = self.einstellungen[k]
                if isinstance(old_val, bool):
                    neue_einstellungen[k] = (val.lower() == 'true')
                else:
                    neue_einstellungen[k] = type(old_val)(val)
            except Exception:
                messagebox.showerror("Error", f"Error at {k}. Please enter a valid value.")
                return
        self.einstellungen = neue_einstellungen
        cm.speichere_einstellungen(self.einstellungen)
        if hasattr(self, "var_pause_min"):
            self.var_pause_min.set(str(self.einstellungen["lern_erinnerung_minuten"]))

        # Taskleisten-Icon sofort an die neue Einstellung anpassen
        self._setze_alarm_farbe(self.einstellungen["pausen_alarm_farbe"])
        if self.blinkt:
            self.stoppe_pausen_alarm()
            self.starte_pausen_alarm()

        messagebox.showinfo("Success", "Settings saved successfully!")

    def baue_listen_manager(self, tab, dateiname, is_activities=False):
        lb = tk.Listbox(tab, height=6, selectmode=tk.EXTENDED); lb.pack(fill=tk.BOTH, expand=True, pady=5)
        for w in utils.lese_textdatei(dateiname): lb.insert(tk.END, w)
        ent = tk.Entry(tab); ent.pack(fill=tk.X, pady=2)
        
        def add(event=None):
            val = ent.get().strip()
            if val: 
                lb.insert(tk.END, val)
                utils.schreibe_textdatei(dateiname, lb.get(0, tk.END))
                ent.delete(0, tk.END)

        ent.bind("<Return>", add)
        ent.bind("<KP_Enter>", add)
                
        def delete_items():
            selection = lb.curselection()
            for i in reversed(selection):
                item_text = lb.get(i)
                if is_activities and item_text in GESCHUETZTE_AKTIVITAETEN:
                    messagebox.showwarning("Warning", f"'{item_text}' is a core category and cannot be deleted.")
                    continue
                lb.delete(i)
            utils.schreibe_textdatei(dateiname, lb.get(0, tk.END))
            
        btn_frame = tk.Frame(tab, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)
        tk.Button(btn_frame, text="Add", command=add, width=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="Delete", fg="red", command=delete_items, width=10).pack(side=tk.LEFT, padx=2)

    def _bind_mousewheel(self, widget, canvas):
        def _on_mousewheel(event):
            if hasattr(event, 'delta') and event.delta:
                amount = int(-1 * (event.delta / 120)) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
                canvas.yview_scroll(amount, "units")
            elif hasattr(event, 'num'):
                if event.num == 4:
                    canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    canvas.yview_scroll(1, "units")
        
        widget.bind("<MouseWheel>", _on_mousewheel, add="+")
        widget.bind("<Button-4>", _on_mousewheel, add="+")
        widget.bind("<Button-5>", _on_mousewheel, add="+")
        
        for child in widget.winfo_children():
            self._bind_mousewheel(child, canvas)

    def erstelle_analysis_ui(self):
        top_header = tk.Frame(self.analysis_frame)
        top_header.pack(fill=tk.X, pady=(0, 2))
        
        tk.Button(top_header, text="⬅ Back", command=lambda: self.zeige_frame(self.home_frame), width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(top_header, text="Session Analytics & History", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        
        filter_frame = tk.LabelFrame(self.analysis_frame, text=" Date Range Filter ", font=("Helvetica", 9, "bold"), padx=5, pady=5)
        filter_frame.pack(fill=tk.X, pady=5)
        
        row1 = tk.Frame(filter_frame)
        row1.pack(fill=tk.X, pady=2)
        
        tk.Label(row1, text="From (YYYY-MM-DD):", font=("Helvetica", 9)).pack(side=tk.LEFT, padx=2)
        self.ent_start_date = tk.Entry(row1, width=11, font=("Helvetica", 9))
        self.ent_start_date.pack(side=tk.LEFT, padx=2)
        
        tk.Label(row1, text="To:", font=("Helvetica", 9)).pack(side=tk.LEFT, padx=2)
        self.ent_end_date = tk.Entry(row1, width=11, font=("Helvetica", 9))
        self.ent_end_date.pack(side=tk.LEFT, padx=2)
        
        tk.Button(row1, text="Filter", command=self.aktualisiere_analysen_anzeige, width=7, font=("Helvetica", 9), bg="lightblue").pack(side=tk.LEFT, padx=5)
        tk.Button(row1, text="Reset", command=self.reset_date_filter, width=7, font=("Helvetica", 9)).pack(side=tk.LEFT, padx=2)
        for ent in (self.ent_start_date, self.ent_end_date):
            ent.bind("<Return>", lambda e: self.aktualisiere_analysen_anzeige())
            ent.bind("<KP_Enter>", lambda e: self.aktualisiere_analysen_anzeige())
        
        row2 = tk.Frame(filter_frame)
        row2.pack(fill=tk.X, pady=(4, 2))
        
        tk.Label(row2, text="Presets:", font=("Helvetica", 9, "italic")).pack(side=tk.LEFT, padx=2)
        tk.Button(row2, text="Today", command=self.set_preset_today, font=("Helvetica", 8), width=8).pack(side=tk.LEFT, padx=2)
        tk.Button(row2, text="Last Week", command=self.set_preset_last_week, font=("Helvetica", 8), width=9).pack(side=tk.LEFT, padx=2)
        tk.Button(row2, text="Last Month", command=self.set_preset_last_month, font=("Helvetica", 8), width=9).pack(side=tk.LEFT, padx=2)

        analysis_nb = ttk.Notebook(self.analysis_frame)
        analysis_nb.pack(expand=True, fill=tk.BOTH, pady=5)
        
        tab_history = tk.Frame(analysis_nb)
        tab_charts_outer = tk.Frame(analysis_nb)
        
        analysis_nb.add(tab_history, text="Summary & History")
        tab_faecher = tk.Frame(analysis_nb)
        analysis_nb.add(tab_faecher, text="Subjects")
        self.erstelle_faecher_tab(tab_faecher)
        analysis_nb.add(tab_charts_outer, text="Performance Charts")
        tab_monat = tk.Frame(analysis_nb)
        analysis_nb.add(tab_monat, text="Monthly Trend")
        self.erstelle_monats_tab(tab_monat)
        
        stats_frame = tk.LabelFrame(tab_history, text=" Productivity Overview ", font=("Helvetica", 10, "bold"), padx=10, pady=10)
        stats_frame.pack(fill=tk.X, pady=5)
        
        self.lbl_total_time = tk.Label(stats_frame, text="Total Productive Time: 0.0 mins (0.0 hrs) | Avg Score: 0.0", font=("Helvetica", 9))
        self.lbl_total_time.pack(anchor="w", pady=1)
        
        self.lbl_break_lunch = tk.Label(stats_frame, text="Total Break: 0.0 mins | Avg Break: 0.0 mins | Avg Lunch: 0.0 mins", font=("Helvetica", 9))
        self.lbl_break_lunch.pack(anchor="w", pady=1)
        
        subject_row = tk.Frame(stats_frame)
        subject_row.pack(fill=tk.X, pady=5)
        tk.Label(subject_row, text="Subject:", font=("Helvetica", 9)).pack(side=tk.LEFT, padx=(0, 5))
        
        self.cbox_subject_stats = ttk.Combobox(subject_row, state="readonly", width=18, font=("Helvetica", 9))
        self.cbox_subject_stats.pack(side=tk.LEFT, padx=(0, 10))
        self.cbox_subject_stats.bind("<<ComboboxSelected>>", self.on_subject_selected)
        
        self.lbl_subject_pct = tk.Label(subject_row, text="Share: 0.0%", font=("Helvetica", 9))
        self.lbl_subject_pct.pack(side=tk.LEFT, padx=5)
        
        self.lbl_subject_time = tk.Label(stats_frame, text="Subject Time: 0.0 mins (0.00 hrs) | Subject Avg Score: 0.0", font=("Helvetica", 9))
        self.lbl_subject_time.pack(anchor="w", pady=(2, 0))
        
        text_container = tk.Frame(tab_history)
        text_container.pack(expand=True, fill=tk.BOTH, pady=5)
        scrollbar = tk.Scrollbar(text_container)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_analysis = tk.Text(text_container, wrap=tk.WORD, yscrollcommand=scrollbar.set, font=("Courier", 9), bg="#f9f9f9")
        self.txt_analysis.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)
        scrollbar.config(command=self.txt_analysis.yview)
        
        chart_controls_frame = tk.Frame(tab_charts_outer, bg="#eef2f5", padx=8, pady=6)
        chart_controls_frame.pack(side=tk.TOP, fill=tk.X)
        
        tk.Label(chart_controls_frame, text="Weekday Filter (Plots 1 & 2):", font=("Helvetica", 9, "bold"), bg="#eef2f5").pack(side=tk.LEFT, padx=5)
        self.cbox_plot1_filter = ttk.Combobox(
            chart_controls_frame, 
            values=["All Days", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            state="readonly",
            width=15,
            font=("Helvetica", 9)
        )
        self.cbox_plot1_filter.pack(side=tk.LEFT, padx=5)
        self.cbox_plot1_filter.current(0)
        self.cbox_plot1_filter.bind("<<ComboboxSelected>>", lambda e: self.aktualisiere_analysen_anzeige())

        canvas_charts_wrapper = tk.Frame(tab_charts_outer)
        canvas_charts_wrapper.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.canvas_charts = tk.Canvas(canvas_charts_wrapper, highlightthickness=0)
        scrollbar_charts = tk.Scrollbar(canvas_charts_wrapper, orient="vertical", command=self.canvas_charts.yview)
        
        self.chart_container = tk.Frame(self.canvas_charts)
        self.chart_container.bind(
            "<Configure>",
            lambda e: self.canvas_charts.configure(scrollregion=self.canvas_charts.bbox("all"))
        )
        
        self.canvas_charts.create_window((0, 0), window=self.chart_container, anchor="nw")
        self.canvas_charts.configure(yscrollcommand=scrollbar_charts.set)
        
        self.canvas_charts.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_charts.pack(side=tk.RIGHT, fill=tk.Y)
        
        self._bind_mousewheel(tab_charts_outer, self.canvas_charts)
        
        btn_frame = tk.Frame(self.analysis_frame)
        btn_frame.pack(pady=2)
        tk.Button(btn_frame, text="🔄 Refresh", command=self.aktualisiere_analysen_anzeige, width=15, bg="lightyellow").pack()

    # ---------- Lernzeit pro Fach ----------

    def erstelle_faecher_tab(self, tab):
        self.lbl_faecher_info = tk.Label(tab, text="", font=("Helvetica", 9), fg="#555", anchor="w", justify="left")
        self.lbl_faecher_info.pack(fill=tk.X, padx=8, pady=(6, 2))

        tabelle_rahmen = tk.Frame(tab)
        tabelle_rahmen.pack(fill=tk.X, padx=8, pady=2)
        spalten = ("fach", "zeit", "anteil", "score")
        self.tree_faecher = ttk.Treeview(tabelle_rahmen, columns=spalten, show="headings", height=6)
        for sp, titel, breite, ausr in [("fach", "Subject", 190, "w"), ("zeit", "Time", 90, "e"),
                                        ("anteil", "Share", 70, "e"), ("score", "Avg score", 80, "e")]:
            self.tree_faecher.heading(sp, text=titel)
            self.tree_faecher.column(sp, width=breite, anchor=ausr, stretch=(sp == "fach"))
        sb = tk.Scrollbar(tabelle_rahmen, orient="vertical", command=self.tree_faecher.yview)
        self.tree_faecher.configure(yscrollcommand=sb.set)
        self.tree_faecher.pack(side=tk.LEFT, fill=tk.X, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.faecher_chart_rahmen = tk.Frame(tab)
        self.faecher_chart_rahmen.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 0))

    @staticmethod
    def _formatiere_dauer(minuten):
        minuten = int(round(minuten))
        return f"{minuten // 60} h {minuten % 60:02d} min" if minuten >= 60 else f"{minuten} min"

    def aktualisiere_faecher_tab(self, subject_details, total_prod):
        if not hasattr(self, "tree_faecher"):
            return
        self.tree_faecher.delete(*self.tree_faecher.get_children())
        sortiert = sorted(subject_details.items(), key=lambda kv: kv[1]["total_mins"], reverse=True)
        for fach, d in sortiert:
            score = f"{d['avg_score']:.1f}" if d["avg_score"] else "–"
            self.tree_faecher.insert("", tk.END, values=(fach, self._formatiere_dauer(d["total_mins"]),
                                                         f"{d['pct']:.0f} %", score))
        if sortiert:
            self.lbl_faecher_info.config(text=f"Focus time in this period: {self._formatiere_dauer(total_prod)} "
                                              f"across {len(sortiert)} subject(s).")
        else:
            self.lbl_faecher_info.config(text="No focus time with a subject in this period yet.\n"
                                              "Pick a subject when you save a Productivity phase.")

        for w in self.faecher_chart_rahmen.winfo_children():
            w.destroy()
        if sortiert:
            fig = analytics.generate_subject_chart(subject_details)
            canvas_fig = FigureCanvasTkAgg(fig, master=self.faecher_chart_rahmen)
            canvas_fig.draw()
            canvas_fig.get_tk_widget().pack(expand=True, fill=tk.BOTH)

    def set_preset_today(self):
        today_str = datetime.now().strftime("%Y-%m-%d")
        self.ent_start_date.delete(0, tk.END)
        self.ent_start_date.insert(0, today_str)
        self.ent_end_date.delete(0, tk.END)
        self.ent_end_date.insert(0, today_str)
        self.aktualisiere_analysen_anzeige()

    def set_preset_last_week(self):
        end_date = datetime.now()
        start_date = end_date - timedelta(days=7)
        self.ent_start_date.delete(0, tk.END)
        self.ent_start_date.insert(0, start_date.strftime("%Y-%m-%d"))
        self.ent_end_date.delete(0, tk.END)
        self.ent_end_date.insert(0, end_date.strftime("%Y-%m-%d"))
        self.aktualisiere_analysen_anzeige()

    def set_preset_last_month(self):
        end_date = datetime.now()
        start_date = end_date - timedelta(days=30)
        self.ent_start_date.delete(0, tk.END)
        self.ent_start_date.insert(0, start_date.strftime("%Y-%m-%d"))
        self.ent_end_date.delete(0, tk.END)
        self.ent_end_date.insert(0, end_date.strftime("%Y-%m-%d"))
        self.aktualisiere_analysen_anzeige()

    def reset_date_filter(self):
        self.ent_start_date.delete(0, tk.END)
        self.ent_end_date.delete(0, tk.END)
        self.aktualisiere_analysen_anzeige()

    def on_subject_selected(self, event=None):
        selected_subj = self.cbox_subject_stats.get()
        if selected_subj and selected_subj in self.current_subject_details:
            details = self.current_subject_details[selected_subj]
            mins = details["total_mins"]
            hrs = mins / 60
            pct = details["pct"]
            avg_sc = details["avg_score"]
            
            self.lbl_subject_pct.config(text=f"Share: {pct:.1f}%")
            self.lbl_subject_time.config(text=f"Subject Time: {mins:.1f} mins ({hrs:.2f} hrs) | Subject Avg Score: {avg_sc:.1f}")
        else:
            self.lbl_subject_pct.config(text="Share: 0.0%")
            self.lbl_subject_time.config(text="Subject Time: 0.0 mins (0.00 hrs) | Subject Avg Score: 0.0")

    def aktualisiere_analysen_anzeige(self):
        start_d = self.ent_start_date.get().strip()
        end_d = self.ent_end_date.get().strip()
        plot1_f = self.cbox_plot1_filter.get().strip() or "All Days"
        
        total_prod, total_break, avg_break, avg_lunch, subject_details, avg_score, report_text = analytics.analysiere_daten(
            cm.DATEI_KOMMENTARE, cm.DATEI_AKTIVITAETEN, SCORE_MAX, start_d, end_d
        )
        
        self.current_subject_details = subject_details
        
        hours = total_prod / 60
        self.lbl_total_time.config(text=f"Total Productive Time: {total_prod:.1f} mins ({hours:.2f} hrs) | Avg Score: {avg_score:.1f}")
        self.lbl_break_lunch.config(text=f"Total Break: {total_break:.1f} mins | Avg Break: {avg_break:.1f} mins | Avg Lunch: {avg_lunch:.1f} mins")
        
        subject_names = list(subject_details.keys())
        self.cbox_subject_stats['values'] = subject_names
        
        if subject_names:
            current_selection = self.cbox_subject_stats.get()
            if current_selection not in subject_names:
                self.cbox_subject_stats.current(0)
        else:
            self.cbox_subject_stats.set('')
            
        self.on_subject_selected()
        self.aktualisiere_faecher_tab(subject_details, total_prod)
            
        self.txt_analysis.config(state=tk.NORMAL)
        self.txt_analysis.delete("1.0", tk.END)
        self.txt_analysis.insert(tk.END, report_text)
        self.txt_analysis.config(state=tk.DISABLED)

        for widget in self.chart_container.winfo_children():
            widget.destroy()
            
        fig = analytics.generate_charts(cm.DATEI_KOMMENTARE, cm.DATEI_AKTIVITAETEN, start_d, end_d, plot1_f)
        canvas_fig = FigureCanvasTkAgg(fig, master=self.chart_container)
        canvas_fig.draw()
        canvas_fig_widget = canvas_fig.get_tk_widget()
        canvas_fig_widget.pack(expand=True, fill=tk.BOTH, padx=10, pady=10)
        
        self._bind_mousewheel(self.chart_container, self.canvas_charts)

        self.aktualisiere_monats_chart()

    # ---------- Monatsverlauf (Konzentration über einen Monat) ----------

    MONATS_MODI = ["Last 30 days (until today)", "30 days from start date", "Calendar month"]

    def erstelle_monats_tab(self, tab):
        steuer = tk.Frame(tab, bg="#eef2f5", padx=8, pady=6)
        steuer.pack(side=tk.TOP, fill=tk.X)

        tk.Label(steuer, text="Period:", font=("Helvetica", 9, "bold"), bg="#eef2f5").pack(side=tk.LEFT, padx=(0, 5))
        self.cbox_monats_modus = ttk.Combobox(steuer, values=self.MONATS_MODI, state="readonly", width=24, font=("Helvetica", 9))
        self.cbox_monats_modus.current(0)
        self.cbox_monats_modus.pack(side=tk.LEFT)
        self.cbox_monats_modus.bind("<<ComboboxSelected>>", lambda e: self._monats_modus_geaendert())

        heute = datetime.now().date()
        # Startdatum (für "30 days from start date")
        self.monat_start_rahmen = tk.Frame(steuer, bg="#eef2f5")
        self.ent_monat_start = tk.Entry(self.monat_start_rahmen, width=11, font=("Helvetica", 9))
        self.ent_monat_start.insert(0, (heute - timedelta(days=29)).strftime("%Y-%m-%d"))
        self.ent_monat_start.pack(side=tk.LEFT, padx=(8, 2))
        self.ent_monat_start.bind("<Return>", lambda e: self.aktualisiere_monats_chart())
        self.ent_monat_start.bind("<KP_Enter>", lambda e: self.aktualisiere_monats_chart())
        btn_kal = tk.Button(self.monat_start_rahmen, text="📅", font=("Helvetica", 9))
        btn_kal.config(command=lambda: self._monat_kalender(btn_kal))
        btn_kal.pack(side=tk.LEFT)

        # Fester Kalendermonat
        from todo_ui import MONATE
        self.monat_kal_rahmen = tk.Frame(steuer, bg="#eef2f5")
        self.cbox_monat_name = ttk.Combobox(self.monat_kal_rahmen, values=MONATE, state="readonly", width=10, font=("Helvetica", 9))
        self.cbox_monat_name.current(heute.month - 1)
        self.cbox_monat_name.pack(side=tk.LEFT, padx=(8, 2))
        self.cbox_monat_jahr = ttk.Combobox(self.monat_kal_rahmen, values=[str(j) for j in range(heute.year - 5, heute.year + 1)],
                                            state="readonly", width=6, font=("Helvetica", 9))
        self.cbox_monat_jahr.set(str(heute.year))
        self.cbox_monat_jahr.pack(side=tk.LEFT)
        for cb in (self.cbox_monat_name, self.cbox_monat_jahr):
            cb.bind("<<ComboboxSelected>>", lambda e: self.aktualisiere_monats_chart())

        self.monats_chart_rahmen = tk.Frame(tab)
        self.monats_chart_rahmen.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    def _monats_modus_geaendert(self):
        modus = self.cbox_monats_modus.current()
        self.monat_start_rahmen.pack_forget()
        self.monat_kal_rahmen.pack_forget()
        if modus == 1:
            self.monat_start_rahmen.pack(side=tk.LEFT)
        elif modus == 2:
            self.monat_kal_rahmen.pack(side=tk.LEFT)
        self.aktualisiere_monats_chart()

    def _monat_kalender(self, knopf):
        try:
            aktuell = datetime.strptime(self.ent_monat_start.get().strip(), "%Y-%m-%d").date()
        except ValueError:
            aktuell = None

        def setzen(d):
            self.ent_monat_start.delete(0, tk.END)
            self.ent_monat_start.insert(0, d.strftime("%Y-%m-%d"))
            self.aktualisiere_monats_chart()

        kal = Kalender(self.root, knopf, aktuell, setzen)
        # Der Kalender gibt beim Schließen den Fokus an sein Elternfenster zurück (inkl. grab).
        # Hier ist das das Hauptfenster, das soll nicht gesperrt bleiben.
        kal.bind("<Destroy>", lambda e: self.root.after(10, self.root.grab_release), add="+")

    def _monats_zeitraum(self):
        """(start, ende, titel) passend zur Auswahl im Monats-Tab."""
        import calendar
        heute = datetime.now().date()
        modus = self.cbox_monats_modus.current()
        if modus == 1:
            try:
                start = datetime.strptime(self.ent_monat_start.get().strip(), "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Monthly Trend", "Start date not recognised. Use e.g. 2026-11-15")
                start = heute - timedelta(days=29)
            ende = start + timedelta(days=29)
            return start, ende, f"from {start:%d.%m.%Y}"
        if modus == 2:
            monat = self.cbox_monat_name.current() + 1
            jahr = int(self.cbox_monat_jahr.get())
            start = datetime(jahr, monat, 1).date()
            ende = datetime(jahr, monat, calendar.monthrange(jahr, monat)[1]).date()
            return start, ende, f"{self.cbox_monat_name.get()} {jahr}"
        return heute - timedelta(days=29), heute, "last 30 days"

    def aktualisiere_monats_chart(self):
        if not hasattr(self, "monats_chart_rahmen"):
            return
        for w in self.monats_chart_rahmen.winfo_children():
            w.destroy()
        start, ende, titel = self._monats_zeitraum()
        fig = analytics.generate_monthly_chart(cm.DATEI_KOMMENTARE, cm.DATEI_AKTIVITAETEN, start, ende, titel)
        canvas_fig = FigureCanvasTkAgg(fig, master=self.monats_chart_rahmen)
        canvas_fig.draw()
        canvas_fig.get_tk_widget().pack(expand=True, fill=tk.BOTH, padx=10, pady=10)


    def erstelle_kommentar_ui(self):
        for w in self.kommentar_frame.winfo_children(): w.destroy()
        
        top_header = tk.Frame(self.kommentar_frame)
        top_header.pack(fill=tk.X, pady=(0, 20))
        
        tk.Button(top_header, text="⬅ Back", command=lambda: self.zeige_frame(self.home_frame), width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(top_header, text="New Session", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        
        tk.Label(self.kommentar_frame, text="Choose or enter session comment:", font=("Helvetica", 10)).pack(pady=5)
        self.entry_kommentar = ttk.Combobox(self.kommentar_frame, font=("Helvetica", 12), width=30)
        self.entry_kommentar.pack(pady=10)
        self.entry_kommentar.bind("<Return>", lambda e: self.starte_session())
        self.entry_kommentar.bind("<KP_Enter>", lambda e: self.starte_session())
        tk.Button(self.kommentar_frame, text="🚀 Start", font=("Helvetica", 12), bg="lightgreen", width=15, height=2, command=self.starte_session).pack(pady=20)

    def starte_session(self):
        kommentar = self.entry_kommentar.get().strip() or "No comment"
        if kommentar and kommentar != "No comment":
            vorhandene_vorlagen = utils.lese_textdatei(cm.DATEI_VORLAGEN)
            if kommentar not in vorhandene_vorlagen:
                vorhandene_vorlagen.append(kommentar)
                utils.schreibe_textdatei(cm.DATEI_VORLAGEN, vorhandene_vorlagen)

        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        with open(cm.DATEI_KOMMENTARE, "a", newline="", encoding="utf-8") as f: csv.writer(f).writerow([self.session_id, datetime.now().strftime("%Y-%m-%d"), kommentar])
        self.erstelle_haupt_ui()
        self.zeige_frame(self.haupt_frame)

    def erstelle_haupt_ui(self):
        for w in self.haupt_frame.winfo_children(): w.destroy()
        
        # Bei wenig Bildschirmhöhe kompakter, damit mehr Platz für die Todo-Liste bleibt
        self.root.update_idletasks()
        kompakt = self.root.winfo_height() < 780

        top_header = tk.Frame(self.haupt_frame)
        top_header.pack(fill=tk.X, pady=(0, 4 if kompakt else 10))
        
        tk.Button(top_header, text="⬅ Back", command=self.session_beenden, width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(top_header, text="Active Session", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        
        self.lbl_status = tk.Label(self.haupt_frame, text="...", font=("Helvetica", 12)); self.lbl_status.pack(pady=0 if kompakt else 5)
        self.lbl_timer = tk.Label(self.haupt_frame, text="00:00", font=("Helvetica", 36 if kompakt else 48, "bold")); self.lbl_timer.pack(pady=0 if kompakt else 5)
        self.lbl_msg = tk.Label(self.haupt_frame, text="", fg="red"); self.lbl_msg.pack(pady=0 if kompakt else 2)
        
        # Pausenerinnerung direkt in der Session ändern
        pause_zeile = tk.Frame(self.haupt_frame); pause_zeile.pack(pady=(0, 2))
        tk.Label(pause_zeile, text="⏰ Break reminder after", font=("Helvetica", 9), fg="#555").pack(side=tk.LEFT)
        self.var_pause_min = tk.StringVar(value=str(self.einstellungen["lern_erinnerung_minuten"]))
        spin = tk.Spinbox(pause_zeile, from_=PAUSE_MIN_MINUTEN, to=PAUSE_MAX_MINUTEN, increment=5, width=4,
                          textvariable=self.var_pause_min, font=("Helvetica", 9), justify="center",
                          command=self.pausen_timer_geaendert)
        spin.pack(side=tk.LEFT, padx=4)
        for taste in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            spin.bind(taste, lambda e: self.pausen_timer_geaendert())
        tk.Label(pause_zeile, text="min", font=("Helvetica", 9), fg="#555").pack(side=tk.LEFT)
        self.lbl_pause_rest = tk.Label(pause_zeile, text="", font=("Helvetica", 8), fg="gray")
        self.lbl_pause_rest.pack(side=tk.LEFT, padx=(6, 0))

        bf = tk.Frame(self.haupt_frame); bf.pack(pady=2 if kompakt else 10)
        self.buttons = {}
        for i, akt in enumerate(utils.lese_textdatei(cm.DATEI_AKT_LISTE)):
            btn = tk.Button(bf, text=akt, width=12, height=1 if kompakt else 2, command=lambda a=akt: self.wechsle_akt(a))
            btn.grid(row=i//2, column=i%2, padx=5, pady=3 if kompakt else 5); self.buttons[akt] = btn

        event_frame = tk.Frame(self.haupt_frame, bd=1, relief=tk.SOLID, padx=10, pady=6)
        event_frame.pack(pady=(6, 0), fill=tk.X)
        
        tk.Label(event_frame, text="Log Event:", font=("Helvetica", 10, "bold")).pack(anchor="w", pady=(0, 5))
        
        sub_event_frame = tk.Frame(event_frame)
        sub_event_frame.pack(fill=tk.X)
        
        self.cbox_events = ttk.Combobox(sub_event_frame, values=utils.lese_textdatei(cm.DATEI_EVENTS), width=18, font=("Helvetica", 10))
        self.cbox_events.pack(side=tk.LEFT, padx=(0, 5), expand=True, fill=tk.X)
        if self.cbox_events['values']:
            self.cbox_events.current(0)
            
        tk.Button(sub_event_frame, text="Log Event 📌", command=self.logge_event, font=("Helvetica", 10), bg="lightyellow").pack(side=tk.LEFT)
        self.cbox_events.bind("<Return>", lambda e: self.logge_event())
        self.cbox_events.bind("<KP_Enter>", lambda e: self.logge_event())

        # Todo-Liste zuletzt: füllt den restlichen Platz und scrollt bei Bedarf
        self.baue_session_todos(self.haupt_frame)

    def pausen_timer_geaendert(self):
        """Neue Minutenzahl für die Pausenerinnerung übernehmen (gilt sofort und wird gespeichert)."""
        try:
            neu = int(self.var_pause_min.get().strip())
        except ValueError:
            neu = None
        if neu is None or not (PAUSE_MIN_MINUTEN <= neu <= PAUSE_MAX_MINUTEN):
            self.var_pause_min.set(str(self.einstellungen["lern_erinnerung_minuten"]))
            return
        if neu == self.einstellungen["lern_erinnerung_minuten"]:
            return
        self.einstellungen["lern_erinnerung_minuten"] = neu
        cm.speichere_einstellungen(self.einstellungen)

        # Auch das Feld in den Einstellungen aktuell halten
        feld = getattr(self, "setting_widgets", {}).get("lern_erinnerung_minuten")
        if isinstance(feld, tk.Entry) and feld.winfo_exists():
            feld.delete(0, tk.END)
            feld.insert(0, str(neu))

        # Wurde schon erinnert und liegt die neue Zeit noch in der Zukunft: erneut erinnern
        if self.erinnerung_gesendet and self.timer_laeuft:
            vergangen = (time.time() - self.aktivitaet_startzeit) / 60
            if vergangen < neu:
                self.erinnerung_gesendet = False
                self.stoppe_pausen_alarm()
                if self.lbl_msg.cget("text").startswith("⏰"):
                    self.lbl_msg.config(text="")
        self._zeige_pausen_rest()

    def _zeige_pausen_rest(self):
        """Zeigt neben dem Pausen-Timer, wie lange es noch bis zur Erinnerung dauert."""
        lbl = getattr(self, "lbl_pause_rest", None)
        if not lbl or not lbl.winfo_exists():
            return
        if not (self.timer_laeuft and self.aktuelle_aktivitaet and "productivity" in self.aktuelle_aktivitaet.lower()):
            lbl.config(text="")
            return
        if not self.einstellungen.get("pausenbenachrichtigung", True):
            lbl.config(text="(notifications off)")
            return
        rest = self.einstellungen["lern_erinnerung_minuten"] * 60 - int(time.time() - self.aktivitaet_startzeit)
        lbl.config(text=f"(in {rest // 60}:{rest % 60:02d})" if rest > 0 else "")

    def logge_event(self):
        event_name = self.cbox_events.get().strip()
        if not event_name:
            messagebox.showwarning("Notice", "Please select an event.")
            return
            
        vorhandene_events = utils.lese_textdatei(cm.DATEI_EVENTS)
        if event_name not in vorhandene_events:
            vorhandene_events.append(event_name)
            utils.schreibe_textdatei(cm.DATEI_EVENTS, vorhandene_events)
            self.cbox_events['values'] = vorhandene_events

        zeitstempel = datetime.now().strftime("%H:%M:%S")
        datum = datetime.now().strftime("%Y-%m-%d")
        aktuelle_akt = self.aktuelle_aktivitaet if self.aktuelle_aktivitaet else "No activity"
        
        with open(cm.DATEI_EVENT_LOGS, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([self.session_id, aktuelle_akt, event_name, f"{datum} {zeitstempel}"])
            
        self.lbl_msg.config(text=f"✅ '{event_name}' logged ({zeitstempel})", fg="green")
        self.root.after(3000, lambda: self.lbl_msg.config(text="") if self.lbl_msg.cget("text").startswith("✅") else None)

    def wechsle_akt(self, neue_akt, todo_id=None):
        """Wechselt die Aktivität. Mit todo_id wird die Fokuszeit diesem Todo zugeordnet."""
        if neue_akt == self.aktuelle_aktivitaet and todo_id == self.aktives_todo_id: return
        if self.aktuelle_aktivitaet: self.speichere_aktuelle_akt()
        self.aktives_todo_id = todo_id

        self.lbl_msg.config(text="") 
        self.erinnerung_gesendet = False
        self.aktuelle_aktivitaet = neue_akt
        self.aktivitaet_startzeit = time.time()
        self.fenster_zeiten = {}
        todo_text = self._todo_text(todo_id)
        self.lbl_status.config(text=f"Current: {neue_akt}" + (f" · {todo_text}" if todo_text else ""))
        self.stoppe_pausen_alarm()
        
        if not self.timer_laeuft: 
            self.timer_laeuft = True
            self.aktualisiere_timer()

        # Todo-Anzeige zuletzt aktualisieren: ein Fehler dort darf das Tracking nie stoppen
        self._todos_geaendert()

    def abfrage_lern_details(self, info_text=None, fest_fach=None):
        top = tk.Toplevel(self.root)
        top.title("Session Summary")
        top.geometry("340x340" if info_text else "320x270")
        top.transient(self.root)
        top.lift()
        top.attributes("-topmost", True)
        top.after(500, lambda: top.attributes("-topmost", False) if top.winfo_exists() else None)
        top.focus_force()

        if info_text:
            tk.Label(top, text=info_text, wraplength=310, justify="left", fg="#1a5c8a").pack(pady=(10, 5), padx=10)
        
        tk.Label(top, text=f"Score (optional, from {SCORE_MIN} to {SCORE_MAX}):").pack(pady=5)
        ent_score = tk.Entry(top)
        ent_score.pack()
        
        fach_frame = tk.Frame(top)
        cbox_fach = None
        if fest_fach:
            # Bei Todo-Fokus ist das Subject das Todo
            tk.Label(top, text="Subject (Todo):").pack(pady=5)
            tk.Label(top, text=fest_fach, font=("Helvetica", 10, "bold"), wraplength=300).pack(pady=2)
        else:
            tk.Label(top, text="Subject (optional):").pack(pady=5)
            fach_frame.pack(pady=2)

            faecher_liste = utils.lese_textdatei(cm.DATEI_FAECHER)
            cbox_fach = ttk.Combobox(fach_frame, values=faecher_liste, width=20)
            cbox_fach.pack(side=tk.LEFT, padx=(0, 5))

            if self.letztes_fach:
                cbox_fach.set(self.letztes_fach)

            def clear_fach():
                cbox_fach.set("")

            tk.Button(fach_frame, text="❌ Clear", command=clear_fach, font=("Helvetica", 8), width=6).pack(side=tk.LEFT)
        
        result = {"score": "", "fach": fest_fach or ""}
        def save():
            sc = ent_score.get()
            if sc:
                try:
                    s_val = int(sc)
                    if not (SCORE_MIN <= s_val <= SCORE_MAX): raise ValueError
                    result["score"] = s_val
                except: 
                    messagebox.showerror("Error", f"Score must be an integer from {SCORE_MIN} to {SCORE_MAX}.")
                    return
            
            if fest_fach:
                top.destroy()
                return

            fach_eingabe = cbox_fach.get().strip()
            result["fach"] = fach_eingabe
            self.letztes_fach = fach_eingabe
            
            if fach_eingabe:
                vorhandene_faecher = utils.lese_textdatei(cm.DATEI_FAECHER)
                if fach_eingabe not in vorhandene_faecher:
                    vorhandene_faecher.append(fach_eingabe)
                    utils.schreibe_textdatei(cm.DATEI_FAECHER, vorhandene_faecher)
                    
            top.destroy()
            
        tk.Button(top, text="Save", command=save, width=15).pack(pady=(20, 2))
        tk.Label(top, text="Enter = save", fg="gray", font=("Helvetica", 8)).pack()
        enter_loest_aus(top, save)
        ent_score.focus_set()
        self.dialog_offen = True
        try:
            self.root.wait_window(top)
        finally:
            self.dialog_offen = False
        return result

    def speichere_aktuelle_akt(self, nachfragen=True):
        snap = self._erstelle_snapshot(time.time())
        self._schliesse_phase_ab(snap, nachfragen=nachfragen and self.timer_laeuft)

    def aktualisiere_timer(self):
        if not self.timer_laeuft: return
        try:
            gesamt_sek = int(time.time() - self.aktivitaet_startzeit)
            mins = gesamt_sek // 60
            secs = gesamt_sek % 60
            self.lbl_timer.config(text=f"{mins:02d}:{secs:02d}")
            
            if self.aktuelle_aktivitaet and "productivity" in self.aktuelle_aktivitaet.lower() and mins >= self.einstellungen["lern_erinnerung_minuten"] and not self.erinnerung_gesendet:
                if self.einstellungen.get("pausenbenachrichtigung", True):
                    self.lbl_msg.config(text="⏰ Time for a break!")
                    self.starte_pausen_alarm()
                    plattform.benachrichtigung("Flow Tracker", "Time for a break!")
                self.erinnerung_gesendet = True
            self._zeige_pausen_rest()
                
            if self.einstellungen.get("aktivitaetentracker", True) and not self.ist_gesperrt and plattform.IST_WINDOWS:
                p, t = utils.hole_aktives_fenster_info()
                self.fenster_zeiten[(p, t)] = self.fenster_zeiten.get((p, t), 0) + 1
        except Exception:
            pass
            
        self.root.after(1000, self.aktualisiere_timer)

    def session_beenden(self):
        if self.ausstehende_phase: self.verarbeite_gesperrte_phase()
        if self.aktuelle_aktivitaet: self.speichere_aktuelle_akt()
        self.aktuelle_aktivitaet = None
        self.aktives_todo_id = None
        self.timer_laeuft = False
        self.lbl_msg.config(text="")
        self.stoppe_pausen_alarm()
        self.zeige_frame(self.home_frame)

    def beim_schliessen(self):
        if self.ausstehende_phase:
            try:
                self.verarbeite_gesperrte_phase(nachfragen=not self.ist_gesperrt)
            except Exception as e:
                print(f"Fehler beim Speichern der gesperrten Phase: {e}")
        if self.aktuelle_aktivitaet:
            try:
                self.speichere_aktuelle_akt(nachfragen=not self.ist_gesperrt)
            except Exception as e:
                print(f"Fehler beim Speichern der Aktivität: {e}")
        self.timer_laeuft = False
        self.blinkt = False
        self.root.destroy()
