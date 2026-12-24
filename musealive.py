#!/usr/bin/env python3
"""小夥伴的聲音：接收 Muse 主聊天室的訊息，用本機 GPT-SoVITS 念出來，並提供網頁給電腦和平板看。
只收發聊天，沒有提供任何可以操作這台電腦的指令。"""
import array, asyncio, base64, ctypes, glob, hashlib, io, json, logging, mimetypes, os, queue, re, secrets, shutil, socket, subprocess, sys, tempfile, threading, time, uuid, wave
import urllib.error, urllib.parse, urllib.request
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ["MUSEGADGET_STATE_DIR"] = str(ROOT / "state")
sys.path.insert(0, str(ROOT))
import winfix
winfix.apply(ROOT)
from musegadget import config, identity
from musegadget.link_client import IMAGE_MIME_TYPES, MAX_IMAGE_BYTES, Header, HttpStreamError
from musegadget.muse_turn import _bare_message_id, _strip_controls
from musegadget.service import Service
from musegadget.terminal_chat import LiveReplies, LiveUsers

log = logging.getLogger("musealive")
DEFAULT = {
    "port": 8786,
    "listen": "127.0.0.1",   # 只給這台電腦用。改成 0.0.0.0 的話，同一個 Wi-Fi 的裝置也連得到
    "name": "",             # 角色的名字，空白就叫小夥伴
    "sovits_url": "http://127.0.0.1:9872",
    "gpt": "",              # GPT-SoVITS 的聲音模型，在設定的「聲音」選
    "sovits": "",
    "ref_text": "",         # ref.wav 裡說的日文
    "lm_url": "http://127.0.0.1:1234",
    "lm_model": "",
    "translator": "lm",     # 用誰翻譯：lm 是這台電腦的 LM Studio，xai 是 xAI 的雲端（金鑰加密後放在 token_xai.bin）
    "xai_url": "https://api.grok.com/v1",
    "xai_model": "grok-4.3",
    "translate_notes": "",
    "auto_speak_max": 150,
    "speed": 1.0,           # 語速，1 是原本的速度
    "pace": True,           # 文字跟著聲音一句一句出來
    "voice_on": "",         # 由哪一台裝置出聲，空白是每一台
    "notify": "plain",      # EXE 的通知：off 不通知、plain 只說有新訊息、full 顯示內容
    "notify_kinds": ["main", "topics", "files"],     # 哪些要通知：主聊天、分話題、圖片檔案、trouble 是出問題
    "push": "plain",        # 手機推播：同上三種，哪些要通知也跟 notify_kinds 一樣
    "notify_front": False,  # 小夥伴的視窗在最前面時也通知
    "sovits_start": False,  # 小夥伴啟動時順便打開 GPT-SoVITS
    "sovits_dir": "",       # GPT-SoVITS 的資料夾，例如 D:/GPT-SoVITS
    "times": {"morning": "05:00", "day": "11:00", "evening": "17:00", "night": "20:00"},     # 各時段的待機影片從幾點開始
    "backup": "",           # 每天自動備份到哪一顆硬碟，例如 "F"，空白是不備份
    "key": "",
}
APP = os.environ.get("MUSEALIVE_APP") == "1"       # 由 MuseAlive.exe 打開
FACE = ROOT / "face"            # 自己換的小頭像
FACES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "mp4": "video/mp4", "webm": "video/webm"}
ALBUM = ROOT / "album"          # 相簿。資料夾裡有什麼，相簿就有什麼，自己放進去的也算
SHELVES = {"image": "圖片", "video": "影片", "audio": "語音", "other": "其他"}
MAX_ALBUM = 2 * 1024 * 1024 * 1024      # 自己放進相簿的，一個最多 2 GB
SHOWN = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
         ".bmp": "image/bmp", ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm", ".wav": "audio/wav",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac"}
# 傳給小夥伴的檔案是哪一種。Windows 自己的對照表會被別的程式改掉，常見的先寫在這裡
SEND_TYPES = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv", ".json": "application/json",
              ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
              ".doc": "application/msword", ".xls": "application/vnd.ms-excel", ".ppt": "application/vnd.ms-powerpoint",
              ".html": "text/html", ".xml": "text/xml", ".zip": "application/zip"}
# 點兩下就會執行的檔案。她傳來的這幾種，檔名後面加一條底線，不會不小心打開
RUNS = {".exe", ".com", ".scr", ".pif", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msix", ".appx",
        ".lnk", ".url", ".website", ".scf", ".reg", ".cpl", ".jar", ".chm", ".library-ms", ".search-ms", ".settingcontent-ms", ".appref-ms", ".py", ".pyw"}
MAX_FACE = 60 * 1024 * 1024
VIDEOS = ROOT / "videos"        # 小夥伴的影片，檔名開頭是哪一種就什麼時候播
VIDEO_KINDS = ("idle", "morning", "day", "evening", "night", "think", "research", "work", "talk", "offline")
VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm"}
MAX_VIDEO = 200 * 1024 * 1024
MAX_VOICE = 2 * 1024 * 1024     # 官方限制：一段語音最多 2 MiB
MAX_IMAGE = 30 * 1024 * 1024    # 聊天室的圖片最大抓多大
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif", "image/avif", "image/bmp")
PLAY_TYPES = ("video/mp4", "video/webm", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4", "audio/ogg", "audio/webm", "audio/flac")
PART = 512 * 1024              # 影片和檔案一次向小夥伴那邊拿多少
HISTORY_ROWS = 100              # 連上時載入最近幾則聊天
LIGHT_S = 20                    # 有人開著網頁時，隔幾秒看一次翻譯和聲音有沒有開
HTTPS_PORT = 8787               # 平板用的 https 網址的連接埠
HISTORY_S = 4.0     # 剛連上時收到的可能是舊訊息：只顯示，不自動念


SAVING = threading.RLock()       # 設定和話題清單一次只存一份，不會互相蓋掉


def write_safe(p, text):
    """先寫到旁邊再換過去，寫到一半停電也不會壞掉。"""
    with SAVING:
        tmp = p.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(p)


def tool(cfg, name):
    """GPT-SoVITS 資料夾裡的程式。沒有設定資料夾、或沒有這個檔案就是 None。"""
    home = Path(cfg["sovits_dir"]) if cfg["sovits_dir"] else None
    if not home or not home.is_absolute():
        return None
    return next((f for f in (home / name, home / "runtime" / name) if f.is_file()), None)       # 新版的 ffmpeg 放在 runtime 裡


def load_settings():
    p = ROOT / "settings.json"
    s = dict(DEFAULT)
    if p.exists():
        try:
            s.update(json.loads(p.read_text(encoding="utf-8-sig")))
        except ValueError as e:
            sys.exit(f"settings.json 格式有誤：{e}")
    if not s["key"]:
        s["key"] = secrets.token_urlsafe(9)
    write_safe(p, json.dumps(s, ensure_ascii=False, indent=2))
    return s


def character(cfg):
    """角色的名字。會放進網頁，所以拿掉會弄壞網頁的符號。"""
    return re.sub(r"[<>&\"'`\\{}$*/\s]+", " ", str(cfg.get("name") or "")).strip()[:20] or "小夥伴"


def voices(cfg):
    """GPT-SoVITS 資料夾裡有哪些聲音模型。設定頁只能從這裡面選。"""
    home = Path(cfg["sovits_dir"] or "?")
    return {k: sorted(p.relative_to(home).as_posix() for p in home.glob(g)) for k, g in (("gpt", "GPT_weights*/*.ckpt"), ("sovits", "SoVITS_weights*/*.pth"))}


def save_settings(cfg, new):
    """設定頁改的東西：馬上生效，也寫回 settings.json。只收這幾項，其他設定不動。"""
    ok = {}
    if "name" in new:
        ok["name"] = str(new["name"]).strip()[:20]
    if "ref_text" in new:
        ok["ref_text"] = str(new["ref_text"]).strip()[:500]
    if new.get("gpt") or new.get("sovits"):
        have = voices(cfg)
        ok.update({k: new[k] for k in ("gpt", "sovits") if new.get(k) in have[k]})
    if new.get("notify") in ("off", "plain", "full"):
        ok["notify"] = new["notify"]
    if new.get("push") in ("off", "plain", "full"):
        ok["push"] = new["push"]
    if isinstance(new.get("notify_kinds"), list):
        ok["notify_kinds"] = [k for k in ("main", "topics", "files", "trouble") if k in new["notify_kinds"]]
    if "notify_front" in new:
        ok["notify_front"] = bool(new["notify_front"])
    if XAI_NAME.fullmatch(str(new.get("xai_model") or "")):
        ok["xai_model"] = new["xai_model"]
    if new.get("translator") in ("lm", "xai"):
        ok["translator"] = new["translator"]
    if "pace" in new:
        ok["pace"] = bool(new["pace"])
    if "sovits_start" in new:
        ok["sovits_start"] = bool(new["sovits_start"])
    if "speed" in new:
        ok["speed"] = min(1.6, max(0.6, round(float(new["speed"]), 2)))
    if "auto_speak_max" in new:
        ok["auto_speak_max"] = min(2000, max(0, int(new["auto_speak_max"])))
    if "translate_notes" in new:
        ok["translate_notes"] = str(new["translate_notes"]).strip()[:2000]
    if "voice_on" in new:
        ok["voice_on"] = str(new["voice_on"])[:40]
    if "backup" in new:
        ok["backup"] = new["backup"] if new["backup"] in [d["n"] for d in drives()] or new["backup"] == cfg["backup"] else ""
    if isinstance(new.get("times"), dict):
        ok["times"] = {k: v if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v := str(new["times"].get(k))) else cfg["times"][k] for k in DEFAULT["times"]}
    p = ROOT / "settings.json"
    with SAVING:
        s = json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else dict(cfg)
        write_safe(p, json.dumps({**s, **ok}, ensure_ascii=False, indent=2))
        cfg.update(ok)


def steady(mid, path):
    """圖片編號：同一則的同一張圖，重開後也一樣，手機存過的才認得。"""
    return hashlib.sha256(f"{mid}|{path}".encode()).hexdigest()[:12]


def spoken(text):
    """要念的部分：有「」就只念台詞；沒有就念去掉動作和格式的內文。回傳（文字, 是否有引號）。"""
    text = re.sub(r"```.*?(```|$)", "", text, flags=re.S)
    quotes = [q.strip() for q in re.findall(r"「([^「」]+)」", text) if q.strip()]
    if quotes:
        return clean("\n".join(quotes)), True
    text = re.sub(r"（[^（）]*）|\([^()]*\)|\*[^*\n]+\*(?!\*)", "", text)
    return clean(text), False


def cut(body, least=10):
    """把要念的切成一句一句。太短的跟下一句一起念，中間隔著場景的除外。
    回傳 [(要念的字, 從原文第幾個字開始, 到第幾個字)]，順序跟原文一樣。"""
    hide = lambda pattern, t, flags=0: re.sub(pattern, lambda m: "\0" * len(m[0]), t, flags=flags)      # 遮住但不改變位置
    t = hide(r"```.*?(```|$)", body, re.S)
    t = hide(r"(?<!\()https?://[^\s「」]+", t)
    areas = [(m.start(1), m.end(1), m.end()) for m in re.finditer(r"「([^「」]+)」", t) if m[1].strip("\0 \n")]
    if not areas:
        t = hide(r"（[^（）]*）|\([^()]*\)|\*[^*\n]+\*(?!\*)", re.sub(r"(\]\()([^)]*)(\))", lambda m: m[1] + "\1" * len(m[2]) + m[3], t))
        t = t.replace("\1", "x")
        areas = [(0, len(t), len(t))]
    out, buf, begin, end = [], "", 0, 0
    for start, stop, after in areas:
        apart = len(re.findall(r"\w", body[end:start])) > 1         # 跟上一句台詞中間隔著場景
        if buf and apart and len(re.findall(r"\w", buf)) > 2:
            out.append((buf, begin, end))
            buf = ""
        for m in re.finditer(r"[^。！？!?…~～\n]*(?:[。！？!?…~～\n]+[」』”\"）)]*|$)", t[start:stop]):
            piece = clean(m[0].replace("\0", ""))
            if not re.search(r"\w", piece):
                continue
            if not buf:
                begin = start + m.start() + re.search(r"[^\0\s]", m[0]).start()
                begin -= body[begin - 1:begin] == "「"
            buf = f"{buf}\n{piece}" if buf else piece
            end = after if start + m.end() >= stop else start + m.end()
            if len(buf) >= least:
                out.append((buf, begin, end))
                buf = ""
    if buf:
        near = out and len(re.findall(r"\w", body[out[-1][2]:begin])) < 2
        if near and len(buf) < 6:
            last = out.pop()
            buf, begin = last[0] + "\n" + buf, last[1]
        out.append((buf, begin, end))
    return out


FAST = 6.0      # 語速 1.0 時，一秒最多念幾個音，超過就放慢


def beats(ja):
    """大概估日文有幾個音：假名一個（拗音的小字不算），漢字平均算 1.8 個。有英文或數字的估不準，回傳 0。"""
    if re.search(r"[A-Za-z0-9Ａ-Ｚａ-ｚ０-９]", ja):
        return 0
    return len(re.findall(r"[ぁ-ゖァ-ヺー]", ja)) - len(re.findall(r"[ぁぃぅぇぉゃゅょゎァィゥェォャュョヮ]", ja)) + 1.8 * len(re.findall(r"[一-鿿々]", ja))


