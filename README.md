# MuseAlive

把你自己的 Muse 變成桌面上會說話的角色：在 Windows 上聊天，回覆翻成日文，用你自己的 GPT-SoVITS 聲音念出來，文字跟著聲音一句一句出現。

> 這是獨立的社群專案，跟 Meta 無關，也沒有經過 Meta 認可。
> *A Windows desktop companion for your own Muse agent. Independent community project, not affiliated with or endorsed by Meta.*

![打字之後，角色先想一下，再開口說話，文字跟著聲音出來](docs/demo.gif)

*GIF 沒有聲音。畫面裡的角色和對話都是示範用的，程式裡沒有附。*

> **先看這裡：第一次配對需要開一次 Linux**（可以用隨身碟開 Linux Mint，不用安裝）。只做一次，之後都在 Windows 上用。Windows 不讓程式自訂藍牙名稱，手機的 Muse App 找不到，所以目前沒辦法直接在 Windows 上配對。

## 有什麼

- 聊天、分話題、圖片和檔案、語音輸入、訊息通知
- 角色影片：待機、思考、做事、說話會自動切換
- 懸浮小窗和小頭像
- 翻譯可以用這台電腦的 LM Studio，或 xAI
- 相簿、每天自動備份

| 大視窗 | 懸浮小窗 |
|---|---|
| <img src="docs/main.png" width="560" alt="大視窗：上面是角色，下面是聊天"> | <img src="docs/mini.png" width="230" alt="懸浮小窗"> |

**不附**聲音、模型、角色圖片和影片，要自己準備。沒有聲音也可以只當聊天視窗用。

## 需要什麼

| 東西 | 用途 | 一定要嗎 |
|---|---|---|
| Windows 10 或 11、Python 3.10 以上 | 執行程式 | 要 |
| Muse 帳號和自己的 SDK token | 連到你的 Muse | 要 |
| 有藍牙的電腦，和 **8 GB 以上的隨身碟**（用來開 Linux，做的時候會清空） | 只有配對時用一次 | 要 |
| GPT-SoVITS 和聲音模型 | 念出聲音，用 V2 ProPlus 和 V3 測試過 | 想聽聲音才要 |
| LM Studio 或 xAI 金鑰 | 翻成日文 | 想聽聲音才要 |

**實際測試過的版本**

| 項目 | 版本 |
|---|---|
| Windows | Windows 11 家用版 26H2 |
| 配對用的 Linux | Linux Mint 27 "Adrien" Xfce，64 位元，用 8 GB 隨身碟開機 |

Windows 10、Ubuntu 和其他 Linux 沒有測試過，不一定能用。

## 安裝

