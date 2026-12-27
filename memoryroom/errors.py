"""Visible error messages. Every failure path uses one of these sentences."""


class PilotError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


LOCKED = "Shared Memory is locked. It is not ready for the public yet."
KILL = "Shared Memory is locked. Pilot access is turned off."
NO_INVITE = "This invite is not valid. Ask for a new invite link."
REVOKED = "This invite was revoked. Shared Memory is locked."
NEED_INVITE = "Open your invite link to use Shared Memory. The room stays locked without it."
ADMIN_MISSING = "The owner admin token is not set. Set ONEROOM_ADMIN_TOKEN and try again."
ADMIN_BAD = "The admin token is wrong. Shared Memory admin stays closed."
BAD_QUERY = "Type something to search for."
BAD_TEXT = "Write a note between 1 and 2000 characters."
SAVE_FAIL = "Shared Memory could not save that. Try again."
READ_FAIL = "Shared Memory could not read notes. Try again."
MCP_AUTH = "This MCP connection has no valid pilot token. Add the invite token and try again."
MCP_ORIGIN = "This browser origin is not allowed to use Shared Memory."
MCP_GET = "This MCP endpoint does not offer a server stream. Send JSON-RPC with POST."
MCP_PARSE = "The MCP request was not valid JSON-RPC."
UNKNOWN_TOOL = "That tool is not available. Use memory_search or memory_propose."
OAUTH_BAD = "That invite token could not start a connection. Check the token and try again."
GENERIC = "Shared Memory could not finish that request. Try again."
