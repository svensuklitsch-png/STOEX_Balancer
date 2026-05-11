export type AssetClass = "stock" | "etf" | "bond" | "cash";

export interface AnalystEstimate {
  date: string;
  growth_pct: number;
  source: string;
}

export interface StockNode {
  id: string;
  type: "stock";
  ticker: string;
  name: string;
  currency: string;
  asset_class: AssetClass;
  analyst_estimates: AnalystEstimate[];
}

export interface GroupNode {
  id: string;
  type: "group";
  name: string;
  children: TreeNode[];
}

export type TreeNode = StockNode | GroupNode;

export interface StocksResponse {
  tree: TreeNode[];
}
