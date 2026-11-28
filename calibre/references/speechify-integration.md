# Speechify + Calibre — Integration

> How to get Calibre books into Speechify (speechify.ai)

## Speechify has TWO separate products

### Speechify App (app.speechify.com)
- Manages a **document library** (EPUB, PDF, MOBI, DOCX)
- Reads aloud with AI voices
- Accepts direct upload, Google Drive, Dropbox, iCloud, URL, Chrome extension
- **Has no public API** for programmatic upload

### Speechify AI API (api.speechify.ai)
- Generates audio from **text** (pure TTS)
- Max 2,000 chars/synthesis / 20,000 chars/streaming
- **No document upload endpoint**
- Does not add anything to the app library

## Integration Routes

### A) Google Drive Sync ✅ (recommended, batch)
1. Sync the Calibre EPUBs/PDFs to a folder in Google Drive
2. Connect Google Drive to Speechify (Settings → Import)
3. Books appear automatically in the Speechify library
4. Automatable with `rclone` or sync scripts

### B) URL Import ⚠️ (individual)
1. Export the Calibre book to an accessible URL (e.g. Calibre-Web + reverse proxy)
2. Speechify App → "+ New" → "Web Link" → paste the URL
3. Works for individual books, not batch

### C) Reverse Engineering 🕵️ (technical, fragile)
- Inspect the POST calls that `app.speechify.com` makes on upload
- Reproduce with curl/script
- **Risk:** breaks with frontend updates

### D) Chrome Extension ❌ (manual)
- The Speechify Chrome Extension reads web pages
- Open the book in the Calibre-Web reader + enable the extension
- Not automatable, requires an open browser

### E) TTS API → MP3 🎧 (alternative)
1. Extract the book text (calibredb export → HTML → text)
2. Send chunks to the Speechify AI API (`POST /v1/audio/speech`)
3. Reassemble the MP3s
4. **Limitation:** 20K chars per request — complex chunking + reassembly
5. Does not add to the Speechify library — generates a standalone audio file

## Speechify API (TTS)

```
POST https://api.speechify.ai/v1/audio/speech
Authorization: Bearer <token>
Content-Type: application/json

{
  "input": "Texto aqui (max 2000 chars)",
  "voice_id": "geffen_32",
  "audio_format": "mp3",
  "model": "simba-multilingual"
}
```

**Models:**
- `simba-english` — English (default)
- `simba-multilingual` — 30+ languages
- `simba-3.2` — streaming, lower latency

**pt-BR voice:** Cristiane (`cristiane_...`) — confirm IDs via `GET /v1/voices`

**Limits:** Rate limit via headers `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`

## Conclusion

| Route | Automatable | Coverage | Robustness |
|:-----|:-------------:|:---------:|:--------:|
| Google Drive sync | ✅ | Batch | High |
| URL import | ⚠️ | Individual | Medium |
| Reverse engineer | ✅ | Batch | Low |
| Chrome ext | ❌ | Individual | N/A |
| TTS API | ✅ | Audio only | Medium |
