#!python
"""
Verifica se c'è una nuova release disponibile.

:Author: Roberto Quintiliani
:Copyright: Copyright (c) Roberto Quintiliani
:License: MIT

"""
import json
from pathlib import Path
from datetime import datetime, timedelta
import requests

from .logging_config import log


class CheckNewRelease():
    """Classe che permette di controllare l'ultima release disponibile.

    :param version: versione attuale
    :type version: str
    """

    def __init__(self, version: str = "0.0.0"):
        self.CONFIG_DIR = Path.home() / ".config" / "axios-get"
        self.STATE_FILE = self.CONFIG_DIR / "last-check.json"
        self.CHECK_INTERVAL_HOURS = 24  # Intervallo tra i check
        self.last_check = {}
        status_check = False

        # Controlla se è il momento di fare il check
        self.load_last_check_time()
        if (self.last_check.get('last_check', None) is None):
            status_check = True
        else:
            last_check = datetime.strptime(self.last_check['last_check'], "%Y-%m-%d")
            # Calcola quando scade il prossimo check
            next_check = last_check + timedelta(hours=self.CHECK_INTERVAL_HOURS)
            if (not datetime.now() >= next_check):
                log.debug(f"Check delle release saltato (prossimo: {next_check.strftime('%d/%m/%Y')})")
            else:
                status_check = True

        checked_new_release = False
        versione_ultima = version
        if (status_check):
            # Esegui il check
            log.debug("🔍 Controllo nuove release su GitHub...")
            checked_new_release, versione_ultima, errore = self.check_new_release(version)

        if (not checked_new_release and self.last_check.get('checked_release', version) != version):
            checked_new_release = True
            versione_ultima = self.last_check.get('checked_release', version)

        self.last_check['checked_release'] = versione_ultima

        if checked_new_release:
            log.info(f"NEWS: la release v{versione_ultima} è ora disponibile su https://github.com/robyquin/axios-get/releases/tag/v{versione_ultima}")
            self.last_check['checked_release'] = versione_ultima
            # Salva la data del check
            self.save_last_check_time()
        else:
            log.debug(f"Stai eseguendo l'ultima release: v{versione_ultima}")

    def load_last_check_time(self):
        """Carica l'ultima data di check dal file."""

        if self.STATE_FILE.exists():
            try:
                with open(self.STATE_FILE, 'r', encoding='utf-8') as f:
                    self.last_check = json.load(f)
            except (ValueError, IOError):
                pass

    def save_last_check_time(self):
        """Salva l'ultima data di check nel file."""

        self.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if (isinstance(self.last_check, dict)):
            with open(self.STATE_FILE, 'w', encoding='utf-8') as f:
                self.last_check['last_check'] = datetime.now().strftime("%Y-%m-%d")
                json.dump(self.last_check, f, indent=2)

    def check_new_release(self, version: str) -> tuple:
        """
        Verifica se esiste una nuova release su GitHub.

        :param version: versione attuale
        :type version: str
        :return: (nuova_release: bool, versione_ultima: str o None, errore: str o None)
        :rtype: tuple
        """

        try:
            url = "https://api.github.com/repos/robyquin/axios-get/releases/latest"
            response = requests.get(url, timeout=5)

            if (response.status_code == 200):
                data = response.json()
                latest_tag = data.get("tag_name", "unknown")

                # Rimuovi prefisso 'v' se presente
                if latest_tag.startswith('v'):
                    latest_tag = latest_tag[1:]

                current_version = version

                latest_tag_version = latest_tag.split(".")
                this_version = current_version.split(".")
                test_version = False
                for i in range(0, min(len(this_version), len(latest_tag_version))):
                    if (latest_tag_version[i] > this_version[i]):
                        test_version = True
                    elif (latest_tag_version[i] < this_version[i]):
                        break

                return test_version, latest_tag, None
            else:
                return False, None, f"Errore HTTP: {response.status_code}"

        except requests.RequestException as e:
            return False, None, f"Errore rete: {e}"
        except Exception as e:
            return False, None, f"Errore: {e}"
