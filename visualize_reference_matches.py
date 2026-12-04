from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,csv
import numpy as np
import cv2
from osgeo import gdal,osr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
O=Path(str(PATHS.workspace / 'outputs/NAC_ShadowCam_auto_BA'))
font_manager.fontManager.addfont(str(PATHS.font))
plt.rcParams.update({'font.family':'Noto Sans CJK JP','axes.unicode_minus':False,'font.size':11})
osr.SetPROJSearchPaths([str(PATHS.proj_data)])
gdal.UseExceptions()
sites=json.loads((O/'自动匹配点_含检查点.json').read_text())
stats=json.loads((O/'评估结果.json').read_text())
def read(p):return gdal.Open(str(p)).ReadAsArray().astype('float32')
nac=read(O/'NAC_reference_10m.tif')
names=['M046654413SC','M046499489SC']
images={n:{mode:read(O/(n+'_'+mode+'_10m.tif')) for mode in ['before','after']} for n in names}
def hp(a):
    z=np.log(np.clip(np.nan_to_num(a,nan=.02),.0001,.3)).astype('float32')
    return z-cv2.GaussianBlur(z,(0,0),4)
hn=hp(nac);hs={n:{mode:hp(a) for mode,a in v.items()} for n,v in images.items()}
def part(a,size,x,y):return cv2.getRectSubPix(a,(size,size),(float(x),float(y)))
validation=[]
for s in sites:
    if s['role']!='check':continue
    candidates=[h for h in s['hits'] if h['scene'] in images]
    if not candidates:continue
    n=max(candidates,key=lambda h:h['score'])['scene']
    x=(s['nac_x']-19500)/10-.5;y=(-16000-s['nac_y'])/10-.5
    record={'point_id':s['point_id'],'scene':n,'x_pixel':x,'y_pixel':y}
    for mode in ['before','after']:
        valid=(images[n][mode]>.003)&(images[n][mode]<.25)
        if part(valid.astype('float32'),73,x,y).min()<.99:break
        template=part(hn,49,x,y);search=part(hs[n][mode],73,x,y)
        cc=cv2.matchTemplate(search,template,cv2.TM_CCOEFF_NORMED)
        yy,xx=np.unravel_index(cc.argmax(),cc.shape)
        if not(1<=xx<24 and 1<=yy<24) or cc[yy,xx]<.4:break
        def sub(l,m,r):return float(np.clip(.5*(l-r)/(l-2*m+r),-.5,.5)) if abs(l-2*m+r)>1e-8 else 0.
        dx=xx-12+sub(cc[yy,xx-1],cc[yy,xx],cc[yy,xx+1]);dy=yy-12+sub(cc[yy-1,xx],cc[yy,xx],cc[yy+1,xx])
        record[mode+'_dx_m']=10*dx;record[mode+'_dy_m']=-10*dy
        record[mode+'_offset_m']=float(10*np.hypot(dx,dy));record[mode+'_ncc']=float(cc[yy,xx])
    if 'after_offset_m' in record:validation.append(record)
