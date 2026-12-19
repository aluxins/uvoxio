from uvoxio.core.helpers import makedirs

from uvoxio.core.flash_journal.segment import Segment
from uvoxio.core.flash_journal.segment_header import SegmentHeader


class FlashJournal:
    """
    Message journal that persists data in flash memory.

    The journal consists of several fixed-size segments. At any
    given time, only one segment is in the ACTIVE state and is
    used to write new messages.

    When the active segment becomes full, writing automatically continues
    in the next segment.

    Two operating modes are supported:

    * Linear (circular=False)
        After all segments are full, further writes are not possible and
        a FlashJournalError exception is raised.

    * Circular (circular=True)
        After all segments are full, the oldest data is automatically
        overwritten by new messages.

    Each message is assigned a monotonically increasing record ID,
    which is used to restore the segment sequence after a
    device reboot.

    The class provides:
        * automatic journal state recovery;
        * segment integrity checks;
        * sequential message writing;
        * reading messages in write order;
        * circular overwrite support.
    """

    def __init__(
            self,
            path,
            segment_count=4,
            segment_size=4096,
            circular=False,
            recovery=True
    ):
        """
        Create a journal instance.

        Args:
            path (str):
                Directory where segment files are stored.

            segment_count (int):
                Number of journal segments.
                Must be at least two.

            segment_size (int):
                Maximum segment file size in bytes,
                including the header and all messages.

            circular (bool):
                Journal operating mode.

                False — linear journal. After all segments are full,
                writing stops and an exception is raised.

                True — circular journal. After all segments are full,
                the oldest segments are automatically cleared and
                reused.

            recovery (bool):
                Automatically recover if files are corrupted.

        Raises:
            ValueError:
                Invalid constructor arguments were provided.
        """

        if segment_count < 1:
            raise ValueError("segment_count must be >= 1")

        if segment_size < 256:
            raise ValueError("segment_size must be >= 256")

        self.path = path.rstrip("/")

        self.segment_count = segment_count
        self.segment_size = segment_size
        self.circular = circular
        self.recovery = recovery

        # All journal segments
        self.segments = []

        # Segment used for writing
        self.write_segment = None

        # Segment used for reading
        self.read_segment = None

        # Next message ID
        self.next_record_id = 1

        # Message counter
        self.record_count = 0


    #####################
    # Open              #
    #####################

    def open(self):

        # Create the journal directory.
        self._makedirs(self.path)

        self.segments.clear()

        for segment_id in range(self.segment_count):

            segment = Segment(self.path, segment_id)

            self.segments.append(segment)

            try:
                segment.open()
            except OSError:
                segment.create()
                segment.open()

            segment.load_header()

        try:
            self.recover()

        except Exception as e:
            self.format()
            raise FlashJournalError(e)

    @staticmethod
    def _makedirs(path):
        """
        Create a directory along with all missing
        parent directories.
        """

        try:
            makedirs(path)

        except OSError as e:
            raise FlashJournalError(e)

    def recover(self):
        """
        Restore the journal state after opening the segments.

        Raises:
            FlashJournalError: the journal is corrupted and cannot be recovered.
        """

        self._validate_segments()

        empty, active, closed = self._classify_segments()

        self._validate_state_counts(
            empty,
            active,
            closed,
        )

        used = self._get_used_segments(
            active,
            closed,
        )

        self._validate_record_sequence(
            used,
        )

        self._restore_segments(
            used,
        )

        self._restore_next_record_id()

        self._restore_record_count()

    def _get_used_segments(
            self,
            active_segments,
            closed_segments,
    ):
        """
        Return the used segments in logical order.

        Args:
            active_segments: list of ACTIVE segments.
            closed_segments: list of CLOSED segments.

        Returns:
            list: list of used segments,
                sorted by first_id.
        """

        used_segments = closed_segments + active_segments

        used_segments.sort(
            key=lambda segment: segment.header.first_id
        )

        return used_segments

    def _restore_segments(self, used_segments):
        """
        Restore the journal working pointers.

        Args:
            used_segments: used segments
                in logical order.
        """

        if used_segments:
            self.read_segment = used_segments[0]
            self.write_segment = used_segments[-1]
        else:
            self.read_segment = self.segments[0]
            self.write_segment = self.segments[0]

    def _restore_next_record_id(self):

        header = self.write_segment.header

        if header.is_empty():
            self.next_record_id = 1
        else:
            self.next_record_id = (
                header.first_id +
                header.record_count
            )

    def _restore_record_count(self):
        """
        Restore the number of unread records.
        """

        self.record_count = 0

        for segment in self.segments:
            self.record_count += (
                segment.header.unread_record_count
            )

    #####################
    # Validate          #
    #####################

    def _validate_segments(self):
        """
        Validate each segment.
        """

        for segment in self.segments:
            self._validate_segment(segment)

    def _validate_segment(self, segment):

        header = segment.header

        if header.state == header.STATE_EMPTY:
            self._validate_empty_invariants(segment)

        elif header.state == header.STATE_ACTIVE:
            self._validate_active_invariants(segment)

        elif header.state == header.STATE_CLOSED:
            self._validate_closed_invariants(segment)

        else:
            raise FlashJournalError(...)

    def _validate_empty_invariants(self, segment):
        """Check the invariants of an empty segment."""

        header = segment.header

        if header.record_count != 0:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires record_count == 0"
            )

        if header.first_id != 0:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires first_id == 0"
            )

        if header.read_offset != header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires read_offset == HEADER_SIZE, not {header.read_offset}"
            )

        if segment.write_offset != header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires write_offset == HEADER_SIZE, not {segment.write_offset}"
            )

    def _validate_active_invariants(self, segment):
        """Check the invariants of an active segment."""

        header = segment.header

        if header.read_offset < header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"read_offset before header"
            )

        if segment.write_offset > self.segment_size:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"write_offset outside segment"
            )

        if header.read_offset > segment.write_offset:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"read_offset exceeds write_offset"
            )

    def _validate_closed_invariants(self, segment):
        """Check the invariants of a closed segment."""

        self._validate_active_invariants(segment)

    def _classify_segments(self):
        """
        Group segments by state.

        Returns:
            tuple:
                (
                    empty_segments,
                    active_segments,
                    closed_segments
                )
        """

        empty_segments = []
        active_segments = []
        closed_segments = []

        for segment in self.segments:

            state = segment.header.state

            if state == SegmentHeader.STATE_EMPTY:
                empty_segments.append(segment)

            elif state == SegmentHeader.STATE_ACTIVE:
                active_segments.append(segment)

            elif state == SegmentHeader.STATE_CLOSED:
                closed_segments.append(segment)

            else:
                raise FlashJournalError(
                    "Unknown segment state: {}".format(state)
                )

        return (
            empty_segments,
            active_segments,
            closed_segments,
        )

    def _validate_state_counts(
            self,
            empty_segments,
            active_segments,
            closed_segments,
    ):
        """
        Check the allowed number of segments in each state.
        """

        if len(active_segments) > 1:
            raise FlashJournalError(
                "Journal contains multiple ACTIVE segments."
            )

        if closed_segments and not active_segments:
            raise FlashJournalError(
                "Journal contains CLOSED segments without ACTIVE segment."
            )

        used = len(active_segments) + len(closed_segments)

        if used == 0:

            if len(empty_segments) != self.segment_count:
                raise FlashJournalError(
                    "Empty journal must contain only EMPTY segments."
                )

            return

        if len(active_segments) != 1:
            raise FlashJournalError(
                "Non-empty journal must contain exactly one ACTIVE segment."
            )

    def _validate_record_sequence(self, used_segments):
        """
        Validate the sequence of record IDs.
        """

        if not used_segments:
            return

        previous = used_segments[0]

        for current in used_segments[1:]:

            expected = (
                    previous.header.first_id +
                    previous.header.record_count
            )

            if current.header.first_id != expected:
                raise FlashJournalError(
                    "Broken record sequence."
                )

            previous = current

        if used_segments[-1].header.state != SegmentHeader.STATE_ACTIVE:
            raise FlashJournalError(
                "Last segment must be ACTIVE."
            )


    #####################
    # Append            #
    #####################

    def append(self, line):
        """
        Append a record to the journal.

        Args:
            line (str): String without newline characters.

        Returns:
            bool: True — the entry has been added, False — it hasn’t.

        Raises:
            FlashJournalError:
                If the journal is full and circular=False.
        """

        written = self._append(line)

        self.write_segment.save_header()

        return written > 0

    def append_batch(self, lines):
        """
        Append multiple records to the journal.

        Args:
            lines (list[str]): Batch of messages.

        Returns:
            int: Number of records appended.

        Raises:
            FlashJournalError:
                If the journal is full and circular=False.
        """

        if not lines:
            return 0

        written = 0

        for line in lines:
            if self._append(line):
                written += 1

        self.write_segment.save_header()

        return written

    def _append(self, line):

        self._ensure_write_segment(line)

        segment = self.write_segment

        if self.write_segment.header.is_empty():
            self.write_segment.header.activate(self.next_record_id)

        written = segment.append(line)

        self.write_segment.header.increment_record_count()

        self.next_record_id += 1

        self.record_count += 1

        return written

    def _next_segment(self, segment):
        """
        Return the next physical segment.
        """

        index = (segment.header.segment + 1) % self.segment_count
        return self.segments[index]

    def _prev_segment(self, segment):
        """
        Return the previous physical segment.
        """

        index = (segment.header.segment - 1) % self.segment_count
        return self.segments[index]

    def _ensure_write_segment(self, line):
        """
        Switch segments.
        """

        if self.write_segment.has_space(self.segment_size - len(line)):
            return

        self._close_write(self.write_segment)

        if self.write_segment != self.read_segment:
            self.write_segment.close()

        next_segment = self._next_segment(self.write_segment)

        if next_segment.header.is_empty():
            next_segment.activate(self.next_record_id)

        elif next_segment.header.is_closed():
            if not self.circular:
                raise FlashJournalError("Journal full error")

            next_segment.clear()
            next_segment.activate(self.next_record_id)

        else:
            raise FlashJournalError("ACTIVE segment found")

        if next_segment is self.read_segment:
            """self.read_segment = self._next_used_segment(
                self.read_segment
            )"""

            self.read_segment = self._next_segment(self.read_segment)

            if not self.read_segment.is_open():
                self.read_segment.open_only_read()

        self.write_segment = next_segment

    def _close_write(self, segment):
        segment.header.close()
        segment.save_header()


    #####################
    # Peek              #
    #####################

    def peek(self):
        """
        Read the first unread record without removing it.

        Returns:
            tuple | None:
                (record, record_size) if a record exists.

                record (str) — record contents without CR/LF characters.
                record_size (int) — record size in bytes, including
                line ending characters.

                None if the journal is empty.
        """

        if self.is_empty():
            return None

        return self.read_segment.peek()

    #####################
    # Pop              #
    #####################

    def pop(self):
        """
        Get and remove the next record.

        Returns:
            str | None:
                The next record, or None if the journal is empty.
        """

        if self.is_empty():
            return None

        record = self.read_segment.pop()

        self.read_segment.save_header()

        self.record_count -= 1

        if self.record_count == 0:
            return record

        if self.read_segment.header.is_exhausted():
            """self.read_segment = self._next_used_segment(
                self.read_segment
            )"""
            self.read_segment = self._next_segment(self.read_segment)

            if not self.read_segment.is_open():
                self.read_segment.open_only_read()

        return record

    def _next_used_segment(self, current_segment):
        """
        Return the next used segment.

        Args:
            current_segment (Segment): Current segment.

        Returns:
            Segment: Next used segment.

        Raises:
            FlashJournalError:
                If the current segment is not among the used segments.
                If no next used segment exists.
        """

        empty, active, closed = self._classify_segments()

        used_segments = self._get_used_segments(
            active,
            closed,
        )

        try:
            index = used_segments.index(current_segment)

        except ValueError:
            raise FlashJournalError(
                "Current segment is not a used segment."
            )

        if index + 1 >= len(used_segments):
            raise FlashJournalError(
                "Next used segment does not exist."
            )

        return used_segments[index + 1]

    def is_empty(self):
        """
        Check whether the journal is empty.

        Returns:
            bool: True if the journal contains no unread records.
        """

        return self.record_count == 0


    #####################
    # Format and repair #
    #####################

    def format(self):
        """
        Completely erase the contents of all segments
        and create a new empty journal.
        """

        for segment in self.segments:
            segment.clear()


    def __len__(self):
        """
        Return the number of messages in the journal.
        """

        return self.record_count

    def __repr__(self):
        return (
            "FlashJournal("
            "path={!r}, "
            "segment_count={}, "
            "segment_size={}, "
            "circular={}, "
            "next_record_id={}, "
            "read_segment={}, "
            "write_segment={})"
        ).format(
            self.path,
            self.segment_count,
            self.segment_size,
            self.circular,
            self.next_record_id,
            self.read_segment.header.segment if self.read_segment else None,
            self.write_segment.header.segment if self.write_segment else None,
        )

    def stats(self):
        return self


class FlashJournalError(Exception):
    pass