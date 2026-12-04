"""KakaoTalk PC MCP server: drives the logged-in KakaoTalk app on this PC through Windows UI Automation."""
from . import winenv

winenv.ensure()

__version__ = "1.1.2"