(O/'DOM影像留出位置复核.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2))
print('Actual reprojected DOM checks:',len(validation),flush=True)
if validation:print('Median offset before/after:',np.median([r['before_offset_m'] for r in validation]),np.median([r['after_offset_m'] for r in validation]),flush=True)
def stretch(a,bounds=None):
    v=np.log(np.clip(a,.0001,.3));valid=np.isfinite(a)&(a>.0001)&(a<.3)
    if bounds is None:bounds=np.percentile(v[valid],[2,98])
    return np.clip((v-bounds[0])/(bounds[1]-bounds[0]),0,1),bounds
fig,axs=plt.subplots(1,2,figsize=(12,5.5),layout='constrained')
back,_=stretch(nac)
axs[0].imshow(back,cmap='gray',extent=[19.5,29.5,-26,-16],vmin=0,vmax=1)
for role,color,marker,label in [('control','#ffb000','o','23 个参考约束点'),('check','#00d9ff','^','11 个留出检查位置')]:
    ss=[s for s in sites if s['role']==role]
    axs[0].scatter([s['nac_x']/1000 for s in ss],[s['nac_y']/1000 for s in ss],s=35,c=color,marker=marker,edgecolors='black',linewidths=.5,label=label)
axs[0].set(xlabel='投影 X（km）',ylabel='投影 Y（km）',title='自动匹配后抽稀的控制与检查位置')
axs[0].legend(loc='lower left',fontsize=9)
rows=list(csv.DictReader((O/'逐点平面偏差.csv').open(encoding='utf-8-sig')))
for run,color,label in [('baseline','#b34a30','仅内部平差'),('nac','#147d92','加入 NAC 约束')]:
    rr=[r for r in rows if r['run']==run and r['role']=='check']
    axs[1].scatter([float(r['east_error_m']) for r in rr],[float(r['north_error_m']) for r in rr],s=50,c=color,label=label,alpha=.8)
axs[1].axhline(0,color='.7',lw=.8);axs[1].axvline(0,color='.7',lw=.8)
axs[1].set(xlabel='相对 NAC 的东向偏差（m）',ylabel='相对 NAC 的北向偏差（m）',title='11 个未施加 NAC 约束的检查位置')
axs[1].set_aspect('equal',adjustable='datalim');axs[1].grid(alpha=.15);axs[1].legend()
fig.suptitle('真实自动匹配与 jigsaw 试验：检查位置偏差中位数 44.2 m → 2.4 m',fontsize=15)
fig.savefig(O/'01_控制点分布与平差效果.png',dpi=160);plt.close(fig)
# Compare real map-projected image pixels; display stretches do not change georeferencing.
chosen=[]
for r in sorted(validation,key=lambda r:r['after_ncc'],reverse=True):
    if not chosen or all(np.hypot(r['x_pixel']-q['x_pixel'],r['y_pixel']-q['y_pixel'])>100 for q in chosen):chosen.append(r)
    if len(chosen)==2:break
assert chosen,'No trustworthy local DOM comparison found'
fig,axs=plt.subplots(len(chosen),3,figsize=(13,4.5*len(chosen)),squeeze=False,layout='constrained')
size=120;yy,xx=np.indices((size,size));checker=(xx//12+yy//12)%2==0
for i,r in enumerate(chosen):
    x,y=r['x_pixel'],r['y_pixel'];n=r['scene']
    a,_=stretch(part(nac,size,x,y));b0=part(images[n]['before'],size,x,y);b1=part(images[n]['after'],size,x,y)
    b,bounds=stretch(b0);c,_=stretch(b1,bounds)
    panels=[a,np.where(checker,a,b),np.where(checker,a,c)]
    titles=['NAC 参考影像',f'仅内部平差：局部偏差 {r["before_offset_m"]:.1f} m',f'加入 NAC：局部偏差 {r["after_offset_m"]:.1f} m']
    for ax,img,title in zip(axs[i],panels,titles):
        ax.imshow(img,cmap='gray',vmin=0,vmax=1,interpolation='nearest');ax.set_title(title);ax.set_xticks([]);ax.set_yticks([])
        ax.plot([8,28],[110,110],color='#ffcc33',lw=3);ax.text(8,105,'200 m',color='#ffcc33',fontsize=9)
    axs[i,0].set_ylabel(r['point_id']+'\n'+n,fontsize=9)
fig.suptitle('实际重新投影的 DOM 棋盘格对比（10 m 格网；显示拉伸仅用于观察）\nNAC 坐标定义为候选；本图不代表绝对定位或 DEM 精度验证',fontsize=13)
fig.savefig(O/'02_DOM平差前后棋盘格对比.png',dpi=160);plt.close(fig)
print('Saved comparison figures',flush=True)
