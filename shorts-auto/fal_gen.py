"""fal.ai 이미지/영상 생성 호출 도구 (키는 환경변수 FAL_KEY 에서만 읽음, 출력하지 않음).

사용:
  python fal_gen.py --model <모델ID> --prompt "..." [--image 참조이미지.png] [--arg key=value ...] --out 결과파일 [--yes]
예:
  python fal_gen.py --model fal-ai/kling-video/v2.5-turbo/pro/image-to-video --prompt "..." --image ref.png --out clip.mp4 --yes
유료 호출이므로 --yes 가 없으면 보내지 않고 요청 내용만 보여 준다.
"""
import argparse, base64, json, mimetypes, os, sys, time, urllib.request, urllib.error
from pathlib import Path


def key():
    k = os.environ.get("FAL_KEY") or os.environ.get("FAL_API_KEY")
    if not k:
        sys.exit("FAL_KEY 환경변수가 없습니다.")
    return k


def call(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Key " + key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"fal 오류 {e.code}: {e.read().decode()[:400]}")


def data_uri(p):
    mt = mimetypes.guess_type(p)[0] or "image/png"
    return f"data:{mt};base64," + base64.b64encode(Path(p).read_bytes()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--image")
    ap.add_argument("--arg", action="append", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    body = {}
    if a.prompt:
        body["prompt"] = a.prompt
    if a.image:
        body["image_url"] = data_uri(a.image)
    for kv in a.arg:
        k, v = kv.split("=", 1)
        try:
            v = json.loads(v)
        except Exception:
            pass
        body[k] = v
    show = {k: (v[:40] + "..." if isinstance(v, str) and len(v) > 80 else v) for k, v in body.items()}
    print("요청:", a.model, json.dumps(show, ensure_ascii=False))
    if not a.yes:
        print("--yes 가 없어 호출하지 않았습니다(유료 호출 전 확인).")
        return
    sub = call("POST", f"https://queue.fal.run/{a.model}", body)
    st, rs = sub["status_url"], sub["response_url"]
    for _ in range(180):
        s = call("GET", st)
        if s.get("status") == "COMPLETED":
            break
        time.sleep(5)
    else:
        sys.exit("시간 초과")
    res = call("GET", rs)
    urls = []
    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("url"), str):
                urls.append(x["url"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(res)
    if not urls:
        sys.exit("결과 URL 없음: " + json.dumps(res)[:300])
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(urls[0], out)
    print("저장:", out, f"({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
