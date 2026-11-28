# Dedup Disaster — Title Normalization Removing Series Books

## The Problem

An automated dedup script used aggressive title normalization that removed
subtitles (everything after `:`, `-`, `_`), punctuation, articles, and
accents. This caused **different books in the same series** to be grouped
as duplicates.

## What Was Lost

| Series | Books Removed | Books Kept |
|--------|--------------|------------|
| Torre Negra Vol 1-6 | IDs 979, 980, 982, 983, 984 | ID 981 (Vol 3) |
| Cronicas Saxonicas | IDs 901, 903, 904 | ID 902 |
| O Capital Vol 1 e 2 | IDs 1125, 1132, 1625 | ID 1626 |
| Cronicas de Artur | ID 899 | ID 898 |
| Senhor dos Aneis | ID 1609 | ID 1608 |
| Da Terra a Lua (so Julio) | ID 1108 | ID 1109 (multi-author) |
| Rangers Ponte em Chamas | ID 1085 | ID 1088 |

### Script that caused it

The dedup script (`/tmp/dedup.py` on host, `/tmp/dedup.py` in container)
used title normalization that was too aggressive. It also deleted the `.trash_dedup`
folder at the end (`rm -rf`), making recovery impossible from trash.

### Total damage

- **895 -> 714** = 181 books removed
- **108** of the removals were real duplicates ✅
- **~16** were series books wrongly removed ❌
- **~57** were Microsoft Word .doc junk or messy organization

## Recovery

The user restored the lost books by copying them back from another server.
They appeared on disk as **orphan folders** (new IDs, not in DB).

### Recovery steps taken

1. Identified 24 orphan folders (IDs on disk but not in DB)
2. Compared each against DB by normalized title + author
3. 11 were genuinely NEW (didn't exist in DB): imported via `calibredb add`
4. 13 were DUPLICATES (existed in DB): deleted from disk
5. Result: DB went from 714 to 719 (+5 net, some were true new books)

### Books that could NOT be recovered from this batch

The Torre Negra volumes 1-6 and some other series books were not among the
24 orphan folders. They would need to come from a different backup.

## Lesson

**Never** automatically delete books grouped by normalized title without
human validation. Always show the user the candidates first.
