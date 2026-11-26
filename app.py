import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import time, csv, os
from datetime import datetime, timedelta
import config_manager as cm
import utils
import analytics
import updater

# Eye-Tracker ist optional: fehlt OpenCV, startet die App trotzdem.
try:
    import eye_tracker
    EYE_TRACKER_VERFUEGBAR = True
except Exception:
    eye_tracker = None
    EYE_TRACKER_VERFUEGBAR = False
import todo_manager as tm
from sperr_melder import SperrMelder
from todo_ui import TodoUIMixin

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

try:
    from plyer import notification
    PLYER_INSTALLIERT = True
except: 
    PLYER_INSTALLIERT = False

try:
    from pynput import keyboard, mouse
    PYNPUT_INSTALLIERT = True
except: 
    PYNPUT_INSTALLIERT = False

SCORE_MIN = 1
SCORE_MAX = 5
GESCHUETZTE_AKTIVITAETEN = ["Productivity", "Break", "Lunch"]
AKTUELLE_VERSION = updater.AKTUELLE_VERSION  # kommt aus version.py
GITHUB_REPO = updater.GITHUB_REPO

# Farben für das Taskleisten-Icon
ICON_FARBE_PRODUKTIV = "#1E6FD9"  # blau
ICON_FARBE_PAUSE = "#2EAA4A"      # grün
ICON_FARBE_ALARM = "#E02424"      # rot (Pausenerinnerung)
ICON_FARBE_NEUTRAL = "#7A7A7A"    # grau (keine Session / andere Aktivität)
PAUSEN_AKTIVITAETEN = ["break", "lunch"]

try:
    # Sorgt dafür, dass Windows die App in der Taskleiste als eigene App mit eigenem Icon zeigt
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FlowTracker.App")
except Exception:
    pass

