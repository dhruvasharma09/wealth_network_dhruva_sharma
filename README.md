# The Network of Wealth — Code & Data

**Author:** Dhruva Sharma
**Course:** INFO I606 — Network Science (Spring 2026), IU Bloomington
**Instructor:** Kristina Lerman

This repository contains the code, data references, and analysis notebooks for the final project *"The Network of Wealth: Mapping Billionaire Connectivity, Corporate Influence, and Pathways to Wealth Concentration."*

## Repository Structure

```
.
├── README.md                          (this file)
├── requirements.txt                   (pip dependencies)
├── notebooks/
│   └── wealth_network_analysis.py     (main pipeline)
├── scripts/
│   └── build_figures.py               (figure generation)
├── data/
│   ├── raw/                           (original sources, see below)
│   └── processed/
│       ├── centrality.csv             (per-node centrality scores)
│       ├── communities.csv            (Louvain community membership)
│       └── final_stats.json           (network-level statistics)
└── figures/
    ├── fig1_degree_dist.png
    ├── fig2_community_network.png
    ├── fig3_wealth_vs_centrality.png
    ├── fig4_top_centrality.png
    ├── fig5_community_composition.png
    └── fig6_friendship_paradox.png
```

## How to Reproduce

1. Clone this repository.
2. Install dependencies: `pip install -r requirements.txt`
3. Place the raw datasets in `data/raw/` (see Data Sources below).
4. Run `python notebooks/wealth_network_analysis.py`.
5. Run `python scripts/build_figures.py` to regenerate the six figures.

## Data Sources

All datasets used in this project are publicly available:

| Source | Description | Link |
| Forbes Billionaires (2023) | 2,640 billionaires with attributes (net worth, industry, country, age, self-made status) | Kaggle: `nelgiriyewithana/billionaires-statistics-dataset` |
| Forbes Historical (1997-2024) | Multi-year billionaire wealth data | Kaggle: `guillemservera/forbes-billionaires-1997-2023` |
| S&P 500 Constituents | 502 large-cap U.S. companies with sector and market cap | github.com/datasets/s-and-p-500-companies |
| SEC 13F Filings | Institutional ownership data (2,222 institutions × 41,244 stocks) | SEC EDGAR |
| ICIJ Offshore Leaks | Panama Papers, Paradise Papers, Pandora Papers entities and officers | offshoreleaks.icij.org |
| Crunchbase | Investments, acquisitions, funding rounds | Kaggle |

## Key Results

- Largest connected component: **316 nodes, 6,515 edges**
- Power law degree distribution with **α = 2.95** (consistent with scale-free, range 2–3)
- **Spearman ρ = 0.81** between billionaire net worth and degree centrality (p < 0.001)
- **Friendship paradox ratio = 1.80×** (neighbors have on average 80% more connections)
- **11 communities** detected via Louvain (modularity Q = 0.147)
- Communities cleanly stratify by industry: Technology, Finance, Automotive, Fashion & Retail
- Top brokers (high betweenness): Westside Investment Management, Berkshire Hathaway, NIKE
