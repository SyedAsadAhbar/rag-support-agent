import re
from pypdf import PdfReader

# Every page of the guide starts with the same running header, e.g.
#   "Florida Insurance Agency  |  floridainsuranceagency.net  |  (850) 994-9211 Page 3"
# It carries no information, and would add the same noise to every chunk's embedding.
HEADER_RE = re.compile(r"^.*\|.*\|.*Page \d+\s*$")


def clean_page_text(text: str) -> str:
    lines = text.splitlines()
    if lines and HEADER_RE.match(lines[0]):
        lines = lines[1:]
    text = "\n".join(lines)
    text = text.replace("\x7f", "-")          # pypdf turns the PDF's bullet glyph into \x7f
    text = re.sub(r"[ \t]+", " ", text)        # squeeze runs of spaces, keep line breaks
    return text.strip()


def load_pdf(path: str) -> list[dict]:
    """Return a list of {'page': int, 'text': str}, one per non-empty page."""
    reader = PdfReader(path)
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = clean_page_text(page.extract_text() or "")
        if text:
            pages.append({"page": i, "text": text})
    return pages
