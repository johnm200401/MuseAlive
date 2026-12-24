# MuseAlive

把你自己的 Muse 變成桌面上會說話的角色：在 Windows 上聊天，回覆翻成日文，用你自己的 GPT-SoVITS 聲音念出來，文字跟著聲音一句一句出現。

> 這是獨立的社群專案，跟 Meta 無關，也沒有經過 Meta 認可。
> *A Windows desktop companion for your own Muse agent. Independent community project, not affiliated with or endorsed by Meta.*

![打字之後，角色先想一下，再開口說話，文字跟著聲音出來](docs/demo.gif)

*GIF 沒有聲音。畫面裡的角色和對話都是示範用的，程式裡沒有附。*

> **先看這裡：第一次配對需要開一次 Linux**（可以用隨身碟開 Ubuntu，不用安裝）。只做一次，之後都在 Windows 上用。Windows 不讓程式自訂藍牙名稱，手機的 Muse App 找不到，所以目前沒辦法直接在 Windows 上配對。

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
| 能開 Linux 的電腦和藍牙（可以用隨身碟開 Ubuntu） | 只有配對時用一次 | 要 |
| GPT-SoVITS 和聲音模型 | 念出聲音，用 V3 測試過 | 想聽聲音才要 |
| LM Studio 或 xAI 金鑰 | 翻成日文 | 想聽聲音才要 |

## 安裝

1. 先裝 [Python](https://www.python.org/downloads/)。
2. 執行 `MuseAlive-Setup.exe`。安裝檔沒有付費簽章，Windows 可能會顯示「不明的發行者」。不放心的話可以看程式碼，自己打包。
3. 裝好的位置是 `%LOCALAPPDATA%\Programs\MuseAlive`，下面叫它「程式資料夾」。建議用這個位置：放在別的硬碟的話，這台電腦的其他使用者可能也讀得到你的鑰匙。

## 配對（只做一次）

1. 到 <https://gadgets.muse.ai/settings/sdk-tokens> 申請**自己的** token，先看過 [使用條款](https://gadgets.muse.ai/sdk-terms)。
2. 把 token 存成 `token.txt`，放進程式資料夾。
3. 把 `pair.sh`、`musegadget` 資料夾和 `token.txt` 放在隨身碟的同一個資料夾，在 Linux 上執行 `sudo bash pair.sh`，照畫面用手機的 Muse App 配對。它會安裝藍牙需要的套件，並修改那個 Linux 的藍牙設定，建議用隨身碟開的 Ubuntu 做。
4. 把隨身碟裡的 `state` 資料夾複製回程式資料夾，打開 MuseAlive。
5. **把隨身碟裡的 `token.txt` 和 `state` 刪掉**，撿到的人能用它們連到你的 Muse。

`token.txt` 和 `state` 等於你的鑰匙，**不要給別人，也不要上傳**。同一份配對同時只能開一個程式。

## 設定聲音

1. 用記事本打開程式資料夾的 `settings.json`，把 `sovits_dir` 改成你的 GPT-SoVITS 位置，例如 `"D:/GPT-SoVITS"`。
2. 放一段 3 到 10 秒的錄音，取名 `ref.wav`。
3. 重新啟動，在「設定 → 聲音」選兩個模型，填參考台詞。

<img src="docs/settings-voice.png" width="560" alt="設定的聲音分頁：選兩個聲音模型，填參考台詞">

翻譯在「設定 → 翻譯」選：

<img src="docs/settings-translate.png" width="560" alt="設定的翻譯分頁">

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

## 解除安裝

在 Windows 的「已安裝的應用程式」移除。**設定、配對鑰匙、token、相簿和影片會留著**，不要了就自己刪掉程式資料夾。開過 Tailscale 網址的話，先在設定裡關掉再移除。

## 自己改

- `start.bat`：不用 EXE，直接執行
- `build_exe.bat`：重做 EXE（要 Rust）
- `測試/執行測試.bat`：改完檢查有沒有弄壞（要 Node.js 和 Edge，全部用假資料）

Meta 可能隨時更改或停止 Gadget SDK，到時這個程式也可能不能用。

## 授權

Apache License 2.0，見 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。EXE 用到的其他軟體，授權在安裝後的 `THIRD_PARTY.txt`。
