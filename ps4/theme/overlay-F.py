import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--allow-file-access-from-files'])
        pg=await b.new_page(viewport={'width':960,'height':540},device_scale_factor=2)
        await pg.goto('file:///tmp/thm/kd/overlay.html'); await pg.wait_for_timeout(500)
        await pg.evaluate("draw('F',0,24,'#4DB848');document.getElementById('scene').style.display='none'")
        await pg.screenshot(path='/tmp/thm/kd/ov2x.png',omit_background=True)
        await b.close()
asyncio.run(main())
