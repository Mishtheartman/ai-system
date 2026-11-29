from pathlib import Path

import pytest

from casta.app import Casta
from casta.extractor import RuleBasedExtractor

ROOT = Path(__file__).resolve().parent.parent
SYN = ROOT / "data" / "synthetic"
MATTER = "M-001"
USER = "paralegal1"


def make_pdf(path: Path, pages: list[str]) -> None:
    """Write a tiny valid PDF (one line of Helvetica text per page). Avoids needing a PDF library."""
    n = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {n} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * i} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>"
        )
        stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = b"%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)


@pytest.fixture
def app(tmp_path):
    a = Casta(tmp_path / "data", extractor=RuleBasedExtractor())
    a.authorize(MATTER, USER)
    return a


@pytest.fixture
def syn():
    return SYN
