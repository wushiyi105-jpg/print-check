"""CLI 入口：python -m print_check web / demo。"""
import json

import typer
import uvicorn

from print_check.adapters.db import init_db
from print_check.app.service import sample_result

app = typer.Typer(help="Print Check：PDF 印前页框与字体嵌入检查")


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000) -> None:
    """启动 Web 工作台。"""
    init_db()
    uvicorn.run("print_check.iface.web:app", host=host, port=port, reload=False)


@app.command()
def demo(json_out: bool = False) -> None:
    """用内置 PDF 样例跑一次，输出结果。"""
    result = sample_result()
    if json_out:
        typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
        return
    typer.echo(result["summary"])
    for section in result["sections"]:
        typer.echo(f"\n## {section['heading']}")
        if section.get("type") == "table":
            for row in section["rows"]:
                typer.echo(" | ".join(str(v) for v in row))
        elif section.get("type") == "list":
            for item in section["items"]:
                typer.echo(f"- {item}")


if __name__ == "__main__":
    app()
