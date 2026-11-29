import numpy as np
from PIL import Image
W,H,N=640,360,48
ac=np.array([0x4D,0xB8,0x48],float)/255; white=np.array([0.96,0.96,0.96])
x=np.linspace(0,1,W)[None,:]; y=np.linspace(0,1,H)[:,None]
waves=[ # base y, amp, wavelength cycles, speed (whole turns per loop), core alpha, glow sigma, colour mix(0=room,1=white)
 (0.72,0.050,1.0, 1,0.9,0.018,0.15),
 (0.76,0.070,0.8,-1,0.6,0.030,0.0),
 (0.80,0.040,1.6, 2,0.5,0.012,0.6),
 (0.84,0.060,1.2,-1,0.4,0.040,0.0),
 (0.69,0.030,2.0, 1,0.35,0.010,1.0),
]
for f in range(N):
    t=f/N*2*np.pi
    img=np.zeros((H,W,3)); img[:]=0.02
    # soft room-colour floor glow
    img+= ac[None,None,:]*(0.22*np.exp(-((y-1.05)/0.25)**2))[...,None]
    for (b,a,k,s,al,sg,mx) in waves:
        yc=b+a*np.sin(2*np.pi*k*x+s*t)+0.012*np.sin(2*np.pi*3*x-2*s*t)
        d=np.abs(y-yc)
        col=ac*(1-mx)+white*mx
        glow=np.exp(-(d/sg)**2)*al*0.55
        core=np.exp(-(d/0.0022)**2)*al
        img+= (glow[...,None]*ac[None,None,:]) + core[...,None]*col[None,None,:]
    img=np.clip(img,0,1)
    Image.fromarray((img*255).astype(np.uint8)).save(f'frames/{f:02d}.png')
print('ok')
