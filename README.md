# PlzLearnCangjie v1.3.1 — 廣東話語音輸入

按住熱鍵講廣東話，放開後離線辨識、轉換成**台灣國語（繁體）**或**普通話（簡體）**，
自動輸入到英雄聯盟聊天框。例：

| 你講 | 台灣繁體 | 普通話簡體 |
|---|---|---|
| 我哋而家去打巴龍 | 我們現在去打巴龍 | 我们现在去打大龙 |
| 唔好入去，佢哋有大絕 | 不要進去，他們有大絕 | 不要进去，他们有大招 |
| 我冇重擊，等陣先打 | 我沒有重擊，等一下再打 | 我没有惩戒，等一下再打 |

LoL 用語按模式自動對應：巴龍／大絕／重擊（台）⇄ 大龙／大招／惩戒（簡）。

## 快速開始（Windows）

1. 安裝 Python 3.10+（python.org，勾選 *Add python.exe to PATH*）。
2. 雙擊 `PlzLearnCangjie.vbs`（不會出現 Cmd 視窗）。首次會自動建立 `.venv`
   並安裝依賴（首次安裝時會顯示進度視窗，屬正常）；之後直接啟動，
   不留任何 Cmd 視窗。`run.bat` 亦可，效果相同。
3. 在程式按「下載模型」（約 241 MB，只需一次，SHA-256 校驗）。
4. 選擇輸出語言與輸入方式；預設熱鍵 **F8**、預設**不自動送出**。
5. 進入遊戲，**按住 F8 講話，放開** → 文字輸入聊天框，檢查後自己按 Enter。

想打包 exe：執行 `build_exe.bat`，產物在 `dist\PlzLearnCangjie\PlzLearnCangjie.exe`。
或把專案推上 GitHub，Actions 會在 Windows 上自動建置並上傳 zip。

## 設定

- **輸出語言**：台灣國語繁體／普通話簡體。
- **輸入方式**：Enter 開隊伍聊天／Shift+Enter 開全體聊天／只輸入到目前游標。
- **自動送出**：預設關。開啟後輸入完自動按 Enter（講錯會直接送出，慎用）。
- **熱鍵**：按「設定熱鍵」後直接按想要的鍵即可，支援組合鍵（如 Ctrl+Alt+V）與滑鼠側鍵。用「按住說話」方式，非切換式；避免用遊戲技能鍵。
- **預錄前段**：預設開。麥克風保持開啟，按鍵前 0.8 秒的聲音也會錄入，解決開頭被吃掉；只存記憶體環形緩衝，不存檔、不外傳。可取消勾選改回按鍵才開麥克風。
- **只在 LoL 為前景時輸入**：預設開，防止文字打進其他程式。
  想先在記事本測試，請暫時取消勾選。
- **自訂詞典**：編輯 `dictionary.json（內置校正詞典）／custom_dict.json（你嘅覆蓋）`（`common`／`tw`／`cn` 三組對照），
  優先於內置詞典，適合加入英雄名、朋友暱稱等。
- 設定存於 `settings.json`；日誌存於 `yuevoice.log`（出錯時先看這裡，
  程式不會無聲失敗，會彈出錯誤視窗）。

## 運作原理與私隱

- 辨識：SenseVoiceSmall（粵語 yue）int8 模型，經 sherpa-onnx **完全離線**運行；
  除首次下載模型外不連網，錄音不離開你的電腦。
- 熱鍵：以 `GetAsyncKeyState` 輪詢按鍵狀態，**不安裝鍵盤 hook**。
- 輸入：以 Windows `SendInput`（KEYEVENTF_UNICODE）模擬打字，
  **不注入遊戲程序、不讀寫遊戲記憶體、不改遊戲檔案**。

## ⚠️ Vanguard 風險（請認真看）

本程式的技術手段（外部程式模擬鍵盤輸入）與一般輸入法／巨集工具同類，
不屬於外掛的注入或記憶體修改。但 Riot 的 Vanguard 反作弊系統對第三方工具的
判定不公開，**任何**在遊戲運行時模擬輸入的工具，理論上都有被誤判、
甚至導致帳號處罰的風險，我們無法保證絕對安全。使用前請自行評估，
建議先用小號或在自訂對局測試；如無法接受風險，請勿使用。

## 啟動就 crash／無 GUI／無 log

1. 雙擊 `run-debug.bat`：console 會留住，所有錯誤直接顯示，
   截圖或複製全部輸出。
2. 日誌在程式資料夾 `yuevoice.log`，寫不入時改寫 `%TEMP%\PlzLearnCangjie.log`。
3. 常見原因：Python 版本低於 3.10、安裝時沒勾 *tcl/tk and IDLE*
   （缺 tkinter）、防毒攔截 `pythonw.exe`／`.vbs`、資料夾無寫入權限
   （不要放在 Program Files）。

## CLI

```
python app.py --help
python app.py --version
python app.py --convert "我哋而家去打巴龍" --mode cn
python app.py --self-test          # 10 例轉換自檢，不需麥克風/模型
python app.py --download-model
python app.py --transcribe test.wav
```

## 開發

```
python -m unittest discover -s tests   # stdlib only，Linux 可跑
```

檔案：`converter.py`（廣東話→國語詞典+文法規則+繁簡）、`t2s_data.py`
（繁→簡字表，源自 OpenCC TSCharacters，Apache-2.0）、`win_input.py`
（SendInput／前景檢查／熱鍵輪詢）、`asr_engine.py`（模型下載校驗／
sherpa-onnx／錄音）、`app.py`（GUI／CLI／狀態機）。

模型：`sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17`，
來自 k2-fsa/sherpa-onnx 官方 GitHub release（asr-models），
SHA-256 `7d1efa21…d347e`，下載後自動校驗。模型授權依 FunASR Model License。

## 已知限制

- 未在真實 Windows／LoL／麥克風環境驗證（開發機為 Linux）；
  首次使用請先在記事本（取消前景限制）確認輸入正常，再進遊戲。
- 辨識準確度受麥克風、口音、背景噪音影響；短句效果較好（上限 30 秒）。
- 轉換為詞典+規則式，複雜句子可能不完全自然，可用 `custom_dict.json` 修補。
