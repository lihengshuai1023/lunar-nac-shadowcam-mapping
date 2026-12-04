from project_config import get_paths
PATHS = get_paths()
exec(open('work/seam_revision/test_blend.py').read().split('can=Image.new')[0])
can=Image.new('RGB',(2066,1538),'white');dr=ImageDraw.Draw(can);font=ImageFont.truetype(str(PATHS.font),25)
for i,p in enumerate(sorted(W.glob('blend_[0-9]*.npz'))):
 w=np.load(p)['weight'];result=base*(1-w)+donor*w
 x=i%2*1033;y=i//2*769;can.paste(Image.fromarray(np.uint8(np.clip(get(result),0,1)*255)),(x,y+70));dr.text((x+10,y+15),p.stem,font=font,fill='black')
can.save(W/'blend_options_partial.jpg')
