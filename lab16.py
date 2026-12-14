"""Fast integer core selection, thread scaling, and isolated process RSS."""
import os, sys, time, hashlib, platform, subprocess, tempfile, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import cv2
import fast, parallel

def peak_rss():
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        class PMC(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
        p=PMC();p.cb=ctypes.sizeof(p)
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=wintypes.HANDLE
        f=ctypes.windll.psapi.GetProcessMemoryInfo;f.argtypes=[wintypes.HANDLE,ctypes.POINTER(PMC),wintypes.DWORD];f.restype=wintypes.BOOL
        if not f(k.GetCurrentProcess(),ctypes.byref(p),p.cb):raise OSError('GetProcessMemoryInfo failed')
        return p.PeakWorkingSetSize
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)

def pngdecode(blob,c):
    b=cv2.imdecode(np.frombuffer(blob,np.uint8),cv2.IMREAD_UNCHANGED)
    if b is None:raise ValueError('PNG decode failed')
    if b.ndim==2:return b[...,None]
    if c==2:return np.ascontiguousarray(b[...,[0,3]])
    return np.ascontiguousarray(b[...,::-1] if c==3 else b[...,[2,1,0,3]])

def mem_worker(path,mode,threads,channels):
    blob=Path(path).read_bytes();before=peak_rss()
    if mode=='png': a=pngdecode(blob,channels)
    elif threads==1:a=parallel.decode(blob)
    else:
        with ThreadPoolExecutor(max_workers=threads) as p:a=parallel.decode(blob,p)
    print(json.dumps({'peak_rss_bytes':peak_rss(),'peak_rss_before_bytes':before,'decoded_bytes':a.nbytes}))

def memory(blob,mode,n,c):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'encoded.bin';p.write_bytes(blob)
        try:
            s=subprocess.check_output([sys.executable,str(Path(__file__).resolve()),'--memory',str(p),mode,str(n),str(c)],text=True,timeout=120)
            return json.loads(s)
        except Exception as e:return {'peak_rss_bytes':'','peak_rss_before_bytes':'','decoded_bytes':'','memory_error':str(e)}

def benchmark(a,path,progress=lambda s:None,include_memory=True):
    h,w,c=a.shape;source=Path(path).read_bytes();rows=[];blobs={}; repeats=10
    ns=sorted(set(min(n,os.cpu_count() or 1) for n in (1,2,4,8)))
    common=dict(source=Path(path).name,source_sha256=hashlib.sha256(source).hexdigest(),source_bytes=len(source),width=w,height=h,channels=c,dtype=a.dtype.name,raw_bytes=a.nbytes,decode_repeats=repeats,cpu_logical=os.cpu_count(),platform=platform.platform(),opencv=cv2.__version__,numpy=np.__version__)
    pools={n:ThreadPoolExecutor(max_workers=n) for n in ns if n>1}
    def measure(name,block,n,blob,et,dec,level=6):
        if not np.array_equal(a,dec(blob)):raise RuntimeError('Round trip mismatch '+name)
        times=[]
        for _ in range(repeats):
            t=time.perf_counter();b=dec(blob);times.append((time.perf_counter()-t)*1000);del b
        dt=float(np.median(times));r=dict(**common,codec=name,block=block,threads=n,level=level,bytes=len(blob),encode_ms=et,decode_ms=dt,decode_min_ms=min(times),decode_max_ms=max(times),decode_MBps=a.nbytes/1000/max(dt,1e-9),bit_exact=True,selected='',peak_rss_bytes='',peak_rss_before_bytes='',decoded_bytes='',memory_error='')
        rows.append(r);progress(f'{name} / {block} / {n} threads: {len(blob):,} B | {dt:.2f} ms');return r
    try:
        # Source PNG is an additional baseline; level 6 is the primary comparison.
        measure('PNG source',0,0,source,'',lambda b:pngdecode(b,c),0)
        if c==2: baseline=rows[0];pngblob=source
        else:
            v=a[...,0] if c==1 else np.ascontiguousarray(a[...,::-1] if c==3 else a[...,[2,1,0,3]])
            t=time.perf_counter();ok,b=cv2.imencode('.png',v,[cv2.IMWRITE_PNG_COMPRESSION,6]);et=(time.perf_counter()-t)*1000
            if not ok:raise ValueError('PNG encode failed')
            pngblob=b.tobytes();baseline=measure('PNG level 6',0,0,pngblob,et,lambda b:pngdecode(b,c))
        modes=['raw','shuffle','delta-shuffle','horizontal']+(['rgb-difference','rgb-horizontal'] if c>=3 else [])
        # Measure all candidate sizes and thread counts on identical encoded bytes.
        for mode in modes:
            for block in (32,64,128,256):
                t=time.perf_counter();blob=fast.encode(a,mode,block);et=(time.perf_counter()-t)*1000
                for n in ns:measure('stripe-'+mode,block,n,blob,et,lambda b,n=n:parallel.decode(b,pools.get(n)))
        serial={(r['codec'],r['block']):r['decode_ms'] for r in rows if r['threads']==1}
        for r in rows:
            r.update(baseline=baseline['codec'],png_size_reduction_pct=100*(1-r['bytes']/baseline['bytes']),png_decode_speedup=baseline['decode_ms']/max(r['decode_ms'],1e-9),serial_speedup=serial.get((r['codec'],r['block']),r['decode_ms'])/max(r['decode_ms'],1e-9))
        candidates=[r for r in rows if r['threads']>0];eligible=[r for r in candidates if r['bytes']<=baseline['bytes']]
        fastest=min(eligible or candidates,key=lambda r:r['decode_ms']);smallest=min(candidates,key=lambda r:r['bytes'])
        fastest['selected']='Fastest within PNG size' if eligible else 'Fastest; exceeds PNG size'
        smallest['selected']+=(' | ' if smallest['selected'] else '')+'Smallest'
        # Encoder-only selection uses size, not measured decoder timing; choose simplest mode within 3% of minimum.
        choices=[r for r in candidates if r['threads']==1];limit=min(r['bytes'] for r in choices)*1.03
        priority={'stripe-raw':0,'stripe-rgb-difference':1,'stripe-shuffle':2,'stripe-horizontal':3,'stripe-rgb-horizontal':4,'stripe-delta-shuffle':5}
        pick=min((r for r in choices if r['bytes']<=limit),key=lambda r:(priority[r['codec']],r['bytes']))
        auto=next(r for r in candidates if r['codec']==pick['codec'] and r['block']==pick['block'] and r['threads']==max(ns))
        auto['selected']+=(' | ' if auto['selected'] else '')+'Auto candidate (size + simplicity)'
        if include_memory:
            for r in [baseline]+[r for r in candidates if r['selected']]:
                progress('Isolated RSS: '+r['codec']+' / '+str(r['threads']))
                blob=pngblob if r is baseline else fast.encode(a,r['codec'][7:],r['block'])
                r.update(memory(blob,'png' if r is baseline else 'ogtex',r['threads'],c))
        return rows
    finally:
        for p in pools.values():p.shutdown()

if __name__=='__main__' and len(sys.argv)>1 and sys.argv[1]=='--memory':mem_worker(sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5]))
