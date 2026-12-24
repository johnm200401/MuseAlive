#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! 小夥伴的外殼：在背景執行 musealive.py，把它的網頁放進自己的視窗，按 X 縮到右下角。
//! 聊天、翻譯、聲音都在 musealive.py，改那邊不用重新打包這個 EXE。

use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU8, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, LogicalSize, Manager, PhysicalPosition, PhysicalSize, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_window_state::StateFlags;

const NO_WINDOW: u32 = 0x0800_0000;
const HOME: &str = "http://tauri.localhost/index.html";

#[derive(Default)]
struct Shell {
    child: Mutex<Option<Child>>,
    /// 網頁的網址（有鑰匙）。準備好才有。
    url: Mutex<Option<String>>,
    /// 視窗裡已經是小夥伴的網頁了。
    loaded: AtomicBool,
    /// 每次啟動加一，舊的那一輪就不再管事。
    round: AtomicU32,
    /// 現在的樣子：BIG、MINI 或 PILL。
    mode: AtomicU8,
    /// 一次只換一次大小，換到一半不能結束。
    changing: Mutex<()>,
    /// 變成小窗之前的位置、大小、是不是最大化。
    normal: Mutex<Option<(PhysicalPosition<i32>, PhysicalSize<u32>, bool)>>,
    /// 小窗這次打開時在哪裡，收起來時才知道被拖了多遠。
    opened: Mutex<Option<PhysicalPosition<i32>>>,
}

const SETTLE: Duration = Duration::from_millis(200);
/// 左、上、右、下。
type Area = (i32, i32, i32, i32);

const NORMAL_MIN: LogicalSize<f64> = LogicalSize::new(420.0, 480.0);
const MINI_MIN: LogicalSize<f64> = LogicalSize::new(290.0, 300.0);
const PILL_SIZE: LogicalSize<f64> = LogicalSize::new(168.0, 72.0);
const BIG: u8 = 0;
const MINI: u8 = 1;
/// 小窗收起來，只留小頭像。小頭像是另一個視窗，只在這時候出現。
const PILL: u8 = 2;

/// EXE 和 musealive.py 放在同一個資料夾；從 desktop\target 直接執行時往上找。
fn root() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let found = exe.ancestors().skip(1).take(6).find(|d| d.join("musealive.py").is_file());
    found.map(Path::to_path_buf)
}

fn settings(root: &Path) -> (u16, String) {
    let text = std::fs::read_to_string(root.join("settings.json")).unwrap_or_default();
    let v: serde_json::Value = serde_json::from_str(text.trim_start_matches('\u{feff}')).unwrap_or_default();
    (v["port"].as_u64().unwrap_or(8786) as u16, v["key"].as_str().unwrap_or("").to_string())
}

fn encode(s: &str) -> String {
    s.bytes().map(|b| if b.is_ascii_alphanumeric() || b"-_.~".contains(&b) { (b as char).to_string() } else { format!("%{b:02X}") }).collect()
}

/// None：沒有程式在聽。Some(true)：是小夥伴。Some(false)：是別的程式。
fn ask(port: u16, key: &str) -> Option<bool> {
    let mut s = TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_millis(400)).ok()?;
    let _ = s.set_read_timeout(Some(Duration::from_secs(4)));
    let _ = write!(s, "GET /settings?k={} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n", encode(key));
    let mut head = [0u8; 12];
    Some(s.read_exact(&mut head).is_ok() && head.ends_with(b"200"))
}

fn show(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        open_page(app);
        if app.state::<Shell>().mode.load(Ordering::SeqCst) == PILL {
            let app = app.clone();
            std::thread::spawn(move || set_mode(&app, MINI));
        }
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
        show_pill(app);
    }
}

/// 把小夥伴的網頁放進視窗。縮在右下角啟動時先不放，第一次打開才放，免得沒看到畫面就出聲。
fn open_page(app: &AppHandle) {
    let y = app.state::<Shell>();
    let url = y.url.lock().unwrap().clone();
    if let (Some(url), Some(w)) = (url, app.get_webview_window("main")) {
        if !y.loaded.swap(true, Ordering::SeqCst) {
            let _ = w.navigate(url.parse().unwrap());
            if let Some(p) = app.get_webview_window("pill") {
                let _ = p.navigate(url.replace("/?k=", "/pill?k=").parse().unwrap());
            }
            if let Some(t) = app.get_webview_window("tip") {
                let _ = t.navigate(url.replace("/?k=", "/tip?k=").parse().unwrap());
            }
            show_pill(app);
        }
    }
}

