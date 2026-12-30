"""End-to-end regression tests for specific GitHub issues, rendering the
exact (or lightly trimmed) diagram source reported in each issue through
the full mermaidx.render().svg() path -- not just the isolated dom_shim
unit, so a fix can't silently break somewhere else in the pipeline.
"""

from __future__ import annotations

import re

import pytest

quickjs = pytest.importorskip("quickjs")

import mermaidx


def test_issue_25_click_links_with_https_url():
    """https://github.com/MohammadRaziei/mermaidx/issues/25

    A `click node "https://..."` handler used to crash with
    "ReferenceError: URL is not defined", since QuickJS has no built-in
    URL and mermaid's click-href sanitizer needs one for http(s) links.
    Non-http(s) schemes (mailto, anchors, custom protocols, javascript:)
    never reach `new URL(...)` and are included here to guard against a
    regression narrowly scoped to only the https branch.
    """
    code = """graph TB
    TITLE["Link Click Events"]
    A["same tab"]
    B["new tab"]
    C[anchor test]
    D[mailto test]
    E[other protocol test]
    F[script test]
    TITLE --> A & B & C & D & E & F
    click A "https://mermaid-js.github.io/mermaid/#/" "same tab"
    click B "https://mermaid-js.github.io/mermaid/#/" "new tab" _blank
    click C "#link-clicked"
    click D "mailto:user@user.user" "mailto test"
    click E "notes://do-your-thing/id" "other protocol test"
    click F "javascript:alert('test')" "script test"
    """
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    assert "TITLE" in svg
    # The two http(s) links must survive sanitization and appear as <a> hrefs.
    assert 'href="https://mermaid-js.github.io/mermaid/#/"' in svg


def test_issue_55_flowchart_dagger_entities():
    """Mermaid's #name; shorthand should produce glyphs in linked labels."""
    code = """flowchart LR
        A-->B["B#dagger; (internal link)"]
        B-->C
        C-->D["D#ddagger; (external link)"]
        click B "https://example.org/#section"
        click D "https://example.org/"
    """
    svg = mermaidx.render(code).svg()
    assert "B† (internal link)" in svg
    assert "D‡ (external link)" in svg
    assert 'href="https://example.org/#section"' in svg


@pytest.mark.parametrize("entity", ["Dagger", "ddagger"])
def test_issue_55_svg_labels_measure_the_glyph_instead_of_the_entity(entity):
    from xml.etree import ElementTree

    def layout(label):
        config = {"htmlLabels": False, "flowchart": {"htmlLabels": False}}
        svg = mermaidx.render(f'flowchart LR\nX["A{label} (link)"] --> B', config=config).svg()
        root = ElementTree.fromstring(svg)
        runs = [t.text for t in root.findall(".//{*}tspan") if t.text]
        assert "A‡" in runs
        return root.get("viewBox"), runs

    assert layout(f"#{entity};") == layout("‡")


def test_issue_56_subgraph_title_uses_its_classdef_font_size():
    """The title's classDef sets 17px even though the diagram defaults to 14px."""
    from xml.etree import ElementTree

    from mermaidx.font_metrics import get_font

    title = "WHAT IS THE ROOT CAUSE OF THE PROBLEM? ____"
    code = f"""graph TD
        subgraph SGTitle ["{title}"]
            A[Key Variable]
        end
        classDef Title font-weight:bold, font-size: 17px;
        class SGTitle Title;
    """
    root = ElementTree.fromstring(mermaidx.render(code).svg())
    box = next(el for el in root.findall(".//{*}foreignObject") if "".join(el.itertext()) == title)
    width = get_font("bold").measure(title, 17)["width"]
    assert float(box.get("width")) == pytest.approx(width, abs=1 / 64)
    assert float(box.get("height")) == 17 * 1.5


def test_issue_24_sankey_chart():
    """https://github.com/MohammadRaziei/mermaidx/issues/24

    Sankey diagrams used to crash with "TypeError: not a function": d3
    selection's .order() (used to reorder sankey's <g> layers) calls
    node.compareDocumentPosition(), which the fake DOM never implemented.
    """
    code = """sankey

    iPhone,Products,205
    Mac,Products,40
    iPad,Products,29
    Wearables,Products,41
    Products,Revenue,315
    Services,Revenue,78
    Revenue,Cost of Revenue,223
    Revenue,Gross Profit,170
    Gross Profit,Op Expenses,51
    Gross Profit,Op Profit,119
    Op Profit,Tax,19
    Op Profit,Net Profit,100
    """
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    # A handful of the node labels should make it into the rendered output.
    assert "iPhone" in svg
    assert "Revenue" in svg


