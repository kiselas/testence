"""Component kits: addresses and actions for UI libraries, composed from ``ex`` steps.

``from testence.kits import koobiq`` and then ``koobiq.select(ex, "Mode").choose("Fast")``.
A kit knows what a component library renders (roles, names, attributes, the traps in
its behaviour); a project adapter knows its own routes, screens and data. See
``docs/en/kits.md``.

- :mod:`testence.kits.react_aria`: roles and behaviour shared by react-aria systems.
- :mod:`testence.kits.koobiq`: Koobiq (``@koobiq/react-components``).
- :mod:`testence.kits.react_select`: ``react-select``, single and ``isMulti``.
- :mod:`testence.kits.xyflow`: ``@xyflow/react`` (React Flow) nodes.
- :mod:`testence.kits.codemirror`: CodeMirror 6 editors.
- :mod:`testence.kits.mui` and :mod:`testence.kits.antd`: Autocomplete and Table.
- :mod:`testence.kits.vue` and :mod:`testence.kits.angular_material`: portals and select.
"""

from __future__ import annotations

from testence.kits import (
    angular_material,
    antd,
    codemirror,
    koobiq,
    mui,
    react_aria,
    react_select,
    vue,
    xyflow,
)

__all__ = [
    "angular_material",
    "antd",
    "codemirror",
    "koobiq",
    "mui",
    "react_aria",
    "react_select",
    "vue",
    "xyflow",
]
