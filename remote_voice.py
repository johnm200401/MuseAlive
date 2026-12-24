#!/usr/bin/env python3
"""用 GPT-SoVITS 的推理頁面說話。只用 Python 標準函式庫。

  python3 remote_voice.py "おはよう。" --ref 參考音檔.wav --out voice.wav

結束代碼：0 成功；2 連不上；3 連上了但合成失敗
每次說話前先指定聲音模型，再合成。
"""
import argparse, hashlib, http.client, json, os, sys, threading, time, urllib.parse, urllib.request, uuid
from pathlib import Path

MEMO = Path.home() / ".cache/remote_voice.json"  # 記住參考音檔傳到電腦後的位置，不用每次重傳
SERVER = "http://127.0.0.1:9872"
GPT = ""
SOVITS = ""
REF_TEXT = ""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("text", help="日文台詞")
    p.add_argument("--ref", required=True, help="參考音檔")
    p.add_argument("--ref-text", default=REF_TEXT)
    p.add_argument("--gpt", default=GPT)
    p.add_argument("--sovits", default=SOVITS)
    p.add_argument("--out", default="voice.wav")
    p.add_argument("--steps", type=int, choices=(4, 8, 16, 32), default=32)
    p.add_argument("--speed", type=float, default=1)
    p.add_argument("--proxy")
    p.add_argument("--server", default=SERVER)
    p.add_argument("--connect-timeout", type=float, default=6)
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--load-only", action="store_true", help="只載入聲音，不合成")
    p.add_argument("--keep", action="store_true", help="聲音剛載入過，直接合成")
    a = p.parse_args()
    if not a.text.strip():
        p.error("台詞是空的")
    with open(a.ref, "rb") as f:
        ref = f.read()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": a.proxy} if a.proxy else {}))
    t0 = time.time()

    def call(path, body=None, ctype="application/json", timeout=20):
        req = urllib.request.Request(a.server + path, data=body, headers={"Content-Type": ctype} if body else {})
        return opener.open(req, timeout=timeout)

    def run(name, data, first=20):
        """呼叫一個 Gradio 功能，等它完成並回傳結果。"""
        with call(f"/call/{name}", json.dumps({"data": data}).encode(), timeout=first) as r:
            event = json.load(r)["event_id"]
        return lambda: wait(name, event)

    def wait(name, event):
        kind = ""
        with call(f"/call/{name}/{event}", timeout=a.timeout) as r:
            for line in r:
                line = line.decode("utf-8", "replace").strip()
                if time.time() - t0 > a.timeout:
                    raise TimeoutError("等待逾時")
                if line.startswith("event:"):
                    kind = line[6:].strip()
                elif line.startswith("data:") and kind == "error":
                    raise RuntimeError(f"電腦端 {name} 回報錯誤：{line[5:].strip()}")
                elif line.startswith("data:") and kind == "complete":
                    return json.loads(line[5:])
        raise RuntimeError(f"{name} 沒有完成")

    key = a.server + "|" + hashlib.sha256(ref).hexdigest()
    try:
        memo = json.loads(MEMO.read_text())
        memo = memo if isinstance(memo, dict) else {}
    except (OSError, ValueError):
        memo = {}

    def upload():
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="ref.wav"\r\n'
                f"Content-Type: audio/wav\r\n\r\n").encode() + ref + f"\r\n--{b}--\r\n".encode()
        with call("/upload", body, f"multipart/form-data; boundary={b}") as r:
            memo[key] = json.load(r)[0]
        try:
            MEMO.parent.mkdir(parents=True, exist_ok=True)
            tmp = MEMO.with_name(f"{MEMO.name}.{os.getpid()}")
            tmp.write_text(json.dumps(memo))
            tmp.replace(MEMO)
        except OSError:
            pass

    def more():
        """新版 GPT-SoVITS（2026 年 10 月起）多了三格：加速、閃電注意力、CFG。舊版沒有，多給會出錯。"""
        with call("/info") as r:
            n = len(json.load(r)["named_endpoints"]["/get_tts_wav"]["parameters"])
        return [True, False, None][:max(0, n - 16)]

    def speak():
        return run("get_tts_wav", [
            {"path": memo[key], "orig_name": "ref.wav", "meta": {"_type": "gradio.FileData"}},
            a.ref_text, "日文", a.text, "日文", "凑四句一切", 15, 1, 1, False, a.speed, False, None, a.steps, False, 0.3, *more()])()

    try:
        gpt = None if a.keep else run("change_gpt_weights", [a.gpt], a.connect_timeout)
    except (OSError, http.client.HTTPException) as e:
        print(f"連不上電腦的語音服務：{e}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, KeyError) as e:
        print(f"電腦的回應不正常：{e!r}", file=sys.stderr)
        sys.exit(3)

    try:
        reused, failed, th = key in memo, [], None
        if not reused:
            def job():
                try:
                    upload()
                except Exception as e:
                    failed.append(e)
            th = threading.Thread(target=job, daemon=True)
            th.start()
        t1 = time.time()
        if gpt:
            gpt()
            run("change_sovits_weights", [a.sovits, "日文", "日文"])()
        if th:
            th.join()
            if failed:
                raise failed[0]
        t2 = time.time()
        if a.load_only:
            return
        try:
            result = speak()
        except RuntimeError:
            if not reused:
                raise
            upload()  # 記住的位置可能已被清掉，重傳一次再試
            result = speak()
        t3 = time.time()
        if not result or not result[0]:
            raise RuntimeError("沒有收到音檔")
        for i in range(3):
            try:
                with call("/file=" + urllib.parse.quote(result[0]["path"], safe="/:")) as r:
                    wav = r.read()
                break
            except (OSError, http.client.HTTPException):
                if i == 2:
                    raise
                time.sleep(1)
        if wav[:4] != b"RIFF" or len(wav) < 1000:
            raise RuntimeError("收到的不是正常的 WAV")
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, KeyError, IndexError) as e:
        print(f"合成失敗：{e!r}", file=sys.stderr)
        sys.exit(3)
    tmp = a.out + ".part"
    with open(tmp, "wb") as f:
        f.write(wav)
    os.replace(tmp, a.out)
    print(f"音檔：{a.out}（{len(wav) / 1024:.0f} KB），總共 {time.time() - t0:.1f} 秒"
          f"（載入聲音 {t2 - t1:.1f}、合成 {t3 - t2:.1f}、傳回 {time.time() - t3:.1f}）")


if __name__ == "__main__":
    main()
