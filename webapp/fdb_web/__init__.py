"""A small web front end that lets several people share one copy of the tool.

Everyone signs in through authentik (forward auth in front of this server). Each person gets their own private
FDB_HOME, and every action runs the tool in a separate process for that person, so two people's records never mix.
Standard library only, like the tool itself."""

VERSION = '0.1.0'
