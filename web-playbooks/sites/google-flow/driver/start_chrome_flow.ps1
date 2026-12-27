# Mở Chrome (hồ sơ riêng cho Flow) ở trạng thái THU NHỎ (thanh tác vụ) để Playwright điều khiển mà không nhảy lên màn hình.
# Người dùng muốn xem: bấm biểu tượng Chrome ở thanh tác vụ (cửa sổ đặt sẵn trên màn hình).
# Dùng:  powershell -File start_chrome_flow.ps1 [-Profile C:\Users\<user>\.flow-profiles\acc1] [-Port 9333] [-Visible]
# -Visible: mở cửa sổ BÌNH THƯỜNG (đăng nhập Google tay lần đầu / gỡ lỗi).
param(
  [string]$Profile = "$env:USERPROFILE\.flow-profiles\acc1",
  [int]$Port = 9333,
  [switch]$Visible
)
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$args = @(
  "--remote-debugging-port=$Port", "--user-data-dir=$Profile", "--no-first-run",
  $(if ($Visible) { "--window-position=100,40" } else { "--window-position=-2400,40" }), "--window-size=1300,900",
  "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-background-timer-throttling",
  "--disable-features=CalculateNativeWinOcclusion",
  "--mute-audio",   # 17/11/2026 Trung: phien Playwright KHONG duoc phat tieng tren may anh

  "https://flow.google.com/"
)
# 30/11/2026 Trung: cua so tu dong KHONG duoc che man hinh, nhung bam bieu tuong Chrome la xem duoc:
# mo ngoai man hinh, roi an_cua_so.py dua ve duoi cung, khong lay tieu diem (khong thu nho).
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();'
$truoc = [W.U]::GetForegroundWindow().ToInt64()
$style = "Normal"
Start-Process -FilePath $chrome -ArgumentList $args -WindowStyle $style
Start-Sleep -Seconds 8
try { "Chrome san sang: " + (Invoke-RestMethod "http://127.0.0.1:$Port/json/version").Browser } catch { "CDP chua san sang: $_" }
if (-not $Visible) { python -X utf8 (Join-Path $PSScriptRoot "an_cua_so.py") $Port $truoc }
# Đóng sạch khi xong (KHÔNG dùng taskkill): Python: Flow().browser.new_browser_cdp_session().send("Browser.close")
