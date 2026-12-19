"""Start one local server and open the dashboard only when it is ready."""

import asyncio
import socket
import webbrowser

import uvicorn

import app


async def main():
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8020))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        server = uvicorn.Server(uvicorn.Config(app.app, log_level="warning"))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started and not task.done():
            await asyncio.sleep(0.1)
        if server.started:
            print(
                f"\nPulseOps is ready at {url}\nKeep this window open. Press Ctrl+C to stop.",
                flush=True,
            )
            webbrowser.open(url)
        await task


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
