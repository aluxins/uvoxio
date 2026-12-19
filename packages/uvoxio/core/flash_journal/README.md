# FlashJournal

**FlashJournal** is a MicroPython library that implements a fault-tolerant message journal in Flash memory.

The journal consists of several fixed-size files (segments). Each segment contains a service header and records. After a device reboot, the journal automatically restores its state without rescanning all messages.

Two operating modes are supported:

- **Linear journal** — writing stops when all segments are full.
- **Circular journal** — the oldest messages are automatically replaced with new ones.

---

# Features

- Simple architecture
- Minimal RAM usage
- Automatic recovery after reboot
- Segment integrity checks
- Sequential message identifiers
- No database required
- Suitable for MQTT queues, logging, and event storage

---

# Journal Structure

```text
FlashJournal
│
├── Segment 0
│      │
│      ├── Header
│      └── Records
│
├── Segment 1
│      │
│      ├── Header
│      └── Records
│
├── Segment 2
│      │
│      ├── Header
│      └── Records
│
└── Segment N
       │
       ├── Header
       └── Records
```

Each segment has one of three states:

```text
EMPTY
    │
    ▼
ACTIVE
    │
    ▼
CLOSED
```

At any given time, there is **exactly one ACTIVE segment**.

---

# Journal Operation

```text
Appending messages

Segment0        Segment1        Segment2

ACTIVE
██████████

        ↓

CLOSED          ACTIVE
██████████      ███████

                ↓

CLOSED          CLOSED          ACTIVE
██████████      ██████████      █████
```

In circular mode, after the last segment becomes full, writing continues from the first segment:

```text
Segment0        Segment1        Segment2

ACTIVE          CLOSED          CLOSED
████            ██████████      ██████████
```

In linear mode, the following exception is raised:

```text
FlashJournalError("Journal full")
```

---

# FlashJournal Operation Diagram

                    append()

         ┌───────────────────────────┐
         │ Is there available space? │
         └──────────────┬─────────┬──┘
                        │         │
                    Yes │       No│
                        │         │
                        ▼         │
                 Append record    │
                        │         │
                        ▼         │
                  Remain ACTIVE   │
                                  │
                                  ▼
                       Close ACTIVE segment
                                  │
                                  ▼
                    Select the next segment
                                  │
             ┌────────────────────┼────────────────────┐
             ▼                    ▼                    ▼
           EMPTY               CLOSED               ACTIVE
             │                    │                    │
             ▼                    ▼                    ▼
         activate()      clear()+activate()          Error
             │                    │
             └────────────┬───────┘
                          │
                          ▼
                    Continue writing
---

# Usage Example

```text
from flash_journal import FlashJournal

journal = FlashJournal(
    "/flash",
    segment_count=4,
    segment_size=4096,
    circular=False
)

journal.open()

journal.append("Hello")
journal.append("World")

print(journal.peek())

print(journal.pop())

journal.close()
```

---

# Recovery After Reboot

No special action is required.

```text
journal = FlashJournal("/flash")
journal.open()
```

When opened, the library automatically:

- detects existing segments;
- verifies their integrity;
- identifies the active segment;
- restores the next record identifier.

---

# Architecture

```text
FlashJournal
    │
    ├── Segment
    │       │
    │       └── SegmentHeader
    │
    ├── Segment
    │       │
    │       └── SegmentHeader
    │
    └── ...
```

### FlashJournal

Manages the journal as a whole.

Responsibilities:

- journal recovery;
- selecting a segment for writing;
- switching between segments;
- reading messages.

### Segment

Represents a single segment file.

Responsibilities:

- writing messages;
- reading messages;
- clearing a segment;
- storing the header.

### SegmentHeader

Stores segment metadata.

Contains:

- segment state;
- first record identifier;
- number of records;
- read offset.

---

# Operating Modes

## Linear

```text
EMPTY
 ↓
ACTIVE
 ↓
CLOSED
 ↓
FlashJournalError
```

## Circular

```text
EMPTY
 ↓
ACTIVE
 ↓
CLOSED
 ↓
clear()
 ↓
ACTIVE
```

---

# Requirements

- MicroPython
- LittleFS or FAT filesystem
- File-write support

---

# License

MIT
