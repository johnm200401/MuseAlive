"""讓官方的 musegadget（為 Linux 寫的）能在 Windows 上收發聊天。不修改官方檔案。"""
import os, ssl, sys, time, types
from pathlib import Path


def apply(root: Path):
    for name, attrs in {"fcntl": {"LOCK_EX": 2, "LOCK_NB": 4, "LOCK_UN": 8, "LOCK_SH": 1, "flock": lambda *a: None},
                        "pwd": {"struct_passwd": tuple}, "curses": {"error": OSError}}.items():
        try:
            __import__(name)
        except ImportError:
            m = types.ModuleType(name)
            m.__dict__.update(attrs)
            sys.modules[name] = m
    for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"):
        if not hasattr(os, flag):
            setattr(os, flag, 0)
    if not hasattr(os, "geteuid"):
        os.geteuid = lambda: 1000

    from musegadget import config, tls
    if os.name == "nt":
        def patient(fn):
            # Windows 上檔案正被讀取時不能替換，稍等再試，免得更新後的憑證沒存到
            def run(*a, **k):
                for i in range(100):
                    try:
                        return fn(*a, **k)
                    except PermissionError:
                        if i == 99:
                            raise
                        time.sleep(.03)
            return run
        os.replace = patient(os.replace)
        config.load_json = patient(config.load_json)
        config._sync_dir = lambda directory: None    # Windows 不能同步資料夾
        # 用 certifi 的憑證清單，並照官方的規定拿掉已外洩的根憑證
        import certifi
        store = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        store.load_verify_locations(cafile=certifi.where())
        good = [d for d in store.get_ca_certs(binary_form=True) if tls.distrusted_name(d) is None]
        ctx = ssl.create_default_context(cadata="".join(map(ssl.DER_cert_to_PEM_cert, good)))
        tls._context = ctx
