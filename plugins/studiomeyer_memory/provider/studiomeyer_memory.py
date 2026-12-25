from dify_plugin import ToolProvider

from memory_tools import validate_credentials


class StudioMeyerMemoryProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict) -> None:
        validate_credentials(credentials)
