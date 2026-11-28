from pathlib import Path

from fastapi.testclient import TestClient

from print_check.iface.web import app

SAMPLE = Path(__file__).resolve().parents[1] / "static" / "samples" / "print-sample.pdf"
FORM = {"trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": "1"}


def test_landing_and_workbench():
    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert "Print Check" in home.text
    assert "真实样例的结果" in home.text
    assert "2 页通过" in home.text
    assert client.get("/app").status_code == 200
    assert "印前检查台" in client.get("/app").text


def test_upload_real_pdf_and_navigate_detail():
    client = TestClient(app)
    with SAMPLE.open("rb") as fh:
        response = client.post("/app/run", data=FORM,
                               files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                               follow_redirects=False)
    assert response.status_code == 303
    url = response.headers["location"]
    detail = client.get(url)
    assert detail.status_code == 200
    assert "3 页有问题" in detail.text
    assert "第 3 页：成品尺寸" in detail.text
    assert "font-table" in detail.text
    assert client.get(url + ".csv").status_code == 200
    assert "trim_w_mm" in client.get(url + ".csv").text
    assert "第 2 页" in client.get(url + ".csv").text
    assert client.get(url + ".md").status_code == 200
    source = client.get(url + "/source.pdf")
    assert source.status_code == 200
    assert source.content[:4] == b"%PDF"


def test_no_file_is_explained():
    client = TestClient(app)
    response = client.post("/app/run", data=FORM)
    assert response.status_code == 400
    assert "请上传 PDF" in response.text
    assert "alert" in response.text


def test_non_pdf_upload_is_rejected():
    client = TestClient(app)
    response = client.post("/app/run", data=FORM,
                           files={"pdf": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400
    assert "只接受 .pdf" in response.text


def test_profile_error_keeps_form():
    client = TestClient(app)
    with SAMPLE.open("rb") as fh:
        response = client.post("/app/run", data={**FORM, "trim_w": "0"},
                               files={"pdf": ("print-sample.pdf", fh, "application/pdf")})
    assert response.status_code == 400
    assert "成品宽必须大于 0" in response.text


def test_settings_and_assistant_pages():
    client = TestClient(app)
    assert client.get("/app/me").status_code == 200
    assert client.get("/app/settings").status_code == 200
    assert client.get("/app/settings/ai").status_code == 200
    assert client.get("/app/assistant").status_code == 200
