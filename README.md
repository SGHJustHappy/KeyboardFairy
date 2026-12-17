# KeyboardFairy

Version: **1.0.0 (v1)**.

## 單檔 Python Bundle

`_BundlePy/KeyboardFairy_v1_bundle.py` 包含完整程式與範例設定，不包含虛擬環境、執行紀錄或個人儲存區。
這是原始碼還原包，套件需另外安裝；還原後雙擊 `run.bat` 即可建立環境並啟動。

```powershell
python _BundlePy/KeyboardFairy_v1_bundle.py C:/KeyboardFairy_v1
```

重新產生 bundle：

```powershell
python _BundlePy/pack_project.py
```

背景常駐的快捷鍵小工具（Windows），**不需要系統管理員權限**。

## 啟動
雙擊 `run.bat`（第一次會自動建立 `.venv` 並安裝套件）。程式會出現在右下角系統匣，右鍵可開「設定」、「儲存區」、「開機自動啟動」、「結束」。

## 快捷鍵（可在設定修改）
| 快捷鍵 | 功能 |
|---|---|
| `Ctrl+Alt+C` | 指令面板：輸入代碼（例 `RA13`，或 `R A 13`），唯一相符時自動執行，否則 Enter |
| `Ctrl+Alt+A` | 把反白文字中符合規則（預設「6～12 個英數字 + . + 2 個英數字」，例 `123456.SA`）的部分加入儲存區 |
| `Ctrl+Alt+Q` | 只開啟儲存區（不加入）：雙擊開啟第一個目標，右鍵選其他網址 / 資料夾 |

右下角通知預設關閉，可在「設定 → 一般」開啟；訊息一律寫入 `keyboard_fairy.log`。

## 指令類型
- **貼上文字**：支援 `{date}` `{time}` `{clipboard}` `{selection}` 變數；可選「貼上」或「逐字輸入」
- **開啟資料夾/檔案**：支援 `%USERPROFILE%` 等環境變數
- **開啟網址**
- **輸入帳密**：可設定每字間隔、帳號後按 Tab/Enter、最後按 Enter；密碼存在 Windows 認證管理員
- **反白文字→網址**：`{selection}` 換成反白文字（自動 URL 編碼）

## 儲存區規則
用正規表示式定義，具名群組就是變數，例如
`\b(?P<code>[A-Za-z0-9]{6,12})\.(?P<ext>[A-Za-z0-9]{2})\b`（例 `123456.SA`） → 範本可用 `{code}` `{ext}` `{text}`。
設定頁有「測試」可以先試算結果。

## 檔案
- `config.json`：設定（不含密碼）
- `storage.json`：儲存區內容
- `keyboard_fairy.log`：紀錄

## 限制
- 一般權限的程式無法對「以系統管理員身分執行」的視窗送按鍵（Windows UIPI 限制），那些視窗裡貼上 / 輸入帳密不會生效。
- 擷取反白是送出 `Ctrl+C`；在終端機沒有反白時，`Ctrl+C` 會變成中斷指令。
