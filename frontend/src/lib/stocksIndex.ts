import type { StockNode, TreeNode } from "../types";

/** Flacht den Featurebaum in eine Map stock_id -> StockNode für O(1)-Lookup. */
export function buildStockIndex(tree: TreeNode[]): Map<string, StockNode> {
  const idx = new Map<string, StockNode>();
  const walk = (nodes: TreeNode[]) => {
    for (const n of nodes) {
      if (n.type === "stock") idx.set(n.id, n);
      else walk(n.children);
    }
  };
  walk(tree);
  return idx;
}

/** Sammelt alle stock_ids, die in irgendeinem Batch liegen. */
export function placedStockIds(batches: { holdings: { stock_id: string }[] }[]): Set<string> {
  const s = new Set<string>();
  for (const b of batches) for (const h of b.holdings) s.add(h.stock_id);
  return s;
}
