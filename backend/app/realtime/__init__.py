"""Live updates: a write publishes a signal, and the people it concerns hear about it at once.

    service -> publish() -> Postgres NOTIFY (on commit) -> Listener -> Hub -> /ws sockets

Messages say WHAT changed (a topic and ids), never the data. The client then refetches through
the normal API, so permission rules stay in one place and a lost or repeated message is harmless.
"""
