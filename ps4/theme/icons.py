import asyncio
from playwright.async_api import async_playwright
S='stroke="#F4F1FB" stroke-width="6" fill="none" stroke-linecap="square" stroke-linejoin="miter"'
I={
 'community':f'<circle cx="44" cy="46" r="13" {S}/><circle cx="84" cy="46" r="13" {S}/><path d="M20 96c2-16 12-24 24-24s22 8 24 24M60 96c2-16 12-24 24-24s22 8 24 24" {S}/>',
 'event':f'<rect x="22" y="28" width="84" height="76" rx="12" {S}/><path d="M22 50h84M44 18v18M84 18v18" {S}/><rect x="58" y="70" width="12" height="12" fill="#F4F1FB"/>',
 'friend':f'<circle cx="54" cy="46" r="16" {S}/><path d="M24 102c2-20 14-30 30-30s28 10 30 30M96 50v24M84 62h24" {S}/>',
 'message':f'<path d="M24 34h80a8 8 0 0 1 8 8v42a8 8 0 0 1-8 8H56l-18 14v-14H24a8 8 0 0 1-8-8V42a8 8 0 0 1 8-8z" {S}/><path d="M38 56h52M38 72h34" {S}/>',
 'notification':f'<path d="M40 88V60a24 24 0 0 1 48 0v28l8 10H32z" {S}/><path d="M56 106h16" {S}/>',
 'party':f'<path d="M26 74v-6a38 38 0 0 1 76 0v6" {S}/><rect x="20" y="72" width="18" height="30" rx="6" {S}/><rect x="90" y="72" width="18" height="30" rx="6" {S}/><path d="M99 102c0 8-8 12-20 12h-8" {S}/>',
 'power':f'<path d="M64 22v38" {S}/><path d="M42 36a36 36 0 1 0 44 0" {S}/>',
 'setting':f'<path d="M24 40h48M92 40h12M24 64h12M56 64h48M24 88h56M100 88h4" {S}/><circle cx="82" cy="40" r="9" {S}/><circle cx="46" cy="64" r="9" {S}/><circle cx="90" cy="88" r="9" {S}/>',
 'trophy':f'<path d="M42 24h44v26a22 22 0 0 1-44 0z" {S}/><path d="M42 32H28v6a14 14 0 0 0 14 14M86 32h14v6a14 14 0 0 1-14 14M64 72v16M48 104h32M52 104v-8h24v8" {S}/>',
}
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        pg=await b.new_page(viewport={'width':152,'height':152})
        for n,svg in I.items():
            await pg.set_content(f'<html><body style="margin:0;background:transparent"><svg width="128" height="128" viewBox="0 0 128 128">{svg}</svg></body></html>')
            await pg.set_viewport_size({'width':128,'height':128}); await pg.screenshot(path=f'./icons/{n}.png',omit_background=True)
            g=svg.replace('#F4F1FB','#0b0914')
            await pg.set_content(f'<html><body style="margin:0;background:transparent"><div style="position:absolute;left:10px;top:18px;width:132px;height:116px;background:#4DB848;clip-path:polygon(0 0,100% 0,88% 100%,0 100%);box-shadow:0 0 18px #4DB848"></div><div style="position:absolute;left:6px;top:14px;width:140px;height:124px;filter:blur(10px);background:rgba(77,184,72,.55);clip-path:polygon(0 0,100% 0,88% 100%,0 100%)"></div><svg style="position:absolute;left:16px;top:16px" width="120" height="120" viewBox="0 0 128 128">{g}</svg></body></html>')
            await pg.set_viewport_size({'width':152,'height':152}); await pg.screenshot(path=f'./icons/{n}_glow.png',omit_background=True)
        await b.close()
asyncio.run(main())
