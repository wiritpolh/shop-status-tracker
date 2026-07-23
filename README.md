# Shop Request Status Tracker

เว็บแอปติดตามสถานะคำขอร้านค้า (Approved / Pending / Rejected / Requested)

- อัปโหลดไฟล์ CSV snapshot ตามวันที่
- อ่านวันที่จากชื่อไฟล์อัตโนมัติ เช่น `shop_requests2007_with_no.csv` = 20 ก.ค.
- ดูภาพรวมสถานะล่าสุด
- เปรียบเทียบระหว่างวัน (จำนวนเพิ่ม/ลด + เปลี่ยนสถานะรายร้าน)
- แนวโน้มตามเวลา + ย้อนดูประวัติ snapshot

## ติดตั้งและรัน

```powershell
cd "$env:USERPROFILE\OneDrive\Desktop\shop-status-tracker"
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

เบราว์เซอร์จะเปิดที่ `http://localhost:8501`

## โหลดไฟล์ครั้งแรกจากโฟลเดอร์

ในแอปไปที่เมนู **อัปโหลด → โหลดจากโฟลเดอร์**  
ค่าเริ่มต้นชี้ไปที่:

`C:\Users\wirit\OneDrive\Desktop\Shop request status`

หรือรัน seed:

```powershell
py seed.py
```

## รูปแบบไฟล์

CSV ต้องมีคอลัมน์อย่างน้อย: `id` (หรือ `shopId`), `status`

สถานะที่รองรับ:

- `DOCUMENT_REQUEST_STATUS_REQUESTED` → Requested
- `DOCUMENT_REQUEST_STATUS_PENDING` → Pending
- `DOCUMENT_REQUEST_STATUS_APPROVED` → Approved
- `DOCUMENT_REQUEST_STATUS_REJECTED` → Rejected

ชื่อไฟล์ที่แนะนำ: `shop_requestsDDMM_with_no.csv` (เช่น 2307 = 23 กรกฎาคม)
