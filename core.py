"""Experimental UINT8/16 lossless codecs. Not a stable interchange specification."""
import cv2, numpy as np, zlib, struct, json, time
from pathlib import Path

def load(path):
    raw=Path(path).read_bytes()
    if raw[:8]!=b'\x89PNG\r\n\x1a\n': raise ValueError('Only integer PNG input is supported in v1.2')
    a=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_UNCHANGED)
    if a is None: raise ValueError('Cannot decode PNG')
    if a.ndim==2: a=a[...,None]
    elif a.shape[2]==3: a=a[...,::-1]
    elif a.shape[2]==4: a=a[...,[2,1,0,3]]
    if raw[25]==4 and a.shape[2]==4: a=a[...,[0,3]]
    return np.ascontiguousarray(a)

def shuffle(a):
    return a.view(np.uint8).reshape(-1,a.shape[-1],a.dtype.itemsize).transpose(1,2,0).tobytes()

def unshuffle(raw,shape,dt):
    return np.ascontiguousarray(np.frombuffer(raw,np.uint8).reshape(shape[2],dt.itemsize,-1).transpose(2,0,1)).view(dt).reshape(shape)

def blocks(a,s):
    h,w,c=a.shape; return a.reshape(h//s,s,w//s,s,c).transpose(0,2,4,1,3).reshape(-1,c,s,s)

def unblock(b,h,w,c,s):
    return b.reshape(h//s,w//s,c,s,s).transpose(0,3,1,4,2).reshape(h,w,c)

def widths(x):
    return np.frexp(x.astype(np.float64))[1].astype(np.uint8)

def candidates(b,plane):
    n,c,s,_=b.shape; x=b.astype(np.int32); base=x.min(axis=(2,3)); r=x-base[...,None,None]; bits=widths(r.max(axis=(2,3)))
    if not plane: return base,bits,r,np.zeros((n,c),bool),np.zeros((n,c,3),np.int32)
    # integer affine prediction with endpoint differences (rounded toward floor)
    origin=x[:,:,0,0]; dx=x[:,:,0,-1]-origin; dy=x[:,:,-1,0]-origin
    k=np.arange(s,dtype=np.int32); pred=origin[...,None,None]+(dx[...,None,None]*k[None,None,None,:])//(s-1)+(dy[...,None,None]*k[None,None,:,None])//(s-1)
    pr=x-pred; pb=pr.min(axis=(2,3)); pr-=pb[...,None,None]; pw=widths(pr.max(axis=(2,3)))
    choose=(pw.astype(np.int32)*s*s+96)<bits.astype(np.int32)*s*s
    return np.where(choose,pb,base),np.where(choose,pw,bits),np.where(choose[...,None,None],pr,r),choose,np.stack([origin,dx,dy],axis=-1)

def pack_group(b,plane,dt):
    n,c,s,_=b.shape; base,bits,r,mode,params=candidates(b,plane); bits=bits.ravel(); mode=mode.ravel(); r=r.reshape(-1,s*s)
    # per width grouped bitplanes, each row has a multiple of eight samples
    payload=[]
    for k in np.unique(bits):
        if k: payload.append(np.packbits(((r[bits==k,None,:]>>np.arange(k,dtype=np.int32)[None,:,None])&1).astype(np.uint8),axis=-1).tobytes())
    return [bits.tobytes(),mode.astype(np.uint8).tobytes(),base.astype('<i4').tobytes(),params.reshape(-1,3)[mode].astype('<i4').tobytes(),b''.join(payload)]

def unpack_group(streams,n,c,s,dt):
    bits=np.frombuffer(streams[0],np.uint8); mode=np.frombuffer(streams[1],np.uint8).astype(bool); base=np.frombuffer(streams[2],'<i4'); params=np.frombuffer(streams[3],'<i4').reshape(-1,3); raw=streams[4]; r=np.zeros((n*c,s*s),np.int32); pos=0
    for k in np.unique(bits):
        if not k: continue
        mask=bits==k; count=int(mask.sum()); length=count*int(k)*s*s//8
        p=np.frombuffer(raw[pos:pos+length],np.uint8).reshape(count,k,s*s//8); pos+=length
        r[mask]=np.sum(np.unpackbits(p,axis=-1).astype(np.int32)<<np.arange(k,dtype=np.int32)[None,:,None],axis=1,dtype=np.int32)
    r=r.reshape(-1,s,s)+base[:,None,None]
    if mode.any():
        o,dx,dy=params.T; k=np.arange(s,dtype=np.int32); r[mode]+=o[:,None,None]+dx[:,None,None]*k[None,None,:]//(s-1)+dy[:,None,None]*k[None,:,None]//(s-1)
    return r.astype(dt).reshape(n,c,s,s)

def encode(a,codec,block=16,level=6):
    a=np.ascontiguousarray(a); h,w,c=a.shape; dt=a.dtype
    if dt not in (np.dtype('uint8'),np.dtype('uint16')): raise ValueError('Integer only')
    meta=dict(shape=[h,w,c],dtype=dt.name,codec=codec,block=block); streams=[]
    if codec=='raw': streams=[a.tobytes()]
    elif codec=='shuffle': streams=[shuffle(a)]
    elif codec=='delta-shuffle':
        v=a.copy(); v[:,1:]=a[:,1:]-a[:,:-1]; streams=[shuffle(v)]
    else:
        v=a.copy(); channel='channel' in codec
        if channel and c>=3: v[...,0]=a[...,0]-a[...,1]; v[...,2]=a[...,2]-a[...,1]
        adaptive='adaptive' in codec; plane='plane' in codec or channel
        ph=(-h)%block; pw=(-w)%block; v=np.pad(v,((0,ph),(0,pw),(0,0)),mode='edge'); H,W=v.shape[:2]; roots=blocks(v,block); N=len(roots)
        sizes=[block] if not adaptive else [s for s in (4,8,16,32) if s<=block]; choice=np.zeros(N,np.uint8); best=np.full(N,np.iinfo(np.int64).max,np.int64)
        def sub(s):
            q=block//s; return roots.reshape(N,c,q,s,q,s).transpose(0,2,4,1,3,5).reshape(N,q*q,c,s,s)
        for i,s in enumerate(sizes):
            b=sub(s).reshape(-1,c,s,s); _,bits,_,mode,_=candidates(b,plane); cost=(bits.astype(np.int64)*s*s+48+mode.astype(np.int64)*96).reshape(N,-1).sum(1); use=cost<best; best[use]=cost[use]; choice[use]=i
        streams=[choice.tobytes()]; meta.update(padded=[H,W],sizes=sizes)
        for i,s in enumerate(sizes):
            selected=sub(s)[choice==i].reshape(-1,c,s,s)
            if len(selected): streams.extend(pack_group(selected,plane,dt))
            else: streams.extend([b'']*5)
    compressed=[zlib.compress(x,level) for x in streams]; meta['lengths']=[len(x) for x in compressed]; header=json.dumps(meta,separators=(',',':')).encode(); return b'OG12'+struct.pack('<I',len(header))+header+b''.join(compressed)

def decode(blob):
    if blob[:4]!=b'OG12': raise ValueError('Not OG12')
    length=struct.unpack_from('<I',blob,4)[0]; meta=json.loads(blob[8:8+length]); pos=8+length; streams=[]
    for n in meta['lengths']: streams.append(zlib.decompress(blob[pos:pos+n])); pos+=n
    h,w,c=meta['shape']; dt=np.dtype(meta['dtype']); codec=meta['codec']; shape=(h,w,c)
    if codec=='raw': return np.frombuffer(streams[0],dt).reshape(shape)
    if codec in ('shuffle','delta-shuffle'):
        a=unshuffle(streams[0],shape,dt); return np.cumsum(a,axis=1,dtype=dt) if codec=='delta-shuffle' else a
    H,W=meta['padded']; block=meta['block']; choice=np.frombuffer(streams[0],np.uint8); N=len(choice); roots=np.empty((N,c,block,block),dt)
    for i,s in enumerate(meta['sizes']):
        count=int((choice==i).sum()); q=block//s
        if count:
            b=unpack_group(streams[1+i*5:6+i*5],count*q*q,c,s,dt); roots[choice==i]=b.reshape(count,q,q,c,s,s).transpose(0,3,1,4,2,5).reshape(count,c,block,block)
    a=unblock(roots,H,W,c,block)[:h,:w].copy()
    if 'channel' in codec and c>=3: a[...,0]+=a[...,1]; a[...,2]+=a[...,1]
    return a

def benchmark(a,path,progress=lambda s:None):
    h,w,c=a.shape; rows=[]; common=dict(source=Path(path).name,source_bytes=Path(path).stat().st_size,width=w,height=h,channels=c,dtype=a.dtype.name,raw_bytes=a.nbytes)
    def measure(name,block,enc,dec):
        progress(f'{name} / {block}'); t=time.perf_counter(); blob=enc(); et=(time.perf_counter()-t)*1000; times=[]
        for _ in range(3):
            t=time.perf_counter(); b=dec(blob); times.append((time.perf_counter()-t)*1000)
        exact=bool(np.array_equal(a,b)); dt=float(np.median(times)); rows.append(dict(**common,codec=name,block=block,bytes=len(blob),reduction_vs_raw=100*(1-len(blob)/a.nbytes),encode_ms=et,decode_ms=dt,decode_MBps=a.nbytes/1000/max(dt,1e-9),bit_exact=exact)); progress(f'{name}: {len(blob):,} B | {dt:.1f} ms | exact={exact}')
    source=Path(path).read_bytes()
    def pngdecode(blob):
        b=cv2.imdecode(np.frombuffer(blob,np.uint8),cv2.IMREAD_UNCHANGED)
        if b.ndim==2:return b[...,None]
        if c==2:return b[...,[0,3]]
        return b[...,::-1] if c==3 else b[...,[2,1,0,3]]
    measure('PNG source',0,lambda:source,pngdecode); rows[-1]['encode_ms']=''
    if c!=2:
        v=a[...,0] if c==1 else a[...,::-1] if c==3 else a[...,[2,1,0,3]]
        for level in (3,6,9): measure(f'PNG level {level}',0,lambda:cv2.imencode('.png',v,[cv2.IMWRITE_PNG_COMPRESSION,level])[1].tobytes(),pngdecode)
    for codec in ('raw','shuffle','delta-shuffle'): measure(codec,0,lambda:encode(a,codec),decode)
    for codec in ('base','adaptive-base','adaptive-plane','adaptive-channel'):
        if codec=='adaptive-channel' and c<3:continue
        for block in (8,16,32):measure(codec,block,lambda:encode(a,codec,block),decode)
    return rows
