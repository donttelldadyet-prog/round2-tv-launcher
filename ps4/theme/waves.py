# Round2 member theme v2 – cues from the TV launcher + round2.sg: void #06050a, CRT scanlines, room-colour glow in the
# middle, chunky 8-bit "pixel" waves (blocks) in the room colour with a white top block, like the segmented PRESS OK bar.
import numpy as np, sys
from PIL import Image, ImageFilter
AC=(0x4D,0xB8,0x48) if len(sys.argv)<2 else tuple(int(sys.argv[1][i:i+2],16) for i in (0,2,4))
W,H,N,B=640,360,48,4            # 48 frames, 640x360, block = 4 px (12 px on a 1080p screen)
ac=np.array(AC,float)/255; void=np.array([6,5,10],float)/255; white=np.array([.96,.95,.98])
yy,xx=np.mgrid[0:H,0:W]
base=np.zeros((H,W,3))+void
g=np.exp(-(((xx-W*0.5)/(W*0.55))**2+((yy-H*0.62)/(H*0.42))**2))   # soft room glow, a little low (like the launcher)
base+=ac*(0.16*g)[...,None]
scan=np.where(yy%3==0,0.80,1.0)[...,None]                           # CRT scanlines (launcher/site)
cols=W//B
def wave(t,amp,k,ph,y0):
    x=np.arange(cols)/cols
    return y0+amp*np.sin(2*np.pi*(k*x)+t+ph)+0.35*amp*np.sin(2*np.pi*(2.3*k*x)-2*t+ph)
for f in range(N):
    t=2*np.pi*f/N
    img=base.copy(); lay=np.zeros((H,W,3))
    for (amp,k,ph,y0,al,tall) in [(26,1.0,0.0,262,0.55,1),(18,1.6,1.7,276,0.9,1)]:
        yc=wave(t*(1 if k<1.2 else -1),amp,k,ph,y0)
        for c in range(cols):
            top=int(round(yc[c]/B))*B
            x0=c*B
            # column of blocks fading down (8-bit "equaliser"), white top block
            for i in range(0,7):
                y=top+i*B
                if y<0 or y+B>H: continue
                fade=al*(1-i/7)**1.6
                colr=white if i==0 else ac
                lay[y+1:y+B,x0+1:x0+B]+=colr*fade
    glow=np.array(Image.fromarray((np.clip(lay,0,1)*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)),float)/255
    img+=lay+glow*ac*1.3
    img=np.clip(img*scan,0,1)
    Image.fromarray((img*255).astype(np.uint8)).save(f'frames/{f:02d}.png')
print('ok')
# baked-in text (Press Start 2P at its native 8 px so it stays sharp when the PS4 scales the scene up 3x)
from PIL import ImageDraw, ImageFont
fnt=ImageFont.truetype('/tmp/mainwt/manager/widget/fonts/PressStart2P-Regular.ttf',8)
ROOM=(sys.argv[2] if len(sys.argv)>2 else 'KAEDEN')
for f in range(N):
    im=Image.open(f'frames/{f:02d}.png'); d=ImageDraw.Draw(im)
    d.text((40,333),'▶ PLAYER 1 · READY'.replace('▶','>'),font=fnt,fill=AC)
    t='ROUND2 MEMBER · '+ROOM; w=d.textlength(t,font=fnt); d.text((W-40-w,333),t,font=fnt,fill=(185,176,207))
    im.save(f'frames/{f:02d}.png')
print('text ok')
