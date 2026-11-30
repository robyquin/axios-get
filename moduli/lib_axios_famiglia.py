#!python
"""
Gestore di acquisizione dati da Axios.

:Author: Roberto Quintiliani
:Copyright: Copyright (c) Roberto Quintiliani
:License: MIT

"""

from datetime import datetime
import os
import shutil
import re
import json
from enum import IntEnum, StrEnum
import hashlib
import difflib

import requests

from . import lib_notifica
from .check_new_release import CheckNewRelease
from .release_version import ReleaseVersion
from .logging_config import log


class AxiosView(StrEnum):
    """Definizione Viste Axios."""

    registro = "registrofamiglie"
    materiale = "collabora"


class UrlIdType(IntEnum):
    """Definizione di corrispondenza nomi e posizione dell'array Link."""

    method = 0
    url = 1
    params = 2
    filename = 3
    data = 4
    type_data = 5
    redirect = 6


DOW_Tr = {
    'Mon': 'Lun',
    'Tue': 'Mar',
    'Wed': 'Mer',
    'Thu': 'Gio',
    'Fri': 'Ven',
    'Sat': 'Sab',
    'Sun': 'Dom'
}


class LibAxiosFamiglia():
    """
    Classe che permette l'acquisizione di dati da Axios.

    :param DIR: percorso di salvataggio log e error
    :type DIR: str
    :param config: dizionario di configurazione
    :type config: dict

    :raises Exception: credenziali vuote.
    :raises RuntimeError: Elaborazione con esito positivi parziale.
    """

    def __init__(self, DIR: str, config: dict) -> None:
        self.__version__ = config['version']
        self.DIR = DIR
        self.DefaultUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:156.0) Gecko/20100101 Firefox/156.0"
        if (len(config['credenziali']) == 1):
            log.info("Presente una sola configurazione di istituto")
        else:
            log.info(f"Presenti {len(config['credenziali'])} configurazione di istituto")

        cnt_warning = 0
        for idx_istituto, credenziali in enumerate(config['credenziali']):
            self.customerid = str(credenziali['customerid'])
            self.username = str(credenziali['username'])
            self.password = str(credenziali['password'])

            self.dir_istituto = os.path.join(DIR, "Istituto_" + str(self.customerid))
            if (not os.path.exists(self.dir_istituto)):
                os.makedirs(self.dir_istituto)

            if (self.customerid != '' and self.username != '' and self.password != ''):
                self.session = requests.session()
            else:
                raise Exception("Controlla il file di configurazione: una delle credenziali di Axios è vuota")

            try:
                if (len(credenziali['alunni']) == 1):
                    log.info(f"{idx_istituto + 1}. Elaborazione Istituto **{str(self.customerid)}** con un solo studente")
                else:
                    log.info(f"{idx_istituto + 1}. Elaborazione Istituto **{str(self.customerid)}** con {len(credenziali['alunni'])} studenti")
                self._login()
                for idx_alunno, item in enumerate(credenziali['alunni'].items()):
                    try:
                        alunno, param = item
                        log.info(f"- {idx_istituto + 1}.{idx_alunno + 1}. per **{alunno}** verrà utilizzata la notificata **{param['tipo']}**")
                        self.nome_alternativo_alunno = ""
                        self.alunni = {}
                        self.alunni[AxiosView.registro] = {}
                        self.alunni[AxiosView.materiale] = {}
                        self.COMPITI = {}
                        self.ARGOMENTI = {}
                        self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES = []
                        self.sha1_REGISTRO = ""
                        self.sha1_REGISTRO_old = ""
                        self.sha1_MD = ""
                        self.sha1_MD_old = ""
                        self.notifica = None
                        tipo_notifica = param['tipo']
                        if (tipo_notifica in config['params_notifiche'].keys()):
                            if (tipo_notifica == 'html'):
                                parametro = param.get('param', config.get('params_notifiche').get(tipo_notifica).get('path', '.'))
                                self.notifica = lib_notifica.NotificaFileHTML(DIR, config['params_notifiche'], parametro)
                            elif (tipo_notifica == 'screenshot'):
                                parametro = param.get('param', config.get('params_notifiche').get(tipo_notifica).get('path', '.'))
                                self.notifica = lib_notifica.NotificaScreenShot(DIR, config['params_notifiche'], parametro)
                            elif (tipo_notifica == 'smtp'):
                                parametro = param.get('param', '')
                                self.notifica = lib_notifica.NotificaMail(DIR, config['params_notifiche'], parametro)
                            elif (tipo_notifica == 'telegram'):
                                parametro = param.get('param', config.get('params_notifiche').get(tipo_notifica).get('CHAT_ID', 'CHAT_ID'))
                                self.notifica = lib_notifica.NotificaTelegram(DIR, config['params_notifiche'], parametro)

                            if (self.notifica is not None):
                                self.nome_alternativo_alunno = param.get('nome_alternativo', '')
                                try:
                                    self.get_session_collabora(alunno)
                                except Exception as e:
                                    log.warning(f"Si è verificato un errore imprevisto nel processare il materiale didattico dello studente {alunno}: {e}")
                                    self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES = []
                                    cnt_warning += 1
                                self.get_session_registrofamiglie(alunno)
                            else:
                                log.error("Error: occorre configurare e selezionare un tipo di notifica")
                    except Exception as e:
                        log.warning(f"Si è verificato un errore imprevisto nel processare lo studente {alunno}: {e}")
                        cnt_warning += 1
                self._logout()
            except Exception as e:
                log.warning(f"Si è verificato un errore imprevisto nel processare l'Istituto {self.customerid}: {e}")
                cnt_warning += 1
        if (cnt_warning > 0):
            log.warning(f"Elaborazione terminata con {cnt_warning} errori; controlla il log")
            raise RuntimeError(f"Esito positivo parziale con {cnt_warning} warnings!")

    def __delete__(self, instance):
        """Chiude la sessione HTTP quando l'oggetto viene eliminato."""

        self.session.close()

    def _login(self):
        """Effettua il login all'istituto."""

        log.info(f"Login all'Istituto: {self.customerid}")
        self.session.headers['User-Agent'] = self.DefaultUserAgent
        prefixes = [AxiosView.registro, AxiosView.materiale]
        for prefix in prefixes:
            link_sequence = []
            if (prefix == AxiosView.registro):
                self.session.headers['Referer'] = "https://registrofamiglie.axioscloud.it/"
                link_sequence = [
                    ['GET', 'https://registrofamiglie.axioscloud.it/', {}, '00_home.html'],
                    ['POST', 'https://registrofamiglie.axioscloud.it/Pages/SD/SD_Login.aspx', {}, '01_login.html', {'customerid': self.customerid, 'username': self.username, 'password': self.password, 'customeridSpid': ''}, '', False]
                ]
            elif (prefix == AxiosView.materiale):
                self.session.headers['Referer'] = "https://collabora.axioscloud.it/"
                link_sequence = [
                    ['GET', 'https://collabora.axioscloud.it/', {}, '00_home.html'],
                    ['POST', 'https://collabora.axioscloud.it/Pages/SD/SD_Login.aspx', {}, '01_login.html', {'customerid': self.customerid, 'username': self.username, 'password': self.password, 'customeridSpid': ''}, '', False]
                ]
            self.__get_session("", link_sequence, prefix)

    def _logout(self):
        """Effettua il logout dall'istituto."""

        log.info(f"Logout all'Istituto: {self.customerid}")
        self.session.headers['User-Agent'] = self.DefaultUserAgent
        prefixes = [AxiosView.registro, AxiosView.materiale]
        for prefix in prefixes:
            link_sequence = []
            if (prefix == AxiosView.registro):
                self.session.headers['Referer'] = "https://registrofamiglie.axioscloud.it/"
                link_sequence = [
                    ['GET', 'https://registrofamiglie.axioscloud.it/Pages/SD/SD_Logout.aspx', {}, '06_logout.html']
                ]
            elif (prefix == AxiosView.materiale):
                self.session.headers['Referer'] = "https://collabora.axioscloud.it/"
                link_sequence = [
                    ['GET', 'https://collabora.axioscloud.it/Pages/SD/SD_Logout.aspx', {}, '08_logout.html']
                ]
            self.__get_session("", link_sequence, prefix)

    def get_session_registrofamiglie(self, Alunno: str) -> None:
        """
        Gestisce una sessione di Registro Famiglie per l'alunno specificato.

        :param Alunno: Nome dell'alunno
        :type Alunno: str
        """
        log.info(f"Elaborazione del Diario di {Alunno}")

        self.session.headers['User-Agent'] = self.DefaultUserAgent
        self.session.headers['Referer'] = "https://registrofamiglie.axioscloud.it/"

        link_registrofamiglie = [
            ['GET', 'https://registrofamiglie.axioscloud.it/Pages/SD/SD_Dashboard.aspx', {}, '02_dashboard.html'],
            ['GET', 'https://registrofamiglie.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'DashboardLoad'}, '03_load_dashboard.html'],
            ['POST', 'https://registrofamiglie.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'FAMILY_CHANGE_ALUNNO'}, '03_FAMILY_CHANGE_ALUNNO.json', 'set_in_session', 'json', False],
            ['POST', 'https://registrofamiglie.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'FAMILY_REGISTRO_CLASSE_COMPITI_LISTA'}, '04_compiti.json', {"draw": 1, "columns": {}, "order": [], "start": 0, "length": 50, "search": {"value": "", "regex": False}, "iMatId": ""}, 'json', True],
            ['POST', 'https://registrofamiglie.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'FAMILY_REGISTRO_CLASSE_ARGOMENTI_LISTA'}, '04_argomenti.json', {"draw": 1, "columns": {}, "order": [], "start": 0, "length": 50, "search": {"value": "", "regex": False}, "iMatId": ""}, 'json', True],
            ['GET', 'https://registrofamiglie.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'FAMILY_REGISTRO_CLASSE_NOTE', 'Others': 2}, '05_annotazioni.json']
        ]

        self.__get_session(Alunno, link_registrofamiglie, AxiosView.registro)

        if (Alunno not in self.alunni[AxiosView.registro].keys()):
            if (self.nome_alternativo_alunno in self.alunni[AxiosView.registro].keys()):
                Alunno = self.nome_alternativo_alunno

        # Notifica qui
        if (self.sha1_REGISTRO != self.sha1_REGISTRO_old or self.sha1_MD != self.sha1_MD_old and self.COMPITI != {}):
            self.notifica.send_notifica(self.prepara_notifica(self.COMPITI, self.ARGOMENTI, Alunno), Alunno)
            log.debug(f"Registro {self.sha1_REGISTRO} {self.sha1_REGISTRO_old}")
            log.debug(f"Materiale-Dit {self.sha1_MD} {self.sha1_MD_old}")
        else:
            log.info("Nessuna notifica: non ci sono modifiche!")

    def get_session_collabora(self, Alunno: str) -> None:
        """
        Gestisce una sessione di Collabora per l'alunno specificato.

        :param Alunno: Nome dell'alunno
        :type Alunno: str
        """
        log.info(f"Elaborazione del Materiale Didattico di {Alunno}")

        self.session.headers['User-Agent'] = self.DefaultUserAgent
        self.session.headers['Referer'] = "https://collabora.axioscloud.it/"
        link_collabora = [
            ['GET', 'https://collabora.axioscloud.it/Pages/SD/SD_Dashboard.aspx', {}, '02_dashboard.html'],
            ['GET', 'https://collabora.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'DashboardLoad'}, '03_load_dashboard.html'],
            ['POST', 'https://collabora.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'MATERIALE_CONDIVISO_ALUNNO'}, '04_MATERIALE_CONDIVISO_ALUNNO.json', 'set_in_session', '', False]
        ]

        self.__get_session(Alunno, link_collabora, AxiosView.materiale)

        if (Alunno not in self.alunni[AxiosView.materiale].keys()):
            if (self.nome_alternativo_alunno in self.alunni[AxiosView.materiale].keys()):
                Alunno = self.nome_alternativo_alunno

        if (len(self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES) > 0):
            dir_alunno = AxiosView.materiale
            if (Alunno != "" and self.alunni.get(AxiosView.materiale, {}).get(Alunno, None) is not None):
                dir_alunno = f'{AxiosView.materiale}_{Alunno}_{hashlib.md5(self.alunni[AxiosView.materiale][Alunno].encode('utf-8')).hexdigest()}'
            matdit_compiti_alunno = os.path.join(self.dir_istituto, dir_alunno, 'materiale-didattico.html')
            text_MD = "\n".join(self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES)
            self.sha1_MD = hashlib.sha1(text_MD.encode('utf-8')).hexdigest()
            if (os.path.exists(matdit_compiti_alunno)):
                with open(matdit_compiti_alunno, 'r', encoding='utf-8', newline='') as f:
                    self.sha1_MD_old = hashlib.sha1(f.read().encode('utf-8')).hexdigest()
            with open(matdit_compiti_alunno, 'w', encoding='utf-8', newline="\n") as fp:
                fp.write(text_MD)
                fp.close()

    def __get_session(self, Alunno: str, link_sequence: list, prefix: str) -> None:
        """
        Gestisce la sessione HTTP per le richieste.

        :param Alunno: Nome dell'alunno
        :type Alunno: str

        :param link_sequence: Sequenza di link da processare
        :type link_sequence: list

        :param prefix: Tipo di sessione (registro o materiale)
        :type prefix: str

        :raises Exception: In caso di errore durante le richieste
        """
        get_error = None
        if (os.path.exists(os.path.join(self.DIR, prefix + "_" + Alunno))):
            shutil.move(os.path.join(self.DIR, prefix + "_" + Alunno), self.dir_istituto)
            os.rename(os.path.join(self.dir_istituto, prefix + "_" + Alunno), os.path.join(self.dir_istituto, "_" + prefix + "_" + Alunno))
        for link in link_sequence:
            dir_alunno = prefix
            if (Alunno != "" and self.alunni.get(prefix, {}).get(Alunno, None) is not None):
                dir_alunno = f'{prefix}_{Alunno}_{hashlib.md5(self.alunni[prefix][Alunno].encode('utf-8')).hexdigest()}'
            registo_compiti_alunno = os.path.join(self.dir_istituto, dir_alunno, link[UrlIdType.filename])
            if (link[UrlIdType.method] == 'GET'):
                res = self.session.get(link[UrlIdType.url], params=link[UrlIdType.params], allow_redirects=True, timeout=(10, 30))

                if ('Action' in link[UrlIdType.params].keys()):
                    if (link[UrlIdType.params]['Action'] == 'DashboardLoad'):
                        text = res.text
                        if (prefix == AxiosView.registro):
                            m = re.findall(r"<a.*data-action='FAMILY_CHANGE_ALUNNO'.*?data-others='(.*?)'.*?<b>(.*?)</b>.*?</a>", text)
                            for elm in m:
                                self.alunni[prefix][elm[1]] = elm[0]
                        elif (prefix == AxiosView.materiale):
                            m = re.findall(r"<button.*?utId = '(.*?)'>.*?<div class='details'><div class='desc'>(.*?)</div></div></button>", text)
                            for elm in m:
                                self.alunni[prefix][elm[1]] = elm[0]
                        if (Alunno not in self.alunni[prefix].keys() and self.nome_alternativo_alunno not in self.alunni[prefix].keys()):
                            log.warning(f"Il nome '{Alunno}' non trovato nella lista alunni!")
                            if (prefix == AxiosView.materiale):
                                log.warning(f"Aggiungi nella configurazione corrispondente di {Alunno} un campo 'nome_alternativo' scegliendo uno tra questi:\n - {"\n - ".join(self.alunni[prefix].keys())}")
                                log.warning("L'elaborazione del contenuto del materiale didattico verrà momentaneamente disabilitata!")
                            else:
                                log.warning(f"Nel file di configurazione, dovresti verificare/controllare la corrispondenza con uno di questi:\n - {"\n - ".join(self.alunni[prefix].keys())}")
                            break
                        elif (self.nome_alternativo_alunno in self.alunni[prefix].keys()):
                            Alunno = self.nome_alternativo_alunno

            else:
                if ('Action' in link[UrlIdType.params].keys()):
                    if (link[UrlIdType.params]['Action'] == 'MATERIALE_CONDIVISO_ALUNNO'):
                        link[UrlIdType.data] = {"fiAlunno": self.alunni[prefix][Alunno], "fuiAlunno": ""}
                    elif (link[UrlIdType.params]['Action'] == 'FAMILY_CHANGE_ALUNNO'):
                        link[UrlIdType.data] = {"alunnoId": self.alunni[prefix][Alunno]}

                if (link[UrlIdType.type_data] == 'json'):
                    res = self.session.post(link[UrlIdType.url], json=link[UrlIdType.data], params=link[UrlIdType.params], allow_redirects=link[UrlIdType.redirect], headers={'Content-Type': 'application/x-www-form-urlencoded'}, timeout=(10, 30))
                else:
                    res = self.session.post(link[UrlIdType.url], data=link[UrlIdType.data], params=link[UrlIdType.params], allow_redirects=link[UrlIdType.redirect], headers={'Content-Type': 'application/x-www-form-urlencoded'}, timeout=(10, 30))

                get_error = re.search(r"SweetMessage.error\('(.*)'\);", res.text)
                if (get_error is None):
                    if ('Action' in link[UrlIdType.params].keys()):
                        if (link[UrlIdType.params]['Action'] == 'FAMILY_REGISTRO_CLASSE_COMPITI_LISTA'):
                            self.COMPITI = json.loads(res.text)
                            self.sha1_REGISTRO = hashlib.sha1(res.text.encode('utf-8')).hexdigest()
                            self.sha1_REGISTRO_old = ""
                            if (os.path.exists(registo_compiti_alunno)):
                                with open(registo_compiti_alunno, "rb") as f:
                                    self.sha1_REGISTRO_old = hashlib.file_digest(f, "sha1").hexdigest()
                        elif (link[UrlIdType.params]['Action'] == 'FAMILY_REGISTRO_CLASSE_ARGOMENTI_LISTA'):
                            self.ARGOMENTI = json.loads(res.text)
                        elif (link[UrlIdType.params]['Action'] == 'MATERIALE_CONDIVISO_ALUNNO'):
                            jj = json.loads(res.text)
                            text = jj['html']
                            m = re.search(r"'userList' value = '(.*?)'", text)
                            if (m is not None):
                                MATERIALE_CONDIVISO_ALUNNO = m.group(1)
                                m = re.search(r"<legend.*?>(.*?)</legend>", text)
                                self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append(f"<h2>{m.group(1)}</h2>")
                                new_link_collabora = [
                                    ['POST', 'https://collabora.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'MATERIALE_DIDATTICO_FOLDERS_SHARED'}, '05_MATERIALE_DIDATTICO_FOLDERS_SHARED.json', MATERIALE_CONDIVISO_ALUNNO, '', False]
                                ]
                                self.__get_session(Alunno, new_link_collabora, prefix)
                            else:
                                log.info(f"Non è presente materiale didattico per {Alunno}")
                        elif (link[UrlIdType.params]['Action'] == 'MATERIALE_DIDATTICO_FOLDERS_SHARED'):
                            MATERIALE_DIDATTICO_FOLDERS_SHARED = json.loads(json.loads(res.text)['json'])
                            MATERIALE_DIDATTICO_FOLDERS_SHARED_PROF = ""
                            for folder, _ in enumerate(MATERIALE_DIDATTICO_FOLDERS_SHARED):
                                FOLDERS_SHARED = str(MATERIALE_DIDATTICO_FOLDERS_SHARED[folder]['id']).split("|")
                                if (MATERIALE_DIDATTICO_FOLDERS_SHARED_PROF != MATERIALE_DIDATTICO_FOLDERS_SHARED[folder]['text']):
                                    m1 = re.findall('(.*?)(<|$)', MATERIALE_DIDATTICO_FOLDERS_SHARED[folder]['text'])
                                    MATERIALE_DIDATTICO_FOLDERS_SHARED_PROF = f"{m1[0][0]}"
                                    self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append(f"<h3 class='professore'>📂 {MATERIALE_DIDATTICO_FOLDERS_SHARED_PROF}</h3>")
                                new_link_collabora = [
                                    ['POST', 'https://collabora.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'MATERIALE_CONDIVISO_CON_ME_DETAIL'}, f'06_MATERIALE_CONDIVISO_CON_ME_DETAIL_{FOLDERS_SHARED[0]}_{FOLDERS_SHARED[1]}.json', {'fiDocId': FOLDERS_SHARED[0], 'fnId': FOLDERS_SHARED[1]}, 'json', False]
                                ]
                                self.__get_session(Alunno, new_link_collabora, prefix)
                        elif (link[UrlIdType.params]['Action'] == 'MATERIALE_CONDIVISO_CON_ME_DETAIL'):
                            jj = json.loads(res.text)
                            text = jj['html']
                            m = re.findall('<a.*?>(.*?)</a>', text)
                            for ll in m:
                                self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append(f"<h4>{ll}</h4>")
                            m = re.findall(r"data-nrow='(.*?)' data-others='(.*?)'", text)
                            for ll in m:
                                new_link_collabora = [
                                    ['POST', 'https://collabora.axioscloud.it/Pages/APP/APP_Ajax_Get.aspx', {'Action': 'MATERIALE_DIDATTICO_CONDIVISO_CONTENT'}, f'07_MATERIALE_DIDATTICO_CONDIVISO_CONTENT_{str(ll[1])}_{str(ll[0])}.json', {"folderId": str(ll[1]), "nRow": str(ll[0]), "uteCanWrite": ""}, 'json', False]
                                ]
                                self.__get_session(Alunno, new_link_collabora, prefix)
                        elif (link[UrlIdType.params]['Action'] == 'MATERIALE_DIDATTICO_CONDIVISO_CONTENT'):
                            jj = json.loads(res.text)
                            text = jj['html']
                            m = re.findall('<td.*?>(.*?)<div.*?<button.*?data-source-filename=\'(.*?)\'.*?</button>.*?<small>(.*?)</small>.*?</td>', text)
                            self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append("<ul>")
                            for ll in m:
                                self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append(f"<li class='file'><b>{ll[0]}</b><div>{ll[1]} - {ll[2]}</div></li>")
                            self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES.append("</ul>")
                else:
                    get_error = f"{get_error.group(1)} ({prefix} - {link[UrlIdType.filename]})"

            self.__debug(res)

            if (prefix is not None and link[UrlIdType.filename] is not None):
                dir_registro_alunno = os.path.join(self.dir_istituto, dir_alunno)
                if (not os.path.exists(dir_registro_alunno)):
                    os.makedirs(dir_registro_alunno)
                with open(registo_compiti_alunno, 'w', encoding='utf-8') as fp:
                    fp.write(res.text)
                    fp.close()
                    log.debug(f"Salvataggio: {registo_compiti_alunno}")

            if (link[UrlIdType.filename].split('.')[1] == 'json'):
                msg_data = json.loads(res.text)
                errorcode = int(msg_data.get("errorcode", -1))
                errormsg = msg_data.get("errormsg", "")
                if (errormsg != ""):
                    if (errorcode == 0):
                        log.debug(f"Return ({errorcode}): {errormsg}")
                    else:
                        log.error(f"Return ({errorcode}): {errormsg}")
                        get_error = errormsg

            if (get_error is not None):
                raise Exception("{}".format(get_error))

    def __debug(self, res: requests.Response) -> None:
        """
        Stampare input e output di una richiesta.

        :param res: Risposta
        :type res: requests.Response
        """

        log.debug(f"[{res.request.method}] {res.request.url}")
        if (res.request.method == 'POST'):
            if ("Login.aspx" in res.request.url):
                log.debug("**[secret information]**")
            else:
                log.debug(f"[BODY] {res.request.body}")
        log.debug(f"[HEADER] {res.request.headers}")

    def prepara_notifica(self, compiti: dict, argomenti: dict, Alunno: str) -> str:
        """
        Costruisce il testo della notifica dal dizionario compiti.

        :param compiti: Dizionario di compiti
        :type compiti: dict
        :param argomenti: Dizionario degli argomenti/lezioni
        :type argomenti: dict
        :param Alunno: Nome dell'alunno
        :type Alunno: str
        :return: corpo della notifica
        :rtype: str
        """
        log.info("Preparazione della notifica...")
        new_compiti = []
        old_compiti = []
        new_argomenti = []
        oggi_long = datetime.strftime(datetime.now(), "%d/%m/%Y %H:%M:%S")

        dir_alunno = AxiosView.registro
        if (Alunno != "" and self.alunni[AxiosView.registro].get(Alunno, None) is not None):
            dir_alunno = f'{AxiosView.registro}_{Alunno}_{hashlib.md5(self.alunni[AxiosView.registro][Alunno].encode('utf-8')).hexdigest()}'

        if (os.path.exists(os.path.join(self.dir_istituto, dir_alunno, 'notifica.html'))):
            with open(os.path.join(self.dir_istituto, dir_alunno, 'notifica.html'), 'r', encoding='utf-8') as f_notify:
                old_compiti = f_notify.read().replace('\r', '').split("\n")

        # FILTRO PER DATA
        # tomorrow = datetime.strftime(datetime.today() + timedelta(days=1), "%d/%m/%Y")
        list_idx_argomenti = []
        for c in argomenti["data"]:
            dt = datetime.strptime(c["giorno"], "%d/%m/%Y")
            if (dt > datetime.now()):
                c["note"] = c.pop("testo")
                new_argomenti.append(c)

        for c in compiti["data"]:
            dt = datetime.strptime(c["giorno"], "%d/%m/%Y")
            if (dt > datetime.now()):
                new_compiti.append(c)
                for t, test in enumerate(new_argomenti):
                    if (c["giorno"] == test["giorno"] and c["materia"] == test["materia"]):
                        if (c["testo"] != test["note"]):
                            new_compiti[-1]["note"] = test["note"]
                        list_idx_argomenti.append(t)

        if (len(new_argomenti) > len(list_idx_argomenti)):
            # non tutti gli elementi di new_argomenti sono stati inseriti
            # mancava il giorno, o mancava la materia nel giorno
            for a, arg_a in enumerate(new_argomenti):
                if (a not in list_idx_argomenti):
                    dt_a = datetime.strptime(arg_a["giorno"], "%d/%m/%Y")
                    # argomento non è stato inserito
                    for c, arg_c in enumerate(new_compiti):
                        dt_c = datetime.strptime(arg_c["giorno"], "%d/%m/%Y")
                        if (dt_c >= dt_a):
                            # potrebbe mancare il giorno
                            if (dt_c == dt_a):
                                # il giorno è presente, ma manca la materia
                                new_compiti.insert(c, arg_a)
                                log.debug(f"Inserimento annotazione {arg_a} - Materia mancante")
                                break
                        else:
                            # non c'è il giorno, e quindi nemmeno la materia
                            new_compiti.insert(c, arg_a)
                            log.debug(f"Inserimento annotazione {arg_a} - Giorno mancante")
                            break

        linee_notifica = ["<html>", "<head><style> hr { border: 0; border-top: 1px solid #e1e4e8; margin: 30px 0 15px 0;} h2 { background-color: beige; border: 1px solid #e1e4e8; text-align: center; } li.compiti {list-style-type: '📗 '; margin-bottom:10px;} li.verifica {list-style-type: '💥 '; margin-bottom:10px;} li.annotazione {list-style-type: '📚 '; margin-bottom:10px;} li.file {list-style-type: '🔗 ';}</style></head>", "<body>", f"<h1>Compiti per {Alunno}</h1>", f"<p>Ciao <i>{Alunno}</i>,<br>\nricorda sempre di verificare e integrare questi compiti con quelli scritti in classe sul tuo diario cartaceo.</p>", "<p>Buon lavoro</p>"]
        giorno_app = ""
        materia = ""
        testo_list = []

        linee_notifica.append("<!-- BEGIN COMPITI -->")

        for c in range(len(new_compiti) - 1, -1, -1):
            giorno = new_compiti[c]["giorno"]
            DayOfWeek = datetime.strptime(giorno, "%d/%m/%Y").strftime("%a")
            if (c == (len(new_compiti) - 1)):
                linee_notifica.append("<!-- BEGIN SCREENSHOT -->")
                linee_notifica.append(f"<h2 class='diario'>📰 {DOW_Tr[DayOfWeek]}, {giorno}</h2>")
            else:
                if (giorno != giorno_app):
                    materia = ""
                    if (len(testo_list) > 0):
                        linee_notifica.append(f"<ul>\n{"\n".join(testo_list)}\n</ul>")
                        linee_notifica.append("<!-- END SCREENSHOT -->")
                        testo_list = []
                    linee_notifica.append("<!-- BEGIN SCREENSHOT -->")
                    linee_notifica.append(f"<h2 class='diario'>📰 {DOW_Tr[DayOfWeek]}, {giorno}</h2>")
            giorno_app = giorno

            if (materia != new_compiti[c]["materia"]):
                if (len(testo_list) > 0):
                    linee_notifica.append(f"<ul>\n{"\n".join(testo_list)}\n</ul>")
                    testo_list = []
                linee_notifica.append(f"<h3>{new_compiti[c]["materia"].capitalize()}</h3>")

            if (new_compiti[c].get("testo", "") != ""):
                testo_list.append(f"<li class='compiti'>{new_compiti[c]["testo"].replace('\n', ' ')}</li>")
            if (new_compiti[c].get("verifica", "") != ""):
                testo_list.append(f"<li class='verifica'><b>Verifica</b>: {new_compiti[c]["verifica"].replace('\n', ' ')}</li>")
            if (new_compiti[c].get("note", "") != ""):
                testo_list.append(f"<li class='annotazione'><b>Annotazione</b>: {new_compiti[c]["note"].replace('\n', ' ')}</li>")

            materia = new_compiti[c]["materia"]

        if (len(testo_list) > 0):
            linee_notifica.append(f"<ul>\n{"\n".join(testo_list)}\n</ul>")
            linee_notifica.append("<!-- END SCREENSHOT -->")
            testo_list = []

        linee_notifica.append("<!-- END COMPITI -->")

        if (len(self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES) > 0):
            linee_notifica.append("<!-- BEGIN MATERIALE DIDATTICO -->")
            linee_notifica.append("<hr>")
            linee_notifica.append("<!-- BEGIN SCREENSHOT -->")
            linee_notifica.extend(self.MATERIALE_CONDIVISO_ALUNNO_TEXT_LINES)
            linee_notifica.append("<!-- END SCREENSHOT -->")
            linee_notifica.append("<!-- END MATERIALE DIDATTICO -->")

        modifiche = []
        if (self.sha1_REGISTRO != self.sha1_REGISTRO_old):
            modifiche.append(f"<i>Compiti</i> ({len(new_compiti)})")
        if (self.sha1_MD != self.sha1_MD_old):
            modifiche.append("<i>Materiale Didattico</i>")

        linee_notifica.append(f"<hr>\n<p style=\"font-size: 11px\">Aggiornamento del {oggi_long} con modifiche su {" e su ".join(modifiche)}</p>")
        CNR = CheckNewRelease(self.__version__)
        CNR.load_last_check_status()
        if (ReleaseVersion(CNR.last_check_status['checked_release']) > ReleaseVersion(self.__version__)):
            linee_notifica.append(f"<hr><p style=\"font-size: 11px; line-height: 1; display: table; margin: 0 auto; padding: 8px 16px; border-radius: 20px; background-color: #E6F4EA; color: #137333; font-weight: bold; text-align: center;\">La release v{CNR.last_check_status['checked_release']} è ora disponibile su <a href='https://github.com/robyquin/axios-get/releases/tag/v{CNR.last_check_status['checked_release']}'>GitHub</a></p>")
        linee_notifica.append("<hr><p style=\"font-size: 11px; text-align: center\">⚡ Generato automaticamente da <a href='https://github.com/robyquin/axios-get'>Axios-Get</a> - Open Source (MIT)</p>")
        linee_notifica.append("</body>")
        linee_notifica.append("</html>")

        str_notifica = "\n".join(linee_notifica).replace('\r', '')
        linee_notifica = str_notifica.split("\n")

        with open(os.path.join(self.dir_istituto, dir_alunno, 'notifica.html'), 'w', encoding='utf-8') as f_notify:
            f_notify.write("\n".join(linee_notifica))

        if (len(old_compiti) > 0):
            linee_notifica = self.evidenzia_cambiamenti(old_compiti, linee_notifica)

        return "\n".join(linee_notifica)

    def evidenzia_cambiamenti(self, linee_file_old: list, linee_file_new: list) -> list:
        """
        Mette in evidenza i cambiamenti: inserimenti e modifiche.

        :param linee_file_old: contenuto dell'ultima notifica
        :type linee_file_old: list
        :param linee_file_new: contenuto dell'attuale notifica
        :type linee_file_new: list
        :return: contenuto con evidenziazione dei cambiamenti
        :rtype: list
        """
        log.info("Elaborazione dell'evidenziatura dei cambiamenti nel contenuto")
        output = []

        start_new = 0
        end_new = len(linee_file_new) - 1

        start_old = 0
        end_old = len(linee_file_old) - 1

        for nl, line in enumerate(linee_file_new):
            if ("<!-- BEGIN COMPITI -->" in line):
                start_new = nl + 1
            if ("<!-- END COMPITI -->" in line):
                end_new = nl

        for nl, line in enumerate(linee_file_old):
            if ("<!-- BEGIN COMPITI -->" in line):
                start_old = nl + 1
            if ("<!-- END COMPITI -->" in line):
                end_old = nl

        corpo_compiti_new = linee_file_new[start_new:end_new]
        corpo_compiti_old = linee_file_old[start_old:end_old]

        matcher = difflib.SequenceMatcher(None, corpo_compiti_old, corpo_compiti_new)

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if (tag == 'equal'):
                for riga in corpo_compiti_new[j1:j2]:
                    output.append(riga)
            else:
                if (tag == 'insert'):
                    for riga in corpo_compiti_new[j1:j2]:
                        riga = re.sub(r'<((?![\/!])[^>]+(?<!\/))>', '<\\1 style=\'color:green\'>', riga)
                        output.append(riga)
                elif (tag == 'replace'):
                    for riga in corpo_compiti_new[j1:j2]:
                        riga = re.sub(r'<((?![\/!])[^>]+(?<!\/))>', '<\\1 style=\'color:orange\'>', riga)
                        output.append(riga)
                # elif (tag=='delete'):
                #     output.append("<div style='color:red'>---</div>")
        if (start_new > 0):
            output[0:0] = linee_file_new[0:start_new]
        if (end_new < len(linee_file_new) - 1):
            output.extend(linee_file_new[end_new:len(linee_file_new) - 1])
        return output
