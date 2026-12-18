# 台股個股全方位分析（iPhone / 電腦通用雲端網頁版）

不需 `.bat` 檔、免架伺服器，3 分鐘免費部署到 **Streamlit Community Cloud** 後，iPhone Safari 開啟網址就能隨時查任意台股的基本面、技術面、籌碼面、國內外新聞與短／波／長線綜合結論。

## 3 步驟免費部署到 iPhone 使用

1. **上傳到 GitHub**
   在您的 GitHub 建立一個新 Repository（公開或私人皆可），將本資料夾內的 `app.py`、`analyzer_core.py`、`requirements.txt` 與 `.streamlit/config.toml` 上傳進去。
2. **免費部署到 Streamlit Cloud**
   - 前往 [share.streamlit.io](https://share.streamlit.io/) 並以 GitHub 帳號登入。
   - 點擊 **Create app** → 選擇剛建立的 Repository → Main file path 填 `app.py` → 點擊 **Deploy**。
   - （選配）若常查詢，可在 App Settings → **Secrets** 填入 `FINMIND_TOKEN = "您的FinMind免費Token"` 以提高籌碼抓取額度。
3. **加入 iPhone 主畫面（像原生 App 一樣用）**
   - 用 iPhone Safari 開啟部署好的 `https://xxx.streamlit.app` 網址。
   - 點擊底部 **分享圖示** → 選擇 **加入主畫面**，以後點桌布圖示即可一秒查詢任意台股。

## 電腦本機測試（選用）

```bash
pip install -r requirements.txt
streamlit run app.py
```
