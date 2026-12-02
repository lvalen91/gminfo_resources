"""pibench web: a FastAPI process that is ONLY a client of the core daemon over its unix socket.

It owns no hardware and holds no lease; it relays status/CAN/events. A web crash or reload never
drops can0 ownership (that lives in pibench.core). Requires fastapi + uvicorn (see requirements);
the core does not import this package.
"""
