from dify_plugin import ToolProvider

from rag_tools import validate_credentials


class StudioMeyerRagProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict) -> None:
        validate_credentials(credentials)