/// 小頭像只在小窗收起來時出現，不和小窗同時在畫面上；網頁還沒準備好時它是空的，先不出現。
fn show_pill(app: &AppHandle) {
    let y = app.state::<Shell>();
    if let Some(p) = app.get_webview_window("pill") {
        if y.mode.load(Ordering::SeqCst) != PILL {
            let _ = p.hide();
            tip(app, 0.0, 0.0);
        } else if y.loaded.load(Ordering::SeqCst) {
            let _ = p.show();
        }
    }
}

/// 小頭像下面的訊息小框，下面放不下就放上面。大小是 0 就收起來。
/// 直接請 Windows 顯示，才不會搶走您正在打字的視窗。
fn tip(app: &AppHandle, width: f64, height: f64) {
    let (Some(t), Some(p)) = (app.get_webview_window("tip"), app.get_webview_window("pill")) else { return };
    let Ok(id) = t.hwnd() else { return };
    let on = width > 0.0 && app.state::<Shell>().mode.load(Ordering::SeqCst) == PILL && p.is_visible().unwrap_or(false);
    if on {
        let _ = (|| {
            let size: PhysicalSize<u32> = LogicalSize::new(width.min(600.0), height.min(500.0)).to_physical(p.scale_factor()?);
            let (o, a) = (rect(&p)?, work_area(&p)?);
            let y = if o.3 + size.height as i32 <= a.3 { o.3 } else { o.1 - size.height as i32 };
            t.set_size(size)?;
            t.set_position(fit(o.0, y, size, a))
        })();
    }
    unsafe { ShowWindow(id.0, if on { 4 } else { 0 }) }; // SW_SHOWNOACTIVATE、SW_HIDE
}

/// 全部藏到右下角。
fn hide(app: &AppHandle) {
    tip(app, 0.0, 0.0);
    for w in app.webview_windows().values() {
        let _ = w.hide();
    }
}

/// 告訴網頁現在是哪一種樣子，它才知道要換哪一種排版。
fn tell_mode(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let mode = app.state::<Shell>().mode.load(Ordering::SeqCst);
        let _ = w.eval(format!("window.mini&&mini({mode})"));
    }
}

/// 同一個視窗在大視窗、懸浮小窗和收起來之間切換，所以話題和正在念的聲音不會中斷。
fn set_mode(app: &AppHandle, to: u8) {
    let y = app.state::<Shell>();
    let _one = y.changing.lock().unwrap();
    let Some(w) = app.get_webview_window("main") else { return };
    let from = y.mode.load(Ordering::SeqCst);
    if from != to {
        y.mode.store(to, Ordering::SeqCst);
        let done = (|| {
            match (from, to) {
                (BIG, _) => shrink(app, &w)?,
                (_, BIG) => grow(app, &w)?,
                _ => {}
            }
            match to {
                PILL => {
                    unsnap(&w)?;
                    if from == MINI {
                        follow(app, &w)?;
                    }
                    w.hide()?;
                }
                MINI => {
                    make_room(app, &w)?;
                    *y.opened.lock().unwrap() = Some(w.outer_position()?);
                    w.show()?;
                    w.set_focus()?;
                }
                _ => {}
            }
            show_pill(app);
            Ok::<_, tauri::Error>(())
        })();
        if let Err(e) = done {
            eprintln!("視窗沒有換成：{e}");
        }
    }
    tell_mode(app);
}

