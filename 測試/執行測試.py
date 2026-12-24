"""檢查小夥伴有沒有被改壞。全部用假資料，在暫存資料夾裡跑，不會碰到真的聊天、金鑰和設定。
用法：python 執行測試.py          全部
      python 執行測試.py 說話 設定   只跑名字裡有這些字的
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SAY = {1: "分段念", 2: "停止和失敗", 3: "等太久", 4: "關掉配合語音", 5: "先場景再念", 6: "長場景", 7: "不用等聲音", 8: "都不能翻譯", 9: "待機影片",
       10: "思考影片", 11: "合成很慢", 13: "連著兩則", 14: "說話影片", 15: "字幕"}
JOBS = [(f"說話-{v}", ["node", HERE / "說話.mjs", str(k)]) for k, v in SAY.items()] + [
    ("設定分頁", ["node", HERE / "設定分頁.mjs"]), ("翻譯設定", ["node", HERE / "翻譯設定.mjs"]),
    ("翻譯備援", [sys.executable, HERE / "翻譯備援.py"]), ("安全", [sys.executable, HERE / "安全.py"])]


def free(n, taken):
    """找一段沒有人在用的埠。"""
    p = 18000
    while True:
        if not any(q in taken for q in range(p, p + n)):
            try:
                for q in range(p, p + n):
                    with socket.socket() as s:
                        s.bind(("127.0.0.1", q))
                taken.update(range(p, p + n))
                return p
            except OSError:
                pass
        p += n


def run(job, port, base):
    name, cmd = job
    d = base / name
    d.mkdir()
    (d / "這是測試.txt").write_text("暫存的測試資料夾，可以刪掉", encoding="utf-8")
    for f in ("musealive.py", "winfix.py", "remote_voice.py", "page.html", "pill.html", "tip.html", "start.bat"):
        shutil.copy(ROOT / f, d)
    shutil.copytree(ROOT / "musegadget", d / "musegadget", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(HERE / "影片", d / "videos")
    for f in ("images", "state", "face", "album"):
        (d / f).mkdir()
    (d / "state" / "pairing.json").write_text("{}", encoding="utf-8")  # 假的配對檔
    (d / "settings.json").write_text(json.dumps({
        "port": port, "listen": "127.0.0.1", "key": "test", "lm_url": f"http://127.0.0.1:{port + 2}", "translator": "lm",
        "sovits_url": f"http://127.0.0.1:{port + 2}", "sovits_start": False, "backup": "", "pace": True,
        "notify_kinds": ["main", "topics", "files", "trouble"]}), encoding="utf-8")
    (d / "topics.json").write_text(json.dumps([{"id": "11111111-1111-4111-8111-111111111111", "name": "京都旅行", "new": False}]), encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "MA_TEST_PORT": str(port),
           "MA_TEST_PY": sys.executable, "MA_TEST_FAKE": str(HERE / "假小夥伴.py")}
    t = time.time()
    p = subprocess.Popen(list(map(str, cmd)), cwd=d, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out = p.communicate(timeout=60)[0].decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        out = p.communicate()[0].decode("utf-8", "replace") + "\n超過 60 秒，停掉了"
    good = p.returncode == 0 and "沒過的 0" in out
    print(("通過  " if good else "沒過  ") + f"{name}  {time.time() - t:.0f} 秒", flush=True)
    if not good:
        print("\n".join("      " + x[:400] for x in out.splitlines() if not x.startswith("ok ")), flush=True)
    return good


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    jobs = [j for j in JOBS if len(sys.argv) < 2 or any(a in j[0] for a in sys.argv[1:])]
    if not shutil.which("node"):
        sys.exit("要先安裝 Node.js 才能測試")
    base, taken = Path(tempfile.mkdtemp(prefix="musealive-test-")), set()
    ports = [free(5, taken) for _ in jobs]
    with ThreadPoolExecutor(4) as ex:  # 一次四個，不要讓電腦太忙，時間才量得準
        res = list(ex.map(lambda x: run(*x, base), zip(jobs, ports)))
    if all(res):
        time.sleep(1)
        shutil.rmtree(base, ignore_errors=True)
        print(f"\n全部通過（{len(res)} 項）")
    else:
        print(f"\n{res.count(False)} 項沒過。紀錄留在 {base}")
    sys.exit(not all(res))
