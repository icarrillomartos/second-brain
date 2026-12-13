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
