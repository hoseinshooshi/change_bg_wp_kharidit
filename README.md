# Change BG — Kharidit IT

## نصب و اجرا در Windows

دستورهای زیر را به‌ترتیب در PowerShell اجرا کنید:

```powershell
git clone https://github.com/hoseinshooshi/change_bg_wp_kharidit.git
Set-Location change_bg_wp_kharidit
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```
