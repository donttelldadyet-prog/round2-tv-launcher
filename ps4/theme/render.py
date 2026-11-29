import asyncio, sys
from playwright.async_api import async_playwright
ROOM=sys.argv[1] if len(sys.argv)>1 else '#4DB848'; NAME=sys.argv[2] if len(sys.argv)>2 else 'KAEDEN'; N=24
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--allow-file-access-from-files'])
        pg=await b.new_page(viewport={'width':960,'height':540})
        await pg.goto('file://./frame.html'); await pg.wait_for_timeout(500)
        await pg.evaluate(f"document.getElementById('rn').textContent={NAME!r}")
        for f in range(N):
            await pg.evaluate(f"draw({f},{N},{ROOM!r})"); await pg.screenshot(path=f'./frames/{f:02d}.png')
        await b.close()
asyncio.run(main())
