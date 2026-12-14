"""Interactive tk.Canvas renderer for arrays, pointers, dicts, linked lists, and trees."""

import tkinter as tk
from typing import Any, Dict, List


_POINTER_NAMES = {"i", "j", "k", "l", "r", "left", "right", "lo", "hi", "low", "high", "mid", "w", "write"}


class DataStructureCanvas(tk.Canvas):
    """Draws live Python data structures from a TraceStep's locals_repr."""

    def __init__(self, master: Any, **kwargs: Any) -> None:
        kwargs.setdefault("bg", "#1A202C")
        kwargs.setdefault("highlightthickness", 0)
        kwargs.setdefault("height", 210)
        super().__init__(master, **kwargs)

    def render_state(
        self, locals_repr: Dict[str, Any], step_active: bool = False, stdout: str = ""
    ) -> None:
        """Render the primary data structures, scalar variables, and stdout."""
        self.delete("all")
        if not locals_repr and not stdout:
            msg = (
                "(No variables assigned yet — click 'Next >' to step forward)"
                if step_active
                else "Click 'Trace Code' to step through variables and structures."
            )
            self.create_text(
                16, 20, anchor="nw", fill="#A0AEC0", font=("Consolas", 11), text=msg, width=420
            )
            return

        y = 14
        # 1. Render linked lists
        for name, val in locals_repr.items():
            if isinstance(val, dict) and val.get("__type__") == "linked_list":
                y = self._draw_linked_list(name, val.get("values", []), val.get("cycle", False), y)

        # 2. Render trees
        for name, val in locals_repr.items():
            if isinstance(val, dict) and val.get("__type__") == "tree" and val.get("root"):
                y = self._draw_tree(name, val["root"], y)

        # 3. Render lists/arrays with pointer arrows
        pointers = {
            k: v for k, v in locals_repr.items()
            if k in _POINTER_NAMES and isinstance(v, int) and not isinstance(v, bool)
        }
        for name, val in locals_repr.items():
            if isinstance(val, list):
                y = self._draw_array(name, val, pointers, y)

        # 4. Render dicts
        for name, val in locals_repr.items():
            if isinstance(val, dict) and "__type__" not in val:
                y = self._draw_dict(name, val, y)

        # 5. Render remaining scalar variables
        scalars = [
            f"{k} = {v!r}"
            for k, v in locals_repr.items()
            if not isinstance(v, (list, dict))
        ]
        if scalars:
            self.create_text(
                14, y, anchor="nw", fill="#E2E8F0", font=("Consolas", 11),
                text="Variables: " + "  |  ".join(scalars), width=460
            )
            y += 28
        if stdout.strip():
            self.create_text(
                14, y, anchor="nw", fill="#68D391", font=("Consolas", 11),
                text="Output: " + stdout.strip(), width=460
            )

    def _draw_array(self, name: str, arr: List[Any], pointers: Dict[str, int], y: int) -> int:
        self.create_text(14, y, anchor="nw", fill="#90CDF4", font=("Consolas", 11, "bold"), text=f"{name} (len={len(arr)}):")
        y += 22
        box_w, box_h = 44, 32
        x = 14
        shown = arr[:10]
        for idx, item in enumerate(shown):
            self.create_rectangle(x, y, x + box_w, y + box_h, fill="#2D3748", outline="#63B3ED", width=1.5)
            self.create_text(x + box_w // 2, y + box_h // 2, text=str(item)[:6], fill="#F7FAFC", font=("Consolas", 11, "bold"))
            self.create_text(x + box_w // 2, y + box_h + 10, text=str(idx), fill="#A0AEC0", font=("Consolas", 9))

            matching_ptrs = [p for p, pv in pointers.items() if pv == idx]
            if matching_ptrs:
                self.create_text(
                    x + box_w // 2, y + box_h + 24,
                    text="^ " + ",".join(matching_ptrs),
                    fill="#68D391", font=("Consolas", 9, "bold")
                )
            x += box_w + 6

        if len(arr) > 10:
            self.create_text(x + 6, y + 16, anchor="w", fill="#A0AEC0", font=("Consolas", 10), text=f"+{len(arr)-10} more")
        return y + box_h + (40 if pointers else 24)

    def _draw_dict(self, name: str, d: Dict[str, Any], y: int) -> int:
        items_str = "  ".join(f"[{k}: {v}]" for k, v in list(d.items())[:8])
        if len(d) > 8:
            items_str += " ..."
        self.create_text(
            14, y, anchor="nw", fill="#FBD38D", font=("Consolas", 11),
            text=f"{name} (dict): {items_str or '{}'}", width=460
        )
        return y + 26

    def _draw_linked_list(self, name: str, values: List[Any], cycle: bool, y: int) -> int:
        self.create_text(14, y, anchor="nw", fill="#90CDF4", font=("Consolas", 11, "bold"), text=f"{name} (Linked List):")
        y += 22
        x = 14
        for idx, val in enumerate(values[:8]):
            self.create_rectangle(x, y, x + 42, y + 28, fill="#2C5282", outline="#90CDF4")
            self.create_text(x + 21, y + 14, text=str(val)[:5], fill="#FFFFFF", font=("Consolas", 10, "bold"))
            if idx < len(values[:8]) - 1:
                self.create_line(x + 42, y + 14, x + 58, y + 14, arrow=tk.LAST, fill="#CBD5E0", width=1.5)
            x += 60
        tail_label = "-> (cycle)" if cycle else "-> None"
        self.create_text(x, y + 14, anchor="w", text=tail_label, fill="#A0AEC0", font=("Consolas", 10))
        return y + 40

    def _draw_tree(self, name: str, root: Dict[str, Any], y: int) -> int:
        self.create_text(14, y, anchor="nw", fill="#90CDF4", font=("Consolas", 11, "bold"), text=f"{name} (Tree):")
        y += 20

        def draw_node(node: Dict[str, Any], cx: int, cy: int, dx: int) -> None:
            if node.get("l"):
                self.create_line(cx, cy, cx - dx, cy + 36, fill="#718096", width=1.5)
                draw_node(node["l"], cx - dx, cy + 36, max(22, dx // 2))
            if node.get("r"):
                self.create_line(cx, cy, cx + dx, cy + 36, fill="#718096", width=1.5)
                draw_node(node["r"], cx + dx, cy + 36, max(22, dx // 2))
            self.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, fill="#2B6CB0", outline="#90CDF4")
            self.create_text(cx, cy, text=str(node["v"])[:4], fill="#FFFFFF", font=("Consolas", 9, "bold"))

        draw_node(root, 240, y + 16, 90)
        return y + 135