fn shrink(app: &AppHandle, w: &WebviewWindow) -> tauri::Result<()> {
    if w.is_fullscreen()? {
        w.set_fullscreen(false)?;
        std::thread::sleep(SETTLE);
    }
    let max = w.is_maximized()?;
    if max {
        w.unmaximize()?;
        std::thread::sleep(SETTLE); // 等視窗真的變回來，量到的才是原本的大小
    }
    *app.state::<Shell>().normal.lock().unwrap() = Some((w.outer_position()?, w.inner_size()?, max));
    let (pos, size, pill) = mini_place(app, w)?;
    w.set_decorations(false)?;
    w.set_min_size(Some(MINI_MIN))?;
    w.set_size(size)?;
    w.set_position(pos)?;
    w.set_always_on_top(true)?;
    w.set_skip_taskbar(true)?;
    if let Some(p) = app.get_webview_window("pill") {
        p.set_position(match pill {
            Some(at) => at,
            None => beside(rect(w)?, p.outer_size()?, work_area(w)?),
        })?;
    }
    Ok(())
}

/// 小窗開著時被拖走多遠，藏起來的小頭像也移多遠，收起來才會在附近出現。沒拖過就回到原來的地方。
fn follow(app: &AppHandle, w: &WebviewWindow) -> tauri::Result<()> {
    let (Some(p), Some(was)) = (app.get_webview_window("pill"), app.state::<Shell>().opened.lock().unwrap().take()) else { return Ok(()) };
    let (now, at) = (w.outer_position()?, p.outer_position()?);
    if now != was {
        p.set_position(fit(at.x + now.x - was.x, at.y + now.y - was.y, p.outer_size()?, work_area(w)?))?;
    }
    Ok(())
}

fn grow(app: &AppHandle, w: &WebviewWindow) -> tauri::Result<()> {
    unsnap(w)?;
    follow(app, w)?;
    if let (Some(f), Ok(p), Ok(s), Some(pill)) = (mini_file(app), w.outer_position(), w.inner_size(), app.get_webview_window("pill")) {
        let at = pill.outer_position()?;
        let _ = std::fs::create_dir_all(f.parent().unwrap()).and_then(|_| std::fs::write(f, serde_json::json!([p.x, p.y, s.width, s.height, at.x, at.y]).to_string()));
        pill.hide()?;
    }
    w.set_always_on_top(false)?;
    w.set_skip_taskbar(false)?;
    w.set_decorations(true)?;
    w.set_min_size(Some(NORMAL_MIN))?; // 會順便重設大小、取消最大化，所以要放在前面
    if let Some((pos, size, max)) = app.state::<Shell>().normal.lock().unwrap().take() {
        w.set_size(size)?;
        w.set_position(pos)?;
        std::thread::sleep(SETTLE);
        if max {
            w.maximize()?;
            std::thread::sleep(SETTLE);
        }
    }
    Ok(())
}

fn rect(w: &WebviewWindow) -> tauri::Result<Area> {
    let (p, s) = (w.outer_position()?, w.outer_size()?);
    Ok((p.x, p.y, p.x + s.width as i32, p.y + s.height as i32))
}

/// 這個視窗所在的螢幕，不含工作列。
fn work_area(w: &WebviewWindow) -> tauri::Result<Area> {
    let Some(m) = w.current_monitor()?.or(w.primary_monitor()?) else { return Ok((0, 0, i32::MAX, i32::MAX)) };
    let a = m.work_area();
    Ok((a.position.x, a.position.y, a.position.x + a.size.width as i32, a.position.y + a.size.height as i32))
}

/// 放在 o 旁邊：上下哪邊空就放哪邊，放不下才放左右。
fn beside(o: Area, size: PhysicalSize<u32>, a: Area) -> PhysicalPosition<i32> {
    let (w, h) = (size.width as i32, size.height as i32);
    let x = if o.0 + o.2 > a.0 + a.2 { o.2 - w } else { o.0 };
    let (up, down) = (o.1 - a.1, a.3 - o.3);
    let (x, y) = if up.max(down) >= h {
        (x, if down > up { o.3 } else { o.1 - h })
    } else {
        (if o.0 - a.0 > a.2 - o.2 { o.0 - w } else { o.2 }, if down > up { o.1 } else { o.3 - h })
    };
    fit(x, y, size, a)
}

/// 超出螢幕的話推回來。
fn fit(x: i32, y: i32, size: PhysicalSize<u32>, a: Area) -> PhysicalPosition<i32> {
    PhysicalPosition::new(x.clamp(a.0, a.0.max(a.2 - size.width as i32)), y.clamp(a.1, a.1.max(a.3 - size.height as i32)))
}