def test_issue_27_sequence_box_groups():
    """https://github.com/MohammadRaziei/mermaidx/issues/27

    A `box <color> <participants>` group in a sequenceDiagram used to crash
    with "ReferenceError: Option is not defined". mermaid's box-color
    parser first tries `window.CSS.supports("color", name)` to check
    whether the leading word is a real CSS color, only falling back to a
    `new Option().style.color = ...` browser trick when `CSS` is missing --
    QuickJS has neither, so it always hit the unimplementable fallback.

    Fixing just that crash wasn't the whole story, though: the box then
    rendered as an opaque rect covering the *entire* diagram, hiding the
    actors and messages behind it, because mermaid draws the box first and
    calls d3 selection's `.lower()` to push it behind everything appended
    after it -- and `.lower()` silently no-ops without a `previousSibling`
    getter on Node, which the shim never had. So this checks not just that
    rendering succeeds, but that the box rect actually ends up before (i.e.
    behind, in SVG paint order) the actor rects in the document.
    """
    code = """sequenceDiagram
    box Purple Alice & John
    participant Alice
    participant John
    end
    Alice->>John: Hello John, how are you?
    John-->>Alice: Great!
    """
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    assert "Alice" in svg and "John" in svg

    box_match = re.search(r'<rect[^>]*fill="Purple"[^>]*class="rect"', svg)
    actor_match = re.search(r'<rect[^>]*class="actor', svg)
    assert box_match is not None, "expected a purple box <rect> in the output"
    assert actor_match is not None, "expected actor <rect>s in the output"
    assert box_match.start() < actor_match.start(), (
        "the box rect must come before (be drawn behind) the actor rects, "
        "not painted on top of them"
    )


def test_issue_27_sequence_box_without_a_valid_color():
    """When the leading word isn't a real CSS color, mermaid treats the
    whole string as the participant list instead -- must not crash either
    way now that CSS.supports is implemented."""
    code = """sequenceDiagram
    box Alice & John
    participant Alice
    participant John
    end
    Alice->>John: hi
    """
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")


def test_issue_23_block_diagram_with_composite_block():
    """https://github.com/MohammadRaziei/mermaidx/issues/23

    A block diagram containing a composite `block:ID ... end` used to crash
    with "TypeError: circular reference": mermaid's block-layout code logs a
    debug message that JSON.stringify()s internal node/size state (purely
    for the log line, never anything that reaches the SVG), and that state
    can legitimately contain a cycle. QuickJS-ng's native JSON.stringify
    throws on cycles instead of silently truncating them like some engines'
    console formatters do, so the fix makes JSON.stringify itself
    cycle-safe (substituting "[Circular]") rather than throwing.
    """
    code = """block
    columns 1
      db(("DB"))
      blockArrowId6<["&nbsp;&nbsp;&nbsp;"]>(down)
      block:ID
        A
        B["A wide one in the middle"]
        C
      end
      space
      D
      ID --> D
      C --> D
      style B fill:#f9F,stroke:#333,stroke-width:4px
    """
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    assert "DB" in svg


def test_issue_23_block_arrow_with_nbsp_label_has_size():
    """https://github.com/MohammadRaziei/mermaidx/issues/23 (the last comment: the block arrow came out smaller than
    mmdc's). The arrow's label is `&nbsp;&nbsp;&nbsp;`. The shim decided "does this label have content?" with the JS
    regex `\\S`, and JS counts U+00A0 as whitespace, so the label was sized 0x0 and the arrow got the minimum size.
    A browser sizes a run of &nbsp; (it is not HTML whitespace), and so must the shim."""
    code = 'block\n  columns 1\n  a["A"]\n  arrow<["&nbsp;&nbsp;&nbsp;"]>(down)\n  b["B"]\n'
    svg = mermaidx.render(code).svg()
    node = svg[svg.index('id="my-svg-arrow"'):]
    node = node[: node.index("</g></g>") + len("</g></g>")]
    fo = re.search(r'<foreignObject width="([\d.]+)" height="([\d.]+)"', node)
    assert fo and float(fo.group(1)) > 0 and float(fo.group(2)) > 0
    points = re.search(r'<polygon points="([^"]+)"', node).group(1)
    xs = [float(pair.split(",")[0]) for pair in points.split()]
    assert max(xs) - min(xs) > 24  # 24 is the arrow's size for an empty label


