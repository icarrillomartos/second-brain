"""OS boundaries: real interprocess locks and durable file replacement."""
import errno
import os
import time


def lock_file(stream, blocking=True):
    """Lock byte zero on Windows / the file on Unix until the stream closes.

    Every writer uses the same protocol; never delete a lock file to unlock it.
    Nonblocking contention raises BlockingIOError on both platforms.
    """
    if os.name != 'nt':
        import fcntl
        fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        return
    import msvcrt
    while True:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            if not blocking:
                raise BlockingIOError(exc.errno, 'Another process holds the lock') from exc
            time.sleep(0.05)


def replace_file(source, destination):
    """Same-directory atomic replacement after the caller has flushed the file."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        # REPLACE_EXISTING | WRITE_THROUGH. Windows cannot fsync a directory
        # opened with POSIX os.open; do not silently ignore replacement errors.
        if not move(str(source), str(destination), 0x1 | 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(source, destination)
        directory = os.open(str(destination.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def publish_file(source, destination):
    """Publish flushed bytes atomically without replacing a concurrent file."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        if not move(str(source), str(destination), 0x8):  # WRITE_THROUGH, no REPLACE_EXISTING
            error = ctypes.get_last_error()
            if error in (80, 183):
                raise FileExistsError(str(destination))
            raise ctypes.WinError(error)
    else:
        os.link(source, destination)
        directory = os.open(str(destination.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def publish_bytes(destination, data):
    """Publish a complete small document without exposing a partial final file."""
    import tempfile
    from pathlib import Path
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".publish-", dir=str(destination.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        publish_file(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
