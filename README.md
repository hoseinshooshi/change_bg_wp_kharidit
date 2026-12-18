1.

   ```powershell
   git clone https://github.com/hoseinshooshi/change_bg_wp_kharidit.git
   ```

2.

   ```powershell
   cd change_bg_wp_kharidit
   ```

3.

   ```powershell
   py -3.11 -m venv .venv
   ```

4.

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   ```

5.

   ```powershell
   python -m pip install --upgrade pip
   ```

6.

   ```powershell
   pip install -r requirements.txt
   ```

7.

   ```powershell
   streamlit run app.py
   ```