/// 小窗想放在 x、y；會蓋住小頭像 o 的話改放到旁邊，才按得到。
fn clear_of(o: Area, x: i32, y: i32, size: PhysicalSize<u32>, a: Area) -> PhysicalPosition<i32> {
    if x < o.2 && o.0 < x + size.width as i32 && y < o.3 && o.1 < y + size.height as i32 {
        beside(o, size, a)
    } else {
        PhysicalPosition::new(x, y)
    }
}

/// 小窗打開時留在原處，除非會蓋住小頭像。
fn make_room(app: &AppHandle, w: &WebviewWindow) -> tauri::Result<()> {
    let Some(p) = app.get_webview_window("pill") else { return Ok(()) };
    let at = w.outer_position()?;
    w.set_position(clear_of(rect(&p)?, at.x, at.y, w.outer_size()?, work_area(&p)?))
}

/// 拖小頭像：跟著滑鼠走，直到放開。小窗也跟著走，收起來的時候也一樣。hold 是滑鼠按在小頭像的哪裡。
/// 不用 Windows 內建的拖動，小頭像才不會被貼齊放大。
fn carry(app: &AppHandle, p: &WebviewWindow, hold: (i32, i32)) -> tauri::Result<()> {
    let Some(w) = app.get_webview_window("main") else { return Ok(()) };
    tip(app, 0.0, 0.0);
    let (from, m) = (p.outer_position()?, w.outer_position()?);
    let (size, mini, full) = (p.outer_size()?, w.outer_size()?, w.is_maximized()?);
    let mut last = from;
    // 左右鍵對調的滑鼠，按的是另一顆
    while unsafe { GetAsyncKeyState(1) < 0 || GetAsyncKeyState(2) < 0 } {
        let c = app.cursor_position()?;
        if let Some(a) = p.monitor_from_point(c.x, c.y)?.map(|m| *m.work_area()) {
            let a = (a.position.x, a.position.y, a.position.x + a.size.width as i32, a.position.y + a.size.height as i32);
            let at = fit(c.x as i32 - hold.0, c.y as i32 - hold.1, size, a);
            if at != last {
                last = at;
                p.set_position(at)?;
                if !full {
                    let to = fit(at.x + m.x - from.x, at.y + m.y - from.y, mini, a);
                    w.set_position(clear_of((at.x, at.y, at.x + size.width as i32, at.y + size.height as i32), to.x, to.y, mini, a))?;
                }
            }
        }
        std::thread::sleep(Duration::from_millis(8));
    }
    Ok(())
}

/// 被 Windows 貼齊放大的小窗，先變回原本的大小。
fn unsnap(w: &WebviewWindow) -> tauri::Result<()> {
    if w.is_maximized()? {
        w.unmaximize()?;
        std::thread::sleep(SETTLE);
    }
    Ok(())
}

fn mini_file(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_local_data_dir().ok()?.join("mini.json"))
}

/// 上次小窗和小頭像放的地方。沒放過，或那個螢幕已經不在了，就放在右下角。
fn mini_place(app: &AppHandle, w: &WebviewWindow) -> tauri::Result<(PhysicalPosition<i32>, PhysicalSize<u32>, Option<PhysicalPosition<i32>>)> {
    let saved = mini_file(app).and_then(|f| std::fs::read_to_string(f).ok()).and_then(|t| serde_json::from_str::<Vec<i32>>(&t).ok()).unwrap_or_default();
    let screens = w.available_monitors()?;
    let on_screen = |x: i32, y: i32| {
        screens.iter().any(|m| {
            let (p, s) = (m.position(), m.size());
            x >= p.x && x < p.x + s.width as i32 && y >= p.y && y < p.y + s.height as i32
        })
    };
    if let [x, y, width, height, ref pill @ ..] = saved[..] {
        let seen = on_screen(x + width / 2, y + 20);
        if seen {
            let pill = match pill[..] {
                [px, py] if on_screen(px + 60, py + 50) => Some(PhysicalPosition::new(px, py)),
                _ => None, // 以前存的沒有小頭像
            };
            return Ok((PhysicalPosition::new(x, y), PhysicalSize::new(width as u32, height as u32), pill));
        }
    }
    let size: PhysicalSize<u32> = LogicalSize::new(340.0, 520.0).to_physical(w.scale_factor()?);
    let Some(m) = w.current_monitor()?.or(w.primary_monitor()?) else { return Ok((w.outer_position()?, size, None)) };
    let a = m.work_area();
    let at = |start: i32, len: u32, mine: u32| start + len as i32 - mine as i32 - 16;
    Ok((PhysicalPosition::new(at(a.position.x, a.size.width, size.width), at(a.position.y, a.size.height, size.height)), size, None))
}

