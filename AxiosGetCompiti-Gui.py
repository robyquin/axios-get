#!python
"""
AxiosGetCompiti GUI.

:Author: Roberto Quintiliani
:Copyright: Copyright (c) Roberto Quintiliani
:License: MIT

"""

import sys
import os
from pathlib import Path
import re
import webbrowser

import tkinter as tk
from tkinter import ttk, scrolledtext
from queue import Queue
import threading
import argparse

from moduli.logging_config import logging, log

from AxiosGetCompiti import run_axios_get_compiti
from moduli.gui.AxiosGetCompitiConfigurator import ApplicationGUIConfigurator


class GuiHandler(logging.Handler):
    """
    Inizializza GuiHandler.

    :param event_queue: Eventi del queue
    :type event_queue: Queue
    """

    def __init__(self, event_queue: Queue):
        super().__init__()
        self.event_queue = event_queue

    def emit(self, record: logging.LogRecord):
        """Emettitore di segnale.

        :param record: LogRecord
        :type record: logging.LogRecord
        """
        try:
            self.event_queue.put({
                "level": record.levelname,
                "message": self.format(record)
            })
        except Exception:
            self.handleError(record)


class ApplicationGUI:
    """
    Inizializza l'applicazione GUI.

    :param logger: Logger per i messaggi
    :type logger: logging.Logger
    :param run_function: Funzione da eseguire
    :type run_function: callable
    """

    def __init__(self, logger: logging.Logger, run_function: callable):
        self.logger = logger
        self.run_function = run_function

        # Coda per ricevere i messaggi
        self.event_queue = Queue()

        # Finestra grid 4x3
        self.root = tk.Tk()

        ttk.Style().theme_use("clam")
        self.root.title("Axios-get GUI")
        self.root.geometry("800x400")

        # Pulsante avvio
        self.start_button = ttk.Button(self.root, text="Avvia", command=self.start)
        self.start_button.grid(row=0, column=0, padx=10, pady=10)

        # Pulsante configuratore
        self.config_button = ttk.Button(self.root, text="Configurazione", command=self.avvia_configuratore)
        self.config_button.grid(row=1, column=0, padx=10, pady=10)

        # Area messaggi
        self.log_text = scrolledtext.ScrolledText(self.root, font=("Consolas", 10), wrap=tk.WORD, width=40, height=10)
        self.log_text.grid(row=0, column=1, columnspan=2, rowspan=3, sticky="ewns", padx=10, pady=10)
        self.log_text.tag_config("INFO", foreground="black")
        self.log_text.tag_config("WARNING", foreground="orange")
        self.log_text.tag_config("ERROR", foreground="red")
        self.log_text.tag_config("DEBUG", foreground="gray")
        self.log_text.tag_config("Bold", foreground="#569cd6", font=("Consolas", 10, "bold"))  # Blu
        self.log_text.config(state="disabled")

        self.label_credit = tk.Text(self.root, font=("Consolas", 8), wrap=tk.WORD, relief="flat", bd=0, height=4, bg=self.root.cget("bg"))
        self.label_credit.tag_config("Bold", foreground="#569cd6", font=("Consolas", 8, "bold"))
        self.label_credit.insert("end", "Axios-get\n", "Bold")
        self.label_credit.insert("end", "Autore: Roberto Quintiliani\n")
        self.label_credit.insert("end", "Licenza: Open Source (MIT)\n")
        self.label_credit.insert("end", "Progetto: https://github.com/robyquin/axios-get")
        self.label_credit.grid(row=3, column=1, sticky="ew", padx=5, pady=5)
        self.label_credit.config(state="disabled")

        self.status_label = tk.Label(self.root, text="Pronto", anchor="w", relief="sunken", padx=5, fg="green")
        self.status_label.grid(row=4, column=0, columnspan=3, sticky="ew")

        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(2, weight=1)

        # Handler per intercettare il logger
        self.gui_handler = GuiHandler(self.event_queue)
        self.gui_handler.setLevel("INFO")
        self.logger.addHandler(self.gui_handler)

        # Controllo periodico della coda
        self.root.after(100, self.check_events)

    def rendi_link_cliccabili(self, text_widget: scrolledtext.ScrolledText):
        """Rende cliccabile il link.

        :param text_widget: log_text
        :type text_widget: scrolledtext.ScrolledText
        """
        text_widget.tag_config("hyperlink", foreground="blue", underline=True)
        text_widget.tag_bind("hyperlink", "<Enter>", lambda e: text_widget.config(cursor="hand2"))
        text_widget.tag_bind("hyperlink", "<Leave>", lambda e: text_widget.config(cursor=""))

        text_widget.tag_bind("hyperlink", "<Button-1>", lambda e: self.gestisci_click_link(e, text_widget))

        pattern_url = r"https?://[^\s]+"
        posizione_inizio = "1.0"
        lunghezza_match = tk.IntVar()

        while True:
            posizione_inizio = text_widget.search(
                pattern_url,
                posizione_inizio,
                stopindex="end",
                regexp=True,
                count=lunghezza_match
            )

            if not posizione_inizio:
                break

            posizione_fine = f"{posizione_inizio}+{lunghezza_match.get()}c"

            text_widget.tag_add("hyperlink", posizione_inizio, posizione_fine)

            posizione_inizio = posizione_fine

    def gestisci_click_link(self, event: object, text_widget: scrolledtext.ScrolledText):
        """Gestisce il click su un link aprendo il browser.

        :param event: Evento Click
        :type event: object
        :param text_widget: log_text
        :type text_widget: scrolledtext.ScrolledText
        """
        indice_click = text_widget.index(f"@{event.x},{event.y}")

        intervallo = text_widget.tag_prevrange("hyperlink", f"{indice_click}+1c")

        if intervallo:
            url = text_widget.get(intervallo[0], intervallo[1])
            webbrowser.open_new(url)

    def start(self):
        """Avvia il processo di elaborazione."""

        self.start_button.config(state="disabled")
        self.status_label.config(text="Elaborazione in corso...", fg="orange")

        self.log_text.config(state="normal")
        self.log_text.delete('1.0', 'end')
        self.log_text.config(state="disabled")

        threading.Thread(
            target=self.run_worker,
            daemon=True
        ).start()

    def run_worker(self):
        """Esegue il worker in background."""

        success = False

        try:
            self.run_function()
            success = True
        except Exception:
            self.logger.exception(
                "Errore durante l'elaborazione"
            )
        finally:
            self.event_queue.put({
                "type": "finished",
                "success": success
            })

    def check_events(self):
        """Controlla gli eventi del queue."""

        while not self.event_queue.empty():
            event = self.event_queue.get()
            # Fine elaborazione
            if event.get("type") == "finished":
                self.start_button.config(state="normal")
                if event["success"]:
                    self.status_label.config(text="Elaborazione completata", fg="green")
                else:
                    self.status_label.config(text="Elaborazione terminata con errori", fg="red")
                continue

            # Messaggi del logger
            level = event["level"]
            message = event["message"]

            self.log_text.config(state="normal")

            inizio_riga = self.log_text.index("end-1c linestart")
            # fine_riga = self.log_text.index("end-1c lineend")

            self.log_text.insert(
                "end",
                f"[{level}] {message}\n",
                level
            )

            regole = [
                (r"\*\*([a-zA-Z0-9_\-\.\s]+)\*\*", "Bold", 1),
            ]

            for pattern, tag, gruppo in regole:
                for match in re.finditer(pattern, f"[{level}] {message}\n", re.MULTILINE):
                    start = f"{inizio_riga} + {match.start(gruppo)} chars"
                    end = f"{inizio_riga} + {match.end(gruppo)} chars"
                    self.log_text.tag_add(tag, start, end)

            self.log_text.see("end")

            self.rendi_link_cliccabili(self.log_text)

            self.log_text.config(state="disabled")

        self.root.after(100, self.check_events)

    def run(self):
        """Esegue il ciclo principale dell'applicazione."""

        self.root.mainloop()

    def avvia_configuratore(self):
        """Avvia il configuratore YAML."""

        if (getattr(sys, 'frozen', False)):
            # Se l'applicazione è compilata con PyInstaller
            DIR = str(os.path.dirname(sys.executable))
        else:
            DIR = str(Path(os.path.dirname(__file__)).absolute())

        gui = ApplicationGUIConfigurator(DIR, self.root)

        if (os.path.exists(os.path.join(DIR, "credenziali.yml"))):
            print(os.path.join(DIR, "credenziali.yml"))
            gui.run(os.path.join(DIR, "credenziali.yml"))
        else:
            gui.run()