1. 先裝 [Python](https://www.python.org/downloads/)。
2. 執行 `MuseAlive-Setup.exe`。安裝檔沒有付費簽章，Windows 可能會顯示「不明的發行者」。不放心的話可以看程式碼，自己打包。
3. 裝好的位置是 `%LOCALAPPDATA%\Programs\MuseAlive`，下面叫它「程式資料夾」。建議用這個位置：放在別的硬碟的話，這台電腦的其他使用者可能也讀得到你的鑰匙。

## 配對（只做一次）

1. 到 <https://gadgets.muse.ai/settings/sdk-tokens> 申請**自己的** token，先看過 [使用條款](https://gadgets.muse.ai/sdk-terms)。
2. 把 token 存成 `token.txt`，放進程式資料夾。
3. 把 `pair.sh`、`musegadget` 資料夾和 `token.txt` 放在隨身碟的同一個資料夾，用它開 Linux、連上網路，打開終端機執行下面的指令，再照畫面用手機的 Muse App 配對。它會安裝藍牙需要的套件，並修改那個 Linux 的藍牙設定，建議用隨身碟開的 Linux 做，不要用平常在用的。

   還沒有開機隨身碟的話：到 [Linux Mint 官網](https://linuxmint.com/download.php) 下載 Xfce 版，用 [Rufus](https://rufus.ie/) 寫進隨身碟，**裡面原本的東西會全部清掉**。寫好之後再把上面的檔案放進去。

   檔案放在**開機用的那支隨身碟**，例如放在 `muse` 資料夾：

   ```bash
   sudo bash /cdrom/muse/pair.sh
   ```

   那支隨身碟在檔案管理員裡可能點不開，這是正常的。檔案放在別的地方的話，先打 `sudo bash `（後面有空格），再把 `pair.sh` 拖進終端機，按 Enter。
   隨身碟裡已經有 `state` 的話要先拿掉，不然會停下來。
4. 把隨身碟裡的 `state` 資料夾複製回程式資料夾，打開 MuseAlive。
5. **把隨身碟裡的 `token.txt` 和 `state` 刪掉**，撿到的人能用它們連到你的 Muse。
6. Windows 的時鐘如果差了幾個小時，到「設定 → 時間與語言 → 日期和時間」按「立即同步」。

`token.txt` 和 `state` 等於你的鑰匙，**不要給別人，也不要上傳**。同一份配對同時只能開一個程式。

## 設定聲音

聲音由你電腦上的 [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) 合成，MuseAlive 把日文台詞送過去，再把聲音拿回來播。所以除了聲音模型，也要有 GPT-SoVITS。

1. 看你的聲音模型是用哪一版練的，下載對應的 GPT-SoVITS Windows 整合包，解壓縮。還沒有模型的話，建議用 V2 ProPlus，實測念得比較快。

   | 聲音模型 | 測試過的整合包 | `.ckpt` 放進 | `.pth` 放進 |
   |---|---|---|---|
   | **V2 ProPlus** | [v5-20261005](https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/GPT-SoVITS-v5-20261005.7z?download=true)（約 10.9 GB） | `GPT_weights_v2ProPlus` | `SoVITS_weights_v2ProPlus` |
   | **V3** | [v3lora-20250228](https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/GPT-SoVITS-v3lora-20250228.7z?download=true)（約 6.8 GB） | `GPT_weights_v3` | `SoVITS_weights_v3` |

2. 把你的兩個模型檔放進整合包裡，位置看上面的表，沒有那個資料夾就自己建一個。`.pth` 不能跨版本用，V3 練的不能當成 V2 ProPlus，要重練。不過 V3 的模型也可以放進新的整合包，照原本的 V3 聲音念。
3. 用記事本打開 MuseAlive 程式資料夾的 `settings.json`，把 `sovits_dir` 改成整合包的位置，斜線用 `/`，例如 `"E:/AI/GPT-SoVITS-v5-20261006"`。要選到裡面看得到 `runtime` 的那一層。
4. 準備一段 3 到 10 秒的日文錄音，取名 `ref.wav`，放進 MuseAlive 的程式資料夾。
5. 重新啟動 MuseAlive，在「設定 → 聲音」選兩個模型，「參考台詞」填錄音裡說的那句話，要一字不差，再勾「小夥伴啟動時順便打開 GPT-SoVITS」。
6. 再重新啟動一次，等大約一分鐘，就會念出聲音。GPT-SoVITS 會在背後執行，看不到視窗，MuseAlive 完全結束時會一起關掉。

還要在「設定 → 翻譯」選好 LM Studio 或 xAI，才有日文可以念。

<img src="docs/settings-voice.png" width="560" alt="設定的聲音分頁：選兩個聲音模型，填參考台詞">

<img src="docs/settings-translate.png" width="560" alt="設定的翻譯分頁">

沒有聲音的話，先看這幾點：

- **V2 ProPlus** 和 **V3** 測試過。V5 接得上，但我們沒有訓練、直接用它附的聲音念日文時，`v5dev` 比較常念錯。V2、V2Pro、V4 沒有測試過。
- 看 `錯誤紀錄/語音程式.txt`，GPT-SoVITS 打不開的原因會寫在裡面。
- 目前只會念**日文**。
- 自動打開只支援整合包。自己從原始碼安裝的，要自己先開好推理頁面（連接埠 9872）。
- 自己打開推理頁面的話，介面語言要用**簡體中文**，不然可能接不上。

請只用你有權使用的聲音。

## 換成自己的角色

- 名字：設定 → 外觀
- 圖片：放進 `images`
- 影片：設定 → 影片，或照 `videos/影片說明書.txt` 的檔名放

## 你的資料會去哪裡

- 聊天內容在你的電腦和 Muse 之間傳送，設定、相簿和記錄都存在你的電腦。
- 選 **xAI** 翻譯時，要念的訊息和前幾句台詞會傳到 xAI。用 LM Studio 就留在你的電腦。
- xAI 金鑰用 Windows 加密後存在你的電腦。
- 預設只有這台電腦連得到。想用平板或手機看，在「設定 → 系統」打開 Tailscale 網址。
- 手機 APP（Android）**還沒推出**：用 Expo Go 在手機上開過測試，但還沒打包成 APK 裝到手機上用過，這裡也還沒有放程式碼。APK 要自己打包，通知也要另外設定 Firebase，比較麻煩，所以現在先用上面的網址。

## 解除安裝

在 Windows 的「已安裝的應用程式」移除。**設定、配對鑰匙、token、相簿和影片會留著**，不要了就自己刪掉程式資料夾。開過 Tailscale 網址的話，先在設定裡關掉再移除。

## 自己改

- `start.bat`：不用 EXE，直接執行
- `build_exe.bat`：重做 EXE（要 Rust）
- `測試/執行測試.bat`：改完檢查有沒有弄壞（要 Node.js 和 Edge，全部用假資料）

Meta 可能隨時更改或停止 Gadget SDK，到時這個程式也可能不能用。

## 授權

Apache License 2.0，見 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。EXE 用到的其他軟體，授權在安裝後的 `THIRD_PARTY.txt`。
