"""Verify the text source in the browser's isolated selector world."""

import json

from playwright.sync_api import FrameLocator, Locator, Page

from testence.engine.playwright_wait import page_selector
from testence.engine.protocol import Target

# json.dumps(..., ensure_ascii=False) constructs an encoder on every call.
# Reuse only the configuration. Never retain a label, selector or DOM result.
_encode_text = json.JSONEncoder(ensure_ascii=False).encode

# Playwright's has_text reads text content, including hidden descendants.
# Keep that matcher, then require laid-out text on the same scoped locator.
# For collections, ambiguity must be checked before discarding hidden text.
# The expected value is selector data, never interpolated into the script.
SELECTOR = r"""(() => {
    // Named form controls can shadow traversal properties. Keep only the
    // native getters, never a document, computed style or resolved node.
    const getter = (type, key) => Object.getOwnPropertyDescriptor(type.prototype, key).get;
    const parentOf = getter(Node, 'parentNode');
    const slotOf = getter(Element, 'assignedSlot');
    const firstOf = getter(Node, 'firstChild');
    const nextOf = getter(Node, 'nextSibling');
    const shadowOf = getter(Element, 'shadowRoot');
    const contentOf = getter(Node, 'textContent');
    const renderedOf = getter(HTMLElement, 'innerText');

    // At a soft wrap the browser may give a single space no ink box.
    // Prove the line change on the two neighbours in this very sample.
    function wrappedSpace(node, style, sample) {
        const parent = node.parentElement;
        const left = node.previousSibling, right = node.nextSibling;
        if (!(parent instanceof HTMLElement) || !left || !right || node.assignedSlot ||
                shadowOf.call(parent) ||
                style.writingMode !== 'horizontal-tb' || !(parseFloat(style.fontSize) > 0) ||
                style.textWrapMode === 'nowrap')
            return false;
        // Moving a word down with CSS is not evidence of a line break.
        for (const word of [left, right]) {
            if (word.nodeType === Node.TEXT_NODE) continue;
            if (word.nodeType !== Node.ELEMENT_NODE) return false;
            const css = getComputedStyle(word);
            if (css.display !== 'inline' || css.position !== 'static' ||
                    css.verticalAlign !== 'baseline') return false;
        }
        const range = sample.range;
        range.selectNodeContents(left);
        const before = range.getClientRects();
        range.selectNodeContents(right);
        const after = range.getClientRects();
        const a = before[before.length - 1], b = after[0];
        if (!a || !b || !(a.width > 0 && a.height > 0 && b.width > 0 && b.height > 0) ||
                a.top + a.height / 2 >= b.top || a.bottom > b.top + b.height / 2)
            return false;
        // Require independent rendered spelling too. Layout alone could
        // describe two blocks. Never recover a hidden or substituted space.
        if (sample.wrapParent !== parent) {
            sample.wrapParent = parent;
            sample.wrapMatch = renderedOf.call(parent).trim() === contentOf.call(parent).trim();
        }
        return sample.wrapMatch;
    }

    function painted(node, sample) {
        const text = node.nodeType === Node.TEXT_NODE;
        const parent = text ? node.assignedSlot || node.parentNode : node;
        const el = parent instanceof ShadowRoot ? parent.host : parent;
        const style = el && getComputedStyle(el);
        if (style && style.visibility !== 'visible') return false;
        const slot = text && node.assignedSlot;
        let crossedRoot = false;
        // Only a real shadow root can lead back to a host. A document
        // may expose a named form as document.host and create a cycle.
        for (let p = slot || el; p instanceof Element; ) {
            // Share only the verified opacity chain from this exact root up.
            // Each descendant keeps its own visibility, slot and range checks.
            if (sample && p === sample.root) {
                if (sample.clear && p !== slot) break;
                crossedRoot = true;
            }
            const current = p === el ? style : getComputedStyle(p);
            if (current.opacity === '0' || (p === slot && current.visibility !== 'visible')) return false;
            const next = slotOf.call(p) || parentOf.call(p);
            p = next instanceof ShadowRoot ? next.host : next;
        }
        if (crossedRoot) sample.clear = true;
        const range = sample ? sample.range : document.createRange();
        if (text) range.selectNodeContents(node);
        else range.selectNode(node);
        const rects = range.getClientRects();
        for (let i = 0; i < rects.length; ++i) {
            const r = rects[i];
            if (r.width > 0 && r.height > 0) return true;
        }
        return !!(text && sample && node.data === ' ' && wrappedSpace(node, style, sample));
    }
    function collect(node, fragments, needle) {
        if (node.nodeType === Node.TEXT_NODE) {
            const value = node.data;
            // A whole substring in one rendered node suffices. Capital sigma
            // can lowercase differently when adjacent fragments are joined.
            if (needle && !value.includes('\u03a3') && normalize(value).includes(needle))
                return painted(node);
            fragments.push(node);
            return false;
        }
        if (!(node instanceof Element) && node.nodeType !== Node.DOCUMENT_FRAGMENT_NODE)
            return false;
        if (['STYLE','SCRIPT','NOSCRIPT'].includes(node.nodeName)) return false;
        if (node.nodeName === 'INPUT' && ['button','submit','reset'].includes(node.type)) {
            fragments.push(node);
            return false;
        }
        // Traverse the flat tree. Unassigned light DOM and unused slot
        // fallback text are not evidence of a rendered result.
        const shadow = node instanceof Element && shadowOf.call(node);
        if (shadow) return collect(shadow, fragments, needle);
        if (node instanceof HTMLSlotElement) {
            const assigned = node.assignedNodes();
            if (assigned.length) {
                for (const child of assigned)
                    if (collect(child, fragments, needle)) return true;
                return false;
            }
        }
        for (let child = firstOf.call(node); child; child = nextOf.call(child))
            if (collect(child, fragments, needle)) return true;
        return false;
    }
    function normalize(value) {
        return value.replace(/[\u200b\u00ad]/g,'').trim().replace(/\s+/g,' ').toLowerCase();
    }
    // The first or_ arm resets the depth on every selector resolution.
    // Only a number is kept. Each scope must produce at most one node
    // before Playwright descends to the next scope or filters by text.
    let depth;
    function query(root, token) {
        if (token === 'begin') {
            depth = Infinity;
            return null;
        }
        if (token[0] === 'd') {
            const next = Number(token.slice(1));
            if (!(next < depth))
                throw new Error('ambiguous text target at depth ' + next);
            depth = next;
            return root;
        }
        if (!(root instanceof Element)) return null;
        const expected = JSON.parse(token.slice(1));
        const exact = token[0] === 'x';
        const child = firstOf.call(root);
        // A single literal needs neither fragment collection nor concatenation.
        // Leave shadow content and non-text sources on the complete traversal.
        if (exact && child && child.nodeType === Node.TEXT_NODE && !child.nextSibling
                && !shadowOf.call(root) && !['STYLE','SCRIPT','NOSCRIPT','INPUT'].includes(root.nodeName)) {
            const value = child.data.trim();
            return value === expected.trim() && (!value || painted(child)) ? root : null;
        }
        const fragments = [];
        const needle = exact ? '' : normalize(expected);
        if (collect(root, fragments, needle)) return root;
        const parts = [];
        // Only this synchronous sample owns the range. Even a whitespace-only
        // separator can originate in a hidden node between two visible words.
        let start = 0, end = fragments.length;
        while (start < end && fragments[start].nodeType === Node.TEXT_NODE
                && !fragments[start].data.trim()) ++start;
        while (end > start && fragments[end-1].nodeType === Node.TEXT_NODE
                && !fragments[end-1].data.trim()) --end;
        const sample = end - start > 1
            ? {root, range: document.createRange(), clear: false} : null;
        for (let i = start; i < end; ++i) {
            const node = fragments[i];
            if (painted(node, sample))
                parts.push(node.nodeType === Node.TEXT_NODE ? node.data : node.value);
        }
        const actual = parts.join('');
        const matches = exact
            ? actual.trim() === expected.trim()
            : normalize(actual).includes(needle);
        return matches ? root : null;
    }
    // All three arms of a collection check run in one synchronous query.
    // Hand the original nodes back to Playwright for native strictness.
    let candidates;
    return {query, queryAll(root, token) {
        if (token === 'start') {
            candidates = [];
            return [];
        }
        if (token === 'add') {
            candidates.push(root);
            return [];
        }
        if (token[0] === 'f') {
            const nodes = candidates;
            candidates = undefined;
            if (nodes.length !== 1) return nodes;
            return query(nodes[0], token.slice(1)) ? nodes : [];
        }
        const match = query(root, token);
        return match ? [match] : [];
    }};
})()"""


