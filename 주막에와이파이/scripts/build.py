import json,subprocess
exec(open('ph.py').read())
V=json.load(open('vad.json'));D=8.0;XF=0.1;SP=1.15;CARD=3.2
plan=[]
for c in range(1,12):
    segs=V[str(c)];n=len(''.join(PH[c]).replace(' ',''))
    S=segs[0][0];exp=n*0.17+0.8;E=segs[0][1]
    for a,b in segs[1:]:
        if a<S+exp:E=b
    if c==6:E=segs[-1][1]
    ss=max(0,S-0.15) if S>0.6 else 0
    end=min(D,E+0.35)
    keep=[(ss,end)]
    spk=[(S,E)]
    if c==6:
        keep=[(0,3.3),(5.0,end)];spk=[(S,2.96),(5.16,E)]
    plan.append(dict(c=c,ss=ss,end=end,keep=keep,spk=spk))
def tmap(p,t):
    off=0
    for a,b in p['keep']:
        if t<=b: return off+max(0,t-a)
        off+=b-a
    return off
for p in plan: p['d']=sum(b-a for a,b in p['keep'])
offs=[];t=0
for p in plan: offs.append(t);t+=p['d']-XF
clips_total=t+XF
def ts(x):
    h=int(x//3600);m=int(x%3600//60);s=x%60
    return f"{h}:{m:02d}:{s:05.2f}"
ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 720","PlayResY: 1280","","[V4+ Styles]",
"Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
"Style: S,Noto Sans CJK KR,56,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,5,1,2,30,30,250,1",
"Style: H,Noto Sans CJK KR,74,&H0000F0FF,&H0000F0FF,&H000000D0,&H80000000,1,0,0,0,100,100,0,0,1,8,2,8,20,20,140,1","","[Events]",
"Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
ass.append(f"Dialogue: 1,{ts(0)},{ts(2.5)},H,,0,0,0,,이 기름진 걸\\N어떻게 먹노?!")
timeline=[]
for k,p in enumerate(plan):
    ph=PH[p['c']];w=[len(x.replace(' ','')) for x in ph];tot=sum(w)
    spt=sum(b-a for a,b in p['spk'])
    def u2t(u):
        for a,b in p['spk']:
            if u<=b-a: return a+u
            u-=b-a
        return p['spk'][-1][1]
    cum=0;
    for x,wi in zip(ph,w):
        u0=spt*cum/tot;cum+=wi;u1=spt*cum/tot
        t0=tmap(p,u2t(u0));t1=tmap(p,u2t(u1))
        a=offs[k]+t0;b=offs[k]+min(t1,p['d']-0.03)
        ass.append(f"Dialogue: 0,{ts(a)},{ts(b)},S,,0,0,0,,{x}")
        timeline.append((p['c'],a))
open('sub.ass','w').write('\n'.join(ass))
inp=[];fc=[]
for k,p in enumerate(plan):
    inp+=['-i',f"gv_{p['c']:02d}.mp4"]
    nseg=len(p['keep'])
    for j,(a,b) in enumerate(p['keep']):
        fc.append(f"[{k}:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS,fps=24,format=yuv420p[v{k}_{j}]")
        fc.append(f"[{k}:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,afade=t=in:d=0.02,afade=t=out:st={b-a-0.03:.3f}:d=0.03[a{k}_{j}]")
    if nseg==1:
        fc.append(f"[v{k}_0]settb=1/24[v{k}];[a{k}_0]anull[a{k}]")
    else:
        cat=''.join(f"[v{k}_{j}][a{k}_{j}]" for j in range(nseg))
        fc.append(f"{cat}concat=n={nseg}:v=1:a=1[vc{k}][a{k}];[vc{k}]fps=24,settb=1/24[v{k}]")
n=len(plan)
inp+=['-loop','1','-framerate','24','-t',str(CARD+0.3),'-i','/mnt/user-data/uploads/Downloads/gam_card.png']
fc.append(f"[{n}:v]split[c1][c2];[c1]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,gblur=sigma=30[bg];[c2]scale=720:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,fps=24,format=yuv420p,setsar=1,settb=1/24[v{n}]")
inp+=['-f','lavfi','-t',str(CARD+0.3),'-i','anullsrc=r=44100:cl=stereo']
fc.append(f"[{n+1}:a]aformat=channel_layouts=stereo[a{n}]")
vp='v0';ap='a0';cum=plan[0]['d']
for k in range(1,n+1):
    dk=plan[k]['d'] if k<n else CARD
    fc.append(f"[{vp}][v{k}]xfade=transition=fade:duration={XF}:offset={cum-XF:.3f}[x{k}]")
    fc.append(f"[{ap}][a{k}]acrossfade=d={XF}[y{k}]")
    vp=f'x{k}';ap=f'y{k}';cum+=dk-XF
total=cum
fc.append(f"[{vp}]subtitles=sub.ass:fontsdir=/usr/share/fonts/opentype/noto,setpts=PTS/{SP}[vo]")
fc.append(f"[{ap}]atempo={SP},aresample=44100[ao]")
json.dump(dict(total=total,out=total/SP,offs=offs,plan=plan,card_start=(cum-CARD)/SP),open('meta.json','w'))
print('total pre-speed',total,'out',total/SP,'card start out',(cum-CARD)/SP)
cmd=['ffmpeg','-y','-v','error']+inp+['-filter_complex',';'.join(fc),'-map','[vo]','-map','[ao]','-c:v','libx264','-crf','22','-preset','veryfast','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-t',f'{total/SP:.2f}','base.mp4']
r=subprocess.run(cmd,capture_output=True,text=True);print(r.stderr[-2000:])
