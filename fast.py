"""Experimental fast integer codecs; all transforms are reversible."""
import numpy as np, cv2, zlib, struct, json, time, hashlib
from pathlib import Path
import core
import predict

# Blocks are independent horizontal stripes, without padding.
# Channel shuffle separates channels; byte shuffle also separates byte planes.
def transform(a, mode):
    if mode in predict.MODES: return predict.forward(a,mode)
    if 'delta' in mode:
        b=a.copy(); b[:,1:]=a[:,1:]-a[:,:-1]; a=b
    if mode=='raw': return a.tobytes()
    if mode=='channel': return a.transpose(2,0,1).tobytes()
    return core.shuffle(a)

def inverse(raw,shape,dt,mode):
    if mode in predict.MODES: return predict.backward(raw,shape,dt,mode)
    if mode=='raw': return np.frombuffer(raw,dt).reshape(shape)
    if mode=='channel': return np.ascontiguousarray(np.frombuffer(raw,dt).reshape(shape[2],shape[0],shape[1]).transpose(1,2,0))
    a=core.unshuffle(raw,shape,dt)
    return np.cumsum(a,axis=1,dtype=dt) if 'delta' in mode else a

def encode(a,mode,block=0,level=6):
    a=np.ascontiguousarray(a); h,w,c=a.shape
    if a.dtype not in (np.dtype('uint8'),np.dtype('uint16')): raise ValueError('Integer only')
    if mode not in ('raw','channel','shuffle','delta-shuffle')+predict.MODES: raise ValueError('Unknown mode')
    if block<0: raise ValueError('Invalid stripe height')
    step=block or h; chunks=[]
    for y in range(0,h,step): chunks.append(zlib.compress(transform(a[y:y+step],mode),level))
    meta=json.dumps(dict(shape=a.shape,dtype=a.dtype.name,mode=mode,block=block,level=level,lengths=list(map(len,chunks))),separators=(',',':')).encode()
    return b'OG14'+struct.pack('<I',len(meta))+meta+b''.join(chunks)

def decode(blob):
    if blob[:4]!=b'OG14': raise ValueError('Not OG14')
    n=struct.unpack_from('<I',blob,4)[0]; m=json.loads(blob[8:8+n]); p=8+n; h,w,c=m['shape']; dt=np.dtype(m['dtype']); step=m['block'] or h
    out=np.empty((h,w,c),dt) if m['block'] else None
    for y,k in zip(range(0,h,step),m['lengths']):
        a=inverse(zlib.decompress(blob[p:p+k]),(min(step,h-y),w,c),dt,m['mode']); p+=k
        if out is None: return a
        out[y:y+step]=a
    return out

def benchmark(a,path,progress=lambda s:None,include_adaptive=True):
    h,w,c=a.shape; source=Path(path).read_bytes(); rows=[]
    common=dict(source=Path(path).name,source_sha256=hashlib.sha256(source).hexdigest(),source_bytes=len(source),width=w,height=h,channels=c,dtype=a.dtype.name,raw_bytes=a.nbytes,decode_repeats=10)
    def measure(name,block,level,enc,dec):
        progress(f'Running {name} / {block} / level {level}')
        t=time.perf_counter(); blob=enc(); et=(time.perf_counter()-t)*1000
        b=dec(blob); exact=bool(np.array_equal(a,b)); del b; times=[]
        for _ in range(10):
            t=time.perf_counter(); b=dec(blob); times.append((time.perf_counter()-t)*1000); del b
        dt=float(np.median(times)); rows.append(dict(**common,codec=name,block=block,level=level,bytes=len(blob),reduction_vs_raw=100*(1-len(blob)/a.nbytes),encode_ms=et,decode_ms=dt,decode_min_ms=min(times),decode_max_ms=max(times),decode_MBps=a.nbytes/1000/max(dt,1e-9),bit_exact=exact)); progress(f'{name}: {len(blob):,} B | {dt:.2f} ms | exact={exact}')
    def pngdecode(blob):
        b=cv2.imdecode(np.frombuffer(blob,np.uint8),cv2.IMREAD_UNCHANGED)
        if b is None: raise ValueError('PNG decode failed')
        if b.ndim==2:return b[...,None]
        if c==2:return b[...,[0,3]]
        return np.ascontiguousarray(b[...,::-1] if c==3 else b[...,[2,1,0,3]])
    measure('PNG source',0,0,lambda:source,pngdecode); rows[-1]['encode_ms']=''
    if c!=2:
        v=a[...,0] if c==1 else np.ascontiguousarray(a[...,::-1] if c==3 else a[...,[2,1,0,3]])
        for level in (3,6,9): measure(f'PNG level {level}',0,level,lambda:cv2.imencode('.png',v,[cv2.IMWRITE_PNG_COMPRESSION,level])[1].tobytes(),pngdecode)
    for mode in ('raw','channel','shuffle','delta-shuffle'):
        measure(mode,0,6,lambda:encode(a,mode),decode)
    for mode in ('shuffle','delta-shuffle'):
        for stripe in (32,128,256): measure('stripe-'+mode,stripe,6,lambda:encode(a,mode,stripe),decode)
    for mode in predict.MODES:
        if mode.startswith('rgb-') and c<3: continue
        measure(mode,0,6,lambda:encode(a,mode),decode)
    for mode in ('horizontal','vertical','rgb-horizontal','rgb-vertical'):
        if mode.startswith('rgb-') and c<3: continue
        measure('stripe-'+mode,128,6,lambda:encode(a,mode,128),decode)
    if include_adaptive:
        for block in (8,16,32): measure('adaptive-base',block,6,lambda:core.encode(a,'adaptive-base',block),core.decode)
    baseline=next((x for x in rows if x['codec']=='PNG level 6'),rows[0])
    for x in rows:
        x.update(baseline=baseline['codec'],png_size_reduction_pct=100*(1-x['bytes']/baseline['bytes']),png_decode_speedup=baseline['decode_ms']/max(x['decode_ms'],1e-9))
    return rows
