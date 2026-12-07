"""通过 Chrome DevTools Protocol 截取管理端与考生端页面。

- 管理端：统计看板、场次管理、考生管理、核验记录、监测记录
- 考生端：P001 登录后的核验监考页（canvas 伪造摄像头，真实调接口）

运行前需：runserver 已启动、Chrome 已带 --remote-debugging-port=9222 启动。
"""

import base64
import json
import os
import time
import urllib.request

import websocket

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(BASE, "screenshots")
PHOTO = os.path.join(BASE, "photos", "P001_2.jpg")


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=60)
        self.next_id = 0

    def call(self, method, params=None):
        self.next_id += 1
        message_id = self.next_id
        self.ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    def eval(self, expression, await_promise=True):
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "awaitPromise": await_promise,
            "returnByValue": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("text") or result["exceptionDetails"])
        return result.get("result", {}).get("value")

    def wait_ready(self, timeout=8):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.eval("document.readyState", await_promise=False) == "complete":
                    return
            except Exception:
                pass
            time.sleep(0.2)
        raise TimeoutError("页面未加载完成")

    def navigate(self, url, wait=1.0):
        self.call("Page.navigate", {"url": url})
        self.wait_ready()
        time.sleep(wait)

    def shot(self, name, full=False):
        """截当前视口；先置前，避免后台标签被节流导致抓图超时。"""
        try:
            self.call("Page.bringToFront")
        except Exception:
            pass
        data = self.call("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": full,
        })["data"]
        path = os.path.join(SHOTS, name)
        with open(path, "wb") as file_obj:
            file_obj.write(base64.b64decode(data))
        print(f"已保存 {path}")

    def login(self, username, password):
        self.call("Network.clearBrowserCookies")
        self.navigate("http://127.0.0.1:8000/login/", wait=1.0)
        self.eval(f"""
            document.querySelector('input[name=username]').value = '{username}';
            document.querySelector('input[name=password]').value = '{password}';
            document.querySelector('form').submit();
            'submitted'
        """, await_promise=False)
        time.sleep(2.2)
        return self.eval("location.pathname", await_promise=False)

    def stop_page(self, wait=0.3):
        """清掉页面上的监测定时器和摄像头轨道，再离开页面。"""
        try:
            self.eval("""
                (function () {
                  if (window.monitorTimer) { clearInterval(window.monitorTimer); }
                  if (window.stream) {
                    window.stream.getTracks().forEach(function (track) { track.stop(); });
                  }
                  return 'stopped';
                })()
            """, await_promise=False)
        except Exception:
            pass
        self.navigate("about:blank", wait=wait)


def find_page():
    with urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=10) as response:
        tabs = json.loads(response.read().decode("utf-8"))
    pages = [tab for tab in tabs if tab.get("type") == "page" and "127.0.0.1:8000" in tab.get("url", "")]
    if not pages:
        pages = [tab for tab in tabs if tab.get("type") == "page" and tab.get("url", "").startswith("http")]
    if not pages:
        raise RuntimeError("没有找到可用的 Chrome 标签页")
    return pages[0]["webSocketDebuggerUrl"]


FAKE_CAMERA = """
(function (dataUrl) {
  const img = new Image();
  img.src = dataUrl;
  const fakeCanvas = document.createElement('canvas');
  fakeCanvas.width = 640; fakeCanvas.height = 480;
  const ctx = fakeCanvas.getContext('2d');
  function draw() {
    if (!img.complete || !img.naturalWidth) return;
    const scale = Math.max(640 / img.width, 480 / img.height);
    const drawW = img.width * scale, drawH = img.height * scale;
    ctx.drawImage(img, (640 - drawW) / 2, (480 - drawH) / 2, drawW, drawH);
  }
  img.onload = function () { draw(); setInterval(draw, 150); };
  const fakeStream = fakeCanvas.captureStream(10);
  navigator.mediaDevices.getUserMedia = async function () { return fakeStream; };
  return 'getUserMedia-stubbed';
})(%s)
"""


def main():
    os.makedirs(SHOTS, exist_ok=True)
    cdp = CDP(find_page())
    cdp.call("Page.enable")
    cdp.call("Runtime.enable")
    cdp.call("Network.enable")
    cdp.call("Network.clearBrowserCookies")
    cdp.call("Emulation.setDeviceMetricsOverride", {
        "width": 1280, "height": 1000, "deviceScaleFactor": 1, "mobile": False,
    })

    print("1) 登录页")
    cdp.navigate("http://127.0.0.1:8000/login/", wait=1.2)
    cdp.shot("01_login.png")

    print("2) 考生端：P001 登录、核验、入座监测")
    landing = cdp.login("P001", "1")
    print("   落地页：", landing)
    time.sleep(1.0)

    with open(PHOTO, "rb") as file_obj:
        data_url = "data:image/jpeg;base64," + base64.b64encode(file_obj.read()).decode("ascii")
    cdp.eval(FAKE_CAMERA % repr(data_url), await_promise=False)
    cdp.eval("document.getElementById('btn-open').click(); 'opened'", await_promise=False)
    for _ in range(30):
        info = cdp.eval("({w: video.videoWidth, h: video.videoHeight})", await_promise=False)
        if info and info.get("w"):
            break
        time.sleep(0.3)
    print("   视频尺寸：", info)

    cdp.eval("document.getElementById('btn-verify').click(); 'clicked'", await_promise=False)
    time.sleep(4.0)
    print("   核验结果：", cdp.eval(
        "document.getElementById('result-box').innerText", await_promise=False).replace("\n", " | "))

    cdp.eval("document.getElementById('btn-monitor').click(); 'monitor'", await_promise=False)
    time.sleep(4.5)
    print("   监测状态：", cdp.eval(
        "document.getElementById('monitor-box').innerText", await_promise=False).replace("\n", " | "))
    cdp.shot("07_candidate_verify.png")
    cdp.stop_page()

    print("3) 管理员端：登录落地看板")
    landing = cdp.login("a", "a")
    print("   落地页：", landing)
    cdp.shot("02_admin_dashboard.png")

    print("4) 场次管理")
    cdp.navigate("http://127.0.0.1:8000/sessions/", wait=1.6)
    cdp.eval("""
        (function () {
          const buttons = Array.from(document.querySelectorAll('#session-list button'));
          const target = buttons.find(function (btn) { return btn.innerText.indexOf('科目一') >= 0; }) || buttons[0];
          if (target) target.click();
          return target ? target.innerText : 'none';
        })()
    """, await_promise=False)
    time.sleep(1.4)
    cdp.shot("03_sessions.png")

    print("5) 考生管理")
    cdp.navigate("http://127.0.0.1:8000/persons/", wait=1.5)
    cdp.shot("04_persons.png")

    print("6) 核验记录")
    cdp.navigate("http://127.0.0.1:8000/records/", wait=2.0)
    cdp.shot("05_records.png")

    print("7) 监测记录")
    cdp.eval("switchTab('monitor'); 'switched'", await_promise=False)
    time.sleep(1.6)
    cdp.shot("06_monitor_records.png")

    print("完成")


if __name__ == "__main__":
    main()
