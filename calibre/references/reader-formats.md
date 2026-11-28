# Calibre-Web — Supported Formats for Reading in the Browser

Source: `cps/helper.py` → function `check_read_formats(entry)`

## ✅ Supported (direct reading in the browser)

| Format | Extension | Type |
|:--------|:---------|:-----|
| **TXT** | `.txt` | Plain text |
| **PDF** | `.pdf` | Portable document |
| **EPUB** | `.epub` | Standard e-book (IDPF) |
| **KEPUB** | `.kepub` | Kobo extended EPUB |
| **CBZ** | `.cbz` | Comics (ZIP) |
| **CBT** | `.cbt` | Comics (TAR) |
| **CBR** | `.cbr` | Comics (RAR) |
| **DJVU** | `.djvu` | Scanned document |
| **DJV** | `.djv` | Alternative DjVu |

## ❌ NOT supported (requires conversion)

| Format | Reason |
|:--------|:-------|
| **MOBI** | Legacy Amazon format — convert to EPUB |
| **AZW3** | Amazon Kindle format — convert to EPUB |
| **AZW** | Old Amazon format — convert to EPUB |
| **DOC/DOCX** | Word — convert to PDF/EPUB |
| **HTML** | Web page — convert to EPUB/PDF |

## Conversion via Calibre

Calibre-Web can convert on the fly if `ebook-convert` is configured:
- MOBI → EPUB
- AZW3 → EPUB
- Any format supported by Calibre

**Configuration:** Admin → Configuration → "Path to Calibre Binaries" → `/usr/bin`
