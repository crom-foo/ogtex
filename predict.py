"""Reversible integer predictors; modular arithmetic in source dtype."""
import numpy as np

def color(a):
    b=a.copy()
    if a.shape[2]>=3:
        b[...,0]-=a[...,1]; b[...,2]-=a[...,1]
    return b

def uncolor(a):
    if a.shape[2]>=3:
        a[...,0]+=a[...,1]; a[...,2]+=a[...,1]
    return a

def horizontal(a):
    b=a.copy(); b[:,1:]=a[:,1:]-a[:,:-1]; return b

def vertical(a):
    b=a.copy(); b[1:]=a[1:]-a[:-1]; return b

def forward(a,mode):
    if mode.startswith('rgb-'): a=color(a); mode=mode[4:]
    if mode=='difference': return a.tobytes()
    if mode=='horizontal': return horizontal(a).tobytes()
    if mode=='vertical': return vertical(a).tobytes()
    if mode=='row-adaptive':
        h=horizontal(a); v=vertical(a); candidates=[a,h,v]
        # Score modular residual magnitude; heuristic, not exact compressed size.
        scores=[]; mod=1<<(8*a.itemsize)
        for b in candidates:
            x=b.astype(np.uint32); scores.append(np.minimum(x,mod-x).sum(axis=(1,2)))
        tags=np.argmin(scores,axis=0).astype(np.uint8)
        out=np.empty_like(a)
        for i,b in enumerate(candidates): out[tags==i]=b[tags==i]
        return tags.tobytes()+out.tobytes()
    raise ValueError(mode)

def backward(raw,shape,dt,mode):
    rgb=mode.startswith('rgb-'); mode=mode[4:] if rgb else mode
    if mode=='row-adaptive':
        h=shape[0]; tags=np.frombuffer(raw[:h],np.uint8); a=np.frombuffer(raw[h:],dt).reshape(shape).copy()
        for y,tag in enumerate(tags):
            if tag==1: a[y]=np.cumsum(a[y],axis=0,dtype=dt)
            elif tag==2 and y: a[y]+=a[y-1]
            elif tag not in (0,2): raise ValueError('Invalid row tag')
    else:
        a=np.frombuffer(raw,dt).reshape(shape)
        if mode=='horizontal': a=np.cumsum(a,axis=1,dtype=dt)
        elif mode=='vertical': a=np.cumsum(a,axis=0,dtype=dt)
        elif mode=='difference': a=a.copy()
        else: raise ValueError(mode)
    return uncolor(a) if rgb else a

MODES=('horizontal','vertical','row-adaptive','rgb-difference','rgb-horizontal','rgb-vertical','rgb-row-adaptive')
