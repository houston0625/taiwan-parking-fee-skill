# 官方 API 與來源驗證
- 交通部 TDX 第三方服務目錄：https://tdx.transportdata.tw/data-service/parkingFee
- 交通部《全國路邊停車費查詢 API 服務規範》V1：https://www.motc.gov.tw/ch/app/data/doc?aplistdn=&detailNo=1&id=2737&module=bussiness&preview=&serno=202203180001&type=s
- V1 直連端點格式：/Parking/PayBill/CarID/{CarID}/CarType/{CarType}；C 汽車、M 機車、O 其他。各機關可能有不同前綴及車種映射，須確認最新文件與服務資格，不假設全國單一端點。TDX 目錄明列免審核提供資料，不意味所有端點免驗證、無帳號或可無限制存取。
- 正式 V1 回應：Status == SUCCESS 且 Result == null 是明確無待繳紀錄；Result 物件時核對 CarID/CarType、TotalCount、TotalAmount、Bills、Reminders；非 SUCCESS 或缺欄位不判定無欠費。Bills 各筆 PayAmount、BillNo、ParkingDate、PayLimitDate、BillStatus；Reminders 各筆 PayAmount、ReminderNo、ReminderLimitDate、ExtraCharge、Bills（明細，不再加總）、IsProsecuted。若資料有矛盾，保留待人工檢查，不以 0 取代缺值。
- 限每 IP 每秒 1 次，建議 2 秒逾時；暫時性錯誤可有限重試，不突破節流。
- 來源證據層級：catalog/listed (官方連結或目錄)；form_seen (本輪公開頁面已能見查詢欄位)；page_only (只見首頁/JS/繳費說明)；candidate (待官方佐證或整併範圍待查)；request_verified (本輪以使用者授權車牌成功查詢，且確認範圍)。不要持久化最後一級或個資。預檢記錄與查詢結果分開。
- 目前 JSON 的 initial_evidence 是 2027-01-01 公開資料盤點及無車牌 HTTP 探測，非實車牌測試。實際瀏覽器已核對 https://tdx.transportdata.tw/api-service-thirdParty/parkingFee 的21個端點（19 HTTPS、2 HTTP；未列連江）。HTTP 端點禁止提交車牌；臺東 TDX 仍列舊委外網域，須先與主管機關核對現行資料，不可逕自提交。地方來源合併/舊單是否遷移尚待確認；所有縣市仍是必查範圍。