fn waiting(app: &AppHandle, error: &str) {
    let y = app.state::<Shell>();
    *y.url.lock().unwrap() = None;
    y.loaded.store(false, Ordering::SeqCst);
    let to = if error.is_empty() { HOME.to_string() } else { format!("{HOME}?e={}", encode(error)) };
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.navigate(to.parse().unwrap());
        if !error.is_empty() && !w.is_visible().unwrap_or(false) {
            tell(app, "小夥伴", error);
        }
    }
}

fn tell(app: &AppHandle, title: &str, body: &str) {
    let _ = app.notification().builder().title(title).body(body).show();
}

fn start(app: &AppHandle) {
    let app = app.clone();
    std::thread::spawn(move || {
        let round = app.state::<Shell>().round.fetch_add(1, Ordering::SeqCst) + 1;
        if let Err(e) = run(&app, round) {
            if app.state::<Shell>().round.load(Ordering::SeqCst) == round {
                waiting(&app, &e);
            }
        }
    });
}

fn run(app: &AppHandle, round: u32) -> Result<(), String> {
    let y = app.state::<Shell>();
    let root = root().ok_or("找不到 musealive.py，請把這個 EXE 放在小夥伴的資料夾裡")?;
    let (port, key) = settings(&root);
    let log = root.join("desktop.log");
    let mut state = ask(port, &key);
    if state == Some(true) {
        // 用 start.bat 開著的不能由外殼重新啟動，會一直是舊的。關掉它再接手；關不掉就請使用者關
        close_black_window(port);
        state = ask(port, &key);
    }
    if state.is_some_and(|ours| ours) {
        waiting(app, "小夥伴已經在黑色視窗（start.bat）裡開著了。\n請關掉那個黑色視窗，這裡會自動接著打開。");
        while state.is_some() {
            std::thread::sleep(Duration::from_secs(1));
            if y.round.load(Ordering::SeqCst) != round {
                return Ok(());
            }
            state = ask(port, &key);
        }
        waiting(app, "");
    }
    match state {
        Some(true) => return Ok(()),
        Some(false) => return Err(format!("連接埠 {port} 被別的程式用了")),
        None => {
            let py = root.join(".venv/Scripts/python.exe");
            if !py.is_file() {
                return Err("還沒安裝好，請先用 start.bat 開一次".into());
            }
            let _ = std::fs::rename(&log, root.join("desktop.old.log")); // 留著上一次的，突然結束時才查得到
            let file = File::create(&log).map_err(|e| e.to_string())?;
            let mut child = Command::new(py)
                .arg("musealive.py")
                .current_dir(&root)
                .env("MUSEALIVE_APP", "1")
                .env("PYTHONUTF8", "1")
                .env("PYTHONUNBUFFERED", "1")
                .creation_flags(NO_WINDOW)
                .stdin(Stdio::piped()) // 外殼不見時這條線會斷，musealive.py 就知道要結束
                .stdout(Stdio::piped())
                .stderr(file)
                .spawn()
                .map_err(|e| format!("Python 打不開：{e}"))?;
            let out = child.stdout.take().unwrap();
            let (a, l) = (app.clone(), log.clone());
            std::thread::spawn(move || listen(&a, out, &l));
            *y.child.lock().unwrap() = Some(child);
        }
    }
    let begin = Instant::now();
    loop {
        if y.round.load(Ordering::SeqCst) != round {
            return Ok(());
        }
        ended(&y, &log)?;
        let (port, key) = settings(&root); // 第一次執行時鑰匙是 musealive.py 產生的
        if ask(port, &key) == Some(true) {
            *y.url.lock().unwrap() = Some(format!("http://127.0.0.1:{port}/?k={}&app=1", encode(&key)));
            break;
        }
        if begin.elapsed() > Duration::from_secs(60) {
            return Err("等了一分鐘還沒打開".into());
        }
        std::thread::sleep(Duration::from_millis(300));
    }
    if app.get_webview_window("main").is_some_and(|w| w.is_visible().unwrap_or(false)) {
        open_page(app);
    }
    while y.round.load(Ordering::SeqCst) == round {
        ended(&y, &log)?;
        std::thread::sleep(Duration::from_secs(1));
    }
    Ok(())
}

