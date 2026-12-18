"""Optional A4 edition of the three checked design-review sheets.

Requires Inkscape, DejaVu Sans, Noto Sans CJK SC and pypdf. The SVGs are the authoritative,
deterministically regenerated sheets. A PDF from a different graphics/font
version may not have identical bytes. Check the graphics and embedded text.
"""
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
FILES = (
    "AR01-kitchen.svg",
    "AR02-laundry.svg",
    "AR03-guest.svg",
)


def main():
    with tempfile.TemporaryDirectory(prefix="176-f01-a4-") as tmp:
        book = PdfWriter()
        for f, needles in zip(FILES, (("厨房北排", "X3200", "40,500"),
                                       ("洗烘阳台", "691.5", "725"),
                                       ("客房床柜", "620", "938"))):
            p = Path(tmp) / Path(f).with_suffix(".pdf").name
            subprocess.run(
                ["inkscape", str(HERE/f), f"--export-filename={p}"],
                check=True, capture_output=True, timeout=60,
            )
            r = PdfReader(p)
            if len(r.pages) != 1:
                raise ValueError(f"Expected one sheet: {f}")
            page = r.pages[0]
            if abs(float(page.mediabox.width)-841.9) > 1 or abs(float(page.mediabox.height)-595.3) > 1:
                raise ValueError(f"Not an A4 landscape page: {f}")
            text = unicodedata.normalize("NFKC", page.extract_text())
            compact = "".join(text.split())
            if "\ufffd" in text or any(s not in compact for s in (f[:4]+"|HOLD", *needles)):
                raise ValueError(f"Review text not extractable: {f}")
            book.add_page(page)
        book.add_metadata({"/Title": "176furnish F01 建筑专业协调：柜体和设备复验", "/Subject": "设计协调 / 不用于施工"})
        book.write(HERE/"F01-建筑柜体与设备复验.pdf")


if __name__ == "__main__":
    main()
