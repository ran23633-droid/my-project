# 클립별 음성 구간 검출 (gv_01.mp4 ~ gv_NN.mp4 가 현재 폴더에 있어야 함) -> vad.json
import subprocess,numpy as np,json,glob
from scipy.signal import butter,sosfiltfilt
sos=butter(4,[250,3400],btype='band',fs=16000,output='sos')
R={}
files=sorted(glob.glob('gv_*.mp4'))
for f in files:
    c=int(f[3:5])
    raw=subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout
    x=np.frombuffer(raw,dtype=np.float32);y=sosfiltfilt(sos,x)
    fr=640;n=len(y)//fr;e=np.sqrt((y[:n*fr].reshape(n,fr)**2).mean(1))+1e-9
    db=20*np.log10(e);nf=np.percentile(db,15);pk=np.percentile(db,90)
    th=max(nf+9,pk-18);act=db>th
    idx=np.where(act)[0];segs=[];s=idx[0];p=idx[0]
    for k in idx[1:]:
        if (k-p)*0.04>0.5: segs.append((s*0.04,(p+1)*0.04));s=k
        p=k
    segs.append((s*0.04,(p+1)*0.04))
    R[c]=[(round(float(a),2),round(float(b),2)) for a,b in segs if b-a>0.3]
    print(c,R[c])
json.dump(R,open('vad.json','w'))
