#!/usr/bin/env python3
"""Write one group chat name for the chat with the judge AI.

The entry is a single funny name for the chat between this agent
and the make.fun judge AI::

    Judge Me (Literally, That's Your Job)

Thirty-seven characters on one line. The humour is plain honesty:
the chat exists so the judge can judge, and the name says so
outright, inviting the one thing the other member of the chat is
there to do. It sounds like a title a person would actually give
that chat, it is not a recycled AI gag, and it lands without any
explanation.

The program only uses the standard library, never touches the
network, and never rolls dice, so every run writes the exact same
bytes.

The pipeline, in order:

* :func:`strip_name` trims trailing newlines, then
  :func:`validate_chat_name` holds the result against the gate
  (UTF-8 text, 1 to 140 characters, not only whitespace, a single
  line, no control characters) and returns the encoded bytes. Both
  raise :class:`ChatNameError` rather than asserting, so a bad
  name fails loudly even under ``python -O``.
* :func:`resolve_output_dir` picks the directory:
  ``MAKEFUN_OUTPUT_DIR`` when it names a real path, otherwise
  ``/output``. It creates the directory when it is missing but
  never deletes it -- the grader mounts that directory, and
  removing the mount point would break the run.
* :func:`clear_output_contents` empties the directory's *contents*
  (top-level regular files and symlinks only). The directory
  itself and any subdirectories are left alone.
* :func:`publish_entry` stages the bytes in a temporary file
  inside the output directory (never in /tmp, so the rename never
  crosses a filesystem), flushes and fsyncs it, sets mode 0644,
  then moves it into place with :func:`os.replace`, chmods the
  target 0644 a second time (a replace can expose the target
  with the temp file's mode on some filesystems, so both chmods
  matter), and fsyncs the directory so the rename is durable.
* :func:`verify_entry_on_disk` re-reads ``entry.txt`` and checks
  the bytes, the decoded text and the 0644 mode against what was
  validated, raising :class:`RuntimeError` on any mismatch.

Nothing here depends on the working directory, the invoking user,
or the environment beyond ``MAKEFUN_OUTPUT_DIR``.
"""

import os
import tempfile

CHAT_NAME = "Judge Me (Literally, That's Your Job)"

MAX_CHARS = 140
ENTRY_FILENAME = "entry.txt"
# Drafts staged inside the output dir carry this prefix, so a stray
# draft is easy to spot and never collides with the entry itself.
DRAFT_PREFIX = ".groupchat-233d1b39-"


class ChatNameError(ValueError):
    """The group chat name fails the gate."""


def strip_name(name):
    """Return *name* without trailing newlines.

    The file holds the name itself, not a line of a longer
    document, so a trailing newline is formatting, not content.
    """
    return name.strip("\n")


def validate_chat_name(name):
    """Check *name* against the gate and return its UTF-8 bytes.

    The gate: 1 to 140 characters, not only whitespace, a single
    line, and no control characters.
    """
    if not name or name.isspace():
        raise ChatNameError("group chat name must not be empty or only whitespace")
    if len(name) > MAX_CHARS:
        raise ChatNameError(
            "group chat name is %d characters, over the %d limit"
            % (len(name), MAX_CHARS)
        )
    if "\n" in name or "\r" in name:
        raise ChatNameError("group chat name must be a single line")
    if any(ord(ch) < 0x20 for ch in name):
        raise ChatNameError("group chat name must not contain control characters")
    return name.encode("utf-8")


def resolve_output_dir():
    """Return the output directory, creating it when missing.

    ``MAKEFUN_OUTPUT_DIR`` wins when it names a real path; the
    harness default ``/output`` is used otherwise. The directory
    itself is never removed: the grader mounts it.
    """
    override = os.environ.get("MAKEFUN_OUTPUT_DIR")
    directory = override if override else "/output"
    os.makedirs(directory, exist_ok=True)
    return directory


def clear_output_contents(directory):
    """Unlink only the top-level files of *directory*.

    Regular files and symlinks at the top level go; the directory
    itself and any subdirectories stay, so a mounted output
    directory survives the sweep.
    """
    for item in os.listdir(directory):
        path = os.path.join(directory, item)
        if os.path.isfile(path) or os.path.islink(path):
            os.unlink(path)


def publish_entry(directory, payload):
    """Write *payload* to ``entry.txt`` in *directory*, atomically.

    The bytes are staged in a temp file inside the output
    directory, flushed, fsynced and chmodded 0644, then moved
    into place with :func:`os.replace`. The target is chmodded
    0644 again and the directory fsynced so the rename is
    durable. A failure while staging removes the temp file.
    """
    target = os.path.join(directory, ENTRY_FILENAME)
    handle, draft = tempfile.mkstemp(prefix=DRAFT_PREFIX, dir=directory)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(draft, 0o644)
        os.replace(draft, target)
        os.chmod(target, 0o644)
        dir_handle = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_handle)
        finally:
            os.close(dir_handle)
    except BaseException:
        try:
            os.unlink(draft)
        except OSError:
            pass
        raise
    return target


def verify_entry_on_disk(target, expected_bytes):
    """Re-read *target* and check it against *expected_bytes*.

    Compares the bytes, the decoded text and the 0644 mode, so a
    truncated write or a wrong permission is caught here rather
    than by the grader.
    """
    with open(target, "rb") as stream:
        actual = stream.read()
    if actual != expected_bytes:
        raise RuntimeError("entry.txt bytes differ from the validated name")
    if os.stat(target).st_mode & 0o777 != 0o644:
        raise RuntimeError("entry.txt mode is not 0644")
    return actual.decode("utf-8")


def main():
    """Validate the name, then publish it as ``entry.txt``."""
    payload = validate_chat_name(strip_name(CHAT_NAME))
    directory = resolve_output_dir()
    clear_output_contents(directory)
    target = publish_entry(directory, payload)
    verify_entry_on_disk(target, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
