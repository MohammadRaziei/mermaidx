"""Tests for the synchronous, mmdr-compatible API (mermaidx.render() / Diagram)."""

from __future__ import annotations

import pytest

import mermaidx

FLOWCHART = "flowchart LR\n    A[Start] --> B{OK?}\n    B -->|Yes| C[Done]"


def test_backends_includes_the_js_backends():
    # 'js:mermaid' and 'js:pele' are always available regardless of whether
    # mmdr happens to be installed in this environment.
    assert mermaidx.backends()[:2] == ["js:mermaid", "js:pele"]


def test_available_engines_v8_reflects_py_mini_racer_availability(monkeypatch):
    """https://github.com/MohammadRaziei/mermaidx/issues/28

    The availability of v8 used to be checked with `import mermaidx.engines.v8_engine`,
    but that module always imports fine -- it deliberately defers
    `from py_mini_racer import MiniRacer` to inside _build_context(), since
    that's meant to run in a multiprocessing child process. So 'v8' showed up
    even when mini-racer was never installed. The check has to import
    py_mini_racer itself.
    """
    import builtins
    import sys

    real_import = builtins.__import__

    def fake_import_missing(name, *args, **kwargs):
        if name == "py_mini_racer" or name.startswith("py_mini_racer."):
            raise ImportError("simulated: mini-racer not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "py_mini_racer", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import_missing)
    assert mermaidx.available_engines() == ["quickjs"]

    monkeypatch.setattr(builtins, "__import__", real_import)
    monkeypatch.setitem(sys.modules, "py_mini_racer", type(sys)("py_mini_racer"))
    assert mermaidx.available_engines() == ["quickjs", "v8"]


def test_engine_v8_without_mini_racer_raises_import_error_with_install_hint(monkeypatch):
    monkeypatch.setattr("mermaidx.diagram.available_engines", lambda: ["quickjs"])
    monkeypatch.setattr("mermaidx.diagram._engines", {})  # no v8 engine cached by an earlier test
    d = mermaidx.render(FLOWCHART, engine="v8")  # lazy: nothing is started yet
    with pytest.raises(ImportError, match=r"mermaidx\[v8engine\]"):
        d.svg()


def test_render_does_not_compute_anything_yet():
    """render() is now fully lazy: constructing a Diagram must not touch
    the engine at all -- not even to render SVG."""
    d = mermaidx.render(FLOWCHART)
    assert isinstance(d, mermaidx.Diagram)
    assert d._cache == {}  # nothing computed yet


def test_svg_computes_on_first_call():
    d = mermaidx.render(FLOWCHART)
    svg = d.svg()
    assert svg.startswith("<svg")
    assert "Start" in svg and "Done" in svg
    assert d._cache  # now populated


def test_svg_is_cached_not_recomputed():
    d = mermaidx.render(FLOWCHART)
    first = d.svg()
    assert d.svg() is first  # identical object, not just equal


def test_png_is_cached_per_arguments():
    d = mermaidx.render(FLOWCHART)
    a = d.png(width=300)
    b = d.png(width=300)
    c = d.png(width=400)
    assert a is b               # same args -> cache hit, same object
    assert a != c or a is not c  # different args -> separate cache entry


def test_png():
    d = mermaidx.render(FLOWCHART)
    png = d.png()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_png_with_background_and_width():
    """novasvg (like most SVG rasterizers) preserves aspect ratio when a
    single dimension is given -- it doesn't stretch to arbitrary w+h."""
    png = mermaidx.render(FLOWCHART).png(width=400, background="#ffffff")
    from mermaidx.png_decode import decode_png
    decoded = decode_png(png)
    assert decoded.width == 400


def test_raw():
    d = mermaidx.render(FLOWCHART)
    raw, w, h = d.raw()
    assert len(raw) == w * h * 4


def test_numpy():
    np = pytest.importorskip("numpy")
    d = mermaidx.render(FLOWCHART)
    arr = d.numpy()
    assert arr.dtype == np.uint8
    assert arr.ndim == 3 and arr.shape[2] == 4


def test_pdf_fully_supported_unlike_mmdr():
    """mmdr's own Diagram.pdf() raises NotImplementedError; ours works."""
    d = mermaidx.render(FLOWCHART)
    pdf = d.pdf()
    assert pdf[:5] == b"%PDF-"


# ── save() ────────────────────────────────────────────────────────────────

def test_save_all_formats(tmp_path):
    d = mermaidx.render(FLOWCHART)
    svg_path, png_path, pdf_path = tmp_path / "d.svg", tmp_path / "d.png", tmp_path / "d.pdf"
    d.save(str(svg_path))
    d.save(str(png_path))
    d.save(str(pdf_path))
    assert svg_path.read_text(encoding="utf-8").startswith("<svg")
    assert png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert pdf_path.read_bytes()[:5] == b"%PDF-"


def test_save_text_extension_is_not_a_format(tmp_path):
    """ASCII output was removed in 0.11.1, so .txt is no longer a known extension."""
    with pytest.raises(ValueError):
        mermaidx.render(FLOWCHART).save(str(tmp_path / "d.txt"))


def test_save_format_override_ignores_extension(tmp_path):
    """save(..., format=...) forces the format regardless of the file extension."""
    out = tmp_path / "d.whatever"
    mermaidx.render(FLOWCHART).save(str(out), format="svg")
    assert out.read_text(encoding="utf-8").startswith("<svg")


def test_save_format_override_png_with_odd_extension(tmp_path):
    out = tmp_path / "d.backup"
    mermaidx.render(FLOWCHART).save(str(out), format="png")
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_save_unknown_extension_raises(tmp_path):
    d = mermaidx.render(FLOWCHART)
    with pytest.raises(ValueError):
        d.save(str(tmp_path / "d.gif"))


def test_save_unknown_format_override_raises(tmp_path):
    d = mermaidx.render(FLOWCHART)
    with pytest.raises(ValueError):
        d.save(str(tmp_path / "d.svg"), format="gif")


# ── misc ──────────────────────────────────────────────────────────────────

def test_repr_svg_for_jupyter():
    d = mermaidx.render(FLOWCHART)
    assert d._repr_svg_() == d.svg()


def test_show_does_not_raise():
    pytest.importorskip("IPython")
    d = mermaidx.render(FLOWCHART)
    d.show()  # just needs to not raise; actual display is a no-op outside a kernel


def test_show_without_ipython_raises_clear_error(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "IPython", None)
    monkeypatch.setitem(sys.modules, "IPython.display", None)
    d = mermaidx.render(FLOWCHART)
    with pytest.raises(ImportError, match="pip install ipython"):
        d.show()


def test_show_is_backend_agnostic():
    """show()/_repr_svg_() live entirely on DiagramBase and just display
    self.svg() -- they don't care which backend produced it."""
    pytest.importorskip("IPython")
    d = mermaidx.render(FLOWCHART, backend="js:mermaid")
    d.show()  # exercises the same DiagramBase.show() a DiagramRust instance would use


def test_repr():
    d = mermaidx.render(FLOWCHART)
    assert "backend='js:mermaid'" in repr(d)


def test_render_invalid_mermaid_raises_on_svg_not_on_render():
    """render() itself is lazy and never touches the engine, so the error
    only surfaces once something (here, .svg()) actually needs the result."""
    d = mermaidx.render("this is not a valid mermaid diagram {{{")
    with pytest.raises(RuntimeError):
        d.svg()


def test_render_unknown_backend_without_mmdr_behaves_correctly():
    """If mmdr isn't installed, an mmdr-only backend must raise ImportError
    with install instructions. If mmdr *is* installed (e.g. a dev machine
    working on both packages), it should just work instead."""
    try:
        import mmdr  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError, match=r"mermaidx\[rust\]"):
            mermaidx.render(FLOWCHART, backend="rust:merman")
    else:
        d = mermaidx.render(FLOWCHART, backend="rust:merman")
        assert d.svg().startswith("<svg") or d.svg().strip().startswith("<?xml")


