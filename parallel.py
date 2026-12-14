"""Independent stripe decoding with reusable worker pool."""
from concurrent.futures import ThreadPoolExecutor
import json,struct,zlib,time,hashlib
from pathlib import Path
import numpy as np
import cv2
import fast

def decode(blob,pool=None):
    if blob[:4]!=b'OG14': raise ValueError('Invalid magic')
    n=struct.unpack_from('<I',blob,4)[0]; m=json.loads(blob[8:8+n]); p=8+n
    h,w,c=m['shape']; dt=np.dtype(m['dtype']); step=m['block'] or h
    out=np.empty((h,w,c),dt); jobs=[]; view=memoryview(blob)
    for y,k in zip(range(0,h,step),m['lengths']):
        jobs.append((y,view[p:p+k])); p+=k
    def work(job):
        y,data=job; end=min(y+step,h)
        out[y:end]=fast.inverse(zlib.decompress(data),(end-y,w,c),dt,m['mode'])
    if pool is None:
        for job in jobs: work(job)
    else:
        list(pool.map(work,jobs))
    return out

def benchmark(a,path,progress=lambda s:None,include_adaptive=False):
    h,w,c=a.shape; source=Path(path).read_bytes(); rows=[]
    common=dict(source=Path(path).name,source_sha256=hashlib.sha256(source).hexdigest(),source_bytes=len(source),width=w,height=h,channels=c,dtype=a.dtype.name,raw_bytes=a.nbytes,decode_repeats=10)
    def measure(name,block,threads,blob,et,dec):
        exact=bool(np.array_equal(a,dec(blob))); times=[]
        if not exact: raise RuntimeError('Round trip mismatch: '+name)
        for _ in range(10):
            t=time.perf_counter(); b=dec(blob); times.append((time.perf_counter()-t)*1000); del b
        dt=float(np.median(times)); row=dict(**common,codec=name,block=block,threads=threads,level=6,bytes=len(blob),reduction_vs_raw=100*(1-len(blob)/a.nbytes),encode_ms=et,decode_ms=dt,decode_min_ms=min(times),decode_max_ms=max(times),decode_MBps=a.nbytes/1000/max(dt,1e-9),bit_exact=exact)
        rows.append(row); progress(f'{name} / {block} / {threads} threads: {len(blob):,} B | {dt:.2f} ms')
    def pngdecode(blob):
        b=cv2.imdecode(np.frombuffer(blob,np.uint8),cv2.IMREAD_UNCHANGED)
        if b.ndim==2:return b[...,None]
        if c==2:return b[...,[0,3]]
        return np.ascontiguousarray(b[...,::-1] if c==3 else b[...,[2,1,0,3]])
    if c==2: raise ValueError('Gray+alpha PNG baseline not supported in this benchmark')
    v=a[...,0] if c==1 else np.ascontiguousarray(a[...,::-1] if c==3 else a[...,[2,1,0,3]])
    t=time.perf_counter(); ok,b=cv2.imencode('.png',v,[cv2.IMWRITE_PNG_COMPRESSION,6]); blob=b.tobytes(); et=(time.perf_counter()-t)*1000
    if not ok: raise ValueError('PNG encode failed')
    measure('PNG level 6',0,0,blob,et,pngdecode)
    modes=['raw','shuffle','delta-shuffle']+(['rgb-difference','rgb-horizontal','rgb-row-adaptive'] if c>=3 else ['horizontal'])
    pools={n:ThreadPoolExecutor(max_workers=n) for n in (2,4,8)}
    try:
        for mode in modes:
            t=time.perf_counter(); blob=fast.encode(a,mode); et=(time.perf_counter()-t)*1000
            measure(mode,0,1,blob,et,fast.decode)
        for mode in modes:
            for block in (32,64,128,256):
                t=time.perf_counter(); blob=fast.encode(a,mode,block); et=(time.perf_counter()-t)*1000
                for n in (1,2,4,8):
                    pool=pools.get(n)
                    measure('stripe-'+mode,block,n,blob,et,lambda b:decode(b,pool))
    finally:
        for pool in pools.values():pool.shutdown()
    baseline=rows[0]; serial={(r['codec'],r['block']):r['decode_ms'] for r in rows if r['threads']==1}
    for r in rows:
        r.update(baseline=baseline['codec'],png_size_reduction_pct=100*(1-r['bytes']/baseline['bytes']),png_decode_speedup=baseline['decode_ms']/max(r['decode_ms'],1e-9),serial_speedup=serial.get((r['codec'],r['block']),r['decode_ms'])/max(r['decode_ms'],1e-9))
    return rows
