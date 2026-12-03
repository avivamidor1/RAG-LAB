"""Catalog of PDF sources for the corpus.

Every file we ingest is listed here with its provenance. Keeping this explicit
(instead of crawling) means the corpus is reproducible and every chunk we later
retrieve can be traced back to an exact file, edition, and publisher.
"""

from dataclasses import dataclass

ITTF_DOCS = "https://documents.ittf.sport/sites/default/files/public"


@dataclass(frozen=True)
class PdfSource:
    source: str  # corpus family: "rulebook" | "larc"
    edition: str  # human label, e.g. "2025" or "2017A"
    year: int  # year the edition applies to (used later for time filtering)
    url: str
    publisher: str  # "ittf" (official) or "mirror:<site>" (third-party copy)


RULEBOOKS = [
    PdfSource("rulebook", "2018", 2018, "https://www.megaspin.net/rules/pdf/2018/ittf-rules-all.pdf", "mirror:megaspin.net"),
    PdfSource("rulebook", "2020", 2020, "https://www.megaspin.net/rules/pdf/2020/ittf-rules-all.pdf", "mirror:megaspin.net"),
    PdfSource("rulebook", "2021", 2021, f"{ITTF_DOCS}/2021-08/2021ITTFHandbook_v2_clean_version_1.pdf", "ittf"),
    PdfSource("rulebook", "2022", 2022, "https://www.megaspin.net/rules/pdf/2022/ittf-rules-all.pdf", "mirror:megaspin.net"),
    PdfSource("rulebook", "2023", 2023, f"{ITTF_DOCS}/2023-09/2023_ITTF_Statutes_clean_version2_2023-09-01_2.pdf", "ittf"),
    PdfSource("rulebook", "2024", 2024, f"{ITTF_DOCS}/2024-02/2024_ITTF_Statutes_clean_version.pdf", "ittf"),
    PdfSource("rulebook", "2025", 2025, f"{ITTF_DOCS}/2025-02/2025_ITTF_Statutes_clean_version.pdf", "ittf"),
    PdfSource("rulebook", "2026", 2026, f"{ITTF_DOCS}/2026-02/2026_Statutes_v1_consolidated_clean.pdf", "ittf"),
]

# List of Authorised Racket Coverings. The ITTF publishes it on a JS-only
# equipment site, so we use PDF copies republished by national federations.
LARC = [
    PdfSource("larc", "2016B", 2016, "https://www.pongiste.fr/wp-content/uploads/2016/10/LARC_2016B.pdf", "mirror:pongiste.fr"),
    PdfSource("larc", "2017A", 2017, "https://www.pongiste.fr/wp-content/uploads/2017/04/LARC_2017A.pdf", "mirror:pongiste.fr"),
    PdfSource("larc", "2018B", 2018, "https://www.httv.de/media/000/Schiedsrichter/Material_SR-Einsatz/LARC_2018B_03.pdf", "mirror:httv.de"),
    PdfSource("larc", "2026-04", 2026, "https://sr.bttv.de/fileadmin/bttv/media/SR/pdf/LARC_2026_04_NEW.pdf", "mirror:bttv.de"),
]

ALL_PDFS = RULEBOOKS + LARC
