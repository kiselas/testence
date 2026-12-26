"""Verify the text source in the browser's isolated selector world."""

import json

from playwright.sync_api import FrameLocator, Locator, Page

from testence.engine.protocol import Target

# Playwright's has_text reads text content, including hidden descendants.
# Keep that matcher, then require laid-out text on the same scoped locator.
# For collections, ambiguity must be checked before discarding hidden text.
# The expected value is selector data, never interpolated into the script.
SELECTOR = r"""(() => {
    function painted(node, checked) {
        // A bare text node inherits visibility from its slot in the flat tree.
        const el = node.nodeType === Node.TEXT_NODE
            ? node.assignedSlot || node.parentElement || node.parentNode?.host : node;
        const style = el && getComputedStyle(el);
        if (style && style.visibility !== 'visible') return false;
        for (let p = el; p; p = p.assignedSlot || p.parentNode || p.host) {
            if (p.nodeType !== Node.ELEMENT_NODE || checked?.has(p)) continue;
            if ((p === el ? style : getComputedStyle(p)).opacity === '0') return false;
            checked?.add(p);
        }
        const range = document.createRange();
        if (node.nodeType === Node.TEXT_NODE) range.selectNodeContents(node);
        else range.selectNode(node);
        return Array.from(range.getClientRects()).some(r => r.width > 0 && r.height > 0);
    }
    function collect(node, fragments, needle) {
        if (node.nodeType === Node.TEXT_NODE) {
            const value = node.data;
            // A whole substring in one rendered node suffices. Capital sigma
            // can lowercase differently when adjacent fragments are joined.
            if (needle && !value.includes('\u03a3') && normalize(value).includes(needle)
                    && painted(node)) return true;
            fragments.push(node);
            return false;
        }
        if (node.nodeType !== Node.ELEMENT_NODE && node.nodeType !== Node.DOCUMENT_FRAGMENT_NODE)
            return false;
        if (['STYLE','SCRIPT','NOSCRIPT'].includes(node.nodeName)) return false;
        if (node.nodeName === 'INPUT' && ['button','submit','reset'].includes(node.type)) {
            fragments.push(node);
            return false;
        }
        // Read distributed children in slot order, excluding unused fallback
        // content and light DOM nodes that did not get a slot.
        if (node.shadowRoot) return collect(node.shadowRoot, fragments, needle);
        let children = node.childNodes;
        if (node.nodeName === 'SLOT' && node.assignedNodes) {
            const assigned = node.assignedNodes();
            if (assigned.length) children = assigned;
        }
        for (const child of children)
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
        if (root.nodeType !== Node.ELEMENT_NODE) return null;
        const expected = JSON.parse(token.slice(1));
        const fragments = [];
        const needle = token[0] === 'x' ? '' : normalize(expected);
        if (collect(root, fragments, needle)) return root;
        // Only skip repeated opacity reads within this synchronous query.
        // Keep walking past checked nodes: a higher ancestor may be transparent.
        const checked = fragments.length > 1 ? new Set() : null;
        const parts = [];
        for (const node of fragments) {
            if (node.nodeType === Node.TEXT_NODE) {
                if (!node.data.trim() || painted(node, checked)) parts.push(node.data);
            } else if (painted(node, checked)) parts.push(node.value);
        }
        const actual = parts.join('');
        const matches = token[0] === 'x'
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
    return f"testence_rendered={mode}{json.dumps(text, ensure_ascii=False)}"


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
    finish = f"testence_rendered=f{mode}{json.dumps(text, ensure_ascii=False)}"
    return (
        scope.locator("testence_rendered=start")
        .or_(candidates.locator("testence_rendered=add"))
        .or_(scope.locator(finish))
    )
