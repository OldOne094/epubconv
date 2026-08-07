"""Shared data models used across stages. Plain dataclasses, no logic beyond computed props."""

from __future__ import annotations

from dataclasses import dataclass, field

Box = tuple[float, float, float, float]  # x0, y0, x1, y1


@dataclass(slots=True)
class OCRWord:
    text: str
    bbox: Box
    conf: float


@dataclass(slots=True)
class TextLine:
    words: list[OCRWord]
    bbox: Box
    text: str = ""
    min_conf: float = 1.0

    @property
    def height(self) -> float:
        return self.bbox[3] - self.bbox[1]

    @property
    def width(self) -> float:
        return self.bbox[2] - self.bbox[0]

    @property
    def center_x(self) -> float:
        return (self.bbox[0] + self.bbox[2]) / 2


@dataclass(slots=True)
class Flagged:
    page: int
    text: str
    conf: float
    bbox: Box
    crop_path: str | None = None


@dataclass(slots=True)
class Paragraph:
    lines: list[TextLine]
    kind: str = "body"  # body | heading1 | heading2 | title
    flagged: list[Flagged] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(l.text for l in self.lines if l.text)


@dataclass(slots=True)
class Chapter:
    title: str
    paragraphs: list[Paragraph] = field(default_factory=list)
    file: str = ""


@dataclass(slots=True)
class Document:
    title: str
    author: str = ""
    chapters: list[Chapter] = field(default_factory=list)
    flagged: list[Flagged] = field(default_factory=list)
