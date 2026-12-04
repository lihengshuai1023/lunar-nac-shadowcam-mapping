from project_config import get_paths
PATHS = get_paths()
exec(open('work/seam_revision/diagnose.py').read().split('a=gdal.Open')[0])
M=np.array(json.loads((W/'screenshot_affine.json').read_text()));h,w=699,1033
get=lambda a:cv2.warpAffine(a,M,(w,h),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
def guided(z,w,r,eps):
 box=lambda a:cv2.boxFilter(a,-1,(2*r+1,2*r+1),normalize=True,borderType=cv2.BORDER_REFLECT)
 weight=np.maximum(box(w),.001);mean=box(z*w)/weight;var=np.maximum(box(z*z*w)/weight-mean*mean,0);a=var/(var+eps);b=mean-a*mean
 return (box(a*w)/weight)*z+box(b*w)/weight
products=json.loads((O/'scene_products.json').read_text());can=Image.new('RGB',(1033*3,749*3),'white');dr=ImageDraw.Draw(can);font=ImageFont.truetype(str(PATHS.font),22)
for i,p in enumerate(products[:7]):
 a=gdal.Open(p['file']).ReadAsArray();valid=(a>.0015)&(a<.2);z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32');ws=cv2.resize(valid.astype('float32'),(1000,1000),interpolation=cv2.INTER_AREA);zs=cv2.resize(z,(1000,1000),interpolation=cv2.INTER_AREA)
 gs=cv2.GaussianBlur(zs,(0,0),10)/np.maximum(cv2.GaussianBlur(ws,(0,0),10),.001);guide=np.where(ws>.8,zs/np.maximum(ws,.001),gs)
 lo=cv2.resize(guided(guide,ws,10,.04),(5000,5000));br=cv2.resize(guided(guide,ws,40,.25),(5000,5000));gd=z-lo
 # same smooth, bounded normalization across all candidates to compare texture
 texture=.31+.19*np.tanh(gd/(.12*1.6))+.07*np.tanh((lo-br)/.2);texture[~valid]=0
 sat=(a>=.2).astype('uint8');dist=cv2.distanceTransform(1-sat,cv2.DIST_L2,5)*2
 np.savez_compressed(W/(p['scene']+'_cache.npz'),texture=cv2.resize(texture,(2500,2500)),distance=cv2.resize(dist,(2500,2500)),radiance=cv2.resize(a,(2500,2500)))
 x=i%3*1033;y=i//3*749;can.paste(Image.fromarray(np.uint8(np.clip(get(texture),0,1)*255)),(x,y+50));dr.text((x+10,y+10),p['scene'],font=font,fill='black');print(p['scene'],flush=True)
can.save(W/'normalized_candidates.jpg')
