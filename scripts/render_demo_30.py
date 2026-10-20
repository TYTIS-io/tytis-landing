"""Build the 30-second actual-app edit; no invented UI or generated footage.

Requires Pillow, numpy, kokoro-onnx, soundfile and ffmpeg/ffprobe.
Use --captures to select the original Oct16 actual-app capture folder and
--models to select downloaded kokoro-v1.0.int8.onnx / voices-v1.0.bin.
The source captures are kept outside the landing-page Git repository.
"""
from pathlib import Path
import argparse, bisect, json, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
W,H,FPS=1920,1080,30
WHITE=(235,243,250);BLUE=(192,223,248);MUTED=(145,165,184);CORAL=(255,107,91)
FONT='/System/Library/Fonts/HelveticaNeue.ttc'
def font(n):return ImageFont.truetype(FONT,n)
def stamp(t):
 ms=round(t*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'
def fit(im,box):
 im=im.copy().convert('RGBA');factor=min(box[2]/im.width,box[3]/im.height)
 im=im.resize((round(im.width*factor),round(im.height*factor)),Image.Resampling.LANCZOS)
 return im,(box[0]+(box[2]-im.width)//2,box[1]+(box[3]-im.height)//2)
def text(draw,xy,words,size,color=WHITE):draw.text(xy,words,font=font(size),fill=color)
def render(args):
 meta=json.loads((ROOT/'docs/demo/demo-30.json').read_text());scenes=meta['scenes']
 out=args.output;out.mkdir(parents=True,exist_ok=True)
 work=args.work;work.mkdir(parents=True,exist_ok=True)
 if not args.reuse_audio_from:
  from kokoro_onnx import Kokoro
  import soundfile as sf
  k=Kokoro(str(args.models/'kokoro-v1.0.int8.onnx'),str(args.models/'voices-v1.0.bin'))
  sr=24000;track=np.zeros(30*sr,np.float32);cue=[]
  for i,s in enumerate(scenes):
   phrase=s['text'].replace('Tytis','Titus')
   # Independently synthesized phrases retain natural pauses, never sped up in the edit.
   audio,rate=k.create(phrase,voice=meta['voice'],speed=.94,lang='en-us')
   assert rate==sr
   active=np.flatnonzero(np.abs(audio)>.003)
   if len(active):audio=audio[max(0,active[0]-int(.04*sr)):min(len(audio),active[-1]+int(.12*sr))]
   dur=len(audio)/sr;available=s['end']-s['start']-.25
   if dur>available:raise ValueError(f"Voice phrase {i} too long: {dur:.2f}>{available:.2f}; shorten copy, don't rush voice")
   start=s['start']+.12;at=round(start*sr);track[at:at+len(audio)]=audio
   s['voice_start']=start;s['voice_end']=start+dur
   sf.write(work/f'voice-{i}.wav',audio,sr)
   words=sum(len(x.split()) for x in s['captions']);cstart=start
   for line in s['captions']:
    cend=cstart+dur*len(line.split())/words;cue.append((cstart,cend,line));cstart=cend
   print('Voice',i,round(dur,2),'seconds',flush=True)
  peak=np.max(np.abs(track));track*=min(.85/max(peak,1e-6),1.4)
  sf.write(work/'narration.wav',track,sr,subtype='PCM_16')
  (out/'tytis-demo-30.vtt').write_text('WEBVTT\n\n'+'\n\n'.join(f'{stamp(a)} --> {stamp(b)}\n{line}' for a,b,line in cue)+'\n')
  (work/'timing.json').write_text(json.dumps(meta,indent=2)+'\n')
  (out/'tytis-demo-30-transcript.txt').write_text('\n\n'.join(s['text'] for s in scenes)+'\n')
 # Actual app pixels: only crops/resizes and editorial framing; no fabricated buttons/states.
 captures={p.name:Image.open(p).convert('RGB') for p in args.captures.glob('[0-9]*.png')}
 current={p.name:Image.open(p).convert('RGB') for p in args.current_captures.glob('current-*.png')} if args.current_captures else {}
 motion=[Image.open(p).convert('RGB') for p in sorted(args.captures.glob('motion-*.png'))]
 times=json.loads((args.captures/'motion-timing.json').read_text())
 logo=Image.open(ROOT/'public/brand/tytis-full-dark.png').convert('RGBA');logo=logo.crop(logo.getbbox());logo.thumbnail((240,74),Image.Resampling.LANCZOS)
 yy,xx=np.mgrid[0:H,0:W];glow=np.exp(-((xx-1470)**2/950**2+(yy-320)**2/700**2))
 bg=np.zeros((H,W,3),np.uint8)
 for c,(b,amp) in enumerate([(7,10),(13,18),(20,27)]):bg[:,:,c]=b+amp*glow
 background=Image.fromarray(bg).convert('RGBA')
 # Render a clean master first; captions are selectable VTT rather than a duplicate burned layer.
 p=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',str(work/'picture-master.mp4')],stdin=subprocess.PIPE)
 poster=None;thumbs=[]
 for fi in range(30*FPS):
  t=fi/FPS;si=next(i for i,s in enumerate(scenes) if s['start']<=t<s['end']);s=scenes[si];kind=s['kind'];elapsed=t-s['start']
  im=background.copy();im.alpha_composite(logo,(76,39));d=ImageDraw.Draw(im)
  text(d,(1470,61),'TYTIS / IN 30 SECONDS',20,MUTED)
  if kind=='hook':
   text(d,(90,252),'YOUR CAMERAS, CONNECTED.',19,CORAL)
   text(d,(85,309),'Your cameras.',86);text(d,(85,415),'A clearer case.',86,BLUE)
   text(d,(90,570),'Watchlist alerts. Useful footage.',28,MUTED)
   text(d,(90,615),'One place to follow up.',28,MUTED)
   idx=max(0,bisect.bisect_right(times,2+elapsed)-1)
   shot=motion[min(idx,len(motion)-1)].crop((290,130,970,620))
   picture,pos=fit(shot,(815,240,1020,735));im.alpha_composite(picture,pos)
   d=ImageDraw.Draw(im);text(d,(90,789),'ACTUAL APP  /  PUBLIC DEMO FOOTAGE',18,MUTED)
  elif kind=='cta':
   text(d,(90,228),'LOCAL PROCESSING. HUMAN JUDGMENT.',22,CORAL)
   text(d,(82,309),'See Tytis',100);text(d,(82,428),'in your store.',100,BLUE)
   text(d,(90,593),'Built around compatible cameras.',32,MUTED)
   text(d,(90,646),'Core processing runs on site.',32,MUTED)
   d.rounded_rectangle((92,765,650,848),radius=20,fill=BLUE)
   text(d,(125,783),'Request a walkthrough',34,(12,31,47))
   d.line((579,798,605,798),fill=(12,31,47),width=2);d.line((593,787,605,798,593,809),fill=(12,31,47),width=2)
   # Minimal right-side journey echoes the actual three feature beats.
   for j,(title,sub) in enumerate([('01  Review','Possible watchlist matches'),('02  Find','Relevant footage and context'),('03  Keep','Visits, clips and notes')]):
    y=300+j*155;text(d,(1190,y),title,42,BLUE);text(d,(1190,y+65),sub,24,MUTED);d.line((1190,y+115,1770,y+115),fill=(44,63,80),width=1)
  else:
   labels={'alert':'01 / SPOT','verify':'02 / VERIFY','review':'03 / FIND','case':'04 / KEEP'}
   text(d,(90,151),labels[kind],19,CORAL);text(d,(86,190),s['headline'],65)
   if kind=='alert':
    source=captures['01-alert.png'];crop=(655,72,1325,515)
   elif kind=='verify':
    source=captures['06-compare.png'] if elapsed<2.65 else captures['02-verify-before.png']
    crop=(655,230,1325,700) if elapsed<2.65 else (655,180,1325,505)
   elif kind=='review':
    idx=max(0,bisect.bisect_right(times,elapsed+.5)-1);source=motion[min(idx,len(motion)-1)];crop=(270,83,1325,758)
   else:
    source=captures['05-person-case.png'] if elapsed<1.5 else captures['10-case-notes.png'];crop=(202,43,1150,705) if elapsed<1.5 else (205,215,1150,750)
   shot=source.crop(crop)
   if current and kind=='alert':
    source=current['current-clip.png'];shot=source.crop((10,40,source.width-10,source.height-34))
   elif current and kind=='verify':
    shot=current['current-compare.png'] if elapsed<2.65 else current['current-verify.png']
   elif current and kind=='case':
    source=current['current-case.png'] if elapsed<1.5 else current['current-case-notes.png']
    shot=source if elapsed<1.5 else source.crop((0,318,source.width,source.height))
   # Hold a fixed crop and scale within each shot; retain only deliberate close-up cuts.
   picture,pos=fit(shot,(90,294,1740,653));im.alpha_composite(picture,pos)
   d=ImageDraw.Draw(im)
   box=(*pos,pos[0]+picture.width,pos[1]+picture.height)
   d.rounded_rectangle((box[0]-1,box[1]-1,box[2]+1,box[3]+1),radius=6,outline=(50,70,87),width=1)
   text(d,(90,962),'ACTUAL APP  /  EDITED DEMO',17,MUTED)
  d=ImageDraw.Draw(im)
  # Discrete scene progress; no busy particles, transitions, fake performance or audio stings.
  for j in range(6):
   x=90+j*291;d.rounded_rectangle((x,1040,x+271,1043),radius=1,fill=BLUE if j<=si else (35,53,70))
  if fi in (60,180,330,480,645,825):
   small=im.convert('RGB');small.thumbnail((640,360));thumbs.append(small)
  if fi==330:poster=im.convert('RGB').copy();poster.save(out/'tytis-demo-30-poster.jpg',quality=92)
  p.stdin.write(im.convert('RGB').tobytes())
  if fi%150==0:print('Rendered',fi,'/900',flush=True)
 p.stdin.close()
 if p.wait():raise RuntimeError('Encoding failed')
 audio_source=args.reuse_audio_from or work/'narration.wav'
 audio_options=['-c:a','copy'] if args.reuse_audio_from else ['-af','loudnorm=I=-16:TP=-1.5:LRA=7','-c:a','aac','-b:a','160k','-ar','48000']
 subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(work/'picture-master.mp4'),'-i',str(audio_source),'-map','0:v:0','-map','1:a:0','-c:v','copy',*audio_options,'-t','30','-movflags','+faststart',str(out/'tytis-demo-30.mp4')],check=True)
 sheet=Image.new('RGB',(1280,1080),(7,13,20))
 for i,im in enumerate(thumbs):sheet.paste(im,((i%2)*640,(i//2)*360))
 sheet.save(work/'storyboard.jpg',quality=94)
 print('Complete: 30 seconds / 1920x1080 /30fps',flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('--reuse-audio-from',type=Path,help='Copy existing MP4 audio exactly; retain existing captions and timing files')
 a.add_argument('--current-captures',type=Path);a.add_argument('--captures',type=Path,required=True);a.add_argument('--models',type=Path,required=True)
 a.add_argument('--work',type=Path,default=ROOT/'output/demo-30');a.add_argument('--output',type=Path,default=ROOT/'public/media')
 render(a.parse_args())
