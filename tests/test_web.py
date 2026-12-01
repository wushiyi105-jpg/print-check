import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from print_check.adapters.db import store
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
    assert 'class="page-stage"' in detail.text
    assert "issue-jump" in detail.text
    record_id = url.rsplit("/", 1)[-1]
    preview = client.get(f"/previews/{record_id}/page-1.png")
    assert preview.status_code == 200
    assert preview.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get(f"/previews/{record_id}/page-99.png").status_code == 404
    assert client.get(url + ".csv").status_code == 200
    assert "trim_w_mm" in client.get(url + ".csv").text
    assert "第 2 页" in client.get(url + ".csv").text
    assert client.get(url + ".md").status_code == 200
    source = client.get(url + "/source.pdf")
    assert source.status_code == 200
    assert source.content[:4] == b"%PDF"


def test_same_request_id_retry_reuses_record_and_artifacts():
    client = TestClient(app)
    token = secrets.token_hex(16)
    before = len(store.list("print-check", 100))
    with SAMPLE.open("rb") as fh:
        first = client.post("/app/run", data={**FORM, "request_id": token},
                            files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                            follow_redirects=False)
    assert first.status_code == 303
    first_url = first.headers["location"]
    # 模拟第一次已落库但响应丢失：同一页面带着同一 token 再提交。
    with SAMPLE.open("rb") as fh:
        retry = client.post("/app/run", data={**FORM, "request_id": token},
                            files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                            follow_redirects=False)
    assert retry.status_code == 303
    assert retry.headers["location"] == first_url + "?reused=1"
    record_id = first_url.rsplit("/", 1)[-1]
    detail = client.get(retry.headers["location"])
    assert detail.status_code == 200
    assert "没有新增重复记录" in detail.text
    assert client.get(f"/previews/{record_id}/page-1.png").status_code == 200
    assert len(store.list("print-check", 100)) == before + 1


def test_new_request_id_creates_second_record():
    client = TestClient(app)
    before = len(store.list("print-check", 100))
    ids = []
    for _ in range(2):
        token = secrets.token_hex(16)
        with SAMPLE.open("rb") as fh:
            response = client.post("/app/run", data={**FORM, "request_id": token},
                                   files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                                   follow_redirects=False)
        assert response.status_code == 303
        ids.append(response.headers["location"])
    assert ids[0] != ids[1]
    assert len(store.list("print-check", 100)) == before + 2


def test_reused_request_id_with_different_file_is_rejected():
    client = TestClient(app)
    token = secrets.token_hex(16)
    with SAMPLE.open("rb") as fh:
        first = client.post("/app/run", data={**FORM, "request_id": token},
                            files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                            follow_redirects=False)
    assert first.status_code == 303
    with SAMPLE.open("rb") as fh:
        conflict = client.post("/app/run", data={**FORM, "trim_w": "297", "request_id": token},
                               files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                               follow_redirects=False)
    assert conflict.status_code == 409
    assert "已经用于另一份文件或规格" in conflict.text
    assert client.get(first.headers["location"]).status_code == 200


def test_new_spec_keeps_old_record():
    client = TestClient(app)
    with SAMPLE.open("rb") as fh:
        old = client.post("/app/run", data=FORM,
                          files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                          follow_redirects=False)
    assert old.status_code == 303
    old_url = old.headers["location"]
    new_form = {"trim_w": "297", "trim_h": "210", "bleed": "3", "font_required": "1"}
    with SAMPLE.open("rb") as fh:
        new = client.post("/app/run", data=new_form,
                          files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
                          follow_redirects=False)
    assert new.status_code == 303
    new_url = new.headers["location"]
    old_detail = client.get(old_url)
    new_detail = client.get(new_url)
    assert "210.0×297.0" in old_detail.text
    assert "297.0×210.0" in new_detail.text
    assert old_url != new_url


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
