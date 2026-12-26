import asyncio

from pyrogram import filters, types

from asian import app, lang


def _run() -> dict:
    import speedtest

    test = speedtest.Speedtest(secure=True)
    test.get_best_server()
    test.download()
    test.upload()
    return test.results.dict()


@app.on_message(filters.command(["speedtest", "spt"]) & app.sudoers)
@lang.language()
async def _speedtest(_, m: types.Message):
    sent = await m.reply_text(m.lang["processing"])
    try:
        r = await asyncio.to_thread(_run)
    except Exception as ex:
        return await sent.edit_text(m.lang["play_error"].format(type(ex).__name__))
    await sent.edit_text(
        f"<b>Download:</b> {r['download'] / 1e6:.1f} Mbps\n<b>Upload:</b> {r['upload'] / 1e6:.1f} Mbps\n"
        f"<b>Ping:</b> {r['ping']:.0f} ms\n<b>Server:</b> {r['server']['name']}, {r['server']['country']}"
    )
