"""쇼츠 자동 편집: 내레이션 음성 -> 받아쓰기 -> 무음 컷 -> 자막 -> BGM -> 검사 -> MP4.

사용: python shorts_edit.py --voice voice.mp3 --out out.mp4 [--bg bg.mp4|bg.jpg] [--bgm bgm.mp3]
                            [--rules rules.json] [--highlight 단어,단어]
"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT_RULES = {
    "width": 1080, "height": 1920,
    "max_chars_per_line": 16,      # 자막 한 줄 글자 수
    "max_gap_s": 0.35,             # 말 사이 이보다 긴 무음은 잘라냄
    "keep_gap_s": 0.12,            # 자른 뒤 남길 쉼
    "bgm_volume": 0.18,            # BGM 기본 음량
    "duck": True,                  # 말할 때 BGM 자동 감소
    "min_len_s": 30, "max_len_s": 40,
    "font": "Malgun Gothic", "font_size": 78,
    "highlight_color": "00A5FF",   # ASS BGR: 주황
    "whisper_model": "small", "language": "ko",
}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        raise SystemExit("명령 실패: " + " ".join(map(str, cmd[:3])) + "\n" + r.stderr[-800:])
    return r


def transcribe(voice, rules):
    from faster_whisper import WhisperModel
    model = WhisperModel(rules["whisper_model"], device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(voice), language=rules["language"], word_timestamps=True)
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append({"w": t, "s": float(w.start), "e": float(w.end)})
    return words


def plan_cuts(words, rules):
    """단어 시각으로 긴 무음을 줄인 새 타임라인 계산. keep 구간과 새 단어 시각을 돌려준다."""
    keep, new_words, cursor = [], [], 0.0
    seg_start = max(0.0, words[0]["s"] - 0.05)
    prev_end = words[0]["e"]
    seg_words = [words[0]]
    def close(seg_start, seg_end, seg_words, cursor):
        keep.append((seg_start, seg_end))
        for w in seg_words:
            new_words.append({"w": w["w"], "s": cursor + w["s"] - seg_start, "e": cursor + w["e"] - seg_start})
        return cursor + (seg_end - seg_start)
    for w in words[1:]:
        gap = w["s"] - prev_end
        if gap > rules["max_gap_s"]:
            end = prev_end + rules["keep_gap_s"] / 2
            cursor = close(seg_start, end, seg_words, cursor)
            seg_start, seg_words = w["s"] - rules["keep_gap_s"] / 2, []
        seg_words.append(w)
        prev_end = w["e"]
    cursor = close(seg_start, prev_end + 0.15, seg_words, cursor)
    return keep, new_words, cursor


def make_ass(words, rules, highlight, path):
    maxc = rules["max_chars_per_line"]
    lines, cur = [], []
    for w in words:
        if cur and len("".join(x["w"] for x in cur)) + len(w["w"]) > maxc:
            lines.append(cur); cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    hc = rules["highlight_color"]
    def ts(t):
        h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
        return f"{h}:{m:02d}:{s:05.2f}"
    ev = []
    for i, ln in enumerate(lines):
        start = ln[0]["s"]
        end = lines[i + 1][0]["s"] if i + 1 < len(lines) else ln[-1]["e"] + 0.3
        end = min(end, ln[-1]["e"] + 0.6)
        text = " ".join(
            ("{\\c&H%s&}%s{\\c&HFFFFFF&}" % (hc, x["w"])) if any(h and h in x["w"] for h in highlight) else x["w"]
            for x in ln)
        ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Default,,0,0,0,,{text}")
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\n\n"
        "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
        "Style: Default,%s,%d,&H00FFFFFF,&H00000000,&H80000000,1,5,2,2,60,60,420\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    ) % (rules["width"], rules["height"], rules["font"], rules["font_size"])
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def qa(out, rules):
    problems = []
    dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out]).stdout.strip())
    if dur < rules["min_len_s"]:
        problems.append(f"길이 {dur:.1f}s < {rules['min_len_s']}s")
    if dur > rules["max_len_s"]:
        problems.append(f"길이 {dur:.1f}s > {rules['max_len_s']}s")
    r = subprocess.run(["ffmpeg", "-i", out, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
    if not m or float(m.group(1)) < -45:
        problems.append("소리 없음/너무 작음")
    r = subprocess.run(["ffmpeg", "-i", out, "-vf", "blackdetect=d=1:pix_th=0.05", "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if "black_start" in r.stderr and "--bg" not in sys.argv:
        pass  # 배경을 안 준 경우 검은 화면은 의도된 것
    elif "black_start" in r.stderr:
        problems.append("1초 이상 검은 화면 구간 있음")
    return dur, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bg")
    ap.add_argument("--bgm")
    ap.add_argument("--rules")
    ap.add_argument("--highlight", default="")
    a = ap.parse_args()
    rules = dict(DEFAULT_RULES)
    rp = Path(a.rules) if a.rules else HERE / "rules.json"
    if rp.exists():
        rules.update(json.loads(rp.read_text(encoding="utf-8")))
    highlight = [h for h in a.highlight.split(",") if h]
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="shorts_"))
    voice = Path(a.voice).resolve()

    print("1/6 받아쓰기...")
    words = transcribe(voice, rules)
    if not words:
        raise SystemExit("받아쓰기 결과가 비어 있음")
    print("2/6 무음 컷 계획...")
    keep, nwords, total = plan_cuts(words, rules)
    print(f"    {len(keep)}개 구간, 새 길이 {total:.1f}s")
    # 음성 컷
    parts = "".join(f"[0:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS[a{i}];" for i, (s, e) in enumerate(keep))
    cat = "".join(f"[a{i}]" for i in range(len(keep))) + f"concat=n={len(keep)}:v=0:a=1[v]"
    cut = work / "voice_cut.wav"
    run(["ffmpeg", "-y", "-i", str(voice), "-filter_complex", parts + cat, "-map", "[v]", "-ar", "44100", str(cut)])
    print("3/6 자막 만들기...")
    make_ass(nwords, rules, highlight, work / "sub.ass")
    print("4/6 영상 합성...")
    W, H = rules["width"], rules["height"]
    inputs = []
    if a.bg:
        bg = Path(a.bg).resolve()
        if bg.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", str(bg)]
        else:
            inputs += ["-stream_loop", "-1", "-t", f"{total:.2f}", "-i", str(bg)]
    else:
        inputs += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", f"color=c=0x131316:s={W}x{H}:r=30"]
    inputs += ["-i", str(cut)]
    vf = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,subtitles=sub.ass[v]"
    n = 2
    if a.bgm:
        inputs += ["-stream_loop", "-1", "-i", str(Path(a.bgm).resolve())]
        vol = rules["bgm_volume"]
        if rules["duck"]:
            af = (f"[2:a]volume={vol}[bg];[1:a]asplit=2[vo][sc];"
                  f"[bg][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck];"
                  f"[vo][duck]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            af = f"[2:a]volume={vol}[bg];[1:a][bg]amix=inputs=2:duration=first:normalize=0[a]"
        fc = vf + ";" + af
    else:
        fc = vf + ";[1:a]anull[a]"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], cwd=work)
    print("5/6 자동 검사...")
    dur, problems = qa(str(out), rules)
    print(f"6/6 완료: {out} ({dur:.1f}s)")
    if problems:
        print("검사 탈락:", "; ".join(problems))
        sys.exit(2)
    print("검사 통과")


if __name__ == "__main__":
    main()
