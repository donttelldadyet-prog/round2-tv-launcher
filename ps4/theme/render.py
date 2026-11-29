import asyncio, os
from playwright.async_api import async_playwright
N=24
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--allow-file-access-from-files'])
        pg=await b.new_page(viewport={'width':960,'height':540})
        await pg.goto('file://./frame.html'); await pg.wait_for_timeout(500)
        for v in 'ABCDEF':
            os.makedirs(f'./{v}',exist_ok=True)
            for f in range(N):
                await pg.evaluate(f"draw('{v}',{f},{N},'#4DB848')"); await pg.wait_for_timeout(60 if v=='F' else 0)
                await pg.screenshot(path=f'./{v}/{f:02d}.png')
        await b.close()
asyncio.run(main())
