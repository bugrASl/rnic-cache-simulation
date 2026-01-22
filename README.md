# RNIC Cache Scalability Simulation

## EE5410 Course Project

**Based on:** "A High-Performance RDMA NIC With Ultrahighly Scalable Connections"  
*IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems, Vol. 44, No. 1, Jan. 2025*

---

## Project Overview

This simulation models the cache behavior of a high-performance RDMA NIC (RNIC) to study how cache design affects connection scalability. The paper proposes a multilevel cache architecture with chain prefetching to support 64K QP connections without performance degradation.

### What This Simulation Does

1. **Reproduces Paper Results (Figures 12 & 14)**
   - Throughput vs. number of QP connections
   - Cache hit rates with/without prefetching
   - Average cache access latency

2. **Extended Analysis**
   - Comparison of replacement policies (LRU vs FIFO vs Random)
   - Analysis under different traffic patterns (Round-Robin, Random, Hotspot, Zipf, Bursty)

---

## Quick Start

```bash
# Install dependencies
pip install numpy matplotlib --break-system-packages

# Run quick test (faster, fewer QPs)
python run_experiments.py --quick

# Run full simulation
python run_experiments.py
```

---

## Project Structure

```
rnic_cache_sim/
├── src/
│   ├── cache.py          # Set-associative cache implementation
│   ├── traffic.py        # Traffic pattern generators
│   ├── simulator.py      # Main RNIC simulation engine
│   └── plotting.py       # Figure generation
├── results/              # Output figures and data
├── run_experiments.py    # Main experiment runner
└── README.md
```

---

## Cache Configuration (From Paper Table IV)

| Cache    | Associativity | Sets  | Entries | Hit Latency | Miss Latency |
|----------|--------------|-------|---------|-------------|--------------|
| QPC L2   | 4-way        | 512   | 2,048   | 13 cycles   | 200 cycles   |
| QPC L1   | 2-way        | 256   | 512     | 5 cycles    | 13 cycles    |
| CQC      | 4-way        | 512   | 2,048   | 5 cycles    | 200 cycles   |
| WQE      | 4-way        | 512   | 2,048   | 13 cycles   | 200 cycles   |
| MR       | 4-way        | 512   | 2,048   | 13 cycles   | 200 cycles   |

**Total Cache Capacity:** 8,704 entries

---

## Key Paper Claims Validated

1. **Throughput maintained at 100 Gbps** from 128 to 64K QPs with prefetching ✓
2. **Throughput drops significantly** without prefetching when QPs exceed cache capacity ✓
3. **WQE hit rate = 0% without prefetch** (each WQE is unique, never reused) ✓
4. **Cache latency stable** (~41 cycles average) regardless of QP count ✓

---

## Generated Figures

### Paper Reproductions
- `fig12_scalability.png` - Throughput vs QP connections
- `fig14_latency.png` - Average cache acquisition latency
- `hit_rates.png` - Cache hit rates for all cache types

### Extended Analysis
- `replacement_policy_combined.png` - LRU vs FIFO vs Random comparison
- `replacement_policy_with_prefetch.png` - Policies with prefetch enabled
- `replacement_policy_no_prefetch.png` - Policies without prefetch
- `traffic_pattern_combined.png` - Traffic pattern comparison
- `traffic_pattern_with_prefetch.png` - Patterns with prefetch enabled
- `traffic_pattern_no_prefetch.png` - Patterns without prefetch

---

## Key Findings

1. **WQE Uniqueness:** Each WQE is consumed exactly once, making prefetch essential (not optional)

2. **Replacement Policy Independence:** With prefetch enabled, LRU/FIFO/Random all perform identically

3. **Traffic Pattern Robustness:** Prefetch provides consistent 100 Gbps across all tested patterns

4. **Capacity Threshold:** Sharp performance cliff at ~4K QPs when working set exceeds cache capacity

---

## Simulation Assumptions

1. Simplified model - does not simulate actual RDMA protocol details
2. Packet processing abstracted to cache accesses
3. Prefetch modeled as completing before data is needed
4. No network congestion or flow control modeled
5. Single RNIC configuration

These assumptions are reasonable for demonstrating cache scalability concepts while keeping the simulation tractable.
