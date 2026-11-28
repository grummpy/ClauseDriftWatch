import json
import threading
import urllib.request

from clausedriftwatch.server import build_app
from clausedriftwatch.webcore import make_server


def _post(port, path, payload):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read()


def test_compare_and_report_endpoints():
    httpd = make_server(build_app(), 0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/samples?set=sample", timeout=5) as r:
            versions = json.loads(r.read())["versions"]
        status, body = _post(port, "/api/compare", {"versions": versions})
        res = json.loads(body)
        assert status == 200 and res["steps"][0]["summary"]["by_severity"]["high"] >= 4
        status, body = _post(port, "/api/report", {"versions": versions})
        assert status == 200 and b"Clause Drift Watch report" in body
        try:
            _post(port, "/api/compare", {"versions": versions[:1]})
            raise AssertionError("expected 400")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
