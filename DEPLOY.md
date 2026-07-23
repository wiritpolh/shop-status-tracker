# ขึ้นออนไลน์ด้วย Streamlit Community Cloud (แบบ A)

ทำตามลำดับนี้ทีละขั้น

---

## ขั้นที่ 1 — สมัคร / เตรียมบัญชี

1. สมัคร **GitHub** (ถ้ายังไม่มี): https://github.com/signup  
2. สมัคร / เข้า **Streamlit Community Cloud**: https://share.streamlit.io  
   - กด Login ด้วย GitHub  
   - อนุญาตให้ Streamlit เข้าถึง repo ของคุณ

---

## ขั้นที่ 2 — ติดตั้ง Git บน Windows

1. ดาวน์โหลด Git: https://git-scm.com/download/win  
2. ติดตั้งแบบ Next ไปเรื่อยๆ (ค่าเริ่มต้นพอ)  
3. ปิด PowerShell/CMD แล้วเปิดใหม่  
4. ทดสอบ:
   ```powershell
   git --version
   ```

---

## ขั้นที่ 3 — สร้าง repo บน GitHub

1. เข้า https://github.com/new  
2. ตั้งชื่อ เช่น `shop-status-tracker`  
3. เลือก **Public** (Streamlit Cloud ใช้ public ได้ง่ายสุด)  
   - ถ้าต้อง Private: ต้องเชื่อม GitHub กับ Streamlit ให้เข้า private repo ได้  
4. **อย่า**ติ๊ก Add README (เรามีโค้ดอยู่แล้ว)  
5. กด **Create repository**  
6. จด URL ไว้ เช่น  
   `https://github.com/YOUR_USERNAME/shop-status-tracker.git`

---

## ขั้นที่ 4 — อัปโหลดโค้ดขึ้น GitHub

เปิด PowerShell:

```powershell
cd "$env:USERPROFILE\OneDrive\Desktop\shop-status-tracker"

git init
git add app.py db.py parser.py reconcile.py team_sheet.py seed.py
git add requirements.txt README.md DEPLOY.md run.bat
git add .streamlit static .gitignore
git commit -m "Initial: Thaimart shop status tracker"

git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/shop-status-tracker.git
git push -u origin main
```

แทน `YOUR_USERNAME` ด้วยชื่อ GitHub ของคุณ  
ตอน push จะให้ login GitHub (browser / token)

**หมายเหตุ:** โฟลเดอร์ `data/` (ไฟล์ DB / cache) **ไม่ถูกอัป** — ปลอดภัยกว่า และบน cloud ต้องอัปโหลด snapshot ใหม่หลัง deploy

---

## ขั้นที่ 5 — Deploy บน Streamlit Cloud

1. เปิด https://share.streamlit.io  
2. กด **Create app** / **New app**  
3. เลือก:
   - **Repository:** `YOUR_USERNAME/shop-status-tracker`
   - **Branch:** `main`
   - **Main file path:** `app.py`
4. กด **Deploy**  
5. รอ 1–3 นาที จนขึ้น Running  
6. ได้ลิงก์ประมาณ:
   `https://shop-status-tracker-xxxxx.streamlit.app`

แชร์ลิงก์นี้ให้ทีมได้เลย

---

## ขั้นที่ 6 — ใช้หลังขึ้นออนไลน์

1. เปิดลิงก์ Streamlit  
2. ไปเมนู **อัปโหลด** → อัป CSV จากระบบ (หรือโหลดจากโฟลเดอร์ถ้า server เข้าถึงได้ — บน cloud มักใช้แต่อัปโหลด)  
3. เมนู **เทียบข้อมูลกับระบบ manual** → ดึง Google Sheet  
   - ชีตต้องแชร์เป็น **Anyone with the link (Viewer)**  
4. ข้อมูลอยู่บนเซิร์ฟเวอร์ cloud ชั่วคราว — ถ้า redeploy อาจต้องอัป CSV ใหม่

---

## อัปเดตเว็บหลังแก้โค้ด

ทุกครั้งที่แก้บนเครื่อง:

```powershell
cd "$env:USERPROFILE\OneDrive\Desktop\shop-status-tracker"
git add .
git commit -m "update feature"
git push
```

Streamlit Cloud จะ **deploy ใหม่เองอัตโนมัติ** ในไม่กี่นาที

---

## ถ้า deploy ไม่ผ่าน

| อาการ | แก้ |
|--------|-----|
| Module not found | เช็ค `requirements.txt` มี streamlit, pandas, plotly |
| App crash | ดู **Manage app → Logs** ใน Streamlit Cloud |
| ดึง Google Sheet ไม่ได้ | แชร์ชีตเป็น Anyone with link |
| โลโก้ไม่ขึ้น | ต้องมีโฟลเดอร์ `static/logo.png` ใน repo |

---

## สรุป checklist

- [ ] มีบัญชี GitHub  
- [ ] ติดตั้ง Git  
- [ ] สร้าง repo + `git push`  
- [ ] Login share.streamlit.io ด้วย GitHub  
- [ ] Create app → เลือก `app.py` → Deploy  
- [ ] เปิดลิงก์ได้  
- [ ] อัปโหลด CSV ครั้งแรกบน cloud  
- [ ] ทดสอบเทียบ manual + ชีตทีม  
