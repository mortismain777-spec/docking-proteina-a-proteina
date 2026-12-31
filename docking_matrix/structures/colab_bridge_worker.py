"""Proceso aislado Python 3.13: puente oficial de Google, sin modelos de lenguaje."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import sys


def emit(value):
    print(json.dumps(value, ensure_ascii=False, default=serializable), flush=True)


def serializable(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", by_alias=True)
    if dataclasses.is_dataclass(value):
        return dataclasses.asdict(value)
    return value


async def main():
    from fastmcp import FastMCP, Client
    from colab_mcp.session import ColabSessionProxy
    from colab_mcp.websocket_server import COLAB, SCRATCH_PATH

    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    proxy = ColabSessionProxy()
    tasks = {}
    try:
        await proxy.start_proxy_server()
        server = FastMCP(name="Docking Matrix · Google Colab")
        server.mount(proxy.proxy_server)
        for middleware in proxy.middleware:
            server.add_middleware(middleware)
        async with Client(server) as client:
            # El token queda sólo en este canal privado y en memoria de la app.
            emit(
                {
                    "event": "ready",
                    "url": f"{COLAB}{SCRATCH_PATH}#mcpProxyToken={proxy.wss.token}&mcpProxyPort={proxy.wss.port}",
                }
            )

            async def dispatch(message):
                identifier = message["id"]
                try:
                    operation = message["op"]
                    if operation == "status":
                        result = {"connected": proxy.wss.connection_live.is_set()}
                    elif operation == "tools":
                        result = [serializable(t) for t in await client.list_tools()]
                    elif operation == "call":
                        result = serializable(
                            await client.call_tool(
                                message["name"],
                                message.get("arguments", {}),
                                timeout=message.get("timeout", 300),
                            )
                        )
                    else:
                        raise ValueError("Operación de conexión desconocida.")
                    emit({"id": identifier, "result": result})
                except asyncio.CancelledError:
                    emit(
                        {
                            "id": identifier,
                            "error": "Operación cancelada; comprueba el estado del cuaderno.",
                        }
                    )
                except Exception as exc:
                    emit({"id": identifier, "error": str(exc)})
                finally:
                    tasks.pop(identifier, None)

            while True:
                line = await asyncio.to_thread(sys.stdin.readline)
                if not line:
                    break
                message = json.loads(line)
                if message.get("op") == "close":
                    break
                if message.get("op") == "cancel":
                    task = tasks.get(message.get("target"))
                    if task:
                        task.cancel()
                    continue
                tasks[message["id"]] = asyncio.create_task(dispatch(message))
            for task in list(tasks.values()):
                task.cancel()
            if tasks:
                await asyncio.gather(*list(tasks.values()), return_exceptions=True)
    finally:
        await proxy.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        emit({"event": "fatal", "error": str(exc)})
        raise SystemExit(1)
