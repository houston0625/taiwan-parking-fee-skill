# 全台路邊停車費查詢 Skill | Taiwan Parking Fee Skill

適用於 AI Agent 的臺灣公有路邊停車費查詢 Skill。以交通部 TDX 正式 API 與各地政府官方查詢入口為基礎，協助查詢本人或獲授權車輛的一般欠費、逾期及催繳單。

An Agent Skill for checking authorized vehicles' unpaid public roadside parking fees in Taiwan, with source verification, API-first lookup, official web fallback and transparent coverage reporting.

## 功能

- 收錄臺灣 22 縣市、26 個網頁入口（包含部分地方獨立收費系統）及 21 個 TDX 目錄 API 端點。
- 每次查詢前檢查官方網址、API、主管機關及帳務涵蓋範圍；經官方證據確認的異動可更新來源清單。
- API 優先；不支援或失敗時改用官方網站，驗證碼或登入限制需要人工協助。
- 分開標記無欠費、有欠費、部分查詢、來源失敗及需人工驗證，不將失敗當作零元欠費。
- 區分一般停車單、逾期及催繳單，避免重複金額。
- 預設汽車；僅查詢公有路邊停車，不含路外停車、私人停車場、ETC、交通罰鍰本身。
- 不自動付款、綁卡或保存個人查詢紀錄。

## 安裝及使用

本專案是 Agent Skill，並非一鍵獨立繳費服務。需使用支援 SKILL.md 的 Agent（例如 Codex），具備必要的網路／瀏覽器工具。下載或 clone 本 Repository 後，依所使用的 Agent 安裝方式將完整資料夾加入 skills 目錄，保留 SKILL.md、references、scripts、agents 和 assets 的相對路徑。

例如在本機 Codex 的個人技能目錄安裝（PowerShell）：

```powershell
$skillRoot = Join-Path $HOME '.codex/skills'
New-Item -ItemType Directory -Force $skillRoot | Out-Null
git clone https://github.com/houston0625/taiwan-parking-fee-skill.git (Join-Path $skillRoot 'taiwan-parking-fee-check')
```

若使用自訂 CODEX_HOME，請改為該位置的 skills 資料夾。ChatGPT 雲端已安裝的個人 Skill 不會因 GitHub 原始碼更新而自動同步；請依使用環境的 Skill 安裝或更新功能操作。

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

