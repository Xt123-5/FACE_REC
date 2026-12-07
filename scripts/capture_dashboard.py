"""只重截统计看板，避免为了刷新图表再写入一条识别记录。"""

import time

from capture_screenshots import CDP, find_page

cdp = CDP(find_page())
cdp.call("Page.enable")
cdp.call("Runtime.enable")
cdp.call("Network.enable")
cdp.call("Network.setCacheDisabled", {"cacheDisabled": True})
cdp.call("Emulation.setDeviceMetricsOverride", {
    "width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False,
})

cdp.navigate("http://127.0.0.1:8000/dashboard/", wait=1.0)
if "/login/" in cdp.eval("location.pathname", await_promise=False):
    cdp.eval("""
        document.querySelector('input[name=username]').value = 'demo';
        document.querySelector('input[name=password]').value = 'demo123456';
        document.querySelector('form').submit();
    """, await_promise=False)
    time.sleep(2.0)
    cdp.navigate("http://127.0.0.1:8000/dashboard/", wait=1.0)

time.sleep(2.5)
print("图表数量：", cdp.eval("document.querySelectorAll('canvas').length", await_promise=False))
cdp.shot("05_dashboard.png")
print("完成")
