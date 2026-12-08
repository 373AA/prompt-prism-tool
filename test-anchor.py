# -*- coding: utf-8 -*-
"""端到端验证：整套换人是否真的换掉身份与服装。用本地 API 后端跑一次真实请求。"""
import base64, json, subprocess, sys, time, urllib.request
from pathlib import Path

PORT = 18899
ROOT = Path(__file__).resolve().parent
IMG = ROOT / "output" / "images" / "035143_tagger.jpg"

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
            "mode": "mode2", "target": "krea2", "backend": "api", "keep": False,
            "images": ["data:image/jpeg;base64," + b64], "meta": "", "prev_en": "",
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
