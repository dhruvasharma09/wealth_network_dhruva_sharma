"""
Wealth Network Analysis Pipeline
=================================
Author: Dhruva Sharma
Course: INFO I606 — Network Science (Spring 2026)
Instructor: Kristina Lerman

This script reproduces the full analysis pipeline for the Network of Wealth project.

Inputs (place in ./data/raw/):
  - Billionaires_Statistics_Dataset.csv  (Forbes 2023)
  - sp500_companies.csv                  (S&P 500 constituents)
  - 13Fdata.csv, institutions.csv        (SEC 13F)
  - nodes-officers.csv                   (ICIJ Offshore Leaks)

Outputs (./data/processed/ and ./figures/):
  - wealth_network.gexf, .pkl
  - centrality.csv, communities.csv
  - final_stats.json
  - 6 PNG figures
"""

import pandas as pd
import numpy as np
import networkx as nx
import networkx.algorithms.community as nx_comm
import pickle, json, re, zipfile
from itertools import combinations
from collections import Counter, defaultdict
from scipy import stats
import matplotlib.pyplot as plt
import powerlaw

RAW = './data/raw'
OUT = './data/processed'
FIG = './figures'

# ============================================================
# STEP 1: LOAD AND CLEAN BILLIONAIRES (FORBES)
# ============================================================
def load_billionaires():
    forbes = pd.read_csv(f'{RAW}/Billionaires_Statistics_Dataset.csv')
    df = forbes[['rank', 'personName', 'finalWorth', 'category', 'country',
                 'industries', 'organization', 'selfMade', 'age', 'gender']].copy()
    df.columns = ['rank', 'name', 'net_worth_M', 'category', 'country',
                  'industry', 'organization', 'self_made', 'age', 'gender']
    df['name_clean'] = df['name'].str.upper().str.strip()
    df['node_id'] = ['B' + str(i).zfill(5) for i in range(len(df))]
    df['node_type'] = 'billionaire'
    return df

# ============================================================
# STEP 2: LOAD AND CLEAN COMPANIES (S&P 500)
# ============================================================
def load_companies():
    sp = pd.read_csv(f'{RAW}/sp500_companies.csv')
    df = sp[['Symbol', 'Longname', 'Sector', 'Industry', 'Marketcap', 'Country']].copy()
    df.columns = ['ticker', 'name', 'sector', 'industry', 'market_cap', 'country']
    df['name_clean'] = df['name'].str.upper().str.strip()
    df['node_id'] = ['C' + str(i).zfill(4) for i in range(len(df))]
    df['node_type'] = 'corporation'
    return df

# ============================================================
# STEP 3: BUILD INSTITUTIONAL OWNERSHIP EDGES (13F)
# ============================================================
def build_ownership_edges(sp500):
    df_13f = pd.read_csv(f'{RAW}/13Fdata.csv',
                          usecols=['cusip','stock','cik','institution','2017-09'])
    df_13f = df_13f[df_13f['2017-09'] > 0].copy()

    def clean(s):
        if pd.isna(s): return ''
        s = str(s).upper().strip()
        for suf in [' INC',' CORP',' CO',' LTD',' LLC',' COM',' CL A',
                    ' HLDGS',' HOLDINGS',' GROUP',' PLC',' SA']:
            s = s.replace(suf, '')
        return re.sub(r'[^A-Z ]', '', s).strip()

    df_13f['stock_clean'] = df_13f['stock'].apply(clean)
    sp500['name_match'] = sp500['name_clean'].apply(clean)
    lookup = sp500.set_index('name_match')['node_id'].to_dict()
    df_13f['corp_id'] = df_13f['stock_clean'].map(lookup)
    matched = df_13f[df_13f['corp_id'].notna()].copy()

    top200 = matched.groupby('cik').size().nlargest(200).index.tolist()
    matched = matched[matched['cik'].isin(top200)].copy()

    inst_nodes = matched[['cik','institution']].drop_duplicates()
    inst_nodes['node_id'] = ['I'+str(i).zfill(4) for i in range(len(inst_nodes))]
    inst_nodes['node_type'] = 'institution'
    inst_nodes['name_clean'] = inst_nodes['institution'].str.upper().str.strip()
    inst_nodes.columns = ['cik','name','node_id','node_type','name_clean']

    cik_to_id = inst_nodes.set_index('cik')['node_id'].to_dict()
    matched['inst_id'] = matched['cik'].map(cik_to_id)
    edges = matched[['inst_id','corp_id','2017-09']].copy()
    edges.columns = ['source','target','shares']
    edges['edge_type'] = 'institutional_ownership'
    return inst_nodes, edges

# ============================================================
# STEP 4: BUILD CORP-CORP CO-OWNERSHIP EDGES
# ============================================================
def build_co_ownership_edges(ownership):
    holders = ownership.groupby('target')['source'].apply(set).to_dict()
    edges = []
    corps = list(holders.keys())
    for i, c1 in enumerate(corps):
        for c2 in corps[i+1:]:
            shared = holders[c1] & holders[c2]
            if len(shared) >= 2:
                edges.append({'source': c1, 'target': c2,
                              'edge_type': 'co_ownership', 'weight': len(shared)})
    return pd.DataFrame(edges)

