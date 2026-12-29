"""Localize a newly built example. Never run this on a loaded user project."""
from functools import lru_cache
import json

from ..model import Project, Text
from ..render.fonts import DATA, fit_text_size, load_font
from ._kit import num_w


@lru_cache(maxsize=1)
def _russian() -> dict:
    return json.loads((DATA / "locales" / "ru.json").read_text(encoding="utf8"))


def localize_design(project: Project, language: str, design: str) -> Project:
    if language != "ru":
        return project
    catalog = _russian()
    captions = catalog["captions"]
    overrides = catalog.get("designs", {}).get(design, {})

    def translate(value):
        return overrides.get(value, captions.get(value, value))

    # Template modules may reuse state lists between invocations.
    p = project.model_copy(deep=True)
    decimals = {v.name: v.decimals for v in p.variables}
    p.name = translate(p.name)
    p.description = catalog["descriptions"].get(design, p.description)
    for var in p.variables:
        var.doc = catalog["variables"].get(var.doc, var.doc)
        if var.type == "text" and var.init == "Ready":
            var.init = translate(var.init)
    for page in p.pages:
        page.name = translate(page.name)
        for element in page.elements:
            if isinstance(element, Text):
                label = translate(element.text)
                if label != element.text:
                    element.text = label
                    element.size = fit_text_size(label, element.w, element.size, element.font or p.theme.font, element.weight)
        for control in page.controls:
            props = control.props
            if control.type == "toggle":
                props.setdefault("on_text", "Вкл.")
                props.setdefault("off_text", "Выкл.")
            if control.type == "number" and props.get("unit"):
                unit = props["unit"]
                if translate(unit) != unit:
                    # Keep the space reserved for the digits in the original design.
                    size = props.get("unit_size") or max(10, control.h * 2 // 5)
                    width = load_font(p.theme.font, size).getlength(unit)
                    props["unit_size"] = fit_text_size(translate(unit), width, size, p.theme.font, "regular")
            if control.type == "live_text":
                props["encode_mode"] = 5
            for key in ("label", "sublabel", "on_text", "off_text", "unit", "value_suffix"):
                if key in props:
                    props[key] = translate(props[key])
            for state in props.get("states", []):
                if "label" in state:
                    state["label"] = translate(state["label"])
            if "options" in props:
                props["options"] = [translate(s) for s in props["options"]]
            if control.type == "number":
                # Digit artwork scales with height. A narrow portrait panel may
                # need shorter digits as well as a smaller unit caption.
                places = props.get("decimals")
                args = (props.get("int_digits", 3), decimals.get(control.var, 0) if places is None else places,
                        props.get("unit", ""), props.get("weight", "regular"), props.get("unit_size"))
                height = control.h
                while height > 6 and num_w(height, *args) > control.w + 2:
                    height -= 1
                control.y += (control.h - height) // 2
                control.h = height
            if control.type == "button" and props.get("label"):
                size = props.get("font_size") or max(12, min(control.h // 2, 36))
                props["font_size"] = fit_text_size(props["label"], control.w - 6, size, p.theme.font,
                                           "semibold", bool(props.get("icon")))
    return p