class FlowTrackerApp(TodoUIMixin):
    def __init__(self, root):
        self.root = root
        self.root.title("Flow Tracker")
        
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
        if "tastatur_tracker" not in self.einstellungen:
            self.einstellungen["tastatur_tracker"] = False
        if "mousetracker" not in self.einstellungen:
            self.einstellungen["mousetracker"] = False
        if "eyetracker" not in self.einstellungen:
            self.einstellungen["eyetracker"] = False
        if "eyetracker_energysparmodus" not in self.einstellungen:
            self.einstellungen["eyetracker_energysparmodus"] = False
        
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
        
        self.kb_listener = None
        self.last_key_time = 0
        self.keystroke_count = 0
        self.typing_pauses = 0
        self.kb_intervals = []

        self.mouse_listener = None
        self.click_count = 0
        self.scroll_count = 0
        self.mouse_move_count = 0

        self.eye_manager = None
        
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
                                ("alarm", ICON_FARBE_ALARM), ("neutral", ICON_FARBE_NEUTRAL)]
        }
        self.blinkt = False
        self.blink_an = False
        self.aktualisiere_icon()
        
        # Startet den kontinuierlichen Hintergrund-Check für Bildschirmsperren
        self.ueberprufe_bildschirmsperre_loop()

    def _arbeitsbereich(self):
        """Freie Bildschirmfläche ohne Taskleiste: (links, oben, breite, hoehe)."""
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - 60

    def _pruefe_bildschirmsperre(self):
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
        """Kleines Protokoll (FlowTrackerData/sperr_log.txt), um Probleme mit der Sperr-Erkennung zu finden."""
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
            "keystroke_count": self.keystroke_count,
            "typing_pauses": self.typing_pauses,
            "kb_intervals": list(self.kb_intervals),
            "click_count": self.click_count,
            "scroll_count": self.scroll_count,
            "mouse_move_count": self.mouse_move_count,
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
        zeit_str = snap["endzeit"].strftime("%Y-%m-%d %H:%M:%S")

        with open(cm.DATEI_AKTIVITAETEN, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([self.session_id, akt, snap["endzeit"].strftime("%H:%M:%S"), snap["dauer"], score, fach])

        if self.einstellungen.get("aktivitaetentracker", True):
            with open(cm.DATEI_FENSTER, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for (p, t), s in snap["fenster_zeiten"].items():
                    writer.writerow([self.session_id, akt, p, t, s])

        if self.einstellungen.get("tastatur_tracker", False) and snap["keystroke_count"] > 0:
            iv = snap["kb_intervals"]
            avg_interval = sum(iv) / len(iv) if iv else 0
            tastatur_datei = os.path.join(cm.BASE_DIR, "tastatur_stats.csv")
            with open(tastatur_datei, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([self.session_id, akt, snap["keystroke_count"], snap["typing_pauses"], round(avg_interval, 3), zeit_str])

        if self.einstellungen.get("mousetracker", False) and (snap["click_count"] > 0 or snap["scroll_count"] > 0 or snap["mouse_move_count"] > 0):
            maus_datei = os.path.join(cm.BASE_DIR, "maus_stats.csv")
            with open(maus_datei, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([self.session_id, akt, snap["click_count"], snap["scroll_count"], snap["mouse_move_count"], zeit_str])

    def _setze_zaehler_zurueck(self):
        self.fenster_zeiten = {}
        self.keystroke_count = 0
        self.typing_pauses = 0
        self.kb_intervals = []
        self.click_count = 0
        self.scroll_count = 0
        self.mouse_move_count = 0

    def bei_sperre(self, sperrzeit=None):
        """Laptop wurde gesperrt: aktuelle Phase einfrieren und automatisch auf Break wechseln."""
        self.ist_gesperrt = True
        self.lock_zeitpunkt = sperrzeit or time.time()
        self.stoppe_keyboard_listener()
        self.stoppe_mouse_listener()
        self.stoppe_eye_tracker()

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

        if self.timer_laeuft and self.aktuelle_aktivitaet:
            self.starte_keyboard_listener()
            self.starte_mouse_listener()
            self.starte_eye_tracker()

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

    def starte_pausen_alarm(self):
        """Icon blinkt rot, bis die Aktivität gewechselt wird."""
        if self.blinkt:
            return
        self.blinkt = True
        self.blink_an = False
        self._blink_schritt()

    def _blink_schritt(self):
        if not self.blinkt:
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

        import webbrowser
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
                "aktivitaetentracker": "Window Activity",
                "tastatur_tracker": "Keyboard Activity Tracker",
                "mousetracker": "Mouse Activity Tracker",
                "eyetracker": "Webcam Eye Tracker",
                "eyetracker_energysparmodus": "Eye Tracker Energy Saving Mode"
            }
            for i, (k, v) in enumerate(self.einstellungen.items()):
                display_name = setting_labels.get(k, k.replace("_", " ").title())
                tk.Label(parent, text=display_name+":", bg="white", font=("Helvetica", 9)).grid(row=i, column=0, sticky="nw", padx=5, pady=5)
                
                right_frame = tk.Frame(parent, bg="white")
                right_frame.grid(row=i, column=1, sticky="w", padx=5, pady=5)
                
                if isinstance(v, bool):
                    cb = ttk.Combobox(right_frame, values=["True", "False"], state="readonly", width=12)
                    cb.set(str(v))
                    cb.pack(side=tk.TOP, anchor="w")
                    self.setting_widgets[k] = cb
                    if k == "aktivitaetentracker":
                        tk.Label(right_frame, text="Tracks active windows & application titles", font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))
                    elif k == "tastatur_tracker":
                        tk.Label(right_frame, text="Measures typing speed & pauses (No keylogging)", font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))
                    elif k == "mousetracker":
                        tk.Label(right_frame, text="Measures clicks, scrolls & filtered movement", font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))
                    elif k == "eyetracker":
                        tk.Label(right_frame, text="Local webcam gaze & blink estimation (Offline)", font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))
                    elif k == "eyetracker_energysparmodus":
                        tk.Label(right_frame, text="Reduces to 2 FPS, skips blink tracking", font=("Helvetica", 8), fg="gray", bg="white").pack(side=tk.TOP, anchor="w", pady=(2, 0))
                else:
                    ent = tk.Entry(right_frame)
                    ent.insert(0, str(v))
                    ent.pack(side=tk.TOP, anchor="w")
                    self.setting_widgets[k] = ent
                    
            tk.Button(parent, text="💾 Save", command=self.speichere_vars, bg="lightgreen", font=("Helvetica", 9)).grid(row=len(self.einstellungen), columnspan=2, pady=10)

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
        neue_einstellungen = {}
        for k, widget in self.setting_widgets.items():
            val = widget.get()
            try:
                old_val = self.einstellungen[k]
                if isinstance(old_val, bool):
                    neue_einstellungen[k] = (val.lower() == 'true')
                else:
                    neue_einstellungen[k] = type(old_val)(val)
            except:
                messagebox.showerror("Error", f"Error at {k}. Please enter a valid value.")
                return
        self.einstellungen = neue_einstellungen
        cm.speichere_einstellungen(self.einstellungen)
        messagebox.showinfo("Success", "Settings saved successfully!")

    def baue_listen_manager(self, tab, dateiname, is_activities=False):
        lb = tk.Listbox(tab, height=6, selectmode=tk.EXTENDED); lb.pack(fill=tk.BOTH, expand=True, pady=5)
        for w in utils.lese_textdatei(dateiname): lb.insert(tk.END, w)
        ent = tk.Entry(tab); ent.pack(fill=tk.X, pady=2)
        
        def add(): 
            val = ent.get().strip()
            if val: 
                lb.insert(tk.END, val)
                utils.schreibe_textdatei(dateiname, lb.get(0, tk.END))
                ent.delete(0, tk.END)
                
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
        analysis_nb.add(tab_charts_outer, text="Performance Charts")
        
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

    def erstelle_kommentar_ui(self):
        for w in self.kommentar_frame.winfo_children(): w.destroy()
        
        top_header = tk.Frame(self.kommentar_frame)
        top_header.pack(fill=tk.X, pady=(0, 20))
        
        tk.Button(top_header, text="⬅ Back", command=lambda: self.zeige_frame(self.home_frame), width=8, font=("Helvetica", 9), bg="lightgray").pack(side=tk.LEFT)
        tk.Label(top_header, text="New Session", font=("Helvetica", 14, "bold")).pack(side=tk.LEFT, padx=10)
        
        tk.Label(self.kommentar_frame, text="Choose or enter session comment:", font=("Helvetica", 10)).pack(pady=5)
        self.entry_kommentar = ttk.Combobox(self.kommentar_frame, font=("Helvetica", 12), width=30)
        self.entry_kommentar.pack(pady=10)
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

        # Todo-Liste zuletzt: füllt den restlichen Platz und scrollt bei Bedarf
        self.baue_session_todos(self.haupt_frame)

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

    def starte_keyboard_listener(self):
        if not self.einstellungen.get("tastatur_tracker", False) or not PYNPUT_INSTALLIERT:
            return
        
        self.keystroke_count = 0
        self.typing_pauses = 0
        self.kb_intervals = []
        self.last_key_time = time.time()
        
        def on_press(key):
            now = time.time()
            diff = now - self.last_key_time
            self.keystroke_count += 1
            if diff > 2.5:
                self.typing_pauses += 1
            else:
                self.kb_intervals.append(diff)
            self.last_key_time = now

        try:
            self.kb_listener = keyboard.Listener(on_press=on_press)
            self.kb_listener.start()
        except Exception:
            pass

    def stoppe_keyboard_listener(self):
        if self.kb_listener:
            try:
                self.kb_listener.stop()
            except Exception:
                pass
            self.kb_listener = None

    def starte_mouse_listener(self):
        if not self.einstellungen.get("mousetracker", False) or not PYNPUT_INSTALLIERT:
            return
        
        self.click_count = 0
        self.scroll_count = 0
        self.mouse_move_count = 0
        self.last_mouse_x = 0
        self.last_mouse_y = 0
        
        def on_click(x, y, button, pressed):
            if pressed:
                self.click_count += 1
                
        def on_scroll(x, y, dx, dy):
            self.scroll_count += 1
            
        def on_move(x, y):
            distanz = abs(x - self.last_mouse_x) + abs(y - self.last_mouse_y)
            if distanz > 50:
                self.mouse_move_count += 1
                self.last_mouse_x = x
                self.last_mouse_y = y

        try:
            self.mouse_listener = mouse.Listener(on_click=on_click, on_scroll=on_scroll, on_move=on_move)
            self.mouse_listener.start()
        except Exception:
            pass

    def stoppe_mouse_listener(self):
        if self.mouse_listener:
            try:
                self.mouse_listener.stop()
            except Exception:
                pass
            self.mouse_listener = None

    def starte_eye_tracker(self):
        if not EYE_TRACKER_VERFUEGBAR or not self.einstellungen.get("eyetracker", False):
            return
        energy_mode = self.einstellungen.get("eyetracker_energysparmodus", False)
        self.eye_manager = eye_tracker.EyeTrackerManager(
            self.session_id, 
            self.aktuelle_aktivitaet or "No activity", 
            energy_saver=energy_mode, 
            output_dir=cm.BASE_DIR
        )
        self.eye_manager.start()

    def stoppe_eye_tracker(self):
        if self.eye_manager:
            self.eye_manager.stop()
            self.eye_manager = None

    def wechsle_akt(self, neue_akt, todo_id=None):
        """Wechselt die Aktivität. Mit todo_id wird die Fokuszeit diesem Todo zugeordnet."""
        if neue_akt == self.aktuelle_aktivitaet and todo_id == self.aktives_todo_id: return
        if self.aktuelle_aktivitaet: self.speichere_aktuelle_akt()
        self.aktives_todo_id = todo_id
        
        self.stoppe_keyboard_listener()
        self.stoppe_mouse_listener()
        self.stoppe_eye_tracker()
        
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
            
        self.starte_keyboard_listener()
        self.starte_mouse_listener()
        self.starte_eye_tracker()

        # Todo-Anzeige zuletzt aktualisieren: ein Fehler dort darf das Tracking nie stoppen
        self._todos_geaendert()

    def abfrage_lern_details(self, info_text=None, fest_fach=None):
        top = tk.Toplevel(self.root)
        top.title("Session Summary")
        top.geometry("340x320" if info_text else "320x250")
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
            
        tk.Button(top, text="Save", command=save, width=15).pack(pady=20)
        self.dialog_offen = True
        try:
            self.root.wait_window(top)
        finally:
            self.dialog_offen = False
        return result

    def speichere_aktuelle_akt(self, nachfragen=True):
        self.stoppe_keyboard_listener()
        self.stoppe_mouse_listener()
        self.stoppe_eye_tracker()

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
                    if PLYER_INSTALLIERT:
                        try:
                            notification.notify(title="Flow Tracker", message="Time for a break!", timeout=10)
                        except Exception:
                            pass
                self.erinnerung_gesendet = True
                
            if self.einstellungen.get("aktivitaetentracker", True) and not self.ist_gesperrt:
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
        self.stoppe_keyboard_listener()
        self.stoppe_mouse_listener()
        self.stoppe_eye_tracker()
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
        self.stoppe_keyboard_listener()
        self.stoppe_mouse_listener()
        self.stoppe_eye_tracker()
        self.timer_laeuft = False
        self.blinkt = False
        self.root.destroy()