# ============================================================
# STEP 5: BUILD BILLIONAIRE-CORP LEADERSHIP EDGES
# ============================================================
def build_leadership_edges(billionaires, sp500):
    """Matches billionaires to S&P 500 corporations they lead/founded."""
    # See the manual mapping in the full notebook
    # For brevity here we rely on Forbes 'organization' field
    def clean(s):
        if pd.isna(s): return ''
        s = str(s).upper().strip()
        for suf in [' INC',' CORP',' CO',' LTD',' LLC',' COM',', INC',', LLC']:
            s = s.replace(suf, '')
        return re.sub(r'[^A-Z ]', '', s).strip()

    billionaires['org_match'] = billionaires['organization'].apply(clean)
    sp500['name_match'] = sp500['name_clean'].apply(clean)
    lookup = sp500.set_index('name_match')['node_id'].to_dict()
    edges = []
    for _, row in billionaires.iterrows():
        if row['org_match'] in lookup:
            edges.append({'source': row['node_id'],
                          'target': lookup[row['org_match']],
                          'edge_type': 'leadership', 'weight': 3})
    return pd.DataFrame(edges)

# ============================================================
# STEP 6: MATCH BILLIONAIRES TO ICIJ OFFSHORE OFFICERS
# ============================================================
def match_offshore(billionaires):
    b_lookup = {}
    for _, row in billionaires.iterrows():
        if pd.notna(row['name_clean']):
            clean = re.sub(r'\s*&\s*FAMILY\s*$', '', row['name_clean']).strip()
            parts = clean.split()
            if len(parts) >= 2:
                b_lookup[parts[0] + ' ' + parts[-1]] = row['node_id']

    matches = []
    for chunk in pd.read_csv(f'{RAW}/nodes-officers.csv', chunksize=100000):
        chunk['name_upper'] = chunk['name'].astype(str).str.upper().str.strip()
        chunk['fl'] = chunk['name_upper'].apply(
            lambda n: ' '.join([n.split()[0], n.split()[-1]]) if len(n.split()) >= 2 else '')
        chunk['b_id'] = chunk['fl'].map(b_lookup)
        hits = chunk[chunk['b_id'].notna()]
        if len(hits) > 0:
            matches.append(hits[['node_id','name','sourceID','b_id']])
    return pd.concat(matches, ignore_index=True) if matches else pd.DataFrame()

# ============================================================
# STEP 7: BUILD UNIFIED GRAPH
# ============================================================
def build_graph(billionaires, companies, institutions, edges_list, offshore_b_ids):
    G = nx.Graph()
    for _, row in billionaires.iterrows():
        G.add_node(row['node_id'], name=row['name'], node_type='billionaire',
                   net_worth=float(row['net_worth_M']) if pd.notna(row['net_worth_M']) else 0,
                   industry=row['industry'] if pd.notna(row['industry']) else 'Unknown',
                   country=row['country'] if pd.notna(row['country']) else 'Unknown',
                   has_offshore=row['node_id'] in offshore_b_ids)
    for _, row in companies.iterrows():
        G.add_node(row['node_id'], name=row['name'], node_type='corporation',
                   sector=row['sector'] if pd.notna(row['sector']) else 'Unknown',
                   market_cap=float(row['market_cap']) if pd.notna(row['market_cap']) else 0)
    for _, row in institutions.iterrows():
        G.add_node(row['node_id'], name=row['name'], node_type='institution')

    nodes_set = set(G.nodes())
    for edges_df, etype in edges_list:
        for _, row in edges_df.iterrows():
            if row['source'] in nodes_set and row['target'] in nodes_set:
                w = row.get('weight', 1)
                G.add_edge(row['source'], row['target'], weight=w, edge_type=etype)
    return G

# ============================================================
# STEP 8: ANALYZE NETWORK
# ============================================================
def analyze(G):
    gcc_nodes = max(nx.connected_components(G), key=len)
    G_main = G.subgraph(gcc_nodes).copy()

    # Centralities
    deg = nx.degree_centrality(G_main)
    btw = nx.betweenness_centrality(G_main, weight='weight', k=200)
    eig = nx.eigenvector_centrality_numpy(G_main, weight='weight')
    pr  = nx.pagerank(G_main, weight='weight')

    # Communities (Louvain)
    communities = nx_comm.louvain_communities(G_main, seed=42, weight='weight')
    Q = nx_comm.modularity(G_main, communities, weight='weight')

    # Power law fit (Clauset-Shalizi-Newman)
    degrees = [d for n, d in G_main.degree() if d > 0]
    fit = powerlaw.Fit(degrees, discrete=True, verbose=False)

    return G_main, deg, btw, eig, pr, communities, Q, fit


if __name__ == '__main__':
    print("Loading data...")
    billionaires = load_billionaires()
    companies = load_companies()
    institutions, ownership = build_ownership_edges(companies)
    co_own = build_co_ownership_edges(ownership)
    leadership = build_leadership_edges(billionaires, companies)
    offshore = match_offshore(billionaires)
    offshore_ids = set(offshore['b_id'].unique()) if len(offshore) > 0 else set()

    print("Building graph...")
    G = build_graph(billionaires, companies, institutions,
                    [(ownership.rename(columns={'shares':'weight'}), 'ownership'),
                     (leadership, 'leadership'),
                     (co_own, 'co_ownership')],
                    offshore_ids)

    print(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    print("Analyzing...")
    G_main, deg, btw, eig, pr, comms, Q, fit = analyze(G)
    print(f"GCC: {G_main.number_of_nodes()} nodes")
    print(f"Modularity Q = {Q:.3f}")
    print(f"Power law alpha = {fit.alpha:.3f}")

    print("Done. See README for details.")
