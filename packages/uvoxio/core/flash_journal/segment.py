import os

from uvoxio.core.flash_journal.segment_header import SegmentHeader

# Sync support for file systems.
_HAS_OS_SYNC = hasattr(os, "sync")


class Segment:
    """
    Operations on a single journal segment.
    """

    __slots__ = (
        "filename",
        "header",
        "file",
        "write_offset",
    )

    def __init__(self, path, segment_id):
        """
        Args:
            path: segment directory.
            segment_id: Segment ID.
        """

        self.filename = "{}/{:03d}.dat".format(
            path,
            segment_id
        )
        self.header = SegmentHeader(segment_id)
        self.file = None

        self.write_offset = None

    def is_open(self):
        """
        Check whether the segment file is open.
        """

        return self.file is not None

    def open(self):
        """
        Open an existing segment.

        Raises:
            OSError: file system error.
            RuntimeError: the segment is already open.
        """

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.file = open(self.filename, "r+b")

        self.write_offset = self.size()

    def open_only_read(self):

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.file = open(self.filename, "r+b")

    def close(self):
        """
        Close the segment file.

        Repeated calls are allowed.
        """

        if self.file is not None:
            self.file.close()
            self.file = None

    def create(self):

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.header.create()

        self.file = open(self.filename, "w+b")

        try:
            self.save_header()

        finally:
            self.close()

    def activate(self, first_id):

        self.header.activate(first_id)
        self.save_header()

    def save_header(self):
        """
        Write the segment header.
        """

        if self.file is None:
            raise RuntimeError("Segment is not open")

        self.file.seek(0)
        self.file.write(self.header.to_line().encode())
        self._sync(self.file)

    def load_header(self):
        """
        Read the segment header.
        """

        self.file.seek(0)

        line = self.file.readline()

        self.header.from_line(line.decode())

    @staticmethod
    def _sync(file):
        file.flush()

        if _HAS_OS_SYNC:
            os.sync()

    def size(self):
        """
        Return the current segment file size in bytes.
        """

        pos = self.file.tell()
        self.file.seek(0, 2)
        size = self.file.tell()
        self.file.seek(pos)
        return size

    def has_space(self, record_size):
        """
        Check whether there is enough free space for the next record.

        Args:
            record_size: Record size in bytes.

        Returns:

        """
        if record_size - self.size() <= 0:
            return False

        return True

    def seek_end(self):
        """
        Move the file pointer to the end of the file.
        """

        self.file.seek(0, 2)

    def append(self, line):
        """
        Append a record to the end of the segment.

        Args:
            line (str): String without newline characters.

        Returns:
            int: Number of bytes written.

        Raises:
            RuntimeError: If the segment is not open.
            TypeError: If line is not a string.
            ValueError: If the string is empty or contains newline characters.
        """

        if self.file is None:
            raise RuntimeError("Segment is not open")

        if not isinstance(line, str):
            raise TypeError("line must be str")

        if not line:
            raise ValueError("line is empty")

        if "\n" in line or "\r" in line:
            raise ValueError("line must not contain CR/LF")

        self.seek_end()

        written = self.file.write(line)
        written += self.file.write("\n")

        self._sync(self.file)

        self.write_offset += written

        return written

    def peek(self):
        """
        Return the next record without changing the segment state.

        Returns:
            str | None

        Raises:
            RuntimeError:
                If the segment is not open.
                If file structure corruption is detected.
        """

        if self.file is None:
            raise RuntimeError(f"Segment {self.filename} is not open")

        if self.header.unread_record_count == 0:
            return None

        self._seek_read_position()

        line = self.file.readline().decode()
        record_size = len(line)

        if line == "":
            return None

        if line in ("\n", "\r\n"):
            raise RuntimeError("Empty record found")

        return line.rstrip("\r\n"), record_size

    def pop(self):

        result = self.peek()

        if result is None:
            return None

        line, record_size = result

        self.header.read_offset += record_size
        self.header.increment_read_record_count()

        self.save_header()

        return line

    def _seek_read_position(self):
        """
        Move the file pointer to the next record.
        """

        if self.header.read_offset == 0:
            self.file.seek(0)
            self.file.readline()  # Skip the header.
        else:
            self.file.seek(self.header.read_offset)

    def clear(self):
        """
        Clear the segment file.
        """

        self.close()

        os.remove(self.filename)

        self.create()

        self.open()

    def __repr__(self):
        return (
            "Segment(filename={!r}, open={}, header={!r})".format(
                self.filename,
                self.is_open(),
                self.header,
            )
        )
