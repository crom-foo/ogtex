import csv,tempfile
from pathlib import Path
import numpy as np,cv2
from lab16 import benchmark
from core import load
from csv_export import save_csv

def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'test.png'; out=Path(d)/'test.csv'
        # Reproduce original failure: optional RSS adds a key absent from first row.
        rows=[{'codec':'PNG source','bytes':20},{'codec':'PNG level 6','bytes':15,'decoded_bytes':100}]
        save_csv(out,rows)
        with out.open(encoding='utf-8-sig',newline='') as f: r=list(csv.DictReader(f))
        assert len(r)==2 and r[1]['decoded_bytes']=='100'
        total=0
        for dtype,c in [(np.uint8,3),(np.uint16,1)]:
            a=np.random.default_rng(42).integers(0,np.iinfo(dtype).max+1,(65,67,c),dtype=dtype)
            assert cv2.imwrite(str(p),a if c>1 else a[...,0])
            rows=benchmark(load(p),p,include_memory=True)
            assert all(r['bit_exact'] for r in rows)
            assert any(r['decoded_bytes'] for r in rows), 'RSS worker failed'
            save_csv(out,rows)
            with out.open(encoding='utf-8-sig',newline='') as f: r=list(csv.DictReader(f))
            assert len(r)==len(rows) and all(x['bit_exact']=='True' for x in r)
            total+=len(r);print(dtype,c,len(r),'rows exported')
        print('PASS',total)
if __name__=='__main__':main()