def rendered_text(text: str, exact: bool) -> str:
    mode = "x" if exact else "s"
    return f"testence_rendered={mode}{_encode_text(text)}"


def text_collection(
    scope: Page | FrameLocator | None, target: Target, candidates: Locator, text: str, exact: bool
) -> Locator | None:
    """Collect content matches before layout, preserving all ambiguous candidates."""
    if scope is None or type(candidates) is not Locator:
        return None
    # Playwright can factor out a common FrameLocator, but cannot nest
    # a raw frame transition inside or_(). Choose before the first read.
    while True:
        if target.kind == "css" and "internal:control" in target.value:
            return None
        if target.within is None:
            break
        target = target.within
    mode = "x" if exact else "s"
    finish = f"testence_rendered=f{mode}{_encode_text(text)}"
    selector = page_selector(scope, candidates)
    if type(selector) is str:
        # Match both native or_ calls, including the second level of
        # JSON quoting around the final rendered-text predicate.
        add = json.dumps(f"{selector} >> testence_rendered=add")
        return scope.locator(
            f"testence_rendered=start >> internal:or={add} >> internal:or={json.dumps(finish)}"
        )
    return (
        scope.locator("testence_rendered=start")
        .or_(candidates.locator("testence_rendered=add"))
        .or_(scope.locator(finish))
    )
