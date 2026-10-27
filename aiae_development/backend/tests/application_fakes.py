class StartupFailure(RuntimeError):
    pass


class CleanupFailure(RuntimeError):
    pass


class ServingFailure(RuntimeError):
    pass


class FakeDatabase:
    def __init__(
        self,
        *,
        check_error: Exception | None = None,
        disconnect_error: Exception | None = None,
    ) -> None:
        self.check_error = check_error
        self.disconnect_error = disconnect_error
        self.events: list[str] = []

    async def connect(self) -> None:
        self.events.append("connect")

    async def check_connection(self) -> None:
        self.events.append("check")
        if self.check_error:
            raise self.check_error

    async def disconnect(self) -> None:
        self.events.append("disconnect")
        if self.disconnect_error:
            raise self.disconnect_error


class FakeAgentGraph:
    def __init__(
        self,
        events: list[str],
        *,
        connect_error: Exception | None = None,
        disconnect_error: Exception | None = None,
    ) -> None:
        self.events = events
        self.connect_error = connect_error
        self.disconnect_error = disconnect_error

    async def connect(self) -> None:
        self.events.append("graph_connect")
        if self.connect_error:
            raise self.connect_error

    async def disconnect(self) -> None:
        self.events.append("graph_disconnect")
        if self.disconnect_error:
            raise self.disconnect_error
