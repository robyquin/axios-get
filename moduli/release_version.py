#!python
"""
Tool di confronto e manipolazione di stringhe versione.

:Author: Roberto Quintiliani
:Copyright: Copyright (c) Roberto Quintiliani
:License: MIT

"""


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
