"""HEALTH_PORT set ho to /health endpoint chalao."""

from aiohttp import web

from asian import app, config, db, logger


async def _health(_) -> web.Response:
    try:
        if not app.is_connected:
            raise RuntimeError("telegram")
        await db.mongo.admin.command("ping")
    except Exception:
        return web.Response(status=503, text="down")
    return web.Response(text="ok")


async def start() -> web.AppRunner | None:
    if not config.HEALTH_PORT:
        return None
    server = web.Application()
    server.router.add_get("/health", _health)
    runner = web.AppRunner(server, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.HEALTH_PORT).start()
    logger.info("Health check on port %s", config.HEALTH_PORT)
    return runner