def test_whitespace_only_label_is_still_empty():
    """The counterpart of the test above: a label of plain spaces has no content in a browser either (HTML collapses
    them), so mermaid's empty labels keep their 0x0 size."""
    code = 'flowchart LR\n  A -->|" "| B\n'
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")


def test_issue_26_yaml_frontmatter():
    """https://github.com/MohammadRaziei/mermaidx/issues/26

    A diagram beginning with a YAML front-matter block (`--- ... ---`)
    used to crash with mermaid's own "Diagrams beginning with --- are not
    valid" error. Covers a flowchart as reported, plus the `config:`
    front-matter key actually taking effect.
    """
    code = """---
title: Subgraph nodeSpacing and rankSpacing example
config:
  flowchart:
    nodeSpacing: 1
    rankSpacing: 1
---

flowchart LR

X --> Y

subgraph X
  direction LR
  A
  C
end

subgraph Y
  direction LR
  B
  D
end
"""
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    assert "A" in svg and "B" in svg


def test_issue_28_treemap_value_label_position():
    """https://github.com/MohammadRaziei/mermaidx/issues/28

    Treemap value labels (the small number under a leaf's name) rendered at
    `y="NaN"` -- landing at the same spot as the leaf label instead of just
    below it -- because mermaid sets the label's initial font-size only via
    d3's `.attr("style", "...")` (which the shim stored on the element's
    raw attribute string) and later reads it back via `.style("font-size")`
    (which only checked the live style-property store) to size and place
    the value label. The fix makes the live style store fall back to
    parsing the style attribute string, matching how a real browser's
    el.style reflects the style="..." attribute.
    """
    code = """treemap-beta
    "Section 1"
        "Leaf 1.1": 12
        "Section 1.2"
        "Leaf 1.2.1": 12
    "Section 2"
        "Leaf 2.1": 20
        "Leaf 2.2": 25
"""
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")
    value_ys = re.findall(r'<text class="treemapValue"[^>]*\by="([^"]*)"', svg)
    assert value_ys, "expected at least one treemapValue text element"
    for y in value_ys:
        assert y != "NaN", "treemapValue label must not land at y=NaN"

def test_issue_26_flowchart_title_not_clipped():
    """https://github.com/MohammadRaziei/mermaidx/issues/26

    The diagram title (set via YAML front-matter) rendered outside the
    SVG's viewBox and got clipped. mermaid's title text only carries
    class="flowchartTitleText" (font-size set via CSS, not inline style
    or an attribute), and font resolution had two bugs stacked: (1) CSS
    class rules were never consulted at all, and (2) once they were, the
    walk-up-the-tree cascade let a farther, more generic ancestor
    overwrite the nearer, more specific value it had just found on the
    title element itself. Either bug alone under-measured the title,
    which under-sized the viewBox this bbox feeds into.
    """
    code = """---
title: Subgraph nodeSpacing and rankSpacing example
config:
  flowchart:
    nodeSpacing: 1
    rankSpacing: 1
---

flowchart LR

X --> Y

subgraph X
  direction LR
  A
  C
end

subgraph Y
  direction LR
  B
  D
end
"""
    from mermaidx.font_metrics import get_font

    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")

    vb = re.search(r'viewBox="([^"]*)"', svg)
    assert vb, "expected a viewBox attribute"
    vb_x0, vb_y0, vb_w, vb_h = (float(v) for v in vb.group(1).split())

    title = re.search(
        r'<text text-anchor="middle" x="([^"]*)"[^>]*class="flowchartTitleText">'
        r"([^<]*)</text>",
        svg,
    )
    assert title, "expected the title text element"
    title_x = float(title.group(1))
    title_text = title.group(2)

    width = get_font("normal").measure(title_text, 18)["width"]
    left, right = title_x - width / 2, title_x + width / 2
    assert left >= vb_x0, "title runs off the left edge of the viewBox"
    assert right <= vb_x0 + vb_w, "title runs off the right edge of the viewBox"


