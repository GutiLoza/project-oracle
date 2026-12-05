"""Validate private Unix sockets used by the foreground pilots."""

import os
import stat


def require_private_socket(path):
    directory = path.parent.stat()
    socket = path.lstat()
    if (
        directory.st_uid != os.geteuid()
        or directory.st_mode & 0o077
        or not stat.S_ISSOCK(socket.st_mode)
        or socket.st_uid != os.geteuid()
        or socket.st_mode & 0o077
    ):
        raise ValueError("unsafe_socket_permissions")
