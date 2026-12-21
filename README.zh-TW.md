# Fearless Forge

[English](README.md) | **繁體中文**

Fearless Forge 是給英雄聯盟教練用的工具，幫你把整個 Fearless Draft 系列賽一起規劃，而不是一場一場看。

Fearless Draft（無畏選角）的規則是：BO3 或 BO5 裡，前面場次選過的英雄，後面場次就不能再選。所以每一次選角，都可能用掉第 4、5 場還需要的英雄。Fearless Forge 會幫你記下每位選手還剩哪些英雄，在有人快沒英雄可用之前先警告你，並指出對手哪位選手可以被 ban 到沒英雄、哪些英雄值得搶先選走。

直接在瀏覽器試用：https://fearless-forge.streamlit.app（打開時已經載入一組示範系列賽）。Demo 影片（不到 3 分鐘，英文字幕）：https://youtu.be/T8Z5IKAtwQ8

![示範系列賽總覽](docs/images/overview.png)

## 要解決的問題

現在很多隊伍是用試算表記錄 Fearless 選過的英雄。試算表看得出哪些英雄已經不能用，但很難回答這種問題：「中路這場玩 Jayce 的話，上路撐得到第 5 場嗎？」如果兩位選手共用同一隻英雄（flex pick，也就是可以打不只一個位置的英雄），就更難算：每個人單獨看都夠用，合起來卻不夠。

## 功能

- **即時選角（Live draft）**：照正式比賽的順序（各 ban 3、各選 3、各 ban 2、各選 2）一步一步輸入進行中的這一場。每一步之後建議都會更新：用剩下的 ban 還能把對手哪位選手 ban 空、我方哪位選手要趕快先選以免被 ban 空、關鍵選角還在不在、對手剛剛的選角對我方整個系列賽造成什麼影響，以及對手過去在這一場次通常選什麼。選完可以直接存進選角紀錄。
- **選角紀錄**：輸入每場雙方的選角、ban 和勝方。被鎖住的英雄會從選單裡消失，畫面上也會變灰。
- **總覽**：檢查雙方每位選手能不能全程只用自己英雄池裡的英雄打完系列賽。結果分三種：*沒問題*、*有風險*（對手只要選走某一隻就會出事）、*排不出來*，並直接說出是哪幾位選手、哪幾場不夠。如果某位選手剩下的英雄少到對手 ban 得完，也會警告。
- **系列賽沙盤推演**：先把後面場次想選的英雄排進去，系統會一次檢查整個安排，並給出一種把剩下空格填滿的排法。
- **Ban 與搶選目標**：ban 和選角的效果不一樣，所以分成兩部分：
  - *下一場的 ban*：ban 只擋一場，沒辦法讓對手整個系列賽都不能用某隻英雄。它能做到的，是把某位選手剩下的英雄全部 ban 掉。系統會列出對手哪些選手剩下的英雄，用我方前三個 ban 就能全部擋掉。前三個 ban 在所有選角之前，對手沒辦法靠先選那位選手來躲開。
  - *整個系列賽的搶選目標*：把對手的英雄依「整個系列賽少了它傷害多大」排序，並標出哪些是我方也會玩的。在 Hard Fearless 下，要讓對手之後都不能用某隻英雄，方法是我方自己先選走它。
- **偵查（Scouting）**：讀入過去系列賽的選角紀錄，看一支隊伍有哪些重複的習慣：第一輪 ban 常 ban 誰、每個位置常選哪些英雄、通常在第幾場選，以及哪些英雄只在系列賽打到第 3 場以後才出現。每個數字都附上樣本數（例如「3 個系列賽裡有 3 個」），也可以把這些英雄加進該隊的英雄池。
- **規則**：Hard Fearless（選過的英雄雙方都不能再用，這是 LoL 職業賽採用的規則）、Soft Fearless（只有選過的那隊不能再用），或不使用 Fearless。另外可以打開「決勝局全部解鎖」。Ban 不會延續到下一場。
- **自己的資料**：可以在 App 裡直接編輯英雄池、匯入 CSV，也可以把整個系列賽存成 JSON 檔，之後再讀回來。

## 試玩示範系列賽

App 打開時會載入一組虛構的 BO5：**Skyforge** 對 **Iron Wolves**，打完兩場是 1 比 1。

1. **總覽**：Skyforge 的狀態是「有風險」。上路 Ridge 剩下剛好 3 隻英雄要撐最多 3 場，其中 K'Sante 也在 Iron Wolves 的英雄池裡。對手如果先選走 K'Sante，Ridge 就不夠用了。Iron Wolves 也可以在第 3 場把 Ridge 剩下的 3 隻英雄全部 ban 掉。
2. **沙盤推演**：在第 3 場把中路 Halcyon 排成 Jayce，畫面會變紅。Jayce 也是 Ridge 僅剩的 3 隻英雄之一，這樣 Ridge 撐不完第 3、4、5 場。

   ![沙盤推演提前兩場抓到問題](docs/images/planner.png)

3. **Ban 與搶選目標**：Iron Wolves 的打野 Hollow 只剩 Gragas、Wukong、Nidalee，所以第 3 場用 3 個 ban 就能讓他沒有拿手英雄可選。從整個系列賽來看，Iron Wolves 最大的弱點是 Gragas，因為他們的上路和打野都要靠它。K'Sante 被標成**關鍵選角**：先選走它，同時保住 Skyforge 的上路，又打亂 Iron Wolves 的安排。

   ![Ban 與搶選目標](docs/images/targets.png)

4. **即時選角**：用藍方打第 3 場。先 ban 掉 Gragas 和 Nidalee，再用第一手選走 Wukong。建議會變成綠色：Hollow 這場已經沒有拿手英雄可選，而且 Iron Wolves 整個系列賽已經排不出來了。

   ![即時選角在 ban 空對手後的建議](docs/images/live.png)

5. **偵查**：示範的歷史紀錄（三個虛構的 Iron Wolves 系列賽）說明了原因：他們 12 場裡有 11 場在第一輪 ban 掉 Jayce，每個系列賽第 1 場都先拿 Sejuani，而從第 3 場開始，打野只玩 Gragas、Wukong 和 Nidalee。Gragas 同時也是他們上路在系列賽後段會拿的英雄，所以它特別關鍵。

   ![從過去的選角紀錄偵查](docs/images/scouting.png)

## 在自己電腦上執行

需要 Python 3.11 以上。

```bash
git clone https://github.com/KJLavender/fearless-forge.git
cd fearless-forge
python -m venv .venv
# Windows：.venv\Scripts\activate    macOS/Linux：source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

開好之後在瀏覽器打開 http://localhost:8501。

執行測試：

```bash
pip install -r requirements-dev.txt
pytest
```

程式碼也用 PyCharm 的程式碼檢查掃過（用 PyCharm 附的 `inspect.bat` 從命令列執行）。它找到一個沒用到的 import、一個可變的預設參數，以及配對演算法裡不夠精確的型別標註，這些都已經修好。

有一個功能是交給 Junie（JetBrains 的 AI 寫程式工具）照書面任務寫的，也就是 Scouting 分頁裡「把這個系列賽下載成選角紀錄」的按鈕。那個 commit 有註明，進主線前看過程式也跑過測試。任務內容和過程寫在 [AI_SHOWCASE.md](AI_SHOWCASE.md)（英文）。

## 用自己的隊伍資料

英雄池用 CSV 檔，每一列是一位選手的一隻英雄：

```csv
team,player,role,champion,tier
Skyforge,Ridge,Top,Jayce,main
Skyforge,Ridge,Top,K'Sante,ok
Skyforge,Halcyon,Mid,Galio,practice
```

- `role` 填 Top、Jungle、Mid、Bot 或 Support。
- `tier` 填 `main`（主力）、`ok`（可用）或 `practice`（練習中），可以不填，預設是 `main`。側邊欄的「Count practice picks」可以切換規劃時要不要算練習中的英雄。
- 英雄名字寫法不用很精確：`kaisa`、`Kai'Sa`、`KaiSa` 都可以，`Wukong` 也可以。

在 **Setup** 分頁上傳檔案，或直接在表格裡改。側邊欄的 **Download series** 可以把整個系列賽（包含已經打完的場次）存下來，之後再讀回來。

英雄列表來自 Riot 的 Data Dragon，存在 `data/champions.json`。出新版本後可以這樣更新：

```bash
python scripts/update_champions.py
```

### 偵查用的選角紀錄

**Scouting** 分頁讀取過去的選角紀錄，每一列是一隊的一場比賽：

```csv
date,series,game,team,opponent,side,result,top,jungle,mid,bot,support,bans
2026-11-01,IW-REDLINE,1,Iron Wolves,Redline,red,win,Ornn,Sejuani,Azir,Kai'Sa,Rell,Jayce;Yone;Zeri;Maokai;Lucian
```

- `series` 用來把同一個系列賽的場次歸在一起，`game` 是第幾場。
- `bans` 是這隊自己的 ban，照選角順序用 `;` 隔開，前三個算第一輪 ban。
- `date`、`opponent`、`side`、`result` 可以不填。只需要放你想偵查的隊伍的資料。
- 試算表可以直接存成 CSV，欄位名稱照上面就好。完整範例在 `data/sample_history.csv`。
- Scouting 分頁的 **Download this series as draft history** 會把這次記錄的比賽存成同樣格式，下一場比賽前可以加進你的選角紀錄檔。比賽紀錄沒有記藍紅方，所以 `side` 會是空的。

## 運作原理

剩下的系列賽被當成一個配對問題：每個還沒選的「選手 × 場次」格子，都要配到一隻不同的、在該選手英雄池裡的英雄。如果找不到能填滿所有格子的配法，就代表這隊沒辦法全程用拿手英雄打完。這時系統會找出「英雄不夠分的最小那群選手和場次」，直接點名。完整的說明和分數怎麼算，請看 [METHODOLOGY.md](METHODOLOGY.md)（英文）。

## 限制

- 選手的英雄池只是一份「願意玩的英雄」清單，系統不懂對線、版本或陣容搭配。
- 預設系列賽會打滿，因為那是你必須準備好的情況。
- 系統不知道對手會選什麼。「有風險」一次只檢查對手的一個選角，不會窮舉所有組合。
- 只有即時選角有考慮選角順序。其他分頁是看整個系列賽，所以那裡的關鍵選角要在對手之前選到才有用。
- 即時選角不知道對手的選角是給哪位選手，要你自己指定；除了歷史紀錄顯示的習慣之外，也不會預測對手下一手。
- 英雄池和選角紀錄目前來自 CSV 或 App 內的表格，還不能直接從 GRID 或其他比賽數據匯入。
- 偵查只統計發生過的事，不考慮版本差異；樣本少就照實顯示樣本少，不會說成趨勢。

## 專案結構

```
app.py                  Streamlit 介面
fearless/models.py      系列賽、隊伍、選手、場次的資料結構
fearless/rules.py       某隊在某場有哪些英雄被鎖住
fearless/feasibility.py 配對演算法、缺英雄的說明、沙盤推演檢查
fearless/analysis.py    警告、ban 與搶選目標、關鍵選角
fearless/draft.py       單場選角流程（照正式比賽順序）
fearless/live.py        選角進行中的即時建議
fearless/history.py     選角紀錄 CSV 與偵查統計
fearless/data.py        Data Dragon 英雄列表、CSV 和 JSON 檔案
data/                   英雄列表、示範英雄池、示範系列賽和示範選角紀錄
tests/                  pytest 測試，包含用 Streamlit AppTest 寫的介面測試
```

## 授權

MIT，請見 [LICENSE](LICENSE)。

Fearless Forge 並未獲得 Riot Games 的認可，也不代表 Riot Games 或任何正式參與製作、管理 Riot Games 產品人員的觀點或意見。Riot Games 及其所有相關產品皆為 Riot Games, Inc. 的商標或註冊商標。英雄圖片從 Riot 的 Data Dragon 載入。
