# Generating Report PDFs (collection list / metadata)

> How to generate a report PDF (e.g. list of books in the collection) with
> reportlab, with no system dependency (no global pip, no pandoc/
> weasyprint/libreoffice). Proven: 96 books → 3-page PDF.

## venv setup (once per session)

The host **has no global pip and no pandoc/weasyprint/libreoffice**.
Use `uv` (present) to create a venv and install reportlab:

```bash
# uv pip install inside the venv (there is no pip directly in the venv)
uv venv /tmp/pdfenv --python 3.13
uv pip install --python /tmp/pdfenv/bin/python reportlab
```

reportlab pulls `pillow` as a dependency automatically.

## Script pattern

```python
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Table,
                                TableStyle)

doc = SimpleDocTemplate("./report.pdf", pagesize=A4,
    rightMargin=16*mm, leftMargin=16*mm, topMargin=16*mm, bottomMargin=16*mm,
    title="Title", author="Calibre Web")
story = []
# ... Paragraphs + Table ...
# Footer with page number:
def add_page(canvas, doc):
    canvas.saveState(); canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(A4[0]/2, 9*mm, f"page {doc.page}")
    canvas.restoreState()
doc.build(story, onFirstPage=add_page, onLaterPages=add_page)
```

## Report tables

- `repeatRows=1` on the Table + `BACKGROUND` on the header = the header repeats
  across page breaks.
- `ROWBACKGROUNDS` alternates row colors (zebra).
- Column widths in `mm`: `Table(table_data, colWidths=[12*mm, 100*mm, ...])`.
- To center numbers/years, create a separate ParagraphStyle
  with `alignment=1` and use it in the cells of that column.

## Run

```bash
/tmp/pdfenv/bin/python /tmp/gerar.py && ls -la ./report.pdf
# Check pages without pdfinfo:
python3 -c "d=open('./report.pdf','rb').read(); print(d.count(b'/Type /Page')-d.count(b'/Type /Pages'))"
```

## Data prerequisite

For metadata in Calibre: `calibredb list --fields id,title,authors,
pubdate,publisher --for-machine`. **There is no `isbn` column in the `books`
table**
— ISBN lives in `identifiers`. `publisher` is the field for
the publisher. `pubdate` with the `0101` prefix = unknown year.
