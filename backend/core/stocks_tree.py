"""Helpers für stocks.json-Tree-Operationen."""

from __future__ import annotations

import secrets
from typing import Optional


def find_node_and_parent(tree: list, node_id: str, parent: Optional[list] = None) -> tuple[Optional[dict], Optional[list]]:
    """Liefert (node, parent_children_list). Top-Level-Knoten haben parent == tree."""
    if parent is None:
        parent = tree
    for n in tree:
        if n.get("id") == node_id:
            return n, parent
        if n.get("type") == "group":
            found, p = find_node_and_parent(n.get("children", []), node_id, n.get("children"))
            if found:
                return found, p
    return None, None


def find_stock(tree: list, stock_id: str) -> Optional[dict]:
    n, _ = find_node_and_parent(tree, stock_id)
    return n if n and n.get("type") == "stock" else None


def find_group(tree: list, group_id: str) -> Optional[dict]:
    n, _ = find_node_and_parent(tree, group_id)
    return n if n and n.get("type") == "group" else None


def all_stock_ids(tree: list) -> set[str]:
    out: set[str] = set()
    for n in tree:
        if n.get("type") == "stock":
            out.add(n["id"])
        elif n.get("type") == "group":
            out.update(all_stock_ids(n.get("children", [])))
    return out


def all_tickers(tree: list) -> set[str]:
    out: set[str] = set()
    for n in tree:
        if n.get("type") == "stock":
            out.add(n["ticker"])
        elif n.get("type") == "group":
            out.update(all_tickers(n.get("children", [])))
    return out


def new_stock_id() -> str:
    return f"stk_{secrets.token_hex(4)}"


def new_group_id() -> str:
    return f"grp_{secrets.token_hex(4)}"


def append_to_group(tree: list, group_id: Optional[str], node: dict) -> bool:
    """Hängt node an parent (group_id) oder Top-Level (None). Returns False wenn group_id nicht existiert."""
    if group_id is None:
        tree.append(node)
        return True
    grp = find_group(tree, group_id)
    if grp is None:
        return False
    grp.setdefault("children", []).append(node)
    return True


def remove_node(tree: list, node_id: str) -> bool:
    """Entfernt einen Knoten aus dem Tree. Returns True wenn entfernt."""
    n, parent_list = find_node_and_parent(tree, node_id)
    if n is None or parent_list is None:
        return False
    parent_list.remove(n)
    return True