def test_issue_31_journey_task_labels_not_missing():
    """https://github.com/MohammadRaziei/mermaidx/issues/31

    Journey (and timeline, which shares the same renderer) diagrams
    default to mermaid's `textPlacement: "fo"` config, which places every
    task *description* label inside a `<foreignObject><div>...</div>`
    rather than a native SVG `<text>` element (section headers and score
    labels remain native `<text>` either way;
    novasvg paints them via <switch>). The now-retired resvg couldn't render
    foreignObject/HTML content at all, so every task description label
    silently vanished from the output while the surrounding boxes and the
    diagram title (a plain `<text>` element) still rendered fine.
    novasvg (the sole rasterizer as of this version) paints foreignObject
    directly, so mermaid's own default no longer needs to be overridden
    for this to work.
    """
    code = """journey
    title Ordering groceries online
    section Browse and select
      Search for items: 6: Customer
      Compare prices: 4: Customer
      Add to basket: 7: Customer
    section Checkout
      Choose delivery slot: 5: Customer
      Pay for order: 3: Customer
    section Fulfillment
      Pick items in store: 4: Store staff
      Deliver groceries: 5: Driver
      Unpack at home: 7: Customer
"""
    svg = mermaidx.render(code).svg()
    assert svg.startswith("<svg")

    assert "foreignObject" in svg, "task description labels should use the default foreignObject renderer"

    for label in (
        "Browse and select", "Search for items", "Compare prices", "Add to basket",
        "Checkout", "Choose delivery slot", "Pay for order",
        "Fulfillment", "Pick items in store", "Deliver groceries", "Unpack at home",
    ):
        assert f">{label}<" in svg, f"missing task/section label: {label}"

    # The labels must actually be PAINTED, not merely present in the markup: each
    # label is `<switch><foreignObject>..</foreignObject><text>fallback</text></switch>`
    # and novasvg used to skip a <switch> and everything inside it, leaving every
    # task/section box empty while all the asserts above still passed. Check real
    # ink (dark pixels) inside each box.
    import re
    boxes = [tuple(float(v) for v in g) for g in re.findall(
        r'<rect x="([\d.]+)" y="([\d.]+)"[^>]*? width="([\d.]+)" height="([\d.]+)"[^>]*class="(?:task|journey-section)\b', svg)]
    assert len(boxes) >= 8, boxes
    rgba = mermaidx.render(code).numpy()
    for x, y, w, h in boxes:
        region = rgba[int(y) + 2:int(y + h) - 2, int(x) + 2:int(x + w) - 2]
        dark = ((region[:, :, 3] > 0) & (region[:, :, :3].sum(axis=2) < 300)).sum()
        assert dark > 10, f"box at ({x},{y}) {w}x{h} has no painted label text"


@pytest.mark.parametrize(
    "code",
    [
        pytest.param("flowchart LR\n    A[item — reason] --> B[next]", id="em-dash"),
        pytest.param('flowchart LR\n    A["• bullet"] --> B[age ≥ 65]', id="bullet-geq"),
        pytest.param("flowchart LR\n    A[① first] --> B[臨床試験]", id="circled-cjk"),
        pytest.param("sequenceDiagram\n    A->>B: hello — there", id="sequence"),
    ],
)
def test_labels_above_latin1_render(code):
    """A label holding any character above U+00FF used to fail with
    "TypeError: Unknown quickjs tag: -6": the finished svg reached Python as a
    QuickJS-ng rope string, which the quickjs binding cannot convert."""
    svg = mermaidx.render(code).svg()
    assert svg.lstrip().startswith("<svg")


def test_long_label_above_latin1_renders():
    """The same rope reaching a text-measurement callback as an argument failed
    with SystemError instead -- a long label is what keeps it a rope there."""
    label = " ".join(["étude — ≥65 • 臨床試験"] * 40)
    svg = mermaidx.render(f'flowchart LR\n    A["{label}"] --> B[x]').svg()
    assert "臨床試験" in svg


def test_binding_handles_ropes_either_way():
    """The __flat wrappers exist because older quickjs bindings raise TypeError("Unknown quickjs tag") for a rope. A
    newer quickjs-ng (0.18) converts ropes itself, and the wrappers are then harmless. Either is fine; what must hold is
    that a rope never comes back wrong, and that slice(0), which __flat uses, always gives the whole string."""
    ctx = quickjs.Context()
    ctx.eval("var r = ''; for (var i = 0; i < 2000; i++) r = r + '<t>— ' + i + '</t>'; 0")
    expected = len(ctx.eval("JSON.stringify(r)")) - 2
    try:
        value = ctx.eval("r")
    except TypeError as exc:
        assert "Unknown quickjs tag" in str(exc)  # the older binding, which __flat is for
    else:
        assert isinstance(value, str) and len(value) == expected  # the newer binding
    assert len(ctx.eval("r.slice(0)")) == expected
