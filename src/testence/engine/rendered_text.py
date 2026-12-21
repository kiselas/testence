"""Verify the text source in the browser's isolated selector world."""

import json

# Playwright's has_text reads text content, including hidden descendants.
# Keep that matcher, then require laid-out text on the same scoped locator.
# The expected value is selector data, never interpolated into the script.
SELECTOR = r"""(() => {
    function painted(node) {
        const el = node.nodeType === Node.TEXT_NODE ? node.parentElement : node;
        if (el && getComputedStyle(el).visibility !== 'visible') return false;
        for (let p = node; p; p = p.assignedSlot || p.parentNode || p.host) {
            if (p.nodeType === Node.ELEMENT_NODE && getComputedStyle(p).opacity === '0')
                return false;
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
        for (const child of node.childNodes)
            if (collect(child, fragments, needle)) return true;
        return node.shadowRoot && collect(node.shadowRoot, fragments, needle);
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
        const parts = [];
        for (const node of fragments) {
            if (node.nodeType === Node.TEXT_NODE) {
                if (!node.data.trim() || painted(node)) parts.push(node.data);
            } else if (painted(node)) parts.push(node.value);
        }
        const actual = parts.join('');
        const matches = token[0] === 'x'
            ? actual.trim() === expected.trim()
            : normalize(actual).includes(needle);
        return matches ? root : null;
    }
    return {query, queryAll(root, token) {
        const match = query(root, token);
        return match ? [match] : [];
    }};
})()"""


def rendered_text(text: str, exact: bool) -> str:
    mode = "x" if exact else "s"
    return f"testence_rendered={mode}{json.dumps(text, ensure_ascii=False)}"
