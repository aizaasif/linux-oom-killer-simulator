"""Custom exceptions, so the dashboard can show friendly messages."""


class SimulatorError(Exception):
    """Base class for every expected simulator error."""


class InvalidProcessError(SimulatorError):
    """Bad input such as an empty name or a negative memory size."""


class ProcessNotFoundError(SimulatorError):
    """No running process has the requested PID."""


class InsufficientMemoryError(SimulatorError):
    """The requested memory cannot be given."""
