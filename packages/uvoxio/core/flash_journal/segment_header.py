class SegmentHeader:
    """
    Header for a single FlashJournal segment.

    Handles serialization and deserialization
    of the first line in the file.

    Format:

        FJ2|02|001|0|0000000001|0000000010|0000000057|0000000002

    Field descriptions:

        * magic _ _ _ _ _ _ = FJ2
        * version _ _ _ _ _ = 02
        * segment _ _ _ _ _ = 001 — segment sequence number.
        * state _ _ _ _ _ _ = 0 — segment state.
        * first_id _ _ _ _ _= 0000000001 — ID of the first record in the segment.
                                      The single source of truth for the logical order of segments.
                                      The value increases monotonically and never decreases.
                                      It starts at 1 after the journal is formatted.
                                      Counter overflow is considered impossible within
                                      the normal service life of the device.
        * record_count _ _ _= 0000000010 — number of records in the segment.
        * read_offset _ _ _ = 0000000057 — file offset of the first unread record.
        * read_record_count = 0000000002 — number of records already read.
    """

    MAGIC = "FJ2"
    VERSION = 2


    STATE_EMPTY  = 0 # File is empty.
    STATE_ACTIVE = 1 # File is open for writing.
    STATE_CLOSED = 2 # File is closed for writing.

    HEADER_SIZE = 57

    __slots__ = (
        "segment",
        "state",
        "first_id",
        "record_count",
        "read_offset",
        "read_record_count"
    )

    def __init__(self, segment=0):
        self.segment = segment
        self.state = None
        self.first_id = None
        self.record_count = None
        self.read_offset = None
        self.read_record_count = None
        self.reset()

    def reset(self):
        """
        Reset the header to the EMPTY state.
        """
        self.state = self.STATE_EMPTY
        self.first_id = 0
        self.record_count = 0
        self.read_record_count = 0
        self.read_offset = self.HEADER_SIZE

    def create(self):
        """
        Initialize a new segment.
        """
        self.reset()

    def is_empty(self):
        return self.state == self.STATE_EMPTY

    def is_active(self):
        return self.state == self.STATE_ACTIVE

    def is_closed(self):
        return self.state == self.STATE_CLOSED

    def to_line(self):
        """
        Convert the header to a file line.
        """

        return (f"{self.MAGIC}|{self.VERSION:02}|{self.segment:03}|{self.state:01}|" +
                f"{self.first_id:010}|{self.record_count:010}|" +
                f"{self.read_offset:010}|{self.read_record_count:010}\n")

    def from_line(self, line):
        """
        Parse the header line.
        """

        parts = line.rstrip("\n").split("|")

        if len(parts) != 8:
            raise ValueError("Invalid header format")

        magic = parts[0]
        version = int(parts[1])
        segment = int(parts[2])
        state = int(parts[3])
        first_id = int(parts[4])
        record_count = int(parts[5])
        read_offset = int(parts[6])
        read_record_count = int(parts[7])

        self._validate_header(
            magic,
            version,
            segment,
            state,
            first_id,
            record_count,
            read_offset,
            read_record_count
        )

        self.segment = segment
        self.state = state
        self.first_id = first_id
        self.record_count = record_count
        self.read_offset = read_offset
        self.read_record_count = read_record_count

    def _validate_header(
            self,
            magic,
            version,
            segment,
            state,
            first_id,
            record_count,
            read_offset,
            read_record_count
    ):
        """Validate the header."""

        if magic != self.MAGIC:
            raise ValueError(f"Invalid magic: {magic}")

        if version != self.VERSION:
            raise ValueError(f"Unsupported version: {version}")

        if state not in (
                self.STATE_EMPTY,
                self.STATE_ACTIVE,
                self.STATE_CLOSED,
        ):
            raise ValueError(f"Invalid state: {state}")

        if segment < 0:
            raise ValueError(f"segment={segment} must be >= 0")

        if first_id < 0:
            raise ValueError(f"first_id={first_id} must be >= 0")

        if record_count < 0:
            raise ValueError(f"record_count={record_count} must be >= 0")

        if read_offset < 0:
            raise ValueError(f"read_offset={read_offset} must be >= 0")

        if read_record_count < 0:
            raise ValueError(f"read_record_count={read_record_count} must be >= 0")

    def copy(self):
        other = SegmentHeader(self.segment)
        other.state = self.state
        other.first_id = self.first_id
        other.record_count = self.record_count
        other.read_offset = self.read_offset
        other.read_record_count = self.read_record_count
        return other
    
    def increment_record_count(self):
        """
        Increment the segment record count by one.
        """

        self.record_count += 1

    def increment_read_record_count(self):
        """
        Increment the number of records read.
        """

        self.read_record_count += 1

    @property
    def unread_record_count(self):
        """
        Number of unread records remaining in the segment.
        """

        return self.record_count - self.read_record_count

    def is_exhausted(self):
        """
        Return True if all records in the segment have been read.
        """

        return self.read_record_count == self.record_count

    def activate(self, first_id):
        self.state = self.STATE_ACTIVE
        self.first_id = first_id
        self.record_count = 0
        self.read_offset = self.HEADER_SIZE
        self.read_record_count = 0
    
    def close(self):
        self.state = self.STATE_CLOSED
    
    def clear(self):
        self.state = self.STATE_EMPTY
        self.first_id = 0
        self.record_count = 0
        self.read_offset = self.HEADER_SIZE
        self.read_record_count = 0

    def __repr__(self):
        return (
            "SegmentHeader("
            "segment={}, "
            "state={}, "
            "first_id={}, "
            "record_count={}, "
            "read_offset={}, "
            "read_record_count={})"
        ).format(
            self.segment,
            self.state,
            self.first_id,
            self.record_count,
            self.read_offset,
            self.read_record_count
        )