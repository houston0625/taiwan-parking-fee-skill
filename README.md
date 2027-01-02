# 全台路邊停車費查詢 Skill | Taiwan Parking Fee Skill

適用於 AI Agent 的臺灣公有路邊停車費查詢 Skill。以交通部 TDX 正式 API 與各地政府官方查詢入口為基礎，協助查詢本人或獲授權車輛的一般欠費、逾期及催繳單。

An Agent Skill for checking authorized vehicles' unpaid public roadside parking fees in Taiwan, with source verification, API-first lookup, official web fallback and transparent coverage reporting.

## 功能

- 收錄臺灣 22 縣市、26 個網頁入口（包含部分地方獨立收費系統）及 21 個 TDX 目錄 API 端點。
- **車牌白名單**：車牌只會送到清單內的政府網域（`.gov.tw`、`.gov.taipei`），或有政府／交通部 TDX 頁面明列的委外主機；其餘主機一律拒絕，Agent 不得於查詢時自行新增來源。
- 每次查詢前以無車牌方式檢查清單內來源是否可用；來源異動只由維護者審核後隨新版本發布。
- API 優先；不支援或失敗時改用官方網站，驗證碼或登入限制需要人工協助。
- 分開標記無欠費、有欠費、部分查詢、來源失敗及需人工驗證，不將失敗當作零元欠費。
- 區分一般停車單、逾期及催繳單，避免重複金額。
- 預設汽車；僅查詢公有路邊停車，不含路外停車、私人停車場、ETC、交通罰鍰本身。
- 不自動付款、綁卡或保存個人查詢紀錄。

## 請 AI Agent 代為安裝（不需要 GitHub 帳號）

把下面三行貼給你的 Agent（例如 Muse、Dot）即可，其餘步驟寫在 [INSTALL.md](INSTALL.md)：

```text
請幫我安裝「臺灣路邊停車費查詢」Skill。
請讀取下面這份安裝說明，並完全照著做：
https://raw.githubusercontent.com/houston0625/taiwan-parking-fee-skill/main/INSTALL.md
```

## 安裝及使用

本專案是 Agent Skill，並非一鍵獨立繳費服務。需使用支援 SKILL.md 的 Agent（例如 Codex），具備必要的網路／瀏覽器工具。下載或 clone 本 Repository 後，依所使用的 Agent 安裝方式將完整資料夾加入 skills 目錄，保留 SKILL.md、references、scripts、agents 和 assets 的相對路徑。

### 本機 Codex 與 Claude Code

新版 GitHub CLI 提供 `gh skill install` / `gh skill update`。先檢查 `gh skill --help` 是否支援此功能（目前為預覽功能）。本專案將 Skill 放在 Repository 根目錄，傳入明確的 `SKILL.md` 路徑：

```powershell
gh skill install houston0625/taiwan-parking-fee-skill SKILL.md --agent codex --scope user
gh skill install houston0625/taiwan-parking-fee-skill SKILL.md --agent claude-code --scope user
gh skill update taiwan-parking-fee-check
```

兩端使用相同來源；可手動更新，或在你確認版本內容後，用作業系統排程執行更新命令。更新遠端程式等同更新可執行程式，不建議無人審核地追蹤 main。GitHub CLI 新功能未在本專案的執行環境驗證；如果版本或根目錄探索不支援，從 [Releases](../../releases) 下載版本 ZIP，檢查 SHA-256，解壓後將 `taiwan-parking-fee-check` 目錄放入 `~/.agents/skills/`（Codex）和 `~/.claude/skills/`（Claude Code）。避免覆蓋尚未備份的本機修改。

### ChatGPT / Claude 網頁版

GitHub Connector 可讀取 Repository，但不等同於自動更新已安裝的雲端 Skill。ChatGPT：Plugins → Skills → Add → Upload；Claude：依介面在 Plugins 或 Customize → Skills 上傳版本 ZIP。更新時使用同一個 Skill 的平台更新流程（若需重新安裝，先確認現有版本與權限）。目前無經確認的原生雙向 GitHub 與個人雲端 Skill 自動同步機制；不要將平台 API 金鑰或登入憑證寫入 CI。平台的支援能力可能隨版本變更。

呼叫範例（車牌請私下提供給 Agent，而不是填進 Repository）：

> 使用全台路邊停車費查詢 Skill，查詢我提供的汽車車牌號碼，包含逾期及催繳。列出有欠費與未完成的縣市。

## 檔案結構

```text
SKILL.md
agents/openai.yaml
assets/icon.svg
references/
  parking-sources.json        # 來源、驗證證據、涵蓋範圍及初步健康狀態
  api-specification.md       # TDX API 規範與判定原則
scripts/
  validate-sources.py        # 不傳車牌的 HTTPS 來源探測
  query-parking-fees.py      # 已驗證的特定 TDX V1 端點查詢與解析
```

## 本機測試與維護

需要 Python 3（目前程式使用標準函式庫）。

```bash
python3 scripts/query-parking-fees.py --self-test
python3 scripts/validate-sources.py --api-docs
```

第一個命令執行離線解析測試，不送出實際車牌；第二個命令檢查來源公開頁面及 HTTPS API 文件，不包含車牌。HTTP 回應成功不代表已完成停車費查詢。

僅在當次確認服務資格、HTTPS、官方來源及涵蓋範圍後選定來源 ID，再執行：

```bash
python3 scripts/query-parking-fees.py --sources <已驗證來源ID> --vehicle C
```

以互動式輸入車牌，勿在指令、GitHub issue 或 log 中填入實際車牌。此腳本僅負責部分正式 TDX V1 API 的請求與解析；完整跨縣市補查、去重及報告由 Agent 依 SKILL.md 完成。

## 資料來源與限制

- [交通部 TDX 路邊停車費查詢 API 目錄](https://tdx.transportdata.tw/api-service-thirdParty/parkingFee)
- [來源清單](references/parking-sources.json)（含各主管機關證據連結）
- [API 規範與驗證原則](references/api-specification.md)

來源初步盤點日期：2027-01-01。目錄收錄不等於可查詢完整欠費。當時 21 筆 API 中 19 筆為 HTTPS、2 筆為 HTTP；禁止向明文 HTTP 端點送出車牌。部分系統可能更換業者、整併、停用、限制查詢或延遲入帳，因此每次查詢前應重新驗證。不保證完整涵蓋，也不得以查詢失敗推論沒有欠費。

尚未以實際車牌完成全台端對端驗證。使用者應以主管機關最終帳務資料為準；本專案不是政府官方服務。

## 資安及隱私

僅使用本人或已取得授權的車牌；不得批量枚舉車牌、迴避網站驗證或存取限制。遵循來源服務條款、查詢頻率限制及個人資料保護規範。不將實際車牌、帳單、查詢回應、憑證或密鑰放進 Repository、issues、PR、CI 或公開 log。

歡迎回報官方來源連結變更，但請勿附上任何車牌或欠費明細。


## 自動測試、來源健康檢查及版本發布

- [Skill CI](../../actions/workflows/ci.yml)：main 分支更新、PR、手動執行時，檢查解析器和來源清單、版本資訊；全程離線，不使用車牌。
- [Public source health check](../../actions/workflows/source-health.yml)：每週一 09:30（臺灣時間）及手動執行，無車牌探測公開網頁/API 文件，異常記入 Actions 摘要，並建立或更新單一 bot-owned GitHub Issue；探測恢復時關閉該 Issue。HTTP 結果不是欠費結果。
- [Publish skill release](../../actions/workflows/release.yml)：main 的 `VERSION` 變更或手動執行時，先通過測試，再發佈對應版本 ZIP、SHA-256、中央白名單 `parking-sources.v1.json` 與 CHANGELOG。既有版本不覆寫；0.x 版本標示為 prerelease。

版本規則：`MAJOR.MINOR.PATCH`。修復用 PATCH，功能增補用 MINOR，重大不相容變更用 MAJOR。維護時同步修改 `VERSION`、`SKILL.md` 的 `<!-- skill-version: vX.Y.Z -->` 標記及 `CHANGELOG.md`，提交 main 後自動發布；如 Actions 未成功執行，可由 Actions 手動 Run workflow。

## License

本專案程式碼與自撰說明採 [MIT License](LICENSE)。政府資料、API、商標及委外服務仍各自受其原始授權、條款及適用規範約束。

## 唯一原始碼與維護流程

**GitHub `houston0625/taiwan-parking-fee-skill` 是唯一 Skill 原始碼來源。** 本機與雲端安裝均為發布副本，不反向同步、不直接修改安裝副本。官方來源異常由 Actions 維護單一追蹤 Issue；維護者可研究官方公告並提出修復 PR（須附政府或 TDX 佐證、不自動合併）；使用者的 Agent 不提交 PR。需要人工驗證時保留 Issue，不猜測端點。合併前確認涵蓋範圍、CI 及版本；合併後由 Release Workflow 發行。GitHub Issue、PR、排程及 CI 不使用任何車牌或帳務資料。

### 自動同步已發布版本（Windows / WSL）

從信任的 GitHub checkout 執行安裝腳本一次（需要 Python 3；Windows 需要工作排程器，WSL 需安裝並啟用 cron）。同步每日當地時間 10:00，從公開 GitHub Release 選擇最高語意版本、包含已發布的 0.x 預覽版，不追蹤 main。程式檢查 ZIP 的 SHA-256、固定檔案清單、安全路徑與檔案大小，不執行下載的 Skill 程式。SHA-256 是完整性檢查，不是獨立發布者簽章；更新仍須信任本 Repository 的發布流程。同步會偵測受管理的本機修改、拒絕降版或同版本內容異動，替換前備份在 `~/.parking-skill-sync/backups/`。

Windows PowerShell（一般使用者）：

```powershell
git clone https://github.com/houston0625/taiwan-parking-fee-skill.git
cd taiwan-parking-fee-skill
.\scripts\install-sync-windows.ps1
```

若已有未受管理的同名 Skill，先確認內容與備份需求，再使用 `-ReplaceExisting` 一次；腳本不會在例行排程自動覆蓋未知安裝。WSL/Linux（一般使用者）：

```bash
git clone https://github.com/houston0625/taiwan-parking-fee-skill.git
cd taiwan-parking-fee-skill
bash scripts/install-sync-wsl.sh
```

同樣可在首次接管時加 `--replace-existing`。WSL 須保持運作並啟用 cron，否則不會按時執行；Windows 與 WSL 是獨立的 home 目錄，按實際使用環境分別安裝。排程使用本機複製的同步工具，工具自身更新需重新執行安裝腳本。只想手動安裝特定版本時：`python3 scripts/sync-release.py --version v0.5.0`；若只接受正式非預覽版則加 `--stable-only`（尚未有正式版時會停止）。

停止排程：Windows 工作排程器停用 `TaiwanParkingSkillSync`；WSL 用 `crontab -e` 移除標有 `taiwan-parking-skill-sync` 的一行。不要重複使用其他 Skill 更新工具覆寫相同目錄。

ChatGPT / Claude 網頁版仍以 Release ZIP 安裝，發布通知可由 ChatGPT 定期檢查 GitHub Releases；不承諾網頁版原生自動安裝。

### 選用：每週主動查詢

首次使用時 Agent 會先詢問未提供的車牌（預設汽車），並說明可選擇每週自動查詢（需平台支援私人排程）。使用者可以選擇每週完整回報，或只在有確認待繳費用時通知；另可選擇是否在查詢失敗/不完整時收到提醒。預設關閉，須取得使用者同意、確認每週時間與私人排程保存必要車牌的方式才建立。GitHub Actions 的公開來源健康檢查不處理個人車牌，與使用者自行啟用的私人查詢排程完全分離。

## 車牌白名單（v0.5.0 起）

**v0.6.0 起，所有查詢均即時讀取 GitHub 中央白名單。** 每次取最高已發布的語意版本（包含預覽版，排除草稿），讀取同版本 tag 的清單，與 Release 附件 `parking-sources.v1.json` 的 SHA-256、大小比對並驗證結構、22 縣市及原有白名單政策。連線或驗證失敗即停止，不使用內建舊清單。查詢結果記錄清單版本及驗證時間；GitHub 不接收車牌。`--registry-digest` 可將本輪預檢、網址判定及 API 查詢綁定同一摘要。

已安裝 v0.5.0 或更早的使用者須先更新至 v0.6.0 或更新版本一次；之後維護者發布新版本的白名單即可生效，無須每次重新安裝。只更新白名單資料，不自動安裝或執行遠端程式；原有程式更新機制維持不變。SHA-256 及 HTTPS 驗證完整性與 GitHub 來源，並非獨立數位簽章，仍須信任本 Repository 的發布流程。

車牌是個資，而假冒停車費查詢的釣魚網站很多，因此能收到車牌的主機由程式強制限制，不靠 Agent 判斷：

| 類別 | 條件 | 是否送出車牌 |
|---|---|---|
| 政府網域 | 主機在來源清單內，且結尾為 `.gov.tw` 或 `.gov.taipei` | 是 |
| 委外主機 | 主機在清單內，列於 `plate_host_policy.contractor_hosts`，佐證網址必須是政府或 TDX 頁面並明列該主機；網址須在 `allowed_prefixes` 之下，且已過 `active_from` | 是 |
| 委外主機（冷卻中／路徑不符） | `active_from` 未到，或網址不在登錄的前綴之下 | 否 |
| 隔離主機 | 列於 `quarantined_hosts`（查無政府佐證） | 否 |
| 其他 | 清單以外的任何主機、明文 HTTP、格式可疑的網址 | 否 |

```bash
python3 scripts/validate-sources.py --list-allowed              # 中央最新版可送車牌與被拒的網址
python3 scripts/validate-sources.py --check-host example.gov.tw  # 判定單一主機（不得含車牌）
```

- 政府網域字尾與可作為佐證的主機寫死在 `scripts/validate-sources.py`；清單中的同名欄位僅供閱讀，CI 會檢查兩者一致，PR 無法只改 JSON 就放寬。
- `query-parking-fees.py` 送出請求前強制檢查，沒有略過參數；被拒來源回傳 `host_refused`。
- CI（`check-release.py`）拒絕任何不屬於上述類別的新主機，也拒絕以業者自身網站作為佐證。
- 每週健康檢查會重新抓取各委外主機的政府佐證頁；頁面不再列出該主機時自動記入 Issue，維護者應先將其移入 `quarantined_hosts`。
- **冷卻期**：新增的委外主機自 `added` 起 21 天後（`active_from`）才接收車牌，期間每週檢查必須持續確認佐證與身分。PR 的 CI 會與 base 分支比對，不允許回填日期或縮短既有主機的冷卻期。
- **網址前綴鎖定**：委外主機只允許登錄的前綴（例如 `https://hl.parchere.com.tw/TrafficPayBill/Parking/PayBill/CarID/`）；含 `..`、`//`、編碼斜線或非預設連接埠的網址一律拒絕。查詢頁位於網站根目錄的主機（苗栗、頭份、竹南），前綴等同整個主機。
- **主機換手偵測**：清單記錄每個委外主機的 TLS 憑證發行者、網域註冊日期與名稱伺服器（`identity`）。每週檢查重新取得並比對，不同即回報 `identity_changed` 並記入 Issue；維護者應先隔離再查明原因。正常換憑證廠商或 DNS 代管也會觸發，確認後以 `python3 scripts/validate-sources.py --print-identity` 更新紀錄。AWS `execute-api` 位址沒有可觀察的網域註冊資料，只比對憑證發行者。偵測到變動不會自動修改已發布的清單。
- 解除隔離或新增委外主機：在 PR 中加入政府或 TDX 佐證網址與 `verified` 日期，由維護者親自開啟佐證頁確認後合併。**這是整個 Skill 最關鍵的審核點。**

目前隔離中：屏東、嘉義縣、臺東的委外查詢網頁，臺東舊 API，金門付款平台備用入口，嘉義舊入口。這些縣市會回報為「無已驗證來源」，需使用者自行向主管機關確認。

### 版本提醒

`python3 scripts/validate-sources.py --check-version` 以無車牌方式比對 GitHub Releases，結果僅作提醒，不阻擋查詢、不自動安裝。更新由使用者自行決定。

### 維護者必做的帳號設定

中央白名單隨 Release 發布，因此發布管道本身必須受保護：GitHub 帳號啟用雙重驗證；`main` 設定分支保護（必須經 PR、CI 通過才能合併）；啟用 immutable releases。
