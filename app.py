import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import threading,csv,traceback
from csv_export import save_csv
from pathlib import Path
from lab16 import benchmark
from core import load
root=tk.Tk();root.title('OGTEX Format Tester 1.6.1 | Crom & GPT');root.geometry('1360x720')
paths=[];rows=[];bar=ttk.Frame(root,padding=10);bar.pack(fill='x');status=tk.StringVar(value='Select one or more original 8/16-bit PNG files');adaptive=tk.BooleanVar(value=True)
cols=('source','codec','block','threads','bytes','decode_ms','png_size_reduction_pct','png_decode_speedup','bit_exact','selected','peak_rss_bytes')
frame=ttk.Frame(root);frame.pack(fill='both',expand=True,padx=10,pady=5);tree=ttk.Treeview(frame,columns=cols,show='headings');tree.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(frame,command=tree.yview);scroll.pack(side='right',fill='y');tree.configure(yscrollcommand=scroll.set)
for k,label,width in zip(cols,('File','Codec','Block / rows','Threads','Bytes','Decode ms','PNG saving %','PNG speed ×','Exact','Selection','Peak RSS B'),(170,140,65,60,90,85,85,85,55,220,110)):
 tree.heading(k,text=label,command=lambda k=k:rank(k));tree.column(k,width=width,anchor='w' if k in ('source','codec') else 'e')
hs=ttk.Scrollbar(root,orient='horizontal',command=tree.xview);hs.pack(fill='x',padx=10);tree.configure(xscrollcommand=hs.set)
out=tk.Text(root,height=9,bg='#191b20',fg='#eee');out.pack(fill='x',padx=10,pady=5)
def log(s):out.insert('end',s+'\n');out.see('end')
def rank(key):
 tree.delete(*tree.get_children());
 for r in sorted(rows,key=lambda r:(r[key] != '', r[key] if r[key] != '' else 0),reverse=key in ('png_size_reduction_pct','png_decode_speedup','bit_exact')):
  tree.insert('','end',values=[f'{r[k]:.3f}' if isinstance(r[k],float) else r[k] for k in cols])
def openfiles():
 global paths,rows
 p=filedialog.askopenfilenames(filetypes=[('PNG','*.png')]);
 if p:paths=list(p);rows=[];rank('source');out.delete('1.0','end');status.set(f'{len(paths)} selected');log('\n'.join(paths))
def run():
 global rows
 if not paths:return
 rows=[];rank('source');out.delete('1.0','end');flag=adaptive.get();selected=paths[:];status.set('Benchmark running');
 for b in buttons:b.config(state='disabled')
 def worker():
  failures=[]
  for i,p in enumerate(selected):
   root.after(0,log,f'\n[{i+1}/{len(selected)}] {Path(p).name}')
   try:
    a=load(p);r=benchmark(a,p,lambda s:root.after(0,log,s),flag);root.after(0,append,r)
   except Exception:
    failures.append(p);root.after(0,log,f'FAILED: {p}: {traceback.format_exc()}')
  root.after(0,done,len(failures))
 threading.Thread(target=worker,daemon=True).start()
def append(r):rows.extend(r);rank('source')
def done(n):
 for b in buttons:b.config(state='normal')
 status.set(f'Complete: {len(rows)} results; {n} failed files')
def export():
 if not rows:return
 p=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='ogtex-v161-batch.csv',filetypes=[('CSV','*.csv')]);
 if p:
  try:
   save_csv(p,rows)
   log(f'Exported {len(rows)} rows: {p}')
   messagebox.showinfo('CSV export',f'Saved {len(rows)} results.')
  except Exception as e:
   log(traceback.format_exc());messagebox.showerror('CSV export failed',str(e))
buttons=[]
for label,cmd in [('Open PNGs',openfiles),('Batch Benchmark',run),('Export All CSV',export),('Speed Ranking',lambda:rank('png_decode_speedup')),('Size Ranking',lambda:rank('png_size_reduction_pct'))]:
 b=ttk.Button(bar,text=label,command=cmd);b.pack(side='left',padx=3);buttons.append(b)
ttk.Checkbutton(bar,text='Measure peak RSS',variable=adaptive).pack(side='left',padx=5)
ttk.Label(root,textvariable=status,padding=8).pack(fill='x');root.mainloop()