/// musealive.py 自己結束了就回報，附上紀錄的最後幾行。
fn ended(y: &Shell, log: &Path) -> Result<(), String> {
    let mut c = y.child.lock().unwrap();
    if !matches!(c.as_mut().map(|c| c.try_wait()), Some(Ok(Some(_)))) {
        return Ok(());
    }
    *c = None;
    let text = String::from_utf8_lossy(&std::fs::read(log).unwrap_or_default()).into_owned();
    let lines: Vec<&str> = text.lines().filter(|l| !l.trim().is_empty()).collect();
    Err(format!("小夥伴的程式結束了\n{}", lines[lines.len().saturating_sub(3)..].join("\n")))
}

#[link(name = "user32")]
unsafe extern "system" {
    fn GetForegroundWindow() -> *mut std::ffi::c_void;
    fn GetAsyncKeyState(key: i32) -> i16;
    fn ShowWindow(window: *mut std::ffi::c_void, how: i32) -> i32;
}

/// 使用者現在是不是正在用小夥伴的視窗。
fn in_front(app: &AppHandle) -> bool {
    app.get_webview_window("main").and_then(|w| w.hwnd().ok()).is_some_and(|h| h.0 == unsafe { GetForegroundWindow() })
}

/// 讀 musealive.py 印出來的東西。通知用一行 \x01notify 開頭的 JSON，其他寫進紀錄。
fn listen(app: &AppHandle, out: impl Read, log: &Path) {
    for line in BufReader::new(out).split(b'\n').map_while(Result::ok) {
        let line = String::from_utf8_lossy(&line).trim_end().to_string();
        let mut line = line;
        if let Some(body) = line.strip_prefix("\u{1}notify ") {
            let v: serde_json::Value = serde_json::from_str(body).unwrap_or_default();
            let show = v["always"].as_bool().unwrap_or(false) || !in_front(app);
            if show {
                tell(app, "小夥伴", v["text"].as_str().unwrap_or("傳了新訊息"));
            }
            line = if show { "通知：已交給 Windows" } else { "通知：小夥伴的視窗在最前面，沒有跳" }.into(); // 不記內容
        }
        if let Ok(mut f) = OpenOptions::new().append(true).open(log) {
            let _ = writeln!(f, "{line}");
        }
    }
}

/// 關掉 start.bat 開的那一份：只認在聽這個連接埠的 musealive.py，和打開它的 start.bat 視窗。
fn close_black_window(port: u16) {
    let ps = format!(
        r#"$id = (Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
$close = @()
while ($id) {{
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
  if (-not (($p.Name -like 'python*' -and $p.CommandLine -match 'musealive\.py') -or ($p.Name -eq 'cmd.exe' -and $p.CommandLine -match 'start\.bat'))) {{ break }}
  $close = @($id) + $close
  $id = $p.ParentProcessId
}}
if ($close) {{ Stop-Process -Id $close -Force }}"#
    );
    let _ = Command::new("powershell").args(["-NoProfile", "-Command", &ps]).creation_flags(NO_WINDOW).status();
    std::thread::sleep(Duration::from_millis(500));
}