def main():
    """Punto di ingresso principale."""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--silent",
        action="store_true",
        help="Esegue senza interfaccia grafica"
    )

    args = parser.parse_args()

    if (getattr(sys, 'frozen', False)):
        # Se l'applicazione è compilata con PyInstaller
        DIR = str(os.path.dirname(sys.executable))
        if (os.path.exists(os.path.join(DIR, "schedula_axios-get.xml_tmp"))):
            content = ""
            with open(os.path.join(DIR, "schedula_axios-get.xml_tmp"), "r", encoding="utf-16") as file_schedule:
                content = file_schedule.read()
            content = content.replace("<Command>Axios-Get</Command>", f"<Command>{str(os.path.abspath(sys.executable))}</Command>")
            content = content.replace("<WorkingDirectory>Axios-Get</WorkingDirectory>", f"<WorkingDirectory>{str(os.path.dirname(sys.executable))}</WorkingDirectory>")
            with open(os.path.join(DIR, "schedula_axios-get.xml"), "w", encoding="utf-16") as file_schedule:
                content = file_schedule.write(content)
                os.remove(os.path.join(DIR, "schedula_axios-get.xml_tmp"))
    else:
        DIR = str(Path(os.path.dirname(__file__)).absolute())

    # Handler file senza colori
    file_handler = logging.FileHandler(filename=os.path.join(DIR, "output.log"), mode="w", encoding='utf-8')
    file_formatter = logging.Formatter("%(asctime)-15s [%(levelname)s] %(message)s")
    file_handler.setFormatter(file_formatter)
    file_handler.setLevel(logging.DEBUG)
    log.addHandler(file_handler)

    logger = log

    if (args.silent):
        logger.info("Avvio in modalità silent")
        run_axios_get_compiti(DIR)
        logger.info("Elaborazione completata")
        return 0
    else:

        gui = ApplicationGUI(
            logger=logger,
            run_function=lambda: run_axios_get_compiti(DIR)
        )

        gui.run()
        return 0


if __name__ == "__main__":

    try:
        sys.exit(main())
    except Exception:
        log.exception("Errore fatale applicazione")
        sys.exit(1)
