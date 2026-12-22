"""模擬校務系統（只給整合測試用）：頁面結構照真實的 Login.aspx／SD0103／SC0106 做，
內容用 112 學年度轉學生（含抵免）的真實畫面資料，驗證碼接受任何輸入。"""
import io
import random
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NAV = ('<nav><div>logo</div><div><ul>'
       '<li><a href="#">學籍</a></li><li><a href="#">課程資訊</a></li>'
       '<li><a href="#">課程地圖</a></li><li><a href="#">成績資訊</a></li></ul></div></nav>'
       '<div style="display:none">'
       '<a href="/STU1/STU1/SD0101.aspx">SD0101</a><a href="/STU1/STU1/SD0103.aspx">SD0103</a><a href="/STU1/STU1/SC0106.aspx">SC0106</a></div>')

LOGIN = ('<html><body><form method="post" action="/STU1/Login.aspx"><div>a</div><div>b</div><div><div><font>'
         '<div>標題</div><label>帳號 User ID</label><label>密碼 Password</label><label>驗證碼 Verification code</label>'
         '<input type="text" name="u"><input type="password" name="p">'
         '<div><a href="#"><img src="/captcha.png" width="120" height="40"></a><input type="text" name="c"></div>'
         '<input type="submit" value="登入">'
         '</font></div></div></form></body></html>')


def _tr(cells, rowspan_first=None):
    out = []
    for i, c in enumerate(cells):
        attr = f' rowspan="{rowspan_first}"' if (i == 0 and rowspan_first) else ""
        out.append(f"<td{attr}>{c}</td>")
    return "<tr>" + "".join(out) + "</tr>"


def sd_html(rows):
    """rows：每列的 <tr>…</tr> 字串（已依真實排法：類別欄跨列合併，只有第一列有類別儲存格）。"""
    body = "".join(rows)
    head = '<div>A28042 資訊科技與管理學系四年乙班 A112280127 測試生 學習計畫適用學年度:112 《成績與課程計畫對照》</div>'
    thr = ('<table id="ContentPlaceHolder1_ContentPlaceHolder1_GridView3">'
           '<tr><th>系門檻</th><th>體適能門檻</th><th>中文門檻</th><th>英檢門檻</th></tr>'
           '<tr><td>通過</td><td>通過</td><td>通過</td><td>通過</td></tr></table>')
    return (f'<html><body>{NAV}{head}{thr}<table id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1">'
            f'<tr><th>表頭</th></tr>{body}</table></body></html>')


def sc_html(courses):
    body = "".join(_tr(["", t, code, name, "", crd, "", "", "", "", "", ""]) for t, code, name, crd in courses)
    return (f'<html><body>{NAV}<table id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1">'
            f'<tr><th>表頭</th></tr>{body}</table></body></html>')


def make_handler(sd_rows, sc_courses, state, hist_html=""):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8", headers=()):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/STU1/Login.aspx":
                self._send(200, LOGIN.replace("標題", state.get("message", "標題")))
            elif path == "/captcha.png":
                from PIL import Image, ImageDraw
                img = Image.new("RGB", (120, 40), "white")
                d = ImageDraw.Draw(img)
                d.text((20, 12), "".join(random.choice("0123456789") for _ in range(4)), fill="black")
                buf = io.BytesIO(); img.save(buf, "PNG")
                self._send(200, buf.getvalue(), "image/png")
            elif path == "/STU1/Main.aspx":
                self._send(200, f"<html><body>{NAV}<p>教務行政資訊系統 目前使用者： 模擬學生</p></body></html>")
            elif path == "/STU1/STU1/SD0101.aspx":
                self._send(200, hist_html or "<html><body>歷年成績</body></html>")
            elif path == "/STU1/STU1/SD0103.aspx":
                self._send(200, sd_html(sd_rows))
            elif path == "/STU1/STU1/SC0106.aspx":
                self._send(200, sc_html(sc_courses))
            else:
                self._send(404, "not found")

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); self.rfile.read(n)
            state["posts"] = state.get("posts", 0) + 1
            if state.get("bad_password"):
                state["message"] = "登入帳號或密碼錯誤！"
                self.send_response(302); self.send_header("Location", "/STU1/Login.aspx"); self.end_headers(); return
            if state.get("captcha_fails", 0) > 0:
                state["captcha_fails"] -= 1; state["message"] = "※驗證碼輸入錯誤，請重新輸入！ Verification code incorrect."
                self.send_response(302); self.send_header("Location", "/STU1/Login.aspx"); self.end_headers(); return
            state["message"] = "標題"
            self.send_response(302); self.send_header("Location", "/STU1/Main.aspx"); self.end_headers()
    return H


def start(sd_rows, sc_courses, port=0, hist_html=""):
    state = {}
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(sd_rows, sc_courses, state, hist_html))
    srv.state = state
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