fn stop(app: &AppHandle) {
    let y = app.state::<Shell>();
    y.round.fetch_add(1, Ordering::SeqCst);
    let child = y.child.lock().unwrap().take();
    if let Some(mut c) = child {
        drop(c.stdin.take()); // 請它好好結束，配對檔才不會寫到一半
        let begin = Instant::now();
        while begin.elapsed() < Duration::from_secs(8) {
            if matches!(c.try_wait(), Ok(Some(_))) {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let _ = Command::new("taskkill").args(["/F", "/T", "/PID", &c.id().to_string()]).creation_flags(NO_WINDOW).status();
    }
}

fn restart(app: &AppHandle) {
    let app = app.clone();
    std::thread::spawn(move || {
        if app.state::<Shell>().mode.load(Ordering::SeqCst) == PILL {
            set_mode(&app, MINI); // 才看得到等待的畫面
        }
        stop(&app);
        waiting(&app, "");
        start(&app);
    });
}

/// 網頁用 musealive:// 開頭的網址告訴外殼要做什麼，不會真的換頁。
fn command(app: &AppHandle, url: &Url) {
    match url.host_str().unwrap_or("") {
        "retry" => restart(app),
        // 換視窗大小要等這次的網址處理完，所以另外開一條執行緒
        "mini" => {
            let (app, to) = (app.clone(), match url.path() { "/1" => MINI, "/2" => PILL, _ => BIG });
            std::thread::spawn(move || set_mode(&app, to));
        }
        // 按小頭像：打開或收起小窗
        "pill" => {
            let app = app.clone();
            std::thread::spawn(move || set_mode(&app, if app.state::<Shell>().mode.load(Ordering::SeqCst) == MINI { PILL } else { MINI }));
        }
        "drag" => {
            if let Some(w) = app.get_webview_window("main") {
                std::thread::spawn(move || w.start_dragging());
            }
        }
        "carry" => {
            let mut at = url.path().split('/').filter_map(|n| n.parse().ok());
            if let (Some(x), Some(y), Some(p)) = (at.next(), at.next(), app.get_webview_window("pill")) {
                let app = app.clone();
                std::thread::spawn(move || carry(&app, &p, (x, y)));
            }
        }
        "pillsize" => {
            let much = url.path().trim_start_matches('/').parse::<f64>().unwrap_or(100.0).clamp(60.0, 250.0) / 100.0;
            if let Some(p) = app.get_webview_window("pill") {
                std::thread::spawn(move || {
                    let size: PhysicalSize<u32> = LogicalSize::new(PILL_SIZE.width * much, PILL_SIZE.height * much).to_physical(p.scale_factor()?);
                    let at = p.outer_position()?;
                    p.set_size(size)?;
                    p.set_position(fit(at.x, at.y, size, work_area(&p)?))
                });
            }
        }
        "tip" => {
            let mut at = url.path().split('/').filter_map(|n| n.parse().ok());
            let (app, w, h) = (app.clone(), at.next().unwrap_or(0.0), at.next().unwrap_or(0.0));
            std::thread::spawn(move || tip(&app, w, h));
        }
        "size" => {
            use tauri_runtime::ResizeDirection::*;
            let way = match url.path() { "/n" => North, "/s" => South, "/e" => East, "/w" => West, "/ne" => NorthEast, "/nw" => NorthWest, "/se" => SouthEast, _ => SouthWest };
            if let Some(w) = app.get_webview_window("main") {
                std::thread::spawn(move || w.as_ref().window().start_resize_dragging(way));
            }
        }
        "hide" => {
            let app = app.clone();
            std::thread::spawn(move || hide(&app));
        }
        "full" => {
            if let Some(w) = app.get_webview_window("main") {
                let on = url.path() == "/1";
                std::thread::spawn(move || w.set_fullscreen(on));
            }
        }
        _ => {}
    }
}

/// 連結用平常的瀏覽器開，只收 http 和 https。
fn browse(url: &Url) {
    if matches!(url.scheme(), "http" | "https") {
        let _ = Command::new("rundll32").args(["url.dll,FileProtocolHandler", url.as_str()]).creation_flags(NO_WINDOW).spawn();
    }
}

/// 沒有安裝過的 EXE 要先登記名稱，Windows 才會顯示它的通知。
fn register(app: &AppHandle) {
    use winreg::{enums::HKEY_CURRENT_USER, RegKey};
    let id = &app.config().identifier;
    if let Ok((key, _)) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(format!(r"Software\Classes\AppUserModelId\{id}")) {
        let _ = key.set_value("DisplayName", &"小夥伴");
        if let Ok(dir) = app.path().app_local_data_dir() {
            let icon = dir.join("icon.png");
            if std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&icon, include_bytes!("../icons/icon.png"))).is_ok() {
                let _ = key.set_value("IconUri", &icon.display().to_string());
            }
        }
    }
}

