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

    :param versione_in_exec: versione attuale
    :type versione_in_exec: str
    """

    def __init__(self, versione_in_exec: str = "0.0.0"):
        self.CONFIG_DIR = Path.home() / ".config" / "axios-get"
        self.STATE_FILE = self.CONFIG_DIR / "last-check.json"
        self.CHECK_INTERVAL_HOURS = 24  # Intervallo tra i check
        self.last_check_status = {
            'current_version': versione_in_exec,
            'last_check': (datetime.now() - timedelta(hours=self.CHECK_INTERVAL_HOURS)).strftime("%Y-%m-%d"),
            'checked_release': versione_in_exec
        }

    def run_check(self):
        """Esegue in check."""

        versione_in_exec = self.last_check_status['current_version']
        exists_new_release = False
        show_notifica = False

        # carico l'ultimo check se esiste
        self.load_last_check_status()

        if (ReleaseVersion(self.last_check_status.get('current_version')) < (ReleaseVersion(versione_in_exec))):
            log.debug(f"Hai aggiornato da v{self.last_check_status.get('current_version')} a {versione_in_exec}")
            self.last_check_status['current_version'] = versione_in_exec
            self.save_current_check_status()

        # Controlla se è il momento di fare il check
        last_check = datetime.strptime(self.last_check_status['last_check'], "%Y-%m-%d")
        # Calcola quando scade il prossimo check
        next_check = last_check + timedelta(hours=self.CHECK_INTERVAL_HOURS)
        if (datetime.now() >= next_check):
            # Esegui il check
            log.debug("Controllo nuove release su GitHub...")
            exists_new_release = self.check_new_release(versione_in_exec)
            show_notifica = exists_new_release
            self.save_current_check_status()
        else:
            log.debug(f"Check delle release saltato (prossimo: {next_check.strftime('%d/%m/%Y')})")

        if (ReleaseVersion(self.last_check_status.get('checked_release')) > (ReleaseVersion(versione_in_exec))):
            show_notifica = True

        if show_notifica:
            log.info(f"NEWS: la release v{self.last_check_status['checked_release']} è ora disponibile su https://github.com/robyquin/axios-get/releases/tag/v{self.last_check_status['checked_release']}")
        else:
            log.debug(f"Stai eseguendo l'ultima release: v{versione_in_exec}")

    def load_last_check_status(self):
        """Carica l'ultima data di check dal file."""

        if self.STATE_FILE.exists():
            try:
                with open(self.STATE_FILE, 'r', encoding='utf-8') as f:
                    log.debug("CheckNewRelease - Carico")
                    self.last_check_status = json.load(f)
            except (ValueError, IOError) as e:
                log.error(f"CheckNewRelease - {e}")
        else:
            self.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            try:
                with open(self.STATE_FILE, 'w', encoding='utf-8') as f:
                    log.debug("CheckNewRelease - Primo salvataggio")
                    json.dump(self.last_check_status, f, indent=2)
            except (ValueError, IOError) as e:
                log.error(f"CheckNewRelease - {e}")

    def save_current_check_status(self):
        """Salva l'ultima data di check nel file."""

        self.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if (isinstance(self.last_check_status, dict)):
            with open(self.STATE_FILE, 'w', encoding='utf-8') as f:
                log.debug("CheckNewRelease - Salvataggio")
                self.last_check_status['last_check'] = datetime.now().strftime("%Y-%m-%d")
                json.dump(self.last_check_status, f, indent=2)

    def check_new_release(self, current_version: str) -> bool:
        """
        Verifica se esiste una nuova release su GitHub.

        :param current_version: versione attuale
        :type current_version: str
        :return: True se esiste un nuova release, altrimenti False
        :rtype: bool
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

                test_version = False

                if (ReleaseVersion(latest_tag) > ReleaseVersion(current_version)):
                    test_version = True
                    self.last_check_status['checked_release'] = latest_tag
                else:
                    self.last_check_status['checked_release'] = current_version

                return test_version
            else:
                log.warning(f"CheckNewRelease -  HTTP: {response.status_code}")
                self.last_check_status['checked_release'] = current_version
                return False

        except requests.RequestException as e:
            log.warning(f"CheckNewRelease - Errore di rete: {e}")
            self.last_check_status['checked_release'] = current_version
            return False
        except Exception as e:
            log.error(f"CheckNewRelease - Errore: {e}")
            self.last_check_status['checked_release'] = current_version
            return False


class ReleaseVersion():
    """
    Classe che definisce relazioni booleane tra Versioni.

    :param version: versione
    :type version: str
    """

    def __init__(self, version: str):
        self.rv = version.split(".")

    def __eq__(self, value: object) -> bool:
        test = False
        if (isinstance(value, type(self))):
            test = True
            for i in range(0, min(len(self.rv), len(value.rv))):
                if (self.rv[i] != value.rv[i]):
                    test = False
                    break
        return test

    def __gt__(self, value: object) -> bool:
        test = False
        if (isinstance(value, type(self))):
            for i in range(0, min(len(self.rv), len(value.rv))):
                if (self.rv[i] > value.rv[i]):
                    test = True
                elif (self.rv[i] < value.rv[i]):
                    break
        return test

    def __lt__(self, value: object) -> bool:
        test = False
        if (isinstance(value, type(self))):
            for i in range(0, min(len(self.rv), len(value.rv))):
                if (self.rv[i] < value.rv[i]):
                    test = True
                elif (self.rv[i] > value.rv[i]):
                    break
        return test

    def __ge__(self, value) -> bool:
        return (self > value or self == value)

    def __le__(self, value) -> bool:
        return (self < value or self == value)

    def __ne__(self, value) -> bool:
        return (not self == value)
