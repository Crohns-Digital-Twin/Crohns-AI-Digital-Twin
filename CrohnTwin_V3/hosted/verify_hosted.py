"""Exercise the hosted viewer on two loopback origins using synthetic data only."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets
import socket
import sys
import threading
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
import uvicorn

import service
from test_service import fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unified"))
from assemble import build


@contextmanager
def loopback(api):
    """Never use the deployed endpoint or change production CORS settings."""
    class Viewer(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/":
                self.send_response(204)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Viewer) as http, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        frontend = f"http://127.0.0.1:{http.server_port}"
        backend = f"http://127.0.0.1:{sock.getsockname()[1]}"
        text, count = re.subn(r"const STUDY_ORIGIN='[^']*';",
                              f"const STUDY_ORIGIN='{backend}';", build())
        assert count == 1
        html = text.encode()
        origin = frontend.encode()
        cors = [(k, origin if k == b"access-control-allow-origin" else v)
                for k, v in service.CORS]
        server = uvicorn.Server(uvicorn.Config(api, lifespan="off", access_log=False,
                                               log_level="error"))
        web = threading.Thread(target=http.serve_forever, daemon=True)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        with patch.multiple(service, ORIGIN=origin, CORS=cors):
            web.start()
            worker.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started:
                    if not worker.is_alive() or time.monotonic() >= deadline:
                        raise RuntimeError("Loopback API did not start")
                    time.sleep(0.02)
                yield frontend + "/", backend + "/"
            finally:
                server.should_exit = True
                http.shutdown()
                web.join(5)
                worker.join(5)


def check_case(page, expected):
    expect(page.locator("#root")).to_have_attribute("data-ready", "yes")
    expect(page.locator("#caseName")).to_have_text(expected["id"])
    expect(page.locator("#patient")).to_have_value(expected["id"])
    # Check the actual displayed labels, the SVG marker and both WebGL view states.
    page.evaluate("""row => {
      const el = id => document.getElementById(id);
      if (!el('gut').querySelector('canvas') || el('gl').hidden) throw Error('WebGL unavailable');
      for (const model of ['clinical','mixed']) {
        el(model).click();
        for (const path of ['forecast','updated']) {
          el(path).click();
          row.models[model][path].forEach((score,i) => {
            document.querySelector('[data-step="'+i+'"]').click();
            const value = score.toFixed(4);
            const marker = el('chart').querySelector('[data-visit="'+i+'"]');
            if (el('align').textContent !== 'All three views agree' ||
                marker.dataset.score !== value ||
                ['score','gutValue','ringValue'].some(key=>el(key).textContent !== value) ||
                ['gut','gl'].some(key=>el(key).dataset.score !== value ||
                                      el(key).dataset.month !== String(i*6))) {
              throw Error('View mismatch in '+model+' '+path+' visit '+i);
            }
          });
        }
      }
    }""", expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Optional browser executable")
    args = parser.parse_args()
    sealed, code = fixture()
    api = service.Service(sealed)
    with loopback(api) as (front, back), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, headless=True,
                                     args=["--enable-webgl", "--use-gl=angle",
                                           "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1366, "height": 845}, service_workers="block")
        errors = []
        page.set_default_timeout(30000)
        expect.set_options(timeout=20000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", lambda route: route.continue_()
                   if route.request.url.startswith((front, back)) else route.abort())
        page.goto(front)
        expect(page.locator("#patient option")).to_have_count(4)
        page.locator("#privateBtn").click()
        page.locator("#accessCode").fill(secrets.token_urlsafe(32))
        page.locator("#accessSubmit").click()
        expect(page.locator("#accessStatus")).to_contain_text("Access denied")
        assert not api.sessions
        page.locator("#accessCode").fill(code)
        page.locator("#accessSubmit").click()
        expect(page.locator("#patient option")).to_have_count(196)
        expect(page.locator("#accessCode")).to_have_value("")
        expect(page.locator("#mode")).to_have_text("Private · live V3")
        expect(page.locator("#root")).to_have_attribute("data-ready", "yes")
        assert page.url == front
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        session, = api.sessions.values()
        for case in ("P1", "P196"):
            page.locator("#patient").select_option(value=case)
            check_case(page, session.model.case(case))

        # Simulate one transient service failure, then exercise Run model again.
        with patch.object(api, "dispatch", return_value=(503, {})):
            page.locator("#run").click()
            expect(page.locator("#root")).to_have_attribute("data-ready", "error")
            expect(page.locator("#work")).to_be_hidden()
        calls = len(session.calls)
        page.locator("#run").click()
        check_case(page, session.model.case("P196"))
        assert len(session.calls) == calls + 1
        for width in (1024, 390, 320):
            page.set_viewport_size({"width": width, "height": 820})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # A sleeping container can wake up without its previous in-memory sessions.
        page.set_viewport_size({"width": 1366, "height": 845})
        api.sessions.clear()
        page.locator("#run").click()
        expect(page.locator("#access")).to_be_visible()
        expect(page.locator("#accessStatus")).to_contain_text("Your session ended")
        expect(page.locator("#patient option")).to_have_count(4)
        expect(page.locator("#accessCode")).to_have_value("")
        page.locator("#accessCode").fill(code)
        page.locator("#accessSubmit").click()
        expect(page.locator("#patient option")).to_have_count(196)
        expect(page.locator("#root")).to_have_attribute("data-ready", "yes")
        assert page.url == front
        page.locator("#logout").click()
        expect(page.locator("#patient option")).to_have_count(4)
        expect(page.locator("#mode")).to_have_text("Synthetic demo")
        assert not errors, errors[:1]
        browser.close()
    print("PASS synthetic hosted study in Chromium. 196 choices, 40 synchronized states, "
          "wrong code, retry, mobile widths, session recovery and sign-out.")


if __name__ == "__main__":
    main()
