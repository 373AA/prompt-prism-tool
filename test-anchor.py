# -*- coding: utf-8 -*-
"""端到端验证：整套换人是否真的换掉身份与服装。用本地 API 后端跑一次真实请求。"""
import base64, json, subprocess, sys, time, urllib.request
from pathlib import Path

PORT = 18899
ROOT = Path(__file__).resolve().parent
IMG = ROOT / "output" / "images" / "035143_tagger.jpg"
MODE1 = "--mode1" in sys.argv
META1 = ("A detailed illustration of a young woman standing full body against a plain white "
         "background. She has very long aqua twin tails tied with black ribbons, aqua eyes, a "
         "confident smile, and a black headset with red accents on her head. She wears a "
         "sleeveless white collared shirt with a teal necktie, detached black sleeves with teal "
         "trim, a black pleated skirt with teal edging, black thigh-high socks and black boots. "
         "Clean lineart, flat cel shading, high contrast, vibrant colors.")

ANCHOR = {
    "scope": "整套换人",
    "trigger": "",
    "character": "YASHU, fair skin, turquoise blue eyes, long pointed elf ears, "
                 "long dark eyelashes, and lightly flushed cheeks.",
    "outfit_trigger": "",
    "outfit": "She is wearing a fitted glossy white knee-length dress with an asymmetric "
              "neckline exposing her left shoulder, a short open two-button placket, long "
              "cuffed sleeves, and a wide fitted waistband, along with white low-heeled pumps.",
    "position": "",
}


def post(path, obj):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def get(path):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=60))


def main():
    proc = subprocess.Popen([sys.executable, "server.py", "--port", str(PORT), "--no-browser"],
                            cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                get("/api/state")
                break
            except Exception:
                time.sleep(0.5)
        else:
            print("SERVER 起不来")
            return

        b64 = base64.b64encode(IMG.read_bytes()).decode()
        body = {
            "mode": "mode1" if MODE1 else "mode2", "target": "krea2", "backend": "api",
            "keep": False,
            "images": ["data:image/jpeg;base64," + b64],
            "meta": META1 if MODE1 else "", "prev_en": "",
            "meta_source": "raw", "pure": False, "char_api": False, "anchor": ANCHOR,
        }
        r = post("/api/run", body)
        job = r["job"]
        print("job:", job)
        t0 = time.time()
        while True:
            p = get("/api/progress?id=" + job)
            st = p.get("status")
            if st == "done":
                res = p.get("result") or {}
                print("\n===== 用时 %.1fs =====" % (time.time() - t0))
                logs = [l for l in (p.get("log") or []) if "第二轮" in l or "替换" in l or "锚定" in l]
                print("LOG:", "\n     ".join(logs))
                print("anchor_applied:", res.get("anchor_applied"))
                secs = res.get("sections") or []
                print("段数:", len(secs), [(s.get("n"), (s.get("title") or "")[:14]) for s in secs])
                print("CARD:\n" + (res.get("card") or "")[:1200])
                print("\nPROMPT:\n" + (res.get("prompt") or ""))
                break
            if st == "error":
                print("ERROR:", p.get("error"))
                break
            time.sleep(1.5)
            if time.time() - t0 > 280:
                print("TIMEOUT at", p.get("stage"))
                break
    finally:
        proc.terminate()


if __name__ == "__main__":
    main()