def test_mmdr_backend_gets_pdf_support_it_does_not_natively_have():
    """The whole point of DiagramBase: mmdr's own Diagram.pdf() raises
    NotImplementedError, but ours reuses our novasvg + PDF writer on top of
    mmdr's svg() -- so PDF export works for mmdr backends too."""
    pytest.importorskip("mmdr")
    d = mermaidx.render(FLOWCHART, backend="rust:merman")
    assert d.pdf()[:5] == b"%PDF-"


def test_render_unknown_backend_name_raises_value_error():
    pytest.importorskip("mmdr")
    with pytest.raises(ValueError):
        mermaidx.render(FLOWCHART, backend="rust:not-a-real-backend")
    with pytest.raises(ValueError, match="js:mermaid"):
        mermaidx.render(FLOWCHART, backend="js:not-a-real-library")


@pytest.mark.parametrize("old, new", [("quickjs", "js:mermaid"), ("v8", "engine='v8'"), ("merman", "rust:merman")])
def test_the_bare_backend_names_of_earlier_versions_are_rejected_with_the_new_name(old, new):
    with pytest.raises(ValueError, match="<kind>:<name>") as exc:
        mermaidx.render(FLOWCHART, backend=old)
    assert new in str(exc.value)


def test_render_js_mermaid_backend_explicit():
    d = mermaidx.render(FLOWCHART, backend="js:mermaid")
    assert isinstance(d, mermaidx.Diagram)
    assert (d.backend, d.engine) == ("js:mermaid", "quickjs")


def test_engine_is_none_unless_set_and_means_quickjs_for_js_backends():
    assert mermaidx.render(FLOWCHART).engine == "quickjs"
    assert mermaidx.render(FLOWCHART, backend="js:pele").engine == "quickjs"
    assert mermaidx.render(FLOWCHART, backend="js:pele", engine="v8").engine == "v8"


def test_unknown_engine_raises_value_error():
    with pytest.raises(ValueError, match="engine"):
        mermaidx.render(FLOWCHART, engine="spidermonkey")


def test_a_rust_backend_takes_no_engine():
    with pytest.raises(ValueError, match="rust:"):
        mermaidx.render(FLOWCHART, backend="rust:merman", engine="quickjs")


# ── js:pele ───────────────────────────────────────────────────────────────

def test_pele_renders_svg_and_png():
    d = mermaidx.render(FLOWCHART, backend="js:pele")
    assert isinstance(d, mermaidx.Diagram)
    assert 'class="pele' in d.svg()
    assert d.png()[:8] == b"\x89PNG\r\n\x1a\n"


def test_pele_png_is_painted_not_black():
    """pele colors everything with nested CSS variables, which novasvg only resolves from 0.11.4 on; before
    that every shape came out solid black."""
    r, g, b, a = mermaidx.render("flowchart LR\n A[Start]", backend="js:pele").numpy()[10, 10]
    assert not (r < 40 and g < 40 and b < 40 and a > 0)


def test_pele_css_is_added_as_a_style_and_reaches_the_png():
    plain = mermaidx.render(FLOWCHART, backend="js:pele")
    dark = mermaidx.render(FLOWCHART, backend="js:pele", css="svg{--pele-surface:#202020}")
    assert "<style>svg{--pele-surface:#202020}</style>" in dark.svg()
    assert dark.png() != plain.png()


def test_pele_has_no_mermaid_themes():
    with pytest.raises(ValueError, match="css"):
        mermaidx.render(FLOWCHART, backend="js:pele", theme="dark")
    mermaidx.render(FLOWCHART, backend="js:pele", theme="default")  # the CLI's default: allowed


def test_pele_invalid_source_raises_on_svg():
    with pytest.raises(RuntimeError, match="Pele"):
        mermaidx.render("this is not a valid diagram {{{", backend="js:pele").svg()


@pytest.mark.skipif("v8" not in mermaidx.available_engines(), reason="needs the optional mini-racer package")
def test_pele_runs_on_v8_too():
    assert mermaidx.render(FLOWCHART, backend="js:pele", engine="v8").svg() == \
        mermaidx.render(FLOWCHART, backend="js:pele").svg()


def test_svg_to_png_standalone_utility():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">' \
          '<rect width="40" height="40" fill="blue"/></svg>'
    png = mermaidx.svg_to_png(svg)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_svg_to_raw_standalone_utility():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">' \
          '<rect width="40" height="40" fill="blue"/></svg>'
    raw, w, h = mermaidx.svg_to_raw(svg)
    assert (w, h) == (40, 40)
    assert len(raw) == 40 * 40 * 4


def test_gantt_diagram_renders():
    """Regression: mermaid's gantt renderer read `.parentElement.offsetWidth`
    off the rendered container, but the DOM shim's Node class had no
    parentElement getter at all, so this raised
    'cannot read property offsetWidth of undefined' (issue #13)."""
    svg = mermaidx.render(
        "gantt\n"
        "    section Section\n"
        "    Completed :done, des1, 2014-01-06, 2014-01-08\n"
        "    Active    :active, des2, 2014-01-07, 3d\n"
    ).svg()
    assert svg.startswith("<svg")
    assert 'aria-roledescription="gantt"' in svg


def test_sequence_width_gives_a_self_loop_label_room():
    """#57: keep the closing bracket on the same line as the loop label."""
    source = """sequenceDiagram
        Client->>Service: Submit
        loop enrolmentCheck
            Service->>Service: Check previous results
        end
    """
    svg = mermaidx.render(source, config={"sequence": {"width": 220}}).svg()
    assert "[enrolmentCheck]" in svg


@pytest.mark.parametrize("width, placement", [(800, "taskTextOutsideRight"), (1000, "taskText")])
def test_gantt_layout_width_changes_task_label_placement(width, placement):
    """#58: changing the layout width can move a label into its bar."""
    from xml.etree import ElementTree

    source = """gantt
        dateFormat YYYY-MM-DD
        section Work
        Completed task :done, one, 2026-01-06, 2026-01-08
        Next task :two, 2026-01-09, 2026-01-23
    """
    svg = mermaidx.render(source, config={"gantt": {"useWidth": width}}).svg()
    root = ElementTree.fromstring(svg)
    task = next(el for el in root.iter() if (el.text or "").strip() == "Completed task")
    assert placement in task.attrib["class"].split()


def test_pie_diagram_renders():
    """Regression: mermaid's default-config cloning calls the real
    structuredClone(), which QuickJS doesn't provide at all, so this raised
    'ReferenceError: structuredClone is not defined' (issue #15)."""
    svg = mermaidx.render('pie\n"Dogs" : 386\n"Cats" : 85.9\n"Rats" : 15\n').svg()
    assert svg.startswith("<svg")
    assert 'aria-roledescription="pie"' in svg


def test_c4_diagram_renders():
    """Regression: mermaid's C4 layout reads `screen.availWidth` to decide
    when to wrap elements onto a new row, but there's no `screen` global in
    QuickJS at all, so this raised 'ReferenceError: screen is not defined'
    (issue #15)."""
    svg = mermaidx.render(
        "C4Context\n"
        'title System Context diagram\n'
        'Person(customerA, "Customer A", "A bank customer.")\n'
        'System(SystemAA, "Banking System", "Lets customers view accounts.")\n'
        'Rel(customerA, SystemAA, "Uses")\n'
    ).svg()
    assert svg.startswith("<svg")


def test_multiline_html_label_flowchart_renders():
    """Regression: multi-line node labels containing embedded HTML (e.g.
    <code>...</code>) go through mermaid's grapheme-splitting helper, which
    feature-detects `Intl.Segmenter` -- but QuickJS has no `Intl` global at
    all (not even as an empty object), so reading `Intl.Segmenter` itself
    raised 'ReferenceError: Intl is not defined' before the fallback ever
    ran (issue #16)."""
    svg = mermaidx.render(
        'flowchart\n'
        '    a["line one\\n<code>line two</code>"]\n'
        '    b["<code>x = 1;</code>"]\n'
        '    a --> b\n'
    ).svg()
    assert svg.startswith("<svg")


def _first_node_box_height(svg: str) -> float:
    import re
    return float(re.findall(r'label-container[^>]*height="([0-9.]+)"', svg)[0])


def test_multiline_node_label_grows_box_height():
    """A node label with <br> line breaks must produce a taller box than a
    single-line label. Regression: the headless bbox shim measured the whole
    <text> as one line, so multi-line boxes stayed single-line height and
    lines after the first overflowed the box border (issue #8)."""
    h1 = _first_node_box_height(
        mermaidx.render("stateDiagram-v2\n s1: One line\n [*] --> s1").svg())
    h2 = _first_node_box_height(
        mermaidx.render("stateDiagram-v2\n s1: Line one<br>line two\n [*] --> s1").svg())
    h3 = _first_node_box_height(
        mermaidx.render("stateDiagram-v2\n s1: a<br>b<br>c\n [*] --> s1").svg())
    assert h2 > h1, "2-line box should be taller than 1-line"
    assert h3 > h2, "3-line box should be taller than 2-line"
    # Each extra line adds roughly one line-step (dy=1.1em) — evenly spaced.
    assert (h2 - h1) == pytest.approx(h3 - h2, rel=0.2)


TREEMAP = (
    'treemap-beta\n'
    '    "Section 1"\n'
    '        "Leaf 1.1": 12\n'
    '        "Section 1.2"\n'
    '        "Leaf 1.2.1": 12\n'
    '    "Section 2"\n'
    '        "Leaf 2.1": 20\n'
    '        "Leaf 2.2": 25\n'
)

VENN = (
    'venn-beta\n'
    '  title "Team overlap"\n'
    '  set Frontend\n'
    '  set Backend\n'
    '  union Frontend,Backend["APIs"]\n'
)


def test_treemap_renders_without_error():
    """Regression for issue #19: element.ownerDocument.defaultView was
    missing from the DOM shim, so d3's cross-window getComputedStyle
    helper (`e.ownerDocument.defaultView.getComputedStyle(...)`) crashed
    with "cannot read property 'getComputedStyle' of undefined"."""
    svg = mermaidx.render(TREEMAP).svg()
    assert svg.startswith("<svg")
    for label in ("Section 1", "Section 2", "Leaf 1.1", "Leaf 2.2"):
        assert label in svg


def test_treemap_rasterizes_without_duplicate_style_attribute():
    """Regression: once #19 was fixed, the treemap label styling combined
    an attribute set via setAttribute('style', ...) with one set via the
    live el.style API, and the (old) serializer emitted two separate
    style="..." attributes on the same element -- invalid SVG/XML that
    novasvg rejected with "attribute 'style' ... already defined"."""
    png = mermaidx.render(TREEMAP).png()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_venn_renders_without_error():
    """Regression for issue #21: mermaid's venn diagram calls the modern
    Element.append() (distinct from appendChild(), accepts multiple args
    and bare strings) while wrapping set labels, which the DOM shim's Node
    class never implemented, crashing with "TypeError: not a function"."""
    svg = mermaidx.render(VENN).svg()
    assert svg.startswith("<svg")
    for label in ("Frontend", "Backend", "APIs"):
        assert label in svg


def test_venn_rasterizes():
    png = mermaidx.render(VENN).png()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_multiline_edge_label_is_centered_on_its_background():
    """Regression for issue #17: a multi-line edge label (e.g. "Two
    line<br/>edge comment") rendered with its text baseline well outside
    its own background rectangle instead of centered inside it.

    Default path (htmlLabels/textPlacement="fo", mermaid's own default --
    see engines/quickjs_engine.py's base_config): the label is now always
    a <foreignObject>, centered by translating its own <g class="label">
    by exactly (-width/2, -height/2) of that foreignObject's own
    (width, height) -- both come from the same
    mermaidx.font_metrics.Font.foreign_object_metrics() call (see
    dom_shim.js's getBoundingClientRect()), so there's no separate
    tspan-position bookkeeping left to disagree with the actual painted
    size at all; this path structurally can't reproduce the original bug.

    Legacy path (config={"flowchart": {"htmlLabels": False}} explicitly,
    forcing mermaid's native <text>/<tspan> renderer): this is where
    the original bug actually lived.
    A multi-line label has one row-tspan PER LINE; the shim once took the
    outer <text>'s vestigial, non-"em" y attribute as its position instead
    of the first row's real y="...em" dy="1.1em" -- putting the computed bbox (and therefore the
    centering transform) tens of pixels off from where the text actually
    paints. Asserts the label's own background rect really encloses
    (rather than merely sits near) the text after the two are combined by
    their respective transforms -- computed straight from the raw SVG so
    it catches a regression even if both elements "look" present.
    """
    import re

    code = (
        "graph TB\n"
        '    od>Odd shape]-- Two line<br/>edge comment --> ro(Rounded shape)\n'
    )

    # -- default (foreignObject) path --
    svg = mermaidx.render(code).svg()

    m = re.search(
        r'<g class="label"[^>]*transform="translate\(([-\d.]+), ?([-\d.]+)\)">'
        r'<foreignObject width="([\d.]+)" height="([\d.]+)">',
        svg,
    )
    assert m, "expected a positioned edge label with a foreignObject"
    dx, dy, w, h = (float(v) for v in m.groups())
    assert dx == pytest.approx(-w / 2, abs=0.01), f"label not horizontally centered: dx={dx}, width={w}"
    assert dy == pytest.approx(-h / 2, abs=0.01), f"label not vertically centered: dy={dy}, height={h}"

    # -- legacy (native <text>/<tspan>) path --
    svg_legacy = mermaidx.render(code, config={"flowchart": {"htmlLabels": False}, "htmlLabels": False}).svg()

    m = re.search(
        r'<g class="label"[^>]*transform="translate\(([-\d.]+), ?([-\d.]+)\)">'
        r'.*?(<rect class="background"[^>]*>)',
        svg_legacy, re.S,
    )
    assert m, "expected a positioned edge label with a background rect"
    dx, dy = float(m.group(1)), float(m.group(2))
    # by name, not position: a browser writes style="" wherever mermaid set it
    rect = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(3)))
    rx, ry, rw, rh = (float(rect[k]) for k in ("x", "y", "width", "height"))

    # First row tspan: y="-0.1em" dy="1.1em" -> real font-size units.
    row = re.search(r'<text[^>]*>\s*<tspan[^>]*y="(-?[\d.]+)em"[^>]*dy="([\d.]+)em"', svg_legacy)
    assert row, "expected the first row tspan with y/dy in em units"
    font_size_guess = 16  # mermaid's default flowchart edge-label font-size
    row_y = (float(row.group(1)) + float(row.group(2))) * font_size_guess

    text_absolute_y = dy + row_y
    rect_top = dy + ry
    rect_bottom = dy + ry + rh

    assert rect_top <= text_absolute_y <= rect_bottom, (
        f"text baseline y={text_absolute_y} falls outside its own "
        f"background rect [{rect_top}, {rect_bottom}]"
    )

# --- JPEG / BMP / TGA output (novasvg's own Bitmap encoders, no Pillow) ---

def _decode_first_pixel_rgba(png_bytes):
    """Straight-RGBA of pixel (0,0), decoded independently of
    mermaidx.png_decode so a regression in one can't hide the other's bug."""
    import struct
    import zlib

    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, width = 8, b"", None
    while pos < len(png_bytes):
        length, kind = struct.unpack(">I4s", png_bytes[pos:pos + 8])
        body = png_bytes[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, _, depth, ctype = struct.unpack(">IIBB", body[:10])
            assert (depth, ctype) == (8, 6), "expected 8-bit RGBA"
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    row = bytearray(zlib.decompress(idat)[: width * 4 + 1])
    filt = row[0]
    if filt == 1:  # Sub: value + left neighbor (0 for the leftmost pixel)
        pass
    elif filt != 0:
        raise AssertionError(f"unexpected PNG row filter {filt} for a tiny solid-color image")
    return tuple(row[1:5])


def test_jpg_bmp_tga_produce_their_formats():
    d = mermaidx.render(FLOWCHART)
    jpg = d.jpg()
    assert jpg[:2] == b"\xff\xd8" and jpg[-2:] == b"\xff\xd9"
    assert d.bmp()[:2] == b"BM"
    assert len(d.tga()) > 18


def test_jpg_defaults_to_opaque_white_background():
    """JPEG has no alpha; novasvg drops it, so an unset background would
    otherwise come out black instead of the transparent the SVG asked for."""
    import io

    pytest.importorskip("PIL")
    from PIL import Image

    d = mermaidx.render("graph LR\n    A --> B")
    im = Image.open(io.BytesIO(d.jpg())).convert("RGB")
    # A corner well outside any node/edge should be pure background.
    assert im.getpixel((2, 2)) != (0, 0, 0)


def test_png_bytes_have_correct_un_premultiplied_color():
    """Regression: an earlier version of mermaidx.raster called
    Bitmap.convert_to_rgba() before Bitmap.to_png()/write_to_png(), and
    novasvg's PNG encoder *also* converts internally -- converting twice
    swapped red and blue and corrupted alpha. An asymmetric color (not
    e.g. gray) so a channel swap can't hide behind a symmetric value."""
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4" fill="#336699"/></svg>'
    png = mermaidx.svg_to_png(svg)
    assert _decode_first_pixel_rgba(png) == (0x33, 0x66, 0x99, 255)


def test_save_dispatches_jpg_bmp_tga_by_extension(tmp_path):
    d = mermaidx.render(FLOWCHART)
    for name, magic in [("out.jpg", b"\xff\xd8"), ("out.jpeg", b"\xff\xd8"), ("out.bmp", b"BM")]:
        path = tmp_path / name
        d.save(str(path))
        assert path.read_bytes()[:2] == magic, name
    tga_path = tmp_path / "out.tga"
    d.save(str(tga_path))
    assert tga_path.stat().st_size > 18


def test_save_jpg_quality_kwarg_changes_size(tmp_path):
    d = mermaidx.render(FLOWCHART)
    lo, hi = tmp_path / "lo.jpg", tmp_path / "hi.jpg"
    d.save(str(lo), quality=10)
    d.save(str(hi), quality=95)
    assert lo.stat().st_size < hi.stat().st_size
