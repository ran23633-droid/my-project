#!/bin/bash
# base.mp4 + bgm.wav -> final.mp4 (BGM 사이드체인 + loudnorm -14 LUFS, 30MB 미만)
D=$(python3 -c "import json;print(round(json.load(open('meta.json'))['out'],2))")
ffmpeg -y -v error -i base.mp4 -i bgm.wav -filter_complex "[1:a]atrim=0:$D,volume=0.30,afade=t=in:d=1.0,afade=t=out:st=$(python3 -c "print($D-2.0)"):d=2.0[b];[0:a]asplit[v1][v2];[b][v2]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[bd];[v1][bd]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]" -map 0:v -map "[a]" -c:v libx264 -crf 26 -maxrate 2500k -bufsize 5000k -preset veryfast -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart -shortest final.mp4
