"""Errors raised by the client."""


class OspaError(Exception):
    """Base class of all errors of this client."""


class OspaConnectionError(OspaError):
    """The controller could not be reached, or the connection was lost."""


class OspaAuthError(OspaError):
    """The controller answered accessAllowed: false: the password is wrong."""


class OspaNotConnectedError(OspaError):
    """A command was sent while the client was not logged in."""


class OspaCommandNotAllowedError(OspaError):
    """A command is not allowed in the controller's current state."""


class OspaCommandTimeoutError(OspaError):
    """The controller did not confirm a command in time."""