def calm(wav, ja, speed, exe):
    """GPT-SoVITS 每次念的快慢不一樣。這句念得太快就放慢一點，最多放慢 15%，音調不變。做不到就用原本的。"""
    n = beats(ja)
    with wave.open(io.BytesIO(wav)) as f:
        kind = f.getparams()
        raw = f.readframes(kind.nframes)
    if n < 6 or kind.sampwidth != 2 or kind.nchannels != 1:
        return wav
    a, h = array.array("h", raw), kind.framerate // 100
    loud = [sum(map(abs, a[i:i + h])) / h for i in range(0, len(a) - h + 1, h)]
    quiet = max(40, max(loud, default=0) * 0.02)
    on = [k for k, v in enumerate(loud) if v > quiet]
    took = sum(min(y - x, 8) for x, y in zip(on, on[1:])) / 100       # 真正在說話的時間，停頓不算
    if not took or n / took <= FAST * speed * 1.04 or not exe:
        return wav
    tempo = max(0.85, FAST * speed / (n / took))
    form = ["-f", "s16le", "-ar", str(kind.framerate), "-ac", "1"]
    try:
        r = subprocess.run([str(exe), "-v", "error", *form, "-i", "pipe:0", "-af", f"atempo={tempo:.3f}", *form, "pipe:1"],
                           input=raw, capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return wav
    if r.returncode or len(r.stdout) < len(raw):
        return wav
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(kind)
        w.writeframes(r.stdout)
    log.info("這句念得太快，放慢 %.0f%%", (1 - tempo) * 100)
    return out.getvalue()


def tighten(wav):
    """剪掉太長的空白：開頭留 0.06 秒，結尾留 0.24 秒，中間最長 0.45 秒。說話的部分不動。"""
    with wave.open(io.BytesIO(wav)) as f:
        kind = f.getparams()
        if kind.sampwidth != 2 or kind.nchannels != 1:
            return wav
        a = array.array("h", f.readframes(kind.nframes))
    h = kind.framerate // 100       # 一格是 0.01 秒
    loud = [sum(map(abs, a[i:i + h])) / h for i in range(0, len(a) - h + 1, h)]
    quiet = max(40, max(loud, default=0) * 0.02)
    on = [k for k, v in enumerate(loud) if v > quiet]
    if not on:
        return wav
    spans, begin = [], max(0, on[0] - 6)
    for k, after in zip(on, on[1:]):
        if after - k > 46:          # 剪掉中間，兩邊都留一點
            spans.append((begin, k + 23))
            begin = after - 22
    spans.append((begin, on[-1] + 25))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(kind)
        w.writeframes(b"".join(a[x * h:y * h].tobytes() for x, y in spans))
    return out.getvalue()


def join_wavs(wavs):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        for n, one in enumerate(wavs):
            with wave.open(io.BytesIO(one)) as f:
                if not n:
                    w.setparams(f.getparams())
                w.writeframes(f.readframes(f.getnframes()))
    return out.getvalue()


def clean(t):
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D*_`#>|]", "", t)
    return re.sub(r"[ \t]*\n\s*", "\n", t).strip()


def send_files(session, files, topic, message):
    """一次傳幾個檔案給小夥伴。files 是 [(檔名, 類型, 內容)]。只有一張圖時用官方的寫法。"""
    if not files or not all(data for _, _, data in files):
        raise ValueError("檔案是空的")
    if sum(len(data) for _, _, data in files) > MAX_IMAGE_BYTES:
        raise ValueError(f"一次最多 {MAX_IMAGE_BYTES // 1024 // 1024} MB")
    if len(files) == 1 and files[0][1] in IMAGE_MIME_TYPES:
        return session.send_image(files[0][2], files[0][1], topic, message=message)
    items = [{"type": "text", "text": message}] if message else []
    for name, mime, data in files:
        end = Path(name).suffix.lower()
        if mime not in IMAGE_MIME_TYPES:
            mime = SEND_TYPES.get(end) or SHOWN.get(end) or mime
            if not mime:        # 程式碼之類的：看得懂的文字就當文字
                try:
                    data.decode("utf-8")
                    mime = "text/plain"
                except UnicodeDecodeError:
                    mime = "application/octet-stream"
        items.append({"type": "image" if mime in IMAGE_MIME_TYPES else "file", "mime_type": mime, "filename": name,
                      "data_base64": base64.b64encode(data).decode("ascii")})
    body = {"message": message, "output_modality": "text", "device_id": session._device.node_id, "items": items}
    if topic:
        body["session_id"] = topic
    return session._post_chat(body)


def split_attachments(text):
    """您傳的附件在文字裡是一行 [image:類型 路徑] 或 [file:類型 路徑]。回傳（去掉那幾行的文字, 附件清單）。"""
    line = r"^\[(?:image|file):(\S+) (.+)\]\s*$"
    found = [(mime, path, 0) for mime, path in re.findall(line, text, flags=re.M)
             if not mime.startswith("audio/")]      # 您的語音訊息只顯示文字
    return re.sub(line, "", text, flags=re.M).strip(), found


def space_card(data):
    """小夥伴做好的作品。網址只認 /space/名稱 這種格式。"""
    path = str(data.get("space_path") or "")
    if not re.fullmatch(r"/space/[\w%.-]+", path):
        return None
    preview = data.get("preview_image") if isinstance(data.get("preview_image"), dict) else {}
    urls = sorted((u for u in preview.values() if isinstance(u, str) and "/fs/raw/" in u), key=lambda u: "card" not in u)
    image = urllib.parse.unquote(urls[0].split("/fs/raw/", 1)[1].split("?")[0]) if urls else ""
    word = lambda k: data[k].strip() if isinstance(data.get(k), str) else ""
    return {"url": "https://agent.meta.ai" + path, "name": word("display_name") or path.rpartition("/")[2],
            "summary": word("summary")[:300], "image": image}


def split_widgets(text, widgets):
    """選項和作品在文字裡只是一串 [hatch_widget:編號]，內容另外放在 widgets。回傳（換掉編號的文字, 選項清單, 作品清單）。"""
    choices, cards, words = [], [], {}
    for w in widgets if isinstance(widgets, list) else []:
        if not isinstance(w, dict):
            continue
        data = w["data"] if isinstance(w.get("data"), dict) else {}
        if w.get("kind") == "option":
            items = [o for o in data.get("options") or [] if isinstance(o, str) and o.strip()]
            state = w.get("state") if isinstance(w.get("state"), dict) else {}
            picked = (state.get("data") or {}).get("selectedText")
            if items:
                choices.append({"items": items, "chosen": picked if picked in items else ""})
        elif w.get("kind") == "space_build_completed" and space_card(data):
            cards.append(space_card(data))
        else:       # 其他卡片：至少顯示名稱
            name = data.get("display_name") or w.get("display_text") or w.get("fallback_text")
            words[w.get("widget_id")] = f"〔{name}〕" if isinstance(name, str) and name else ""
    text = re.sub(r"\[(\[hatch_widget:[^\]\s]*\])(?:\]|$)", r"\1", text)      # 有時外面會多包一層 [ ]
    text = re.sub(r"\[hatch_widget:([^\]\s]*)\]", lambda m: words.get(m[1], ""), text)
    text = re.sub(r"\[{1,2}hatch_widget:[^\]\s]*$", "", text)      # 還在傳、只收到一半的編號
    half = re.search(r"\[{1,2}([a-z_]*)$", text)
    if half and "hatch_widget:".startswith(half[1]):
        text = text[:half.start()]
    if choices or cards:        # 編號拿掉後只剩空括號的那幾行
        text = re.sub(r"^[ \t]*\[[\s,]*\][ \t]*$", "", text, flags=re.M)
    return text.strip(), choices, cards


def shown_card(event):
    """作品也可能單獨傳來（delta.presentation）。"""
    p = event.get("payload")
    if event.get("event") != "delta.presentation" or not isinstance(p, dict) or p.get("kind") != "space_build_completed":
        return []
    c = space_card(p["data"]) if isinstance(p.get("data"), dict) else None
    return [c] if c else []


def shown_images(event):
    """小夥伴傳來的圖片、影片、語音和檔案（delta.presentation）。回傳（訊息編號, 附件清單）。"""
    p = event.get("payload")
    if event.get("event") != "delta.presentation" or not isinstance(p, dict) or not isinstance(p.get("data"), dict):
        return "", []
    found = []
    for key in ("images", "videos", "audios", "files", "image", "video", "audio", "file"):
        v = p["data"].get(key)
        found += v if isinstance(v, list) else [v]
    return str(p.get("message_id") or p.get("id") or ""), [
        (str(i.get("mime")), i["path"], i["byte_len"] if isinstance(i.get("byte_len"), int) else 0) for i in found
        if isinstance(i, dict) and isinstance(i.get("path"), str) and not i.get("missing")]


async def fetch_history(session, before=0, topic=""):
    """讀一頁聊天紀錄，由舊到新。before 是只要這個序號以前的，0 是最新的一頁。回傳（紀錄, 前面還有沒有）。"""
    data = bytearray()
    async with session.stream_http("GET", f"/chat/history?limit={HISTORY_ROWS}" + (f"&before_seq={before}" if before else "") + (f"&session_id={topic}" if topic else ""), max_buffer_bytes=16 * 1024 * 1024) as r:
        if not 200 <= r.status < 300:
            raise RuntimeError(f"HTTP {r.status}")
        async for part in r:
            data += part
    d = json.loads(data)
    d = d.get("result") or d
    rows = sorted((x for x in d.get("chat_events") or [] if isinstance(x, dict)), key=lambda x: x.get("seq") or 0)
    return rows, bool(rows and d.get("has_more"))


async def still_there(session, topic=""):
    """Muse 裡還有沒有這個話題（空白是主聊天）：有是 True，明確說沒有是 False，看不出來是 None。"""
    try:
        async with asyncio.timeout(30):
            async with session.stream_http("GET", "/chat/history?limit=1" + (f"&session_id={topic}" if topic else "")) as r:
                return True if 200 <= r.status < 300 else False if r.status == 404 else None
    except (OSError, RuntimeError, asyncio.TimeoutError):
        return None


def read_row(row):
    """一筆聊天紀錄變成 Hub.message 要的內容；不用顯示的回傳 None。"""
    mid, name = str(row.get("message_id") or ""), row.get("event_name")
    if not mid or row.get("display_text_ready") is False:
        return None
    text, files, choices, cards = _strip_controls(row.get("display_text") or ""), [], None, []
    if name == "message.user":
        key, role = "u" + mid, "user"
        text, files = split_attachments(text)
    elif name == "message.assistant":
        key, role = _bare_message_id(mid), "muse"
        text, choices, cards = split_widgets(text, (row.get("payload") or {}).get("widgets"))
    else:
        event = {"event": name, "payload": row.get("payload")}
        key, role, text, files, cards = "p" + mid, "muse", "", shown_images(event)[1], shown_card(event)
    if not key or not (text or files or choices or cards):
        return None
    return {"mid": key, "role": role, "text": text, "images": files, "choices": choices, "cards": cards,
            "at": (row["occurred_at_ms"] / 1000) if isinstance(row.get("occurred_at_ms"), int) else 0}


async def fetch_image(session, path):
    """從小夥伴那邊讀一張圖片。"""
    data = bytearray()
    async with session.stream_http("GET", "/fs/raw/" + urllib.parse.quote(path), max_buffer_bytes=MAX_IMAGE) as r:
        if not 200 <= r.status < 300:
            raise RuntimeError(f"小夥伴那邊拿不到這張圖（{r.status}）")
        async for part in r:
            data += part
            if len(data) > MAX_IMAGE:
                raise RuntimeError("圖片太大")
    return bytes(data)


async def fetch_part(session, path, first, last):
    """讀檔案的一段。回傳（內容, 整個檔案的大小）。"""
    data = bytearray()
    async with session.stream_http("GET", "/fs/raw/" + urllib.parse.quote(path), max_buffer_bytes=64 * 1024 * 1024,
                                   headers=[Header("Range", f"bytes={first}-{last}")]) as r:
        if r.status not in (200, 206):
            raise RuntimeError(f"小夥伴那邊拿不到這個檔案（{r.status}）")
        async for part in r:
            data += part
        if r.status == 200:     # 對方直接給了整個檔案
            return bytes(data[first:]), len(data)
        total = next((h.value.rpartition("/")[2] for h in r.headers if h.key.lower() == "content-range"), "")
    if not total.isdigit():
        raise RuntimeError("小夥伴那邊沒有說檔案多大")
    return bytes(data), int(total)


# Muse 傳來的狀態碼 -> (狀態, 顯示的字)。busy、reply 要用哪種影片由網頁決定：一般聊天在想的時候，Muse 傳的是 working。
# 沒列出來的當成在忙；空白是待機
DOING = {"online": ("", ""), "idle": ("", ""), "listening": ("", ""), "": ("", ""),
         **{k: ("", "") for k in ("completed", "failed", "errored", "cancelled", "canceled")},
         "thinking": ("think", ""), "planning": ("think", "在想怎麼做"), "responding": ("reply", "在回覆"), "speaking": ("reply", "在回覆"),
         "researching": ("research", "在查資料"), "working": ("busy", ""), "executing": ("work", "在執行"),
         "processing": ("work", "在處理"), "waiting_for_subagents": ("work", "請幫手處理中"), "generating": ("work", "在產生內容"),
         **{k: ("offline", "") for k in ("offline", "asleep", "sleeping")}}
TIDY_S, TIDY_N = 120, 3      # 每隔幾秒看話題還在不在；連續幾次都沒有才從清單拿掉
DOING_S = 600       # 這麼久沒有新的狀態，就不再當成在忙
ASLEEP = "睡著了"    # page.html 看到這個字會換成叫醒她的提示
POKE_S = 10         # 點提示重試，最快隔幾秒一次
REPLIED_S = 30      # 她回完話，狀態卻停在「在忙」或「在回覆」這麼久，當作漏收了「忙完了」


def read_status(event):
    """Muse 說小夥伴現在在做什麼。回傳（狀態碼, 影片, 顯示的字），不是狀態就回傳 None。"""
    p, name = event.get("payload"), event.get("event")
    if not isinstance(p, dict) or name not in ("agent.status", "task.status"):
        return None
    code = p.get("activity_code") if isinstance(p.get("activity_code"), str) else p.get("status")
    if not isinstance(code, str):
        return None
    code = code.strip().lower()
    state, text = DOING.get(code, ("work", "在忙"))
    if name == "task.status" and state:     # 一件事開始了沒有細節，等 agent.status；只看它結束
        return None
    more = p.get("activity_text")
    if state and isinstance(more, str) and re.search("[\u4e00-\u9fff]", more):       # 英文的說明不顯示，用上面的中文
        text = " ".join(_strip_controls(more).split())[:60]
    return code, state, text


class Hub:
    """網頁共用的狀態。主聊天是一個 Hub，每個話題也各有一個：聊天內容各自分開，圖片、聲音、裝置和狀態共用。"""
    SHARED = ("lock", "pages", "listeners", "private", "files", "parts", "audio", "images", "status", "rooms", "topics")

    def __init__(self, base=None, tid=""):
        self.base, self.tid = base or self, tid     # tid：話題編號，主聊天是空白
        self.last = ""                  # 小夥伴最新一則的編號，網頁用來判斷有沒有新訊息
        self.doing = {"state": "", "text": ""}      # 小夥伴在這個話題裡正在做什麼。每台都照這個顯示，不自己猜
        self.doing_told = self.doing_from = self.doing_at = self.replied = 0.0      # 從什麼時候開始、最後一次收到、她什麼時候回了話
        self.gone = False               # Muse 那邊已經沒有這個話題
        self.wake = asyncio.Event()     # 新話題送出第一句後才開始收
        self.lock = threading.Lock()
        self.album = None               # 相簿，主聊天那個才有
        self.rooms = {"": self}         # 話題編號 -> Hub
        self.topics = []                # 使用者的話題清單：{"id", "name", "new"}，new 是還沒說過話
        self.main_id = ""               # 主聊天自己的編號
        self.clients, self.messages = {}, OrderedDict()     # clients：連線 -> 網頁編號
        self.old = OrderedDict()        # 往上捲才載入的更早訊息
        self.oldest, self.more = 0, True        # 目前最舊的序號（0 是要從最新的往回找）、前面還有沒有
        self.run = secrets.token_hex(4)         # 換了就表示網頁要整個重排
        self.pages = {}                 # 網頁編號 -> (裝置編號, 名稱)
        self.listeners = {}             # 網頁編號 -> "on" 在聽、"muted" 靜音；還沒按開始的不在裡面
        self.private = set()            # 開著私人模式的網頁
        self.notify = lambda text, topic, kind, unseen=False, tid="": None      # 跳 Windows 通知和手機推播
        self.voice_on = lambda: ""      # 設定裡指定由哪一台出聲
        self.files = OrderedDict()      # 編號 -> [類型, 小夥伴那邊的路徑]
        self.parts = OrderedDict()      # (檔案編號, 第幾段) -> (內容, 總大小)，最多留 32 MB
        self.audio = OrderedDict()
        self.images = OrderedDict()     # 編號 -> [類型, 小夥伴那邊的路徑, 已抓下來的內容]
        self.status = {"muse": "連線中", "voice": "", "lm": "", "tts": "", "by": ""}     # lm、tts：空白是還沒看，"ok" 是正常
        for k in self.SHARED if base else ():
            setattr(self, k, getattr(base, k))

    # ---- 話題
    def everyone(self):
        """所有開著的網頁，不管在看哪個話題。呼叫前要先拿到 lock。"""
        return [c for r in self.rooms.values() for c in r.clients.values()]

    def topic(self):
        return next((t for t in self.topics if t["id"] == self.tid), None)

    def load_topics(self):
        try:
            saved = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = []
        for t in saved:
            self.add_topic(t["id"], t["name"], t.get("new", False), save=False)

    def add_topic(self, tid, name, new, save=True):
        with self.lock:
            self.topics.append({"id": tid, "name": name, "new": new})
            self.rooms[tid] = room = Hub(self, tid)
            room.more = not new
        if save:
            self.save_topics()

    def drop_topic(self, tid):
        with self.lock:
            self.topics[:] = [t for t in self.topics if t["id"] != tid]
            room = self.rooms.pop(tid)
        self.save_topics()
        room.publish("topics", self.topic_list())

    def save_topics(self):
        with SAVING:
            with self.lock:
                text = json.dumps(self.topics, ensure_ascii=False, indent=2)
            write_safe(ROOT / "topics.json", text)
        self.announce()

    def topic_list(self):
        with self.lock:
            return [{"id": "", "name": "主聊天", "last": self.base.last, "gone": False}] + [
                {"id": t["id"], "name": t["name"], "last": self.rooms[t["id"]].last, "gone": self.rooms[t["id"]].gone} for t in self.topics]

    def announce(self):
        self.everywhere("topics", self.topic_list())

    def everywhere(self, kind, data):
        for r in list(self.rooms.values()):
            r.publish(kind, data)

    def tell(self, text, kind=""):
        t = self.topic()
        self.base.notify(text, t["name"] if t else "", kind or ("topics" if t else "main"), not self.clients, self.tid)

    def publish(self, kind, data):
        with self.lock:
            for q in list(self.clients):
                try:
                    q.put_nowait((kind, data))
                except queue.Full:
                    self.clients.pop(q, None)

    def target(self):
        """自動念的時候由誰出聲。回傳網頁編號；"" 是每一台；None 是沒有人要聽。
        指定的那台沒開著網頁時，改回每一台都出聲；它只是靜音的話就安靜。"""
        with self.lock:
            here = {c: self.listeners[c] for c in self.clients.values() if c in self.listeners}
            away = [c for c in self.everyone() if c in self.listeners and c not in here]
            want = self.base.voice_on()
            mine = [c for c in here if want and self.pages.get(c, ("",))[0] == want]
            if mine:
                return next((c for c in mine if here[c] == "on"), None)
            if want and any(self.pages.get(c, ("",))[0] == want for c in away):
                return None         # 指定的那台正在看別的話題
            return "" if "on" in here.values() else None

    def secret(self):
        """有任何一台開著私人模式。"""
        with self.lock:
            return any(c in self.private for c in self.everyone())

    def devices(self):
        with self.lock:
            return dict(self.pages[c] for c in self.everyone() if c in self.pages)

    def first(self):
        """網頁剛連上時要的全部內容。呼叫前要先拿到 lock。"""
        return {"messages": [dict(m) for m in self.messages.values()], "status": dict(self.status),
                "run": self.run, "before": self.oldest, "more": self.more, "topic": self.tid,
                "doing": {**self.doing, "for": round(time.monotonic() - self.doing_from, 1)}}

    def do(self, state="", text=""):
        new, now = {"state": state, "text": text}, time.monotonic()
        with self.lock:
            self.doing_at = now
            if new == self.doing and (not state or now - self.doing_told < 30):     # 一樣的偶爾再說一次，網頁才知道還在忙
                return
            self.doing_told = now
            if state != self.doing["state"]:
                self.doing_from = now
            self.doing = new
            ago = round(now - self.doing_from, 1)
        self.publish("doing", {**new, "for": ago})

    def settle(self):
        """太久沒消息，就不再當成在忙。查資料、請幫手這種明確的事，回了話也可能還在做，要等 Muse 說做完。"""
        now, s = time.monotonic(), self.doing["state"]
        if s and (now - self.doing_at > DOING_S or
                  s in ("busy", "reply") and self.replied >= self.doing_from and now - max(self.replied, self.doing_at) > REPLIED_S):
            self.do()

    def find(self, mid):
        return self.messages.get(mid) or self.old.get(mid)

    def snapshot(self):
        """重新送出整個聊天，網頁會當成舊訊息，不會有思考或字幕的反應。"""
        with self.lock:
            s = self.first()
        self.publish("init", s)

    def choose(self, text, quiet=False):
        """您說的話剛好是最近一次的選項，就把那個選項標成已選。"""
        with self.lock:
            m = next((m for m in reversed(self.messages.values()) if m["choices"]), None)
            c = next((c for c in m["choices"] if not c["chosen"] and text in c["items"]), None) if m else None
            if not c:
                return
            c["chosen"] = text
            data = {"id": m["id"], "choices": [dict(c) for c in m["choices"]]}
        if not quiet:
            self.publish("choices", data)

    def message(self, mid, role, text, images=(), quiet=False, choices=None, cards=(), old=False, at=0, pace=None, lead=0):
        if role == "muse" and images and self.base.album:
            self.base.album.want(mid, images, at)
        if role == "user" and not old:
            self.choose(text, quiet)
        with self.lock:
            m = (self.old if old else self.messages).setdefault(mid, {
                "id": mid, "role": role, "text": "", "audio": "", "images": [], "files": [], "choices": [], "cards": []})
            m["text"] = text
            if choices and not any(c["chosen"] for c in m["choices"]):
                m["choices"] = choices
            for c in cards:
                if any(x["url"] == c["url"] for x in m["cards"]):
                    continue
                iid = ""
                if c["image"] and ".." not in c["image"].split("/"):
                    iid = steady(mid, c["image"])
                    self.images[iid] = [mimetypes.guess_type(c["image"])[0] or "image/webp", c["image"], None]
                    if self.images[iid][0] not in IMAGE_TYPES:
                        del self.images[iid]
                        iid = ""
                m["cards"] = m["cards"] + [{**c, "image": iid}]
            for mime, path, size in images:
                path = path.removeprefix("sandbox://").lstrip("/")
                if ".." in path.split("/"):
                    continue
                if mime not in IMAGE_TYPES:
                    if not any(self.files.get(f["id"], [0, 0])[1] == path for f in m["files"]):
                        fid = secrets.token_hex(6)
                        self.files[fid] = [mime, path]
                        m["files"] = m["files"] + [{"id": fid, "kind": mime.split("/")[0] if mime in PLAY_TYPES else "file",
                                                    "name": path.rpartition("/")[2], "size": size}]
                    continue
                if any(self.images.get(i, [0, 0])[1] == path for i in m["images"]):
                    continue
                iid = steady(mid, path)
                self.images[iid] = [mime, path, None]
                m["images"] = m["images"] + [iid]
            for box in (self.images, self.files, self.old):
                while len(box) > 3000:
                    box.popitem(last=False)
            while len(self.messages) > 300:
                self.messages.popitem(last=False)
                self.oldest, self.more = 0, True        # 被擠掉的，往上捲時再載入
            m = dict(m)
            fresh = role == "muse" and not old and self.last != mid
            if fresh:
                self.last = mid
            if role == "muse" and not old and not quiet:
                self.replied = time.monotonic()
        if not quiet:
            if pace is not None:        # 這則會念：要出聲的那台先不顯示文字，等聲音。只跟這次的通知走，不記下來
                m["pace"], m["lead"] = pace, lead       # lead：第一句台詞前面的場景到第幾個字，可以先打出來
            self.publish("message", m)
            if fresh:
                self.announce()

    def keep_image(self, iid, data):
        """留著最近 20 張的內容，重新整理時不必再抓。"""
        with self.lock:
            if iid in self.images:
                self.images[iid][2] = data
            for old in [v for v in self.images.values() if v[2]][:-20]:
                old[2] = None

    def set_status(self, **kw):
        with self.lock:
            self.status.update(kw)
            s = dict(self.status)
        self.everywhere("status", s)

    def keep_audio(self, wav):
        aid = secrets.token_hex(6)
        with self.lock:
            self.audio[aid] = wav
            while len(self.audio) > 120:
                self.audio.popitem(last=False)
        return aid

    def add_part(self, mid, wav, auto, n, at, text):
        """念好的一句。at 是這句在原文的（開頭, 結尾, 下一句的開頭），中間的場景由網頁先打出來再念。"""
        self.publish("audio", {"id": mid, "audio": self.keep_audio(wav), "auto": auto, "to": self.target() if auto else "",
                               "part": n, "at": at, "text": text})

    def add_audio(self, mid, wav):
        """整段接起來的，給「念給我聽」和相簿用。"""
        aid = self.keep_audio(wav)
        with self.lock:
            if self.find(mid):
                self.find(mid)["audio"] = aid
        return aid

    def forget_audio(self):
        """語速或翻譯提醒改了：之後再按「念給我聽」要重新合成。"""
        with self.lock:
            for r in self.rooms.values():
                for m in [*r.messages.values(), *r.old.values()]:
                    m["audio"] = ""
        self.everywhere("forget", {})


XAI_NAME = re.compile(r"[A-Za-z0-9._:-]{1,80}")
XAI_KEY = ROOT / "token_xai.bin"     # 檔名是 token 開頭的，不進 git 也不進備份


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def windows_lock(data, lock=True):
    """用 Windows 內建的加密（DPAPI）鎖起來或打開。只有同一台電腦的同一個 Windows 帳號打得開。"""
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    call = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    call.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    wrap = lambda b: Blob(len(b), ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    if not call(wrap(data), None, wrap(b"musealive"), None, None, 1, out):      # 1：不要跳出 Windows 的視窗
        raise OSError(ctypes.get_last_error(), "Windows 沒辦法加密或解密")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def xai_key():
    old = XAI_KEY.with_suffix(".txt")
    try:
        if old.is_file():       # 之前沒有加密的：加密後換掉
            save_xai_key(old.read_text(encoding="utf-8-sig").strip())
            old.unlink()
        return windows_lock(XAI_KEY.read_bytes(), False).decode()
    except (OSError, ValueError):
        return ""


def no_xai_key():
    return "xAI 金鑰解不開，請重新貼上" if XAI_KEY.exists() else "還沒有 xAI 金鑰"


def save_xai_key(key):
    """空白是移除。"""
    if not key:
        return XAI_KEY.unlink(missing_ok=True)
    if not re.fullmatch(r"[\x21-\x7e]{10,300}", key):
        raise ValueError("這不像是 xAI 的金鑰")
    tmp = XAI_KEY.with_suffix(".tmp")
    tmp.write_bytes(windows_lock(key.encode()))
    tmp.replace(XAI_KEY)


class StayPut(urllib.request.HTTPRedirectHandler):
    """不跟著轉址，金鑰才不會被帶到別的網站。"""
    def redirect_request(self, *a):
        return None


class NotJapanese(RuntimeError):
    pass


XAI_REST = 300      # xAI 沒回應之後，先用 LM Studio 幾秒，再回去試 xAI


class Speaker(threading.Thread):
    """一次處理一句：翻成日文，再用 GPT-SoVITS 合成。"""

    def __init__(self, cfg, hub):
        super().__init__(daemon=True)
        self.cfg, self.hub, self.jobs = cfg, hub, queue.Queue()
        self.thinker = ""       # 不能關掉思考的 LM Studio 模型
        self.fresh()

    def fresh(self):
        """忘掉 xAI 上次的狀況，下一句直接試。"""
        self.trouble, self.rest = "", 0

    def say(self, mid, body, auto=True, hub=None):
        self.jobs.put((mid, body, auto, hub or self.hub))

    def run(self):
        while True:
            mid, body, auto, hub = self.jobs.get()
            whole = ""
            try:
                whole = self.speak(mid, body, auto, hub)
            except Exception as e:
                log.warning("這句沒有念出來：%s", e)
                self.hub.set_status(voice=f"沒有聲音：{e}")
                self.hub.notify("這句沒有念出來", "", "trouble")
            hub.publish("audio", {"id": mid, "audio": whole, "auto": False, "done": True})      # 這則念完了，或不念了

    def speak(self, mid, body, auto, hub):
        """一句一句念：翻譯走在前面，合成好一句就送出一句。回傳整段接起來的聲音編號。"""
        parts, said, wavs = cut(body), [], []
        if not parts or auto and hub.target() is None:
            return ""       # 靜音或沒有開著網頁：不讓顯卡白做工
        t = time.time()
        with ThreadPoolExecutor(1) as load, ThreadPoolExecutor(1) as trans:
            ready = load.submit(self.voice, "--load-only", "")     # 趁翻譯的時候先把聲音載入好
            lines = [trans.submit(self.translate, p, said) for p, _, _ in parts]
            try:
                for n, (p, begin, end) in enumerate(parts):
                    if auto and hub.target() is None:
                        break
                    self.hub.set_status(voice="翻譯中" if not lines[n].done() else "合成中")
                    try:
                        ja = lines[n].result()
                    except NotJapanese:
                        if n == len(parts) - 1 and not wavs:
                            raise
                        continue            # 這一句翻不出來就跳過，後面照念
                    self.hub.set_status(voice="合成中")
                    try:
                        ready.result()
                        keep = "--keep"
                    except Exception:
                        keep = ""
                    wavs.append(calm(tighten(self.synth(ja, keep)), ja, self.cfg["speed"], tool(self.cfg, "ffmpeg.exe")))
                    if len(wavs) == 1:
                        log.info("第一句 %.1f 秒開口，共 %d 句", time.time() - t, len(parts))
                    hub.add_part(mid, wavs[-1], auto, len(wavs) - 1, (begin, end, parts[n + 1][1] if n + 1 < len(parts) else len(body)), p)
            finally:
                for f in lines:
                    f.cancel()
        self.hub.set_status(voice="")
        log.info("語音完成：%d 句，%.1f 秒", len(wavs), time.time() - t)
        return hub.add_audio(mid, join_wavs(wavs)) if len(wavs) == len(parts) else ""

    def _json(self, path, body=None, timeout=90):
        r = urllib.request.Request(self.cfg["lm_url"].rstrip("/") + path,
                                   data=json.dumps(body).encode() if body else None,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout) as f:
            return json.load(f)

    def model(self):
        if self.cfg["lm_model"]:
            return self.cfg["lm_model"]
        for m in self._json("/api/v0/models", timeout=5).get("data", []):
            if m.get("state") == "loaded" and m.get("type") in ("llm", "vlm"):
                return m["id"]
        raise RuntimeError("LM Studio 沒有載入模型")

    def ask_lm(self, rule, talk):
        """叫模型不要先想，直接翻：會想的模型一句要想十幾秒，念起來就一直卡。不能關的模型照它自己的。"""
        try:
            body = {"model": self.model(), "temperature": 0.3, "max_tokens": 4000, "messages": [{"role": "system", "content": rule}, *talk]}
            try:
                r = self._json("/v1/chat/completions", {**body, "reasoning_effort": "none"} if body["model"] != self.thinker else body)
            except urllib.error.HTTPError as e:
                if e.code != 400 or body["model"] == self.thinker:
                    raise
                r = self._json("/v1/chat/completions", body)
                self.thinker = body["model"]        # 記住它不能關，下次不用再試
        except urllib.error.URLError as e:
            raise RuntimeError(f"LM Studio 無法翻譯（{getattr(e, 'reason', e)}）") from None
        return r["choices"][0]["message"].get("content") or ""

    def xai(self, path, key, body=None, timeout=20):
        """問 xAI。出錯時丟出看得懂的原因。"""
        if not key:
            raise RuntimeError(no_xai_key())
        try:
            q = urllib.request.Request(self.cfg["xai_url"].rstrip("/") + path, data=json.dumps(body).encode() if body else None,
                                       headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
            with urllib.request.build_opener(StayPut).open(q, timeout=timeout) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            why = e.read(2000).decode("utf-8", "replace")
            if e.code == 400 and "reasoning" in why.lower() and body and body.pop("reasoning", None):
                return self.xai(path, key, body, timeout)        # 這個模型不能調思考多少，照它自己的
            raise RuntimeError("xAI 金鑰不對" if e.code == 401 or "API key" in why else "xAI 說額度用完了" if re.search(r"credit|spending|billing", why, re.I)
                               else "xAI 不讓這把金鑰用" if e.code == 403 else "xAI 找不到這個模型，換一個試試" if e.code == 404
                               else "xAI 說用得太頻繁" if e.code == 429 else f"xAI 出錯（{e.code}）") from None
        except (OSError, ValueError):
            raise RuntimeError("連不上 xAI") from None

    def xai_models(self, key=""):
        """這把金鑰能用的文字模型。畫圖、影片、語音那些不列。"""
        found = [str(m.get("id") or "") for m in self.xai("/models", key or xai_key()).get("data") or [] if isinstance(m, dict)]
        return sorted((m for m in found if XAI_NAME.fullmatch(m) and not re.search(r"imag|video|voice|audio|tts|embed|multi-agent", m)), reverse=True)

    def ask_xai(self, rule, talk, key="", model="", trying=False):
        """store 是 false：請 xAI 不要保留內容。翻譯不用想太多，能關掉思考的就關掉，不能關的用最少，比較快也比較省。
        trying 是設定頁在試，不影響狀態燈。"""
        model = model or self.cfg["xai_model"]
        effort = "none" if model.startswith("grok-4.3") else "low" if re.match(r"grok-4\.[5-9]", model) else ""
        body = {"model": model, "instructions": rule, "input": talk, "store": False, "max_output_tokens": 2000, "temperature": 0.3}
        if effort:
            body["reasoning"] = {"effort": effort}
        try:
            d = self.xai("/responses", key or xai_key(), body, 20 if trying else 10)
        except RuntimeError as e:
            if not trying:
                self.trouble = str(e)       # 狀態燈會顯示，下次翻譯成功就消掉
            raise
        if not trying:
            self.fresh()
        return "".join(c.get("text") or "" for o in d.get("output") or [] if o.get("type") == "message"
                       for c in o.get("content") or [] if c.get("type") == "output_text")

    def lm_state(self):
        """LM Studio 能不能翻譯。回傳 "ok" 或原因。"""
        try:
            self._json("/api/v0/models", timeout=4) if self.cfg["lm_model"] else Speaker.model(self)
            return "ok"
        except urllib.error.URLError:
            return "沒有開"
        except RuntimeError:
            return "沒有載入模型"
        except Exception:
            return "沒有回應"

    def ask(self, rule, talk):
        """選 xAI 時，xAI 不行就換 LM Studio，兩個都不行才算失敗。選 LM Studio 時不會自己換成要花錢的 xAI。"""
        if self.cfg["translator"] != "xai":
            return self.ask_lm(rule, talk)
        if time.monotonic() < self.rest:        # 剛剛才不行，先用 LM Studio，不用每一句都等
            try:
                return self.ask_lm(rule, talk)
            except Exception:
                pass
        try:
            return self.ask_xai(rule, talk)
        except RuntimeError as e:
            why = str(e)
        try:
            ja = self.ask_lm(rule, talk)
        except Exception:
            state = self.lm_state()
            raise RuntimeError(f"{why}，LM Studio 也" + ("翻譯失敗" if state == "ok" else state)) from None
        self.rest = time.monotonic() + XAI_REST
        log.warning("%s，這幾分鐘先用 LM Studio 翻譯", why)
        return ja

    def translate(self, text, said=None):
        """said 是這一則前面翻好的句子，給模型接著翻，語氣才連貫。"""
        if re.search(r"[\u3040-\u30ff]", text):     # 已經是日文
            return text
        said = [] if said is None else said
        note = self.cfg["translate_notes"]
        rule = ("你是配音台詞翻譯。把使用者給的中文台詞翻成自然的日文口語，保持女性說話者的語氣。"
                "英文和數字改成日文念法。只輸出日文台詞，不要解釋、不要引號、不要羅馬拼音。" + (f"\n{note}" if note else ""))
        talk = [{"role": r, "content": c} for zh, jp in said[-3:] for r, c in (("user", zh), ("assistant", jp))] + [{"role": "user", "content": text}]
        ja = self.ask(rule, talk)
        ja = clean(re.sub(r"<think>.*?(</think>|$)", "", ja, flags=re.S)).strip("「」『』\"")
        # 很短的句子可能剛好全是漢字（大丈夫。），只要不是原封不動就算
        if not ja or not re.search(r"[\u3040-\u30ff]", ja) and (len(ja) > 10 or re.sub(r"\W", "", ja) == re.sub(r"\W", "", text)):
            raise NotJapanese("翻譯結果不是日文")
        ja = ja if ja[-1] in "。！？!?…" else ja + "。"
        said.append((text, ja))
        return ja

    def synth(self, ja, more=""):
        return self.voice(more, ja)

    def voice(self, more, ja):
        ref = next((p for p in sorted(ROOT.glob("ref*.wav"))), None)
        if not ref:
            raise RuntimeError("程式資料夾裡沒有 ref.wav（參考音檔）")
        if not (self.cfg["gpt"] and self.cfg["sovits"] and self.cfg["ref_text"]):
            raise RuntimeError("聲音還沒設定好，請到設定的「聲音」選模型、填參考台詞")
        fd, out = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            r = subprocess.run([sys.executable, str(ROOT / "remote_voice.py"), f"--ref={ref}", f"--ref-text={self.cfg['ref_text']}",
                                f"--gpt={self.cfg['gpt']}", f"--sovits={self.cfg['sovits']}", f"--server={self.cfg['sovits_url']}",
                                f"--speed={self.cfg['speed']}", f"--out={out}", "--timeout=90", *([more] if more else []), "--", ja or "-"],
                               stdin=subprocess.DEVNULL,       # 不能共用主程式的：EXE 開的時候那條管道有人在等，會一起卡住
                               timeout=30 if more == "--load-only" else 100, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env={**os.environ, "PYTHONUTF8": "1", "NO_PROXY": "127.0.0.1,localhost"},
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode:
                raise RuntimeError((r.stderr.strip().splitlines() or ["GPT-SoVITS 沒有回應"])[-1][:200])
            return Path(out).read_bytes()
        except subprocess.TimeoutExpired:
            raise RuntimeError("GPT-SoVITS 太久沒有回應") from None
        finally:
            os.unlink(out)


class Album(threading.Thread):
    """把小夥伴傳來的圖片、影片、語音和檔案存進 album 資料夾。一次抓一個，不跟聊天搶。"""

    def __init__(self, cfg, hub, gadget, loop):
        super().__init__(daemon=True)
        self.cfg, self.hub, self.gadget, self.loop = cfg, hub, gadget, loop
        self.jobs, self.left, self.scanning, self.note = queue.Queue(), 0, False, ""
        self.lock, self.drawing = threading.Lock(), threading.Semaphore(2)
        try:        # 收過的編號。移除之後也不會再收一次
            self.had = set((ALBUM / "收過的.txt").read_text(encoding="utf-8").split())
        except OSError:
            self.had = set()
        self.asked = set(self.had)
        hub.album = self

    def want(self, mid, items, at=0):
        for mime, path, _ in items:
            path = path.removeprefix("sandbox://").lstrip("/")
            iid = steady(mid, path)
            with self.lock:
                if ".." in path.split("/") or iid in self.asked:
                    continue
                self.asked.add(iid)
                self.left += 1
            self.jobs.put((iid, mime, path, at or time.time()))

    def run(self):
        while True:
            iid, mime, path, at = self.jobs.get()
            for wait in (5, 30, 0):
                try:
                    while (session := self.gadget._routable()) is None:
                        time.sleep(2)
                    self.fetch(session, iid, mime, path, at)
                    break
                except Exception as e:
                    log.warning("相簿有一個檔案沒有收到：%s", e or type(e).__name__)
                    time.sleep(wait)
            else:
                with self.lock:
                    self.asked.discard(iid)     # 下次再看到這則訊息時重試
            with self.lock:
                self.left -= 1
            self.tell()

    def fetch(self, session, iid, mime, path, at):
        name = path.rpartition("/")[2]
        if Path(name).suffix.lower() not in SHOWN:      # 檔名看不出種類的，照小夥伴說的種類補上
            name += next((x for x, t in SHOWN.items() if t == mime), "")
        if Path(name.strip(". ")).suffix.lower() in RUNS:
            name = name.strip(". ") + "_"
        ALBUM.mkdir(exist_ok=True)
        tmp = ALBUM / f"new-{secrets.token_hex(4)}.tmp"
        try:
            got, total = 0, 1
            with tmp.open("wb") as f:
                while got < total:
                    data, total = asyncio.run_coroutine_threadsafe(fetch_part(session, path, got, got + PART - 1), self.loop).result(90)
                    if not data:
                        raise RuntimeError("沒有內容")
                    if max(total, got + len(data)) > MAX_ALBUM or total - got > shutil.disk_usage(ALBUM).free - (1 << 30):
                        raise RuntimeError("檔案太大，或硬碟快滿了")
                    f.write(data)
                    got += len(data)
            to = self.put(tmp, name, at)
            try:        # 跟瀏覽器下載的檔案一樣做記號，打開時 Windows 才會檢查
                with open(f"{to}:Zone.Identifier", "w", encoding="ascii") as f:
                    f.write("[ZoneTransfer]\nZoneId=3\n")
                os.utime(to, (at, at))
            except OSError:
                pass
            self.mark(iid)
        finally:
            tmp.unlink(missing_ok=True)

    def mark(self, iid):
        with self.lock:
            self.had.add(iid)
            with (ALBUM / "收過的.txt").open("a", encoding="utf-8") as f:
                f.write(iid + "\n")

    def put(self, tmp, name, at):
        """放進照種類分的資料夾，檔名前面加上日期。"""
        name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", name).strip(". ") or "檔案"
        stem, ext = Path(name).stem[:80], Path(name).suffix[:12]
        folder = ALBUM / SHELVES[SHOWN.get(ext.lower(), "other").split("/")[0]]
        folder.mkdir(parents=True, exist_ok=True)
        head = time.strftime("%Y-%m-%d %H%M ", time.localtime(at)) + stem
        with self.lock:
            to = next(f for i in range(1, 100000) if not (f := folder / (head + (f" ({i})" if i > 1 else "") + ext)).exists())
            tmp.replace(to)
        os.utime(to, (at, at))
        return to

    def keep_voice(self, m):
        """把小夥伴念過的一句收進相簿。"""
        wav = self.hub.audio.get(m["audio"])
        if not wav:
            return "先按一次「念給我聽」，再收進相簿"
        iid = "v" + m["audio"]
        if iid in self.had:
            return "這句已經收過了"
        ALBUM.mkdir(exist_ok=True)
        tmp = ALBUM / f"new-{secrets.token_hex(4)}.tmp"
        try:
            tmp.write_bytes(wav)
            self.put(tmp, re.sub(r"[\s.]+", " ", spoken(m["text"])[0])[:24] + ".wav", time.time())
            self.mark(iid)
        finally:
            tmp.unlink(missing_ok=True)
        self.tell()
        return ""

    def files(self, kind):
        folder = ALBUM / SHELVES[kind]
        return [f for f in folder.iterdir() if f.is_file()] if kind in SHELVES and folder.is_dir() else []

    def find(self, kind, name):
        return next((f for f in self.files(kind) if f.name == name), None) if kind in SHELVES else None

    def state(self):
        return {"left": self.left, "scanning": self.scanning, "note": self.note}

    def shown(self):
        out = {}
        for k in SHELVES:
            rows = [{"n": f.name, "v": f"{(t := f.stat()).st_mtime_ns:x}-{t.st_size:x}", "size": t.st_size, "t": int(t.st_mtime * 1000),
                     "show": SHOWN.get(f.suffix.lower(), "").split("/")[0]} for f in self.files(k)]
            out[k] = sorted(rows, key=lambda x: (-x["t"], x["n"]))
        return {"files": out, **self.state()}

    def tell(self):
        self.hub.everywhere("album", self.state())

    def remove(self, f):
        """移除的搬到「移除的」資料夾，不會真的刪掉。"""
        old = ALBUM / "移除的"
        old.mkdir(exist_ok=True)
        f.replace(old / f"{f.stem} {secrets.token_hex(2)}{f.suffix}")
        self.tell()

    def small(self, f):
        """縮圖。用 GPT-SoVITS 附的 ffmpeg 做，做過的留著。沒有 ffmpeg 或做不出來就回傳 None。"""
        t = f.stat()
        to = ALBUM / ".small" / (hashlib.sha256(f"{f.parent.name}|{f.name}|{t.st_mtime_ns}|{t.st_size}".encode()).hexdigest()[:20] + ".jpg")
        if to.is_file():
            return to
        exe = tool(self.cfg, "ffmpeg.exe")
        if not exe:
            return None
        to.parent.mkdir(exist_ok=True)
        tmp = to.with_name(f"{to.stem}-{secrets.token_hex(3)}.tmp")
        movie = SHOWN.get(f.suffix.lower(), "").startswith("video/")
        size = "scale='min(480,iw)':-2"
        try:
            with self.drawing, f.open("rb") as pic:
                r = subprocess.run([str(exe), "-v", "error", "-y", *(["-protocol_whitelist", "file", "-f", "matroska" if f.suffix.lower() == ".webm" else "mov"] if movie else ["-protocol_whitelist", "pipe"]),
                                    "-i", str(f) if movie else "pipe:0", "-frames:v", "1", "-vf", ("thumbnail=30," if movie else "") + size,
                                    "-q:v", "4", "-f", "mjpeg", str(tmp)], stdin=subprocess.DEVNULL if movie else pic, capture_output=True, timeout=40,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode or not tmp.stat().st_size:
                return None
            tmp.replace(to)
            return to
        except (OSError, subprocess.SubprocessError):
            return to if to.is_file() else None
        finally:
            tmp.unlink(missing_ok=True)

    async def scan(self):
        """從頭翻一遍聊天紀錄，把以前傳過的也收進來。只讀，不會傳東西給小夥伴。"""
        self.scanning, self.note = True, ""
        self.tell()
        try:
            for tid, room in list(self.hub.rooms.items()):
                before, more = 0, not (room.topic() or {}).get("new")
                while more:
                    session = self.gadget._routable()
                    if session is None:
                        raise RuntimeError("還沒連上小夥伴")
                    rows, more = await fetch_history(session, before, tid)
                    for m in filter(None, map(read_row, rows)):
                        if m["role"] == "muse":
                            self.want(m["mid"], m["images"], m["at"])
                    first = min((x.get("seq") or 0 for x in rows), default=0)
                    if not first or before and first >= before:
                        break
                    before = first
            self.note = "以前的都找過了"
        except Exception as e:
            log.warning("以前的檔案沒有找完：%s", e or type(e).__name__)
            self.note = "沒有找完，等一下再按一次"
        finally:
            self.scanning = False
            self.tell()


def drives():
    """可以拿來備份的硬碟：固定的和隨身的，小夥伴自己在的那一顆不算。"""
    out = []
    for d in os.listdrives():
        if d[0].upper() != ROOT.drive[:1].upper() and ctypes.windll.kernel32.GetDriveTypeW(d) in (2, 3):
            try:
                out.append({"n": d[0].upper(), "free": shutil.disk_usage(d).free // 1024 ** 3})
            except OSError:
                pass        # 沒有插卡的讀卡機
    return out


class Backup(threading.Thread):
    """每天把小夥伴的東西抄一份到另一顆硬碟。只抄有變的，備份那邊的檔案從來不刪。"""
    FOLDER = "小夥伴備份"
    # 配對金鑰不備份（舊的蓋回去會壞掉），其他是可以重新產生的
    SKIP_DIRS = {"state", "__pycache__", "node_modules", "target", "gen", ".small", ".expo", "錯誤紀錄"}
    SKIP_FILES = re.compile(r"token.*|desktop.*\.log|phones\.json", re.I)        # 只管最外層
    HELP = """小夥伴的備份
==========

muse 資料夾       小夥伴的程式、相簿、影片、圖片、設定
聲音模型 資料夾   GPT-SoVITS 用的小夥伴聲音
設定紀錄 資料夾   最近 30 天的設定和話題清單，改壞了可以拿以前的

怎麼還原
  1. 只是少了幾個檔案：從這裡複製回程式資料夾的同一個位置。
  2. 整台電腦換掉：重新安裝，把檔案複製回去，聲音模型放回 GPT-SoVITS 的資料夾，
     再跟 Muse 重新配對。

配對金鑰沒有備份，因為舊的不能再用，重新配對就好。
在小夥伴裡刪掉或換掉的檔案，這裡還會留著。不要了再自己刪。
"""

    def __init__(self, cfg, hub):
        super().__init__(daemon=True)
        self.cfg, self.hub, self.wake = cfg, hub, threading.Event()
        self.busy, self.error, self.tried = False, "", ""

    def home(self):
        return Path(f"{self.cfg['backup']}:/") / self.FOLDER

    def last(self):
        """上次完整備份好的時間。沒有就是 0。"""
        try:
            return (self.home() / "上次備份.txt").stat().st_mtime if self.cfg["backup"] else 0
        except OSError:
            return 0

    def state(self):
        return {"to": self.cfg["backup"], "drives": drives(), "busy": self.busy, "error": self.error, "last": int(self.last() * 1000),
                "folder": str(self.home()) if self.cfg["backup"] else ""}

    def run(self):
        self.wake.wait(180)         # 剛打開時先讓聊天連上
        while True:
            asked = self.wake.is_set()
            self.wake.clear()
            today = time.strftime("%Y-%m-%d")
            if self.cfg["backup"] and (asked or time.strftime("%Y-%m-%d", time.localtime(self.last())) != today):
                self.busy, self.error = True, ""
                try:
                    n, size = self.copy()
                    log.info("備份好了：%d 個檔案有變，%.0f MB", n, size / 1048576)
                except Exception as e:
                    self.error = str(e) if isinstance(e, RuntimeError) else "沒有備份完，可能是空間不夠或硬碟被拿掉了"
                    log.warning("沒有備份好：%s", e or type(e).__name__)
                    if self.tried != today:     # 一天只提醒一次，之後每小時自己再試
                        self.hub.notify("今天的備份沒有成功", "", "trouble")
                    self.tried = today
                finally:
                    self.busy = False
            self.wake.wait(3600 if self.error else 600)

    def copy(self):
        if not os.path.exists(f"{self.cfg['backup']}:/"):
            raise RuntimeError(f"找不到 {self.cfg['backup']} 槽")
        home, jobs, missed = self.home(), [], 0
        for top, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in self.SKIP_DIRS and not os.path.isjunction(os.path.join(top, d))]
            to = home / "muse" / os.path.relpath(top, ROOT)
            jobs += [(Path(top) / f, to / f) for f in files if not (f.endswith(".tmp") or top == str(ROOT) and self.SKIP_FILES.fullmatch(f))]
        for k in ("gpt", "sovits") if self.cfg["sovits_dir"] else ():
            if self.cfg[k]:
                jobs.append((Path(self.cfg["sovits_dir"]) / self.cfg[k], home / "聲音模型" / self.cfg[k]))
        for f in ("settings.json", "topics.json"):
            if (ROOT / f).is_file():
                jobs.append((ROOT / f, home / "設定紀錄" / time.strftime("%Y-%m-%d") / f))
        n = size = 0
        for src, to in jobs:
            try:
                a = src.stat()
            except OSError:
                continue            # 剛好被移走
            try:
                b = to.stat()
                if b.st_size == a.st_size and abs(b.st_mtime - a.st_mtime) < 2:
                    continue
            except OSError:
                pass
            to.parent.mkdir(parents=True, exist_ok=True)
            tmp = to.with_name(to.name + ".備份中")
            try:
                shutil.copy2(src, tmp)
                if tmp.stat().st_size != src.stat().st_size:
                    raise OSError("大小不一樣")
                if src == ROOT / "settings.json":       # 網址的鑰匙不放進備份，還原後會自動換一把新的
                    tmp.write_text(json.dumps({**json.loads(tmp.read_text(encoding="utf-8-sig")), "key": ""}, ensure_ascii=False, indent=2), encoding="utf-8")
                if to.exists():
                    os.chmod(to, 0o666)     # git 的檔案是唯讀的
                tmp.replace(to)
            except OSError as e:
                if shutil.disk_usage(f"{self.cfg['backup']}:/").free < a.st_size + 1048576:
                    raise RuntimeError(f"{self.cfg['backup']} 槽空間不夠") from None
                log.warning("備份時有一個檔案沒有抄到：%s（%s）", src.name, type(e).__name__)
                missed += 1
                continue
            finally:
                if tmp.exists():
                    os.chmod(tmp, 0o666)
                    tmp.unlink()
            n, size = n + 1, size + a.st_size
        if missed:
            raise RuntimeError(f"有 {missed} 個檔案沒有抄到，等一下會再試")
        self.trim(home / "設定紀錄")
        (home / "備份說明.txt").write_text(self.HELP, encoding="utf-8-sig")
        (home / "上次備份.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        return n, size

    def trim(self, folder):
        """設定紀錄只留最近 30 天有備份的，只刪自己抄過去的那兩個檔案。"""
        days = sorted(d for d in folder.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)) if folder.is_dir() else []
        for d in days[:-30]:
            for f in ("settings.json", "topics.json"):
                (d / f).unlink(missing_ok=True)
            if not any(d.iterdir()):
                d.rmdir()


def look(cfg, speaker):
    """看翻譯和聲音能不能用。只問有沒有回應，不翻譯也不合成。by 是 xAI 不行、改用 LM Studio 的原因。"""
    by = ""
    if cfg["translator"] == "xai":      # 不真的去問 xAI，免得花錢。上次翻譯出錯才看 LM Studio 能不能代替
        lm = speaker.trouble or ("ok" if xai_key() else no_xai_key())
        if lm != "ok":
            other = speaker.lm_state()
            lm, by = ("ok", lm) if other == "ok" else (f"{lm}，LM Studio 也{other}", "")
    else:
        lm = speaker.lm_state()
    u = urllib.parse.urlsplit(cfg["sovits_url"])
    try:
        socket.create_connection((u.hostname, u.port or 80), timeout=4).close()
        tts = "ok"
    except OSError:
        tts = "沒有開"
    return {"lm": lm, "tts": tts, "by": by}


def watch(cfg, hub, speaker):
    """狀態燈。沒有人開著網頁就不看，有變才通知網頁。"""
    seen = -LIGHT_S
    while True:
        if any(r.clients for r in list(hub.rooms.values())) and time.monotonic() - seen >= LIGHT_S:
            new = look(cfg, speaker)
            if any(hub.status[k] != v for k, v in new.items()):
                hub.set_status(**new)
            seen = time.monotonic()
        time.sleep(1)


class ChatOnly:
    """不提供任何指令：小夥伴不能操作這台電腦。"""
    account = None

    def specs(self, **_):
        return {}

    def run(self, name, params, timeout_ms=None):
        return {"ok": False, "error": "this device only relays chat"}


class Gadget(Service):
    def attach(self, cfg, hub, speaker):
        self.cfg, self.hub, self.speaker = cfg, hub, speaker
        self.tries, self.last_poke, self.poked, self.poking = 0, float("-inf"), None, threading.Lock()
        self.done = deque(maxlen=500)
        self.codes = set()      # 這次收過的狀態碼
        self.lost = {}          # 話題編號 -> 連續幾次在 Muse 裡找不到
        self.widgets = OrderedDict()    # 訊息編號 -> 選項和卡片

    async def serve(self, session, vm, stop):
        chat = asyncio.ensure_future(self.chats(session))
        try:
            return await session.run(stop)
        finally:
            chat.cancel()
            await asyncio.gather(chat, return_exceptions=True)
            if self.hub.status["muse"] != ASLEEP:
                self.hub.set_status(muse="重新連線中")

    def _start_wake(self, *a):
        """網路正常，但小夥伴的主機沒有回應：她睡著了，通常要打開 Muse App 才會醒。"""
        self.hub.set_status(muse=ASLEEP)
        self.tries += 1
        super()._start_wake(*a)

    async def _sleep(self, seconds):
        """兩次重試中間的等待。使用者點了「睡著了」的提示就不等了，馬上試。"""
        self.loop, self.poked = asyncio.get_running_loop(), asyncio.Event()
        waits = [asyncio.ensure_future(e.wait()) for e in (self._stop, self.poked)]
        try:
            await asyncio.wait(waits, timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for w in waits:
                w.cancel()

    def poke(self):
        """馬上重試一次，回答結果。太常點的話不會真的送出去，免得 Muse 覺得太頻繁。"""
        with self.poking:
            if self.hub.status["muse"] != ASLEEP:
                return "awake"
            if time.monotonic() - self.last_poke < POKE_S or not self.poked:
                return "soon"
            self.last_poke, was = time.monotonic(), self.tries
        self.loop.call_soon_threadsafe(self.poked.set)
        for _ in range(60):
            time.sleep(.25)
            if self.hub.status["muse"] == "已連線":
                return "awake"
            if self.tries != was:
                break
        return "asleep"

    async def chats(self, session):
        """主聊天和每個話題各自收。話題增加或拿掉時跟著開始或停止。"""
        tasks = {}
        tidy = asyncio.ensure_future(self.tidy(session))
        try:
            while True:
                rooms = dict(self.hub.rooms)
                for tid in [t for t in tasks if t not in rooms]:
                    tasks.pop(tid).cancel()
                for tid, room in rooms.items():
                    if tid not in tasks:
                        tasks[tid] = asyncio.ensure_future(self.follow(session, room))
                    room.settle()
                await asyncio.sleep(.5)
        finally:
            for t in (tidy, *tasks.values()):
                t.cancel()
            await asyncio.gather(tidy, *tasks.values(), return_exceptions=True)

    async def tidy(self, session):
        """在 Muse 裡刪掉的話題，這邊也從清單拿掉。主聊天讀得到的時候才算，免得 Muse 出問題時誤刪。"""
        await session.wait_registered(60)
        while True:
            await asyncio.sleep(TIDY_S)
            try:
                lost = [t["id"] for t in list(self.hub.topics) if not t["new"] and await still_there(session, t["id"]) is False]
                if lost and await still_there(session) is not True:
                    continue
                self.lost = {t: self.lost.get(t, 0) + 1 for t in lost}
                for tid in [t for t, n in self.lost.items() if n >= TIDY_N]:
                    del self.lost[tid]
                    if tid in self.hub.rooms:
                        self.hub.drop_topic(tid)
                        log.info("有個話題在 Muse 裡刪掉了，從清單拿掉")
            except Exception as e:
                log.warning("沒有檢查到話題還在不在：%s", type(e).__name__)

    async def follow(self, session, hub=None):
        hub = hub or self.hub
        await session.wait_registered(60)
        fresh = missing = 0
        while True:
            try:
                if hub.tid and (hub.topic() or {}).get("new"):      # 說第一句話之後 Muse 才會有這個話題
                    hub.wake.clear()
                    if (hub.topic() or {}).get("new"):
                        await hub.wake.wait()
                    fresh = True
                await self.load_history(session, hub)
                replies, users, opened = LiveReplies(), LiveUsers(), asyncio.Event()
                since = []
                mark = asyncio.ensure_future(opened.wait())

                def accepted(_):
                    since.append(time.monotonic())
                    if hub.gone and opened.is_set():
                        hub.gone = False
                        hub.announce()
                mark.add_done_callback(accepted)
                try:
                    async for event in session.subscribe_chat(hub.tid or None, opened=opened):
                        missing = 0
                        p = event.get("payload")
                        sid = (isinstance(p, dict) and p.get("session_id")) or event.get("session_id")
                        if sid and sid != hub.tid and (hub.tid or sid in hub.rooms):
                            continue        # 別的話題的，由那邊收
                        old = not fresh and (not since or time.monotonic() - since[0] < HISTORY_S)
                        now = None if old or (sid and not hub.tid and hub.main_id and sid != hub.main_id) else read_status(event)
                        if now:
                            if now[0] not in self.codes:        # 只記狀態碼，不記內容
                                self.codes.add(now[0])
                                log.info("小夥伴傳來的狀態：%s", now[0][:30])
                            hub.do(*now[1:])
                        for text in users.feed(event):
                            text, images = split_attachments(text)
                            if text or images:
                                p = event["payload"]
                                uid = "u" + str(p.get("message_id") or event.get("message_id") or p.get("id"))
                                if uid not in hub.messages:
                                    hub.message(uid, "user", text, images)
                        (mid, images), cards = shown_images(event), shown_card(event)
                        if images or cards:
                            p = event["payload"]
                            mid = mid or str(p.get("message_id") or p.get("id") or secrets.token_hex(6))
                            hub.message("p" + mid, "muse", "", images, cards=cards)
                            if images and not old:
                                hub.tell("傳了圖片或檔案", "files")
                        before = replies.last_reply
                        replies.feed(event)
                        p = event.get("payload")
                        if isinstance(p, dict) and p.get("widgets") and p.get("role") in (None, "assistant"):
                            wid = _bare_message_id(p.get("message_id") or event.get("message_id") or p.get("id"))
                            self.widgets[wid] = p["widgets"]
                            while len(self.widgets) > 100:
                                self.widgets.popitem(last=False)
                            if wid in replies.messages:
                                self.reply(replies.messages[wid], old, hub)
                        if replies.last_reply is not before:
                            self.reply(replies.last_reply, old, hub)
                finally:
                    mark.cancel()
                    hub.do()
                fresh = False
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if hub.tid and isinstance(e, HttpStreamError) and e.status == 404:
                    missing += 1
                    if missing > 3 and not hub.gone:
                        hub.gone = True
                        hub.announce()
                    await asyncio.sleep(60 if hub.gone else 0)
                else:
                    log.warning("聊天訂閱中斷：%s: %s", type(e).__name__, e)
                    if not hub.tid:
                        hub.set_status(muse=f"收不到聊天（{e}）")
            await asyncio.sleep(3)

    async def load_history(self, session, hub=None):
        """把之前的聊天和圖片放進頁面。只顯示，不念。斷線重連時也會補上漏掉的。"""
        hub = hub or self.hub
        try:
            rows, more = await fetch_history(session, topic=hub.tid)
        except Exception as e:
            log.warning("之前的聊天沒有載入：%s", e or type(e).__name__)
            return
        if not hub.tid:
            hub.main_id = next((s for x in reversed(rows) if (s := (x.get("payload") or {}).get("session_id"))), hub.main_id)
        added, known, empty = 0, False, not hub.messages
        for r in filter(None, map(read_row, rows)):
            if r["mid"] in hub.messages:
                known = True
                continue
            if r["role"] == "muse":
                self.done.append(r["mid"])      # 之後再收到同一則也不念
            hub.message(**r, quiet=True)
            added += 1
        with hub.lock:
            if empty:
                hub.oldest, hub.more = min((x.get("seq") or 0 for x in rows), default=0), more
            elif added and not known:       # 斷線太久，中間漏了一段：只留新的，舊的往上捲再載入
                for mid in list(hub.messages)[:-added]:
                    del hub.messages[mid]
                hub.oldest, hub.more = min(x.get("seq") or 0 for x in rows), more
                hub.run = secrets.token_hex(4)
        if added:
            hub.snapshot()
            hub.announce()
            log.info("載入之前的聊天：%d 則", added)

    def reply(self, r, old, hub=None):
        hub = hub or self.hub
        body, choices, cards = split_widgets(r.text, self.widgets.get(r.message_id))
        if not body and not choices and not cards:
            return
        text, quoted = spoken(body)
        fits = quoted or len(text) <= self.cfg["auto_speak_max"]
        works = all(self.hub.status[k] in ("", "ok") for k in ("lm", "tts"))
        pace = hub.target() if self.cfg["pace"] and works and fits and not old and (text or not r.done) and r.message_id not in self.done else None
        now = hub.messages.get(r.message_id, {})
        if now.get("text") != body or (choices and not now.get("choices")) or len(cards) > len(now.get("cards", [])):
            hub.message(r.message_id, "muse", body, choices=choices, cards=cards, pace=pace,
                        lead=next((p[1] for p in cut(body)), 0) if pace is not None else 0)
        if r.done and r.message_id not in self.done:
            self.done.append(r.message_id)
            if not old:
                hub.tell(body)
            if text and not old and fits:
                self.speaker.say(r.message_id, body, hub=hub)
            elif not old:           # 不念：文字不用再等
                hub.publish("audio", {"id": r.message_id, "audio": "", "auto": False, "done": True})


def my_videos():
    return sorted((p for p in VIDEOS.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_TYPES), key=lambda p: p.name.lower()) if VIDEOS.is_dir() else []


def retire_video(f):
    """替換或移除的影片不刪掉，搬到「換下來的」資料夾，後悔了還找得回來。"""
    old = VIDEOS / "換下來的"
    old.mkdir(exist_ok=True)
    f.replace(old / f"{f.stem} {time.strftime('%Y-%m-%d %H%M%S')} {secrets.token_hex(2)}{f.suffix}")


def my_face():
    return [f for k in FACES if (f := FACE / f"face.{k}").is_file()]


def make_server(cfg, hub, speaker, gadget, loop, phones, album, backup):
    page, pill = *(((ROOT / f).read_text(encoding="utf-8").replace("小夥伴", character(cfg)).encode()) for f in ("page.html", "pill.html")),
    tip = (ROOT / "tip.html").read_text(encoding="utf-8").replace("小夥伴", character(cfg)).encode()
    hub.voice_on = lambda: cfg["voice_on"]

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30        # 還沒拿出鑰匙的連線，不能一直占著

        def log_message(self, *a):
            pass

        def send(self, body, ctype="application/json", code=200, cache="no-store", **more):
            body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in more.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            self.wfile.write(body)

        def send_file(self, f, ctype):
            """圖片和影片：瀏覽器存過而且沒換過的話，不用再傳一次。"""
            t = f.stat()
            tag = f'"{t.st_mtime_ns:x}-{t.st_size:x}"'
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.send_header("Cache-Control", "private, no-cache")
                return self.end_headers()
            self.send(f.read_bytes(), ctype, cache="private, no-cache", ETag=tag)

        def album_file(self, q):
            """相簿的檔案。影片和語音可以拖時間軸，所以要能只給一段。"""
            f = album.find(q.get("d"), q.get("n"))
            if not f:
                return self.send({}, code=404)
            if "small" in q:
                pic = album.small(f)
                if pic:
                    return self.send(pic.read_bytes(), "image/jpeg", cache="private, max-age=31536000, immutable")
                if q["d"] != "image":
                    return self.send({}, code=404)
            ctype, size = SHOWN.get(f.suffix.lower()), f.stat().st_size
            want = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            at, end = 0, size - 1
            if want and want[1]:
                at, end = int(want[1]), min(int(want[2] or end), end)
            elif want and want[2]:
                at = max(0, size - int(want[2]))
            else:
                want = None
            if want and at > end:
                return self.send(b"", "text/plain", 416, Content_Range=f"bytes */{size}")
            self.send_response(206 if want else 200)
            self.send_header("Content-Type", ctype if ctype and "dl" not in q else "application/octet-stream")
            self.send_header("Content-Length", str(end - at + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=31536000, immutable" if q["d"] == "image" else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if want:
                self.send_header("Content-Range", f"bytes {at}-{end}/{size}")
            if not ctype or "dl" in q:
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(f.name, safe='')}")
            self.end_headers()
            try:
                with f.open("rb") as body:
                    body.seek(at)
                    left = end - at + 1
                    while left and (part := body.read(min(left, 1 << 18))):
                        self.wfile.write(part)
                        left -= len(part)
                self.close_connection = self.close_connection or bool(left)
            except OSError:
                self.close_connection = True        # 網頁關掉或拖了時間軸

        def album_add(self, q, size):
            """自己放一個檔案進相簿。"""
            tmp = ALBUM / f"new-{secrets.token_hex(4)}.tmp"
            try:
                ALBUM.mkdir(exist_ok=True)
                left = size
                with tmp.open("wb") as f:
                    while left and (part := self.rfile.read(min(left, 1 << 20))):
                        f.write(part)
                        left -= len(part)
                if left or not size:
                    self.close_connection = True
                    return self.send({"error": "檔案沒有傳完" if left else "這個檔案是空的"}, code=400)
                album.put(tmp, q.get("n", ""), time.time())
            except OSError as e:
                self.close_connection = True
                log.warning("相簿的檔案沒有存好：%s", e)
                return self.send({"error": "沒有存好，可能是空間不夠"}, code=500)
            finally:
                tmp.unlink(missing_ok=True)
            album.tell()
            self.send({"ok": True})

        def route(self):
            u = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            if not secrets.compare_digest(q.get("k", "").encode(), cfg["key"].encode()):
                self.close_connection = True
                self.send(b"403", "text/plain", 403)
                return None, None
            self.connection.settimeout(600)
            self.room = hub.rooms.get(q.get("t", ""))       # 網頁正在看的話題
            return u.path, q

        def no_room(self):
            self.send({"error": "這個話題已經不在清單裡"}, code=404)

        def do_GET(self):
            path, q = self.route()
            if path == "/":
                self.send(page, "text/html; charset=utf-8")
            elif path == "/images":
                self.send(sorted(p.name for p in (ROOT / "images").iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")))
            elif path == "/image":
                f = ROOT / "images" / Path(q.get("n", "")).name
                if f.is_file():
                    self.send_file(f, mimetypes.guess_type(f.name)[0] or "image/png")
                else:
                    self.send({}, code=404)
            elif path == "/pill":       # 小頭像的視窗
                self.send(pill, "text/html; charset=utf-8")
            elif path == "/tip":        # 小頭像下面的訊息小框
                self.send(tip, "text/html; charset=utf-8")
            elif path == "/face":       # 小頭像：自己換過的，沒有就用 EXE 的圖示
                f = next(iter(my_face()), ROOT / "desktop/icons/icon.png")
                self.send(f.read_bytes(), FACES[f.suffix[1:]])
            elif path == "/videos":
                self.send([{"n": p.name, "v": str(p.stat().st_mtime_ns), "size": p.stat().st_size} for p in my_videos()])
            elif path == "/backup":
                self.send(backup.state())
            elif path == "/times":
                self.send(cfg["times"])
            elif path == "/album":
                self.send(album.shown())
            elif path == "/albumfile":
                self.album_file(q)
            elif path == "/video":
                f = next((p for p in my_videos() if p.name == q.get("n")), None)
                self.send_file(f, VIDEO_TYPES[f.suffix.lower()]) if f else self.send({}, code=404)
            elif path == "/chatimage":
                self.chat_image(q.get("id", ""), "dl" in q)
            elif path == "/file":
                self.chat_file(q.get("id", ""), "dl" in q)
            elif path == "/audio":
                wav = hub.audio.get(q.get("id", ""))
                self.send(wav, "audio/wav") if wav else self.send({}, code=404)
            elif path == "/older":
                self.older(q.get("before", "0")) if self.room else self.no_room()
            elif path == "/settings":
                self.send({**{k: cfg[k] for k in ("speed", "pace", "auto_speak_max", "translate_notes", "translator", "xai_model", "voice_on", "notify", "push", "notify_kinds", "notify_front", "sovits_start", "name", "gpt", "sovits", "ref_text")},
                           "voices": voices(cfg), "ref_here": any(ROOT.glob("ref*.wav")),
                           "xai_key": bool(xai_key()),      # 只說有沒有，不送出金鑰
                           "app": APP, "phones": list(phones.all.values()), "sovits_here": bool(sovits_python(cfg)),
                           "devices": [{"id": d, "name": n} for d, n in hub.devices().items()]})
            elif path == "/system":
                sites = tailscale_sites()
                self.send({"autostart": autostart_on(), "blocked": start_blocked(), "exe": EXE.exists(), "errors": ErrorFile.summary(), "tailscale": sites is not None,
                           "https": tailscale_url(cfg["port"], sites or {})})
            elif path == "/topics":
                self.send(hub.topic_list())
            elif path == "/events":
                self.events(q.get("c", ""), q.get("d", "")[:40], q.get("n", "")[:20])
            elif path:
                self.send({}, code=404)

        def chat_image(self, iid, download):
            item = hub.images.get(iid)
            session = gadget._routable()
            if not item or (not item[2] and session is None):
                return self.send({}, code=404 if not item else 503)
            data = item[2]
            if not data:
                try:
                    data = asyncio.run_coroutine_threadsafe(fetch_image(session, item[1]), loop).result(90)
                except Exception as e:
                    log.warning("圖片沒有抓到：%s", e or type(e).__name__)
                    return self.send({}, code=502)
                hub.keep_image(iid, data)
            name = {"Content_Disposition": f'attachment; filename="musealive-{iid}{mimetypes.guess_extension(item[0]) or ".png"}"'} if download else {}
            self.send(data, item[0], cache="private, max-age=31536000, immutable", **name)      # 同一個編號永遠是同一張

        def chat_file(self, fid, download):
            """影片、語音和檔案：一段一段向小夥伴那邊拿，邊拿邊給網頁，影片才能拖時間軸。"""
            item, session = hub.files.get(fid), gadget._routable()
            if not item or session is None:
                return self.send({}, code=503 if item else 404)

            def get(at):
                """從 at 開始到那一段結束。瀏覽器常重複要同一段，所以拿過的先留著。"""
                n = at // PART
                got = hub.parts.get((fid, n))
                if not got:
                    ask = fetch_part(session, item[1], n * PART, (n + 1) * PART - 1)
                    data, total = asyncio.run_coroutine_threadsafe(ask, loop).result(90)
                    got = data[:PART], total
                    with hub.lock:
                        hub.parts[fid, n] = got
                        while len(hub.parts) > 64:
                            hub.parts.popitem(last=False)
                return got[0][at - n * PART:], got[1]
            want = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            at = int(want[1]) if want else 0
            end = int(want[2]) if want and want[2] else None
            try:
                data, total = get(at)
                if not data:
                    raise RuntimeError("沒有內容")
            except Exception as e:
                log.warning("檔案沒有抓到：%s", e or type(e).__name__)
                return self.send({}, code=502)
            end = total - 1 if end is None else min(end, total - 1)
            play = item[0] in PLAY_TYPES and not download
            self.send_response(206 if want else 200)
            self.send_header("Content-Type", item[0] if play else "application/octet-stream")
            self.send_header("Content-Length", str(end - at + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if want:
                self.send_header("Content-Range", f"bytes {at}-{end}/{total}")
            if not play:
                name = urllib.parse.quote(item[1].rpartition("/")[2], safe="")
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{name}")
            self.end_headers()
            try:
                while True:
                    data = data[:end - at + 1]
                    self.wfile.write(data)
                    at += len(data)
                    if at > end:
                        return
                    data = get(at)[0]
                    if not data:
                        raise RuntimeError("檔案中途斷掉")
            except OSError:
                self.close_connection = True        # 網頁關掉或拖了時間軸
            except Exception as e:
                self.close_connection = True
                log.warning("檔案傳到一半中斷：%s", e or type(e).__name__)

        def older(self, before):
            """往上捲：載入更早的一頁聊天。"""
            hub, session = self.room, gadget._routable()
            if (hub.topic() or {}).get("new"):
                return self.send({"messages": [], "before": 0, "more": False})
            if session is None:
                return self.send({"error": "還沒連上小夥伴"}, code=503)
            try:
                ask = fetch_history(session, int(before) if before.isdigit() else 0, hub.tid)
                rows, more = asyncio.run_coroutine_threadsafe(ask, loop).result(60)
            except Exception as e:
                log.warning("更早的聊天沒有載入：%s", e or type(e).__name__)
                return self.send({"error": "沒有載入"}, code=502)
            page = []
            for r in filter(None, map(read_row, rows)):
                if not hub.find(r["mid"]):
                    if r["role"] == "user":     # 您說的話剛好是前面的選項，就標成已選
                        asked = next((m for m in reversed(page) if m["choices"]), None)
                        for c in asked["choices"] if asked else []:
                            if not c["chosen"] and r["text"] in c["items"]:
                                c["chosen"] = r["text"]
                                break
                    hub.message(**r, quiet=True, old=True)
                page.append(hub.find(r["mid"]))
            self.send({"messages": page, "before": min((x.get("seq") or 0 for x in rows), default=0), "more": more})

        def events(self, cid, device, name):
            box = queue.Queue(300)
            room = self.room or hub         # 話題已經拿掉的話，回到主聊天
            with hub.lock:
                for r in hub.rooms.values():        # 同一個網頁換話題或重新連線：舊的那條不算
                    for q in [q for q, c in r.clients.items() if c == cid]:
                        del r.clients[q]
                room.clients[box] = cid
                if device:
                    hub.pages[cid] = (device, name or "裝置")
                first = room.first()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                self.push("init", first)
                self.push("topics", hub.topic_list())
                while box in room.clients:
                    try:
                        self.push(*box.get(timeout=15))
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
            except OSError:
                pass
            finally:
                with hub.lock:
                    room.clients.pop(box, None)
                    if cid not in hub.everyone():
                        hub.listeners.pop(cid, None)
                        hub.pages.pop(cid, None)

        def push(self, kind, data):
            self.wfile.write(f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()

        def face(self, data):
            """換小頭像。沒有內容就是換回原本的。"""
            kind = next((k for k, t in FACES.items() if t == self.headers.get("Content-Type")), None)
            if data and not kind:
                return self.send({"error": "只能用 JPG、PNG、GIF、WebP 圖片，或 MP4、WebM 影片"}, code=400)
            old = my_face()
            if data:
                FACE.mkdir(exist_ok=True)
                (FACE / "new.tmp").write_bytes(data)
                (FACE / "new.tmp").replace(FACE / f"face.{kind}")       # 先放好新的，才拿掉舊的
            for f in old:
                if not data or f.name.lower() != f"face.{kind}":
                    f.unlink()
            self.send({"ok": True})

        def video(self, q, size):
            """新增一段影片；有 old 就是替換那一段。內容直接寫進檔案，不先全部放進記憶體。"""
            kind, old = q.get("kind"), next((p for p in my_videos() if p.name == q.get("old")), None)
            tmp = VIDEOS / f"new-{secrets.token_hex(4)}.tmp"
            try:
                VIDEOS.mkdir(exist_ok=True)
                left = size
                with tmp.open("wb") as f:
                    while left and (part := self.rfile.read(min(left, 1 << 20))):
                        f.write(part)
                        left -= len(part)
                with tmp.open("rb") as f:
                    head = f.read(12)
                ext = ".mp4" if head[4:8] == b"ftyp" else ".webm" if head[:4] == b"\x1aE\xdf\xa3" else ""
                if left or not ext or kind not in VIDEO_KINDS:
                    self.close_connection = True
                    return self.send({"error": "影片沒有傳完" if left else "只能用 MP4 或 WebM 影片"}, code=400)
                if "old" in q and not old:
                    return self.send({"error": "要替換的那一段已經不在了"}, code=409)
                with hub.lock:
                    if old:
                        name = old.stem
                        retire_video(old)
                    else:
                        used = {p.stem.lower() for p in my_videos()}
                        name = next(x for i in range(1, 1000) if (x := kind + (str(i) if i > 1 else "")) not in used)
                    tmp.replace(VIDEOS / (name + ext))
            except OSError as e:
                log.warning("影片沒有存好：%s", e)
                return self.send({"error": "沒有存好，可能是空間不夠，或檔案正在使用"}, code=500)
            finally:
                tmp.unlink(missing_ok=True)
            hub.everywhere("videos", None)
            self.send({"ok": True, "name": name + ext})

        def do_POST(self):
            path, q = self.route()
            if not path:
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n < 0:
                    self.close_connection = True
                    return self.send({"error": "內容不對"}, code=400)
                if n > ({"/voice": MAX_VOICE, "/sendfiles": 4 * 1024 * 1024, "/face": MAX_FACE, "/video": MAX_VIDEO, "/albumadd": MAX_ALBUM}.get(path, 65536)):
                    self.close_connection = True
                    return self.send({"error": "太長了"}, code=413)
                if path == "/voice":
                    wav = self.rfile.read(n)
                    return self.voice(wav) if self.room else self.no_room()
                if path == "/video":
                    return self.video(q, n)
                if path == "/albumadd":
                    return self.album_add(q, n)
                if path == "/face":
                    data = self.rfile.read(n)
                    if len(data) != n:
                        self.close_connection = True
                        return self.send({"error": "沒有傳完，再試一次"}, code=400)
                    return self.face(data)
                body = json.loads(self.rfile.read(n) or b"{}")
                if path == "/videoremove":
                    f = next((p for p in my_videos() if p.name == body.get("n")), None)
                    try:
                        if f:
                            retire_video(f)
                    except OSError:
                        return self.send({"error": "檔案正在使用，等一下再試"}, code=500)
                    hub.everywhere("videos", None)
                    return self.send({"ok": True})
                if path == "/backup":       # 馬上備份一次
                    if not cfg["backup"]:
                        return self.send({"error": "先選一顆硬碟"}, code=400)
                    if not backup.busy:
                        backup.busy, backup.error = True, ""
                        backup.wake.set()
                    return self.send({"ok": True})
                if path == "/album":
                    return self.album(body)
                if path == "/xaimodels":
                    try:
                        return self.send({"models": speaker.xai_models(str(body.get("key") or "").strip())})
                    except (RuntimeError, ValueError) as e:
                        return self.send({"error": str(e) if isinstance(e, RuntimeError) else "這不像是 xAI 的金鑰"}, code=502)
                if path == "/xaitest":      # 設定頁的「試翻一句」
                    try:
                        t0 = time.time()
                        ja = speaker.ask_xai("把中文翻成自然的日文口語，只輸出日文。", [{"role": "user", "content": "今天辛苦了，歡迎回來。"}],
                                             str(body.get("key") or "").strip(), str(body.get("model") or ""), trying=True)
                        return self.send({"ja": ja.strip()[:200], "s": round(time.time() - t0, 1)})
                    except (RuntimeError, ValueError) as e:
                        return self.send({"error": str(e) if isinstance(e, RuntimeError) else "這不像是 xAI 的金鑰"}, code=502)
                if path == "/poke":         # 點了「睡著了」的提示
                    return self.send({"r": gadget.poke()})
                if path == "/listen":
                    with hub.lock:
                        if body.get("c") in hub.everyone():
                            if body.get("on") in ("on", "muted"):
                                hub.listeners[body["c"]] = body["on"]
                            else:
                                hub.listeners.pop(body["c"], None)
                            (hub.private.add if body.get("p") else hub.private.discard)(body["c"])
                    return self.send({"ok": True})
                if path == "/settings":
                    if body.get("xai_key") or body.get("xai_forget"):
                        try:
                            save_xai_key(str(body.get("xai_key") or "").strip())
                        except (ValueError, OSError) as e:
                            return self.send({"error": str(e) if isinstance(e, ValueError) else "金鑰沒有存成功"}, code=400)
                        speaker.fresh()
                    if "translator" in body or "xai_model" in body:
                        speaker.fresh()
                    was, kept = (cfg["speed"], cfg["translate_notes"]), cfg["backup"]
                    try:
                        save_settings(cfg, body)
                    except (ValueError, TypeError):
                        return self.send({"error": "設定的內容不對"}, code=400)
                    if cfg["backup"] and cfg["backup"] != kept:     # 剛選好硬碟，馬上備份第一次
                        backup.busy = True
                        backup.wake.set()
                    if "times" in body:
                        hub.everywhere("videos", None)
                    if was != (cfg["speed"], cfg["translate_notes"]):
                        hub.forget_audio()
                    return self.send({"ok": True})
                if path == "/system":
                    try:
                        if "notify_test" in body:
                            hub.notify("通知正常，會在這裡出現", "", "test")
                        if "push_test" in body:
                            phones.test()
                        if "errors" in body:
                            ErrorFile.DIR.mkdir(exist_ok=True)
                            os.startfile(ErrorFile.DIR)
                        if "album" in body:
                            ALBUM.mkdir(exist_ok=True)
                            os.startfile(ALBUM)
                        if "videos" in body:
                            VIDEOS.mkdir(exist_ok=True)
                            os.startfile(VIDEOS)
                        if "autostart" in body:
                            set_autostart(bool(body["autostart"]))
                        if "https" in body:
                            set_tailscale(cfg["port"], bool(body["https"]))
                    except RuntimeError as e:
                        return self.send({"error": str(e)}, code=502)
                    return self.send({"ok": True})
                if path == "/phone":        # 公開版沒有手機版，不收登記，也就不會有推播
                    return self.send({}, code=404)
                if path == "/phone":
                    try:
                        phones.add(str(body.get("code")), str(body.get("name"))[:40])
                    except ValueError as e:
                        return self.send({"error": str(e)}, code=400)
                    return self.send({"ok": True})
                if path == "/oops":
                    log.warning("網頁出錯：%s（%s）", str(body.get("m"))[:300], str(body.get("at"))[:60])
                    return self.send({"ok": True})
                if path == "/topic":
                    return self.topic(body)
                if path in ("/sendfiles", "/send", "/speak") and not self.room:
                    return self.no_room()
                if path == "/sendfiles":
                    session = gadget._routable()
                    if session is None:
                        return self.send({"error": "還沒連上小夥伴"}, code=503)
                    try:
                        files = [(re.sub(r'[\x00-\x1f\\/:*?"<>|]', "_", str(f.get("name") or "file"))[:120], str(f.get("mime") or ""),
                                  base64.b64decode(f.get("data", ""), validate=True)) for f in body.get("files", [])]
                        ask = send_files(session, files, self.room.tid or None, str(body.get("text", "")).strip())
                        r = asyncio.run_coroutine_threadsafe(ask, loop).result(120)
                    except ValueError as e:
                        return self.send({"error": f"檔案沒有傳出去：{e}"}, code=400)
                    return self.sent(r)
                if path == "/speak":
                    m = self.room.find(body.get("id"))
                    text = spoken(m["text"])[0] if m else ""
                    if not text:
                        return self.send({"error": "沒有可以念的內容"}, code=400)
                    speaker.say(m["id"], m["text"], auto=False, hub=self.room)
                    return self.send({"ok": True})
                if path == "/send":
                    text = str(body.get("text", "")).strip()
                    session = gadget._routable()
                    if not text or session is None:
                        return self.send({"error": "還沒連上小夥伴" if text else "沒有內容"}, code=503)
                    r = asyncio.run_coroutine_threadsafe(session.send_chat(text, self.room.tid or None), loop).result(90)
                    return self.sent(r)
                self.send({}, code=404)
            except Exception as e:
                log.warning("網頁請求失敗：%s", type(e).__name__)
                self.send({"error": f"失敗：{type(e).__name__}"}, code=500)

        def album(self, body):
            """相簿：移除、收一句語音、找以前的。"""
            error = ""
            if "remove" in body:
                f = album.find(body.get("d"), body["remove"])
                try:
                    if f:
                        album.remove(f)
                except OSError:
                    error = "檔案正在使用，等一下再試"
            elif "voice" in body:
                m = self.room.find(body["voice"]) if self.room else None
                error = album.keep_voice(m) if m else "找不到這則訊息"
            elif "scan" in body and not album.scanning:
                if gadget._routable() is None:
                    error = "還沒連上小夥伴"
                else:
                    asyncio.run_coroutine_threadsafe(album.scan(), loop)
            self.send({"error": error} if error else {"ok": True}, code=400 if error else 200)

        def voice(self, wav):
            """把麥克風錄到的聲音當成語音訊息傳給小夥伴。"""
            if len(wav) <= 44 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
                return self.send({"error": "錄音格式不對"}, code=400)
            session = gadget._routable()
            if session is None:
                return self.send({"error": "還沒連上小夥伴"}, code=503)
            r = asyncio.run_coroutine_threadsafe(session.send_voice(wav, self.room.tid or None, output_modality="text"), loop).result(90)
            if not r.get("ok"):
                return self.sent(r)
            sec = (len(wav) - 44) / 32000       # 網頁固定傳 16 kHz、16 位元、單聲道
            self.room.message("v" + secrets.token_hex(6), "user", f"🎤 語音 {sec:.0f} 秒")
            self.sent(r)

        def sent(self, r):
            if not r.get("ok"):
                return self.send({"error": f"小夥伴沒有收下（{r.get('status')}）"}, code=502)
            t = self.room.topic()
            if t and t["new"]:      # 新話題的第一句：Muse 那邊現在有了，開始收
                t["new"] = False
                hub.save_topics()
                loop.call_soon_threadsafe(self.room.wake.set)
            self.send({"ok": True})

        def topic(self, body):
            """話題清單：開新的、用網址加入、改名、從清單拿掉。拿掉不會刪除 Muse 裡的聊天。"""
            do, tid, name = body.get("do"), str(body.get("id", "")), str(body.get("name", "")).strip()[:40]
            if do == "new":
                tid = str(uuid.uuid4())
                hub.add_topic(tid, name or "新話題", True)
            elif do == "add":
                m = re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", str(body.get("link", "")).lower())
                if not m:
                    return self.send({"error": "這個網址裡沒有話題編號"}, code=400)
                tid = m[0]
                if tid == hub.main_id:
                    tid = ""
                elif tid not in hub.rooms:
                    session = gadget._routable()
                    if session is None:
                        return self.send({"error": "還沒連上小夥伴"}, code=503)
                    if not asyncio.run_coroutine_threadsafe(session.open_side_chat(tid), loop).result(30).exists:
                        return self.send({"error": "Muse 裡找不到這個話題"}, code=404)
                    hub.add_topic(tid, name or "話題", False)
            elif not tid or tid not in hub.rooms:
                return self.no_room()
            elif do == "rename" and name:
                hub.rooms[tid].topic()["name"] = name
                hub.save_topics()
            elif do == "remove":
                hub.drop_topic(tid)
            else:
                return self.send({"error": "要取個名字"}, code=400)
            self.send({"id": tid})

    class S(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = os.name != "nt"       # Windows 上重複啟動要直接失敗

        def handle_error(self, request, client_address):
            if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):     # 網頁自己關掉連線不算
                log.exception("網頁的要求沒有處理完")

    return S((cfg["listen"], cfg["port"]), H)


def lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def run_quiet(*args, timeout=20):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                          timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def tailscale_sites():
    """目前 tailscale serve 的網址：{主機:連接埠: 指到哪裡}。沒裝或沒開 Tailscale 就回傳 None。"""
    try:
        r = run_quiet("tailscale", "serve", "status", "--json", timeout=8)
        if r.returncode:
            return None
        web = json.loads(r.stdout or "{}").get("Web") or {}
        return {h: s.get("Handlers", {}).get("/", {}).get("Proxy", "").rstrip("/") for h, s in web.items()}
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None


def tailscale_url(port, sites=None):
    """有用 tailscale serve 指到這個連接埠的話，回傳它的 https 網址。平板要用這個網址才能開麥克風。"""
    for host, to in ((tailscale_sites() if sites is None else sites) or {}).items():
        if to == f"http://127.0.0.1:{port}":
            return "https://" + host.removesuffix(":443")
    return ""


def set_tailscale(port, on):
    """開或關平板用的 https 網址。只動指到自己的那一個，別的服務不碰。"""
    sites = tailscale_sites()
    if sites is None:
        raise RuntimeError("Tailscale 沒有開")
    url = tailscale_url(port, sites)
    if on == bool(url):
        return
    if on:
        if any(h.endswith(f":{HTTPS_PORT}") for h in sites):
            raise RuntimeError(f"Tailscale 的 {HTTPS_PORT} 已經給別的服務用了")
        run_quiet("tailscale", "serve", "--bg", f"--https={HTTPS_PORT}", f"http://127.0.0.1:{port}")
    else:
        run_quiet("tailscale", "serve", f"--https={urllib.parse.urlsplit(url).port or 443}", "off")
    if bool(tailscale_url(port)) != on:
        raise RuntimeError("Tailscale 沒有照做")


EXE = Path(__file__).resolve().with_name("MuseAlive.exe")


def autostart_on():
    return (Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/MuseAlive.lnk").exists()


def start_blocked():
    """start.bat 還有「從網路下載」的記號時，Windows 每次都會先跳出安全性警告。有 EXE 就不會用到它。"""
    if EXE.exists():
        return False
    try:
        return "ZoneId=3" in Path(str(Path(__file__).resolve().with_name("start.bat")) + ":Zone.Identifier").read_text()
    except OSError:
        return False


def set_autostart(on, again=False):
    if on == autostart_on() and not again:
        return
    run_quiet("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
              str(Path(__file__).resolve().with_name("autostart.ps1")), *([] if on else ["-Off"]))
    if autostart_on() != on:
        raise RuntimeError("開機啟動沒有改成")


def sovits_python(cfg):
    return tool(cfg, "runtime/python.exe")


# 不跳瀏覽器分頁，其他照原本的方式打開推理頁面
QUIET_PAGE = ("import runpy, sys, webbrowser; webbrowser.open = lambda *a, **k: True; sys.path[:0] = ['.', 'GPT_SoVITS']; "
              "sys.argv = ['GPT_SoVITS/inference_webui.py', 'zh_CN']; runpy.run_path(sys.argv[0], run_name='__main__')")
VOICE = {}      # 小夥伴自己打開的 GPT-SoVITS


def die_together(p):
    """小夥伴不管怎麼結束，這個程式都跟著結束，不會留在背後占顯示卡。"""
    class Limit(ctypes.Structure):
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", ctypes.c_uint32), ("sizes", ctypes.c_size_t * 2), ("count", ctypes.c_uint32),
                    ("cpus", ctypes.c_size_t), ("priority", ctypes.c_uint32 * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    job, limit = k.CreateJobObjectW(None, None), Limit(flags=0x2000)        # 0x2000：小夥伴結束時一起關掉
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(limit), ctypes.sizeof(limit)) and k.AssignProcessToJobObject(job, int(p._handle))):
        log.warning("小夥伴結束時，GPT-SoVITS 可能不會一起關掉（%s）", ctypes.get_last_error())
    return job


def start_sovits(cfg):
    """在背後打開 GPT-SoVITS 的推理頁面，沒有視窗也不跳分頁。已經開著就不動。"""
    port = urllib.parse.urlsplit(cfg["sovits_url"]).port
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        return
    except OSError:
        pass
    exe = sovits_python(cfg)
    if not exe:
        return log.warning("找不到 GPT-SoVITS：%s", cfg["sovits_dir"])
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "MUSEALIVE"))}
    ErrorFile.DIR.mkdir(exist_ok=True)
    # 只留錯誤訊息，每次打開重新記。一般訊息裡有念的台詞，不存
    with open(ErrorFile.DIR / "語音程式.txt", "wb") as err:
        VOICE["p"] = subprocess.Popen([str(exe), "-s", "-c", QUIET_PAGE], cwd=cfg["sovits_dir"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                      env={**env, "infer_ttswebui": str(port), "is_share": "False", "PYTHONUTF8": "1", "TQDM_DISABLE": "1",
                                           "PATH": str(exe.parent) + os.pathsep + env.get("PATH", "")}, creationflags=subprocess.CREATE_NO_WINDOW)
    VOICE["job"] = die_together(VOICE["p"])
    log.info("已在背後打開 GPT-SoVITS，載入大約要一分鐘")


def stop_sovits():
    """關掉小夥伴自己打開的 GPT-SoVITS。別人開的不動。"""
    p = VOICE.pop("p", None)
    if p:
        p.kill()
        p.wait(5)


class ErrorFile(logging.Handler):
    """警告和錯誤另外記成一天一個檔，留 30 天。不記聊天內容，鑰匙會遮掉。
    同樣的一句十分鐘內只記一次，小夥伴睡著時才不會記滿整頁。"""
    DIR, DAYS = ROOT / "錯誤紀錄", 30
    HIDE = re.compile(r"mgst_[\w-]+|(?<=[?&]k=)[^&\s\"']+|[\w+/=-]{40,}|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

    def __init__(self):
        super().__init__(logging.WARNING)
        self.seen, self.day = {}, ""

    def emit(self, r):
        try:
            text = self.HIDE.sub("[遮掉]", r.getMessage()[:500])
            if r.exc_info and r.exc_info[0]:
                text += "\n" + self.HIDE.sub("[遮掉]", logging.Formatter().formatException(r.exc_info)[-3000:])
            now = time.time()
            self.seen = {k: t for k, t in self.seen.items() if now - t < 600}
            if text in self.seen:
                return
            self.seen[text] = now
            self.DIR.mkdir(exist_ok=True)
            day = time.strftime("%Y-%m-%d")
            if day != self.day:
                self.day, old = day, time.strftime("%Y-%m-%d", time.localtime(now - (self.DAYS - 1) * 86400))
                for f in self.files():
                    if f.stem < old:
                        f.unlink()
            with open(self.DIR / f"{day}.txt", "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {text}\n")
        except Exception:
            pass        # 記不了就算了，不能影響小夥伴

    @classmethod
    def files(cls):
        return sorted(cls.DIR.glob("20[0-9][0-9]-[01][0-9]-[0-3][0-9].txt"))

    @classmethod
    def summary(cls):
        files = cls.files()
        today = [f for f in files if f.stem == time.strftime("%Y-%m-%d")]
        return {"days": len(files), "today": len(re.findall(r"^\[\d\d:", today[0].read_text(encoding="utf-8"), re.M)) if today else 0}

    @classmethod
    def install(cls):
        root = logging.getLogger()
        if not any(isinstance(h, cls) for h in root.handlers):
            root.addHandler(cls())
        threading.excepthook = lambda a: log.error("背景工作停下來了：%s", a.exc_type.__name__, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


class Phones:
    """裝了手機版的手機。推播走 Expo 的服務，手機沒開著小夥伴也收得到。"""
    FILE = ROOT / "phones.json"         # {推播編號: 手機名稱}
    API = "https://exp.host/--/api/v2/push/"

    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.all = dict(json.loads(self.FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            self.all = {}

    def save(self):
        tmp = self.FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.all, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.FILE)

    def add(self, code, name):
        if not re.fullmatch(r"Expo(nent)?PushToken\[[\w:-]+\]", code):
            raise ValueError("推播編號不對")
        with self.lock:
            if self.all.get(code) != name:
                self.all[code] = name
                self.save()

    def drop(self, code):
        with self.lock:
            if self.all.pop(code, None) is not None:
                self.save()

    def ask(self, what, body):
        req = urllib.request.Request(self.API + what, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)["data"]

    def push(self, text, tid="", test=False):
        """傳給每一支手機，回傳（傳出去的單號, 出錯的原因）。"""
        with self.lock:
            codes = list(self.all)
        good, bad = {}, []
        for i in range(0, len(codes), 100):         # Expo 一次最多收 100 則
            part = codes[i:i + 100]
            for code, t in zip(part, self.ask("send", [{"to": c, "title": "小夥伴", "body": text, "data": {"t": tid, "test": test},
                                                        "channelId": "default", "priority": "high", "sound": "default"} for c in part])):
                if t.get("status") == "ok":
                    good[t["id"]] = code
                else:
                    bad.append(self.wrong(code, t))
        return good, bad

    def wrong(self, code, t):
        why = (t.get("details") or {}).get("error") or "不明原因"
        if why == "DeviceNotRegistered":        # 手機版已經移除，或通知換了編號
            self.drop(code)
        log.warning("手機推播沒有送到：%s", why)
        return {"DeviceNotRegistered": "那支手機已經收不到，請在手機上重開小夥伴", "InvalidCredentials": "Expo 上的 Firebase 金鑰沒有放好",
                "MismatchSenderId": "Expo 上的 Firebase 金鑰和手機版不是同一個 Firebase 專案"}.get(why, f"沒有送到（{why}）")

    def later(self, text, tid):
        """聊天時用：在背景傳，斷線就再試兩次。"""
        def run():
            for wait in (3, 15, 0):
                try:
                    return self.push(text, tid)
                except (OSError, ValueError, KeyError, TypeError) as e:
                    log.warning("手機推播沒有傳出去：%s", type(e).__name__)
                    time.sleep(wait)
        if self.all:
            threading.Thread(target=run, daemon=True).start()

    def test(self):
        """試傳一個，等 Google 那邊的結果，最多等十秒左右。"""
        if not self.all:
            raise RuntimeError("還沒有手機。要先用打包好的手機版連上一次")
        try:
            good, bad = self.push("通知正常，會在這裡出現", test=True)
            for _ in range(5):
                if not good:
                    break
                time.sleep(2)
                for n, t in self.ask("getReceipts", {"ids": list(good)}).items():
                    code = good.pop(n, None)
                    if code and t.get("status") != "ok":
                        bad.append(self.wrong(code, t))
        except (OSError, ValueError, KeyError, TypeError):
            raise RuntimeError("連不上 Expo 的推播服務，檢查一下網路")
        if bad:
            raise RuntimeError(bad[0])


def start_notify(cfg, hub, phones):
    """新訊息和出問題時，請 EXE 跳 Windows 通知、傳推播給手機。"""
    last = {}

    def words(how, text, topic, kind):
        if kind in ("test", "trouble"):
            return text         # 程式自己的話，沒有聊天內容
        full = how == "full" and not hub.secret()
        return (f"〔{topic}〕" if topic and full else "") + ((clean(text)[:200] if full else "") or
                {"files": "傳了圖片或檔案", "topics": "別的話題有新訊息"}.get(kind, "傳了新訊息"))

    def tell(text, topic, kind, unseen=False, tid=""):
        """unseen：沒有任何一台在看那個話題，小夥伴的視窗在最前面也要通知。"""
        if kind != "test" and kind not in cfg["notify_kinds"]:
            return
        if kind == "trouble":
            if time.monotonic() - last.get(text, -1e9) < 600:       # 同一種問題十分鐘內只說一次
                return
            last[text] = time.monotonic()
        if APP and (kind == "test" or cfg["notify"] != "off"):
            print("\x01notify " + json.dumps({"text": words(cfg["notify"], text, topic, kind),
                                              "always": kind in ("test", "trouble") or unseen or cfg["notify_front"]}), flush=True)
        if kind != "test" and cfg["push"] != "off":
            phones.later(words(cfg["push"], text, topic, kind), tid)
    hub.notify = tell


def join_app(stop):
    """由 MuseAlive.exe 打開時：它關掉時（標準輸入會斷線）這邊也跟著結束。"""
    def wait():
        sys.stdin.buffer.read()
        stop()
    threading.Thread(target=wait, daemon=True).start()


def token():
    for f in sorted(glob.glob(str(ROOT / "token*"))):
        b = Path(f).read_bytes()
        m = re.search(r"mgst_[A-Za-z0-9_-]+", b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "ignore"))
        if m:
            return m.group()
    sys.exit("找不到 token.txt。請照說明（README）申請自己的 SDK token")


def show_addresses(cfg, safe):
    print(f"\n這台電腦打開： http://127.0.0.1:{cfg['port']}/?k={cfg['key']}")
    if cfg["listen"] == "0.0.0.0":
        print(f"平板打開：     http://{lan_ip()}:{cfg['port']}/?k={cfg['key']}")
    if safe:
        print(f"平板要用麥克風：{safe}/?k={cfg['key']}　（平板要開著 Tailscale）")
    print("（網址裡的 k 是鑰匙，不要給別人。按 Ctrl+C 結束）\n", flush=True)


async def main():
    ErrorFile.install()
    if not (ROOT / "state/pairing.json").exists():
        sys.exit("還沒有跟 Muse 配對。請照說明（README）的「配對」做一次，把 state 資料夾放進來")
    cfg, hub = load_settings(), Hub()
    hub.load_topics()
    speaker, phones = Speaker(cfg, hub), Phones()
    start_notify(cfg, hub, phones)
    gadget = Gadget(identity.load_or_create(), ChatOnly(), token(), display_name="MuseAlive PC", guide=None)
    gadget.attach(cfg, hub, speaker)
    backup = Backup(cfg, hub)
    album = Album(cfg, hub, gadget, asyncio.get_running_loop())
    try:
        server = make_server(cfg, hub, speaker, gadget, asyncio.get_running_loop(), phones, album, backup)
    except OSError:
        sys.exit(f"連接埠 {cfg['port']} 已被使用，可能已經開著一個了")
    speaker.start()
    album.start()
    backup.start()
    threading.Thread(target=watch, args=(cfg, hub, speaker), daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if cfg["sovits_start"]:
        start_sovits(cfg)
    if APP:
        loop, me = asyncio.get_running_loop(), asyncio.current_task()
        join_app(lambda: loop.call_soon_threadsafe(me.cancel))
        if autostart_on():      # 之前設的是 start.bat 的話，換成 EXE
            threading.Thread(target=set_autostart, args=(True, True), daemon=True).start()
    else:
        show_addresses(cfg, await asyncio.to_thread(tailscale_url, cfg["port"]))

    async def show_state():
        lost = 0
        while True:
            s = gadget._routable()
            lost = 0 if s and s.chat_subscribed.is_set() else lost + 1
            if lost == 180:
                hub.notify("超過三分鐘連不上小夥伴。打開 Muse 可以叫醒它", "", "trouble")
            if s and s.chat_subscribed.is_set() and hub.status["muse"] != "已連線":
                hub.set_status(muse="已連線")
                log.info("已連上小夥伴，開始收聊天")
            await asyncio.sleep(1)
    task = asyncio.ensure_future(show_state())
    try:
        await gadget.run()
    finally:
        task.cancel()
        stop_sovits()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    except SystemExit as e:
        if isinstance(e.code, str):
            log.error("沒有打開：%s", e.code)
        raise
    except Exception:
        log.exception("程式停下來了")
        sys.exit(1)
