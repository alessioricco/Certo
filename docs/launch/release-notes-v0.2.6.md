# Certo v0.2.6

Not released yet.

## New: a settings file for the MCP server

`certo mcp --settings FILE` gives one MCP server its own settings file,
read in place of the user settings file: its own model, time budget and
limits, while your other Certo commands keep theirs. The file has the
same format as `~/.config/certo/.env`, and a key can stay out of it
with a `${NAME}` reference. Your model files are still found in the
user settings folder. See
[One server with its own settings](../guides/use-certo-over-mcp.md#one-server-with-its-own-settings).
