from project_config import get_paths
PATHS = get_paths()
exec(open('work/seam_revision/diagnose.py').read().split('a=gdal.Open')[0])
M=np.array(json.loads((W/'screenshot_affine.json').read_text()))/2
get=lambda a:cv2.warpAffine(a,M,(1033,699),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
base=cv2.resize(gdal.Open(str(O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif')).ReadAsArray(),(2500,2500))
mask=cv2.resize(gdal.Open(str(R/'outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif')).ReadAsArray(),(2500,2500)).astype('float32')
d=np.load(W/'M023623631SC_cache.npz')['distance'];f=np.load(W/'M056296395SC_cache.npz');g=np.load(W/'M060955242SC_cache.npz')
donor=.85*f['texture']+.15*g['texture'];valid=(f['radiance']>.0015)&(f['radiance']<.2)&(g['radiance']>.0015)&(g['radiance']<.2)
can=Image.new('RGB',(2066,1538),'white');dr=ImageDraw.Draw(can);font=ImageFont.truetype(str(PATHS.font),25)
for i,(radius,sigma) in enumerate([(150,60),(300,100),(450,150),(600,200)]):
 zone=cv2.dilate(mask,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(radius/2)*2+1,)*2));zone=cv2.GaussianBlur(zone,(0,0),sigma/4)
 q=np.clip((1800-d)/800,0,1);q=q*q*(3-2*q);w=zone*q*valid
 result=base*(1-w)+donor*w
 np.savez_compressed(W/f'blend_{radius}.npz',weight=w)
 x=i%2*1033;y=i//2*769;can.paste(Image.fromarray(np.uint8(np.clip(get(result),0,1)*255)),(x,y+70));dr.text((x+10,y+15),f'feather zone {radius} m, sigma {sigma} m',font=font,fill='black')
can.save(W/'blend_options.jpg')