fn main() {
    let flags = StateFlags::POSITION | StateFlags::SIZE | StateFlags::MAXIMIZED;
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_window_state::Builder::default().with_state_flags(flags).with_denylist(&["pill", "tip"]).build())
        .manage(Shell::default())
        .setup(|app| {
            let h = app.handle().clone();
            register(&h);
            let nav = h.clone();
            let main = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("小夥伴")
                .inner_size(1280.0, 800.0)
                .min_inner_size(NORMAL_MIN.width, NORMAL_MIN.height)
                .visible(false)
                .disable_drag_drop_handler() // 檔案拖進來時交給網頁處理
                .on_navigation(move |url| {
                    if url.scheme() == "musealive" {
                        command(&nav, url);
                        return false;
                    }
                    let ours = matches!(url.host_str(), Some("127.0.0.1" | "tauri.localhost")) || url.scheme() == "about";
                    if !ours {
                        browse(url);
                    }
                    ours
                })
                .on_page_load(|w, p| {
                    if p.event() == PageLoadEvent::Finished {
                        tell_mode(w.app_handle());
                    }
                })
                .on_new_window(|url, _| {
                    browse(&url);
                    NewWindowResponse::Deny
                })
                .build()?;
            for (name, title) in [("pill", "小夥伴小頭像"), ("tip", "小夥伴傳來的訊息")] {
                let nav = h.clone();
                WebviewWindowBuilder::new(app, name, WebviewUrl::External("about:blank".parse().unwrap()))
                    .title(title)
                    .inner_size(PILL_SIZE.width, PILL_SIZE.height)
                    .decorations(false)
                    .shadow(false)
                    .resizable(false)
                    .maximizable(false)
                    .transparent(true) // 四周要是透明的
                    .always_on_top(true)
                    .skip_taskbar(true)
                    .focused(false)
                    .visible(false)
                    .owner(&main)? // 永遠在小窗上面，不會被它蓋住
                    .on_navigation(move |url| {
                        if url.scheme() == "musealive" {
                            command(&nav, url);
                            return false;
                        }
                        url.host_str() == Some("127.0.0.1") || url.scheme() == "about"
                    })
                    .build()?;
            }
            let item = |id, text| MenuItem::with_id(app, id, text, true, None::<&str>);
            let menu = Menu::with_items(app, &[&item("show", "打開小夥伴")?, &item("mini", "懸浮小窗／大視窗")?, &item("restart", "重新啟動")?, &item("quit", "完全結束")?])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("小夥伴")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, e| match e.id.as_ref() {
                    "show" => show(app),
                    "mini" => {
                        let app = app.clone();
                        std::thread::spawn(move || {
                            set_mode(&app, if app.state::<Shell>().mode.load(Ordering::SeqCst) == BIG { MINI } else { BIG });
                            show(&app);
                        });
                    }
                    "restart" => restart(app),
                    "quit" => {
                        // 先變回大視窗，下次打開才會是原本的位置和大小
                        let app = app.clone();
                        std::thread::spawn(move || {
                            set_mode(&app, BIG);
                            app.exit(0);
                        });
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, e| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
                        show(tray.app_handle());
                    }
                })
                .build(app)?;
            start(&h);
            if !std::env::args().any(|a| a == "--autostart") {
                show(&h);
            }
            Ok(())
        })
        .on_window_event(|w, e| {
            if let WindowEvent::CloseRequested { api, .. } = e {
                api.prevent_close();
                hide(w.app_handle());
            }
        })
        .build(tauri::generate_context!())
        .expect("小夥伴打不開")
        .run(|app, e| {
            if let RunEvent::Exit = e {
                stop(app);
            }
        });
}
