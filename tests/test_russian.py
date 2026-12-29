"""Check the live backend catalog, actual project files and display output."""
import json
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest
from pydantic import TypeAdapter

from opendgus.codegen.samples import SAMPLES
from opendgus.compiler import check_elements, compile_project
from opendgus.emulator.engine import Device
from opendgus.model import Element, Project
from opendgus.server import create_app
from opendgus.templates import TEMPLATES
from opendgus.templates._localize import localize_design
from opendgus.tools import core

LOCALES = Path(__file__).resolve().parents[1] / "app/src/locales"
RU = json.loads((LOCALES / "ru.json").read_text(encoding="utf8"))
CAT = json.loads((LOCALES / "catalog/ru.json").read_text(encoding="utf8"))
CYRILLIC = re.compile("[А-Яа-яЁё]")
TECHNICAL = {"BIG5", "GB2312", "GBK", "ICL + WAE", "SJIS", "UNICODE", "float32", "float64",
             "int16", "int32", "int64", "uint16", "uint32", "%"}


def check_message(source):
    if source and source not in TECHNICAL:
        message = CAT["messages"][source]
        assert CYRILLIC.search(message) or (source, message) == ("0.5deg", "0,5°"), source


def test_expert_control_catalog():
    hidden = {"x", "y", "x1", "y1", "x2", "y2", "page", "vp"}  # RAW_HIDDEN in schemaForm.ts
    specs = core.list_dgus_controls()
    assert {d["type"][4:] for d in specs} == set(CAT["controls"])
    for d in specs:
        translated = CAT["controls"][d["type"][4:]]
        assert CYRILLIC.search(translated["title"]) and CYRILLIC.search(translated["desc"])
        assert CYRILLIC.search(CAT["categories"][d["category"]])
        assert CYRILLIC.search(CAT["kinds"][d["kind"]])
        for key, field in core.get_widget_schema(d["type"])["properties"].items():
            if key in hidden:
                continue
            assert CYRILLIC.search(CAT["fields"][key]), key
            if not field.get("description"):
                assert CYRILLIC.search(CAT["hints"][key]), key
            check_message(field.get("description"))
            check_message(field.get("unit"))
            for option in field.get("enumNames", []):
                check_message(option)


def test_widget_and_sample_catalog(monkeypatch, tmp_path):
    def walk(schema):
        if isinstance(schema, dict):
            check_message(schema.get("description"))
            for key in schema.get("properties", {}):
                if key not in {"id", "type", "x", "y", "w", "h", "visible", "points"}:
                    assert key in RU["fieldNames"], key
            for value in schema.get("enumNames", schema.get("enum", [])):
                if value not in TECHNICAL:
                    assert value in RU["enum"], value
            for v in schema.values():
                walk(v)
        elif isinstance(schema, list):
            for v in schema:
                walk(v)

    walk(TypeAdapter(Element).json_schema())
    for widget in core.list_widgets():
        w = RU["widgets"][widget["type"]]
        assert CYRILLIC.search(w["title"]) and CYRILLIC.search(w["desc"])
        check_message(widget["runtime_input"])
        walk(core.get_widget_schema(widget["type"])["props"])
    for sample in core.list_controller_samples():
        check_message(sample["title"])
        check_message(sample["description"])
    monkeypatch.setattr(core, "SESSION", core.Session())
    core.create_project(str(tmp_path), language="ru")
    assert core.SESSION.load().pages[0].name == "Главная"
    assert core.SESSION.load().name == "Без названия"
    core.apply_template("home_control", language="ru")
    assert core.SESSION.load().pages[0].name == "Устройства"
    assert core.SESSION.load().name == "Без названия"
    for board in core.list_controller_boards():
        if board["id"] == "pc":
            check_message(board["title"])
        for line in board["wiring"]:
            check_message(line)


@pytest.mark.parametrize("width,height", [(800, 480), (272, 480)])
def test_new_russian_designs_preserve_bindings_and_fit(width, height):
    assert set(RU["templates"]) == set(TEMPLATES)
    designs = {k: t.build for k, t in TEMPLATES.items()} | {k: s.design for k, s in SAMPLES.items()}
    for key, create in designs.items():
        original = create(width, height)
        before = original.model_dump()
        translated = localize_design(original, "ru", key)
        assert CYRILLIC.search(translated.name), key
        assert original.model_dump() == before
        assert translated.allocate_vps() == original.allocate_vps()
        for var in translated.variables:
            assert not var.doc or CYRILLIC.search(var.doc), (key, var.doc)
        for old, new in zip(original.pages, translated.pages, strict=True):
            assert not new.name or CYRILLIC.search(new.name), (key, new.name)
            warnings = []
            check_elements(translated, new, None, warnings)
            assert not warnings, (key, warnings)
            for a, b in zip(old.controls, new.controls, strict=True):
                assert (a.id, a.type, a.var, a.props.get("action")) == (b.id, b.type, b.var, b.props.get("action"))


def test_russian_project_preview_and_unicode_output(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "SESSION", core.Session())
    client = TestClient(create_app("test"), headers={"X-OpenDGUS-Token": "test"})
    url = "/api/template/home_control.png?width=800&height=480"
    ru = client.get(url + "&language=ru")
    en = client.get(url)
    assert ru.status_code == en.status_code == 200
    assert ru.content.startswith(b"\x89PNG") and ru.content != en.content
    folder = tmp_path / "Дом и датчики"
    core.create_project(str(folder), "Home", template="status_dashboard", language="ru")
    project = Project.load(folder)
    assert project.name == "Home"  # A user-supplied name is never translated.
    message = next(v for v in project.variables if v.name == "message")
    assert message.init == "Готово"
    message.init = "Привет, Ёж!"
    message.length = 21
    result = compile_project(project, folder)
    assert result.ok, result.issues
    vp = result.vps["message"]
    raw = (result.out_dir / "22.bin").read_bytes()[2 * vp:2 * vp + 21]
    assert raw == "Привет, Ёж".encode("utf-16-be") + b"\0"
    dev = Device.from_folder(result.out_dir)
    assert dev._decode_text(dev._text_bytes(vp, 21), 5) == "Привет, Ёж"
