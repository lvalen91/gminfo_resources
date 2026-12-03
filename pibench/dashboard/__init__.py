"""pibench.dashboard -- standalone browser dashboard over the core daemon's unix-socket IPC.

Owns no hardware. Every action is one core IPC op; destructive ops are refused by the core
unless the request carries confirm=true, and the frontend only sends that after a two-step
in-browser arm. See app.py for the endpoint list.
"""
