from enum import StrEnum, auto


class DocumentNodeType(StrEnum):
    TOC = auto()
    HEADING = auto()
    TEXT = auto()


class DocumentPurpose(StrEnum):
    GENERAL = auto()
    THEORY = auto()
    PRACTICE = auto()
    REQUIREMENTS = auto()
    CURRICULUM = auto()
    ASSESSMENT = auto()
    REFERENCE = auto()
