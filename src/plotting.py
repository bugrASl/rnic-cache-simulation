"""
Plotting Module for RNIC Cache Simulation
Author: bugrASl
-----------------------------------------------------------------------------
This file generates all the figures.
-----------------------------------------------------------------------------
FIGURE DESCRIPTIONS:
    1. fig12_scalability.png - Reproduction of paper's Figure 12
    2. fig14_latency.png - Reproduction of paper's Figure 14
    3. hit_rates.png - Cache hit rates vs QP count
    4. replacement_policy_with_prefetch.png - Replacement policy comparison WITH prefetch
    5. replacement_policy_no_prefetch.png - Replacement policy comparison WITHOUT prefetch
    6. replacement_policy_combined.png - Combined comparison (2x2 grid)
    7. traffic_pattern_with_prefetch.png - Traffic pattern comparison WITH prefetch
    8. traffic_pattern_no_prefetch.png - Traffic pattern comparison WITHOUT prefetch
    9. traffic_pattern_combined.png - Combined comparison (side by side)
=============================================================================
"""

import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict
import os

from simulator import SimulationResult, ReplacementPolicy
from traffic import TrafficPattern

# Style Setting
plt.style.use('seaborn-v0_8-whitegrid')

# Color palette
COLORS = {
    'proposed': '#2E86AB',      # Blue - for "with prefetch"
    'no_prefetch': '#E94F37',   # Red - for "without prefetch"
    'lru': '#2E86AB',           # Blue
    'fifo': '#E94F37',          # Red (changed from Orange for better contrast)
    'random': '#27AE60'         # Green
}

# Line styles for replacement policies (to make them distinguishable when overlapping)
POLICY_STYLES = {
    'lru': {'linestyle': '-', 'marker': 'o', 'linewidth': 2.5, 'markersize': 8},
    'fifo': {'linestyle': '--', 'marker': 's', 'linewidth': 2, 'markersize': 7},
    'random': {'linestyle': ':', 'marker': '^', 'linewidth': 2, 'markersize': 7}
}

# Traffic pattern colors
TRAFFIC_COLORS = {
    TrafficPattern.ROUND_ROBIN: '#2E86AB',  # Blue
    TrafficPattern.RANDOM: '#E94F37',        # Red
    TrafficPattern.HOTSPOT: '#F39C12',       # Orange
    TrafficPattern.BURSTY: '#27AE60',        # Green
    TrafficPattern.ZIPF: '#9B59B6'           # Purple
}


# FIGURE 12 REPRODUCTION - Throughput vs QP Count
def plot_scalability_comparison(
    results_with_prefetch: List[SimulationResult],
    results_without_prefetch: List[SimulationResult],
    output_path: str = "results/fig12_scalability.png"
):
    """
    Reproduce Figure 12 from paper: Throughput vs Number of QPs
    """
    # Create figure and axes
    fig, ax = plt.subplots(figsize=(10, 6))
    
    # Extract data from results
    qp_counts = [r.num_qps for r in results_with_prefetch]
    throughput_with = [r.effective_throughput_gbps for r in results_with_prefetch]
    throughput_without = [r.effective_throughput_gbps for r in results_without_prefetch]
    
    # Plot both lines
    ax.plot(qp_counts, throughput_with, 'o-', color=COLORS['proposed'], 
            linewidth=2, markersize=8, label='With Prefetch (Proposed)')
    
    ax.plot(qp_counts, throughput_without, 's--', color=COLORS['no_prefetch'],
            linewidth=2, markersize=8, label='Without Prefetch')
    
    # Add a reference line at 90 Gbps
    ax.axhline(y=90, color='gray', linestyle=':', alpha=0.7, label='90 Gbps Target')
    
    # Set logarithmic scale for X-axis (128, 256, 512, ... 64K)
    ax.set_xscale('log', base=2)
    
    # Labels and title
    ax.set_xlabel('Number of QP Connections', fontsize=12)
    ax.set_ylabel('Aggregate Throughput (Gbps)', fontsize=12)
    ax.set_title('Connection Scalability Test Results\n(Reproduction of Paper Fig. 12)', fontsize=14)
    
    # Legend and grid
    ax.legend(loc='lower left', fontsize=10)
    ax.set_ylim(0, 105)  # Y-axis from 0 to 105 Gbps
    ax.grid(True, alpha=0.3)
    
    # Custom X-axis tick labels (show "32K" instead of "32768")
    ax.set_xticks(qp_counts)
    ax.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    # Save the figure
    plt.tight_layout()  # Adjust spacing to prevent labels from being cut off
    os.makedirs(os.path.dirname(output_path), exist_ok=True)  # Create directory if needed
    plt.savefig(output_path, dpi=150, bbox_inches='tight')  # dpi=150 for good quality
    plt.close()  # Close to free memory
    
    print(f"Saved: {output_path}")


# HIT RATES PLOT - Shows cache behavior in detail
def plot_hit_rates(
    results_with_prefetch: List[SimulationResult],
    results_without_prefetch: List[SimulationResult],
    output_path: str = "results/hit_rates.png"
):
    """
    Plot cache hit rates vs number of QPs.
    """
    # Create 2x2 grid of subplots (one for each cache type)
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    
    qp_counts = [r.num_qps for r in results_with_prefetch]
    
    cache_data = [
        ('QPC Cache', 'qpc_hit_rate', axes[0, 0]),  # Top-left
        ('WQE Cache', 'wqe_hit_rate', axes[0, 1]),  # Top-right
        ('MR Cache', 'mr_hit_rate', axes[1, 0]),    # Bottom-left
        ('CQC Cache', 'cqc_hit_rate', axes[1, 1])   # Bottom-right
    ]
    
    for title, attr, ax in cache_data:
        hit_with = [getattr(r, attr) * 100 for r in results_with_prefetch]
        hit_without = [getattr(r, attr) * 100 for r in results_without_prefetch]
        
        # Plot both lines
        ax.plot(qp_counts, hit_with, 'o-', color=COLORS['proposed'],
                linewidth=2, markersize=6, label='With Prefetch')
        ax.plot(qp_counts, hit_without, 's--', color=COLORS['no_prefetch'],
                linewidth=2, markersize=6, label='Without Prefetch')
        
        # Formatting
        ax.set_xscale('log', base=2)
        ax.set_xlabel('Number of QPs')
        ax.set_ylabel('Hit Rate (%)')
        ax.set_title(title)
        ax.legend(loc='lower left')
        ax.set_ylim(0, 105)
        ax.grid(True, alpha=0.3)
        ax.set_xticks(qp_counts)
        ax.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts], 
                          rotation=45)  # Rotate labels to fit
    
    # Add overall title
    plt.suptitle('Cache Hit Rates vs Number of QP Connections', fontsize=14, y=1.02)
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


# FIGURE 14 REPRODUCTION - Latency histogram
def plot_latency_histogram(
    results: List[SimulationResult],
    output_path: str = "results/fig14_latency.png"
):
    """
    Reproduce Figure 14: Cache request average acquisition time.
    """

    fig, ax = plt.subplots(figsize=(10, 6))
    
    qp_counts = [r.num_qps for r in results]
    latencies = [r.avg_qpc_latency for r in results]
    
    # Bar positions
    x = np.arange(len(qp_counts))
    width = 0.6
    
    # Create bar chart
    bars = ax.bar(x, latencies, width, color=COLORS['proposed'], edgecolor='black')
    
    # Labels
    ax.set_xlabel('Number of QPs', fontsize=12)
    ax.set_ylabel('Average Acquisition Time (cycles)', fontsize=12)
    ax.set_title('Cache Request Average Acquisition Time\n(Reproduction of Paper Fig. 14)', fontsize=14)
    ax.set_xticks(x)
    ax.set_xticklabels([f'{qp//1000}K' if qp >= 1000 else str(qp) for qp in qp_counts])
    
    # Add value labels on top of each bar
    for bar, lat in zip(bars, latencies):
        height = bar.get_height()
        ax.annotate(f'{lat:.1f}',
                   xy=(bar.get_x() + bar.get_width() / 2, height),
                   xytext=(0, 3),  # 3 points above the bar
                   textcoords="offset points",
                   ha='center', va='bottom', fontsize=9)
    
    ax.set_ylim(0, max(latencies) * 1.2)
    ax.grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


#  Replacement Policy Comparison
def plot_replacement_policy_comparison(
    results: Dict[ReplacementPolicy, List[SimulationResult]],
    output_path: str = "results/replacement_policy_comparison.png",
    prefetch_enabled: bool = True
):
    """
    Compare different replacement policies.
    
    Parameters:
        results : Dict mapping policy -> list of results
        output_path : Where to save the figure
        prefetch_enabled : Whether this is with or without prefetch (for title)
    """

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    
    # Get QP counts from first policy's results
    first_policy = list(results.keys())[0]
    qp_counts = [r.num_qps for r in results[first_policy]]
    
    # Color for each policy
    policy_colors = {
        ReplacementPolicy.LRU: COLORS['lru'],
        ReplacementPolicy.FIFO: COLORS['fifo'],
        ReplacementPolicy.RANDOM: COLORS['random']
    }
    
    # Style for each policy (different line styles and markers)
    policy_styles = {
        ReplacementPolicy.LRU: POLICY_STYLES['lru'],
        ReplacementPolicy.FIFO: POLICY_STYLES['fifo'],
        ReplacementPolicy.RANDOM: POLICY_STYLES['random']
    }
    
    prefetch_str = "With Prefetch" if prefetch_enabled else "Without Prefetch"
    
    # Left plot: Throughput comparison
    ax1 = axes[0]
    for policy, policy_results in results.items():
        throughputs = [r.effective_throughput_gbps for r in policy_results]
        style = policy_styles[policy]
        ax1.plot(qp_counts, throughputs, 
                color=policy_colors[policy],
                linestyle=style['linestyle'],
                marker=style['marker'],
                linewidth=style['linewidth'],
                markersize=style['markersize'],
                label=policy.value.upper())
    
    ax1.set_xscale('log', base=2)
    ax1.set_xlabel('Number of QPs')
    ax1.set_ylabel('Throughput (Gbps)')
    ax1.set_title(f'Throughput vs Replacement Policy\n({prefetch_str})')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0, 105)
    ax1.set_xticks(qp_counts)
    ax1.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    # Right plot: Hit Rate comparison
    ax2 = axes[1]
    for policy, policy_results in results.items():
        hit_rates = [r.qpc_hit_rate * 100 for r in policy_results]
        style = policy_styles[policy]
        ax2.plot(qp_counts, hit_rates, 
                color=policy_colors[policy],
                linestyle=style['linestyle'],
                marker=style['marker'],
                linewidth=style['linewidth'],
                markersize=style['markersize'],
                label=policy.value.upper())
    
    ax2.set_xscale('log', base=2)
    ax2.set_xlabel('Number of QPs')
    ax2.set_ylabel('QPC Hit Rate (%)')
    ax2.set_title(f'Cache Hit Rate vs Replacement Policy\n({prefetch_str})')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(0, 105)
    ax2.set_xticks(qp_counts)
    ax2.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plt.suptitle(f'Replacement Policy Analysis - {prefetch_str}', fontsize=14, y=1.02)
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


# Replacement Policy - Combined Plot (WITH and WITHOUT prefetch)
def plot_replacement_policy_combined(
    results_with: Dict[ReplacementPolicy, List[SimulationResult]],
    results_without: Dict[ReplacementPolicy, List[SimulationResult]],
    output_path: str = "results/replacement_policy_combined.png"
):
    """
    Combined plot showing replacement policies With and Without prefetch.
    
    This creates a 2x2 grid:
        Top row: With prefetch (throughput, hit rate)
        Bottom row: Without prefetch (throughput, hit rate)
    """
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    first_policy = list(results_with.keys())[0]
    qp_counts = [r.num_qps for r in results_with[first_policy]]
    
    policy_colors = {
        ReplacementPolicy.LRU: COLORS['lru'],
        ReplacementPolicy.FIFO: COLORS['fifo'],
        ReplacementPolicy.RANDOM: COLORS['random']
    }
    
    # Style for each policy (different line styles and markers)
    policy_styles = {
        ReplacementPolicy.LRU: POLICY_STYLES['lru'],
        ReplacementPolicy.FIFO: POLICY_STYLES['fifo'],
        ReplacementPolicy.RANDOM: POLICY_STYLES['random']
    }
    
    # Helper function to plot with consistent style
    def plot_with_style(ax, policy, data_list, data_attr='effective_throughput_gbps', scale=1):
        for policy_enum, policy_results in data_list.items():
            if data_attr == 'qpc_hit_rate':
                values = [getattr(r, data_attr) * 100 for r in policy_results]
            else:
                values = [getattr(r, data_attr) * scale for r in policy_results]
            style = policy_styles[policy_enum]
            ax.plot(qp_counts, values,
                    color=policy_colors[policy_enum],
                    linestyle=style['linestyle'],
                    marker=style['marker'],
                    linewidth=style['linewidth'],
                    markersize=style['markersize'],
                    label=policy_enum.value.upper())
    
    # Top row: WITH prefetch
    ax1, ax2 = axes[0]
    plot_with_style(ax1, None, results_with, 'effective_throughput_gbps')
    ax1.set_xscale('log', base=2)
    ax1.set_xlabel('Number of QPs')
    ax1.set_ylabel('Throughput (Gbps)')
    ax1.set_title('Throughput - With Prefetch')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0, 105)
    ax1.set_xticks(qp_counts)
    ax1.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plot_with_style(ax2, None, results_with, 'qpc_hit_rate')
    ax2.set_xscale('log', base=2)
    ax2.set_xlabel('Number of QPs')
    ax2.set_ylabel('QPC Hit Rate (%)')
    ax2.set_title('Hit Rate - With Prefetch')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(0, 105)
    ax2.set_xticks(qp_counts)
    ax2.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    # Bottom row: WITHOUT prefetch
    ax3, ax4 = axes[1]
    plot_with_style(ax3, None, results_without, 'effective_throughput_gbps')
    ax3.set_xscale('log', base=2)
    ax3.set_xlabel('Number of QPs')
    ax3.set_ylabel('Throughput (Gbps)')
    ax3.set_title('Throughput - Without Prefetch')
    ax3.legend()
    ax3.grid(True, alpha=0.3)
    ax3.set_ylim(0, 105)
    ax3.set_xticks(qp_counts)
    ax3.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plot_with_style(ax4, None, results_without, 'qpc_hit_rate')
    ax4.set_xscale('log', base=2)
    ax4.set_xlabel('Number of QPs')
    ax4.set_ylabel('QPC Hit Rate (%)')
    ax4.set_title('Hit Rate - Without Prefetch')
    ax4.legend()
    ax4.grid(True, alpha=0.3)
    ax4.set_ylim(0, 105)
    ax4.set_xticks(qp_counts)
    ax4.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plt.suptitle('Replacement Policy Comparison: With vs Without Prefetch', fontsize=14, y=1.02)
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


# Traffic Pattern Comparison
def plot_traffic_pattern_comparison(
    results: Dict[TrafficPattern, List[SimulationResult]],
    output_path: str = "results/traffic_pattern_comparison.png",
    prefetch_enabled: bool = True
):
    """
    Compare different traffic patterns.
    
    Parameters:
        results : Dict mapping pattern -> list of results
        output_path : Where to save the figure
        prefetch_enabled : Whether this is with or without prefetch (for title)
    """
    fig, ax = plt.subplots(figsize=(10, 6))
    
    first_pattern = list(results.keys())[0]
    qp_counts = [r.num_qps for r in results[first_pattern]]
    
    prefetch_str = "With Prefetch" if prefetch_enabled else "Without Prefetch"
    
    for pattern, pattern_results in results.items():
        throughputs = [r.effective_throughput_gbps for r in pattern_results]
        label = pattern.value.replace('_', ' ').title()
        ax.plot(qp_counts, throughputs, 'o-', color=TRAFFIC_COLORS[pattern],
                linewidth=2, markersize=6, label=label)
    
    ax.set_xscale('log', base=2)
    ax.set_xlabel('Number of QPs', fontsize=12)
    ax.set_ylabel('Throughput (Gbps)', fontsize=12)
    ax.set_title(f'Throughput Under Different Traffic Patterns\n({prefetch_str})', fontsize=14)
    ax.legend(loc='lower left')
    ax.grid(True, alpha=0.3)
    ax.set_ylim(0, 105)
    ax.set_xticks(qp_counts)
    ax.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


# Traffic Pattern - Combined Plot (WITH and WITHOUT prefetch)
def plot_traffic_pattern_combined(
    results_with: Dict[TrafficPattern, List[SimulationResult]],
    results_without: Dict[TrafficPattern, List[SimulationResult]],
    output_path: str = "results/traffic_pattern_combined.png"
):
    """
    Combined plot showing traffic patterns WITH and WITHOUT prefetch.
    
    This creates a side-by-side comparison:
        Left: With prefetch
        Right: Without prefetch
    """
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    
    first_pattern = list(results_with.keys())[0]
    qp_counts = [r.num_qps for r in results_with[first_pattern]]
    
    # Left: WITH prefetch
    ax1 = axes[0]
    for pattern, pattern_results in results_with.items():
        throughputs = [r.effective_throughput_gbps for r in pattern_results]
        label = pattern.value.replace('_', ' ').title()
        ax1.plot(qp_counts, throughputs, 'o-', color=TRAFFIC_COLORS[pattern],
                linewidth=2, markersize=6, label=label)
    
    ax1.set_xscale('log', base=2)
    ax1.set_xlabel('Number of QPs', fontsize=12)
    ax1.set_ylabel('Throughput (Gbps)', fontsize=12)
    ax1.set_title('With Prefetch', fontsize=14)
    ax1.legend(loc='lower left')
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0, 105)
    ax1.set_xticks(qp_counts)
    ax1.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    # Right: WITHOUT prefetch
    ax2 = axes[1]
    for pattern, pattern_results in results_without.items():
        throughputs = [r.effective_throughput_gbps for r in pattern_results]
        label = pattern.value.replace('_', ' ').title()
        ax2.plot(qp_counts, throughputs, 'o-', color=TRAFFIC_COLORS[pattern],
                linewidth=2, markersize=6, label=label)
    
    ax2.set_xscale('log', base=2)
    ax2.set_xlabel('Number of QPs', fontsize=12)
    ax2.set_ylabel('Throughput (Gbps)', fontsize=12)
    ax2.set_title('Without Prefetch', fontsize=14)
    ax2.legend(loc='lower left')
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(0, 105)
    ax2.set_xticks(qp_counts)
    ax2.set_xticklabels([f'{x//1000}K' if x >= 1000 else str(x) for x in qp_counts])
    
    plt.suptitle('Traffic Pattern Comparison: With vs Without Prefetch', fontsize=14, y=1.02)
    
    plt.tight_layout()
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"Saved: {output_path}")


# SUMMARY TABLE - Text output
def create_summary_table(
    results_with_prefetch: List[SimulationResult],
    results_without_prefetch: List[SimulationResult],
    output_path: str = "results/summary_table.txt"
):
    """
    Create a text summary table of results.
    """

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # Get simulation parameters from first result
    first_result = results_with_prefetch[0]
    traffic_pattern = first_result.traffic_pattern.value.replace('_', ' ').title()
    replacement_policy = first_result.replacement_policy.value.upper()
    
    with open(output_path, 'w') as f:
        f.write("=" * 100 + "\n")
        f.write("RNIC Cache Simulation Results Summary\n")
        f.write("=" * 100 + "\n\n")
        
        # Simulation parameters
        f.write("SIMULATION PARAMETERS:\n")
        f.write(f"  Traffic Pattern    : {traffic_pattern}\n")
        f.write(f"  Replacement Policy : {replacement_policy}\n")
        f.write(f"  Cache Capacity     : {first_result.cache_capacity} entries\n")
        f.write(f"  Packets Simulated  : {first_result.num_packets}\n\n")
        
        # Cache sizes breakdown
        f.write("CACHE CONFIGURATION (from paper Table IV):\n")
        f.write("  QPC L2: 4-way, 512 sets = 2048 entries (hit: 13cy, miss: 200cy)\n")
        f.write("  QPC L1: 2-way, 256 sets = 512 entries  (hit: 5cy,  miss: 13cy)\n")
        f.write("  WQE:    4-way, 512 sets = 2048 entries (hit: 13cy, miss: 200cy)\n")
        f.write("  MR:     4-way, 512 sets = 2048 entries (hit: 13cy, miss: 200cy)\n")
        f.write("  CQC:    4-way, 512 sets = 2048 entries (hit: 5cy,  miss: 200cy)\n\n")
        
        # Table header
        f.write("WITH PREFETCH:\n")
        f.write("-" * 100 + "\n")
        f.write(f"{'QPs':>8} {'Throughput':>12} {'QPC Hit':>10} {'WQE Hit':>10} {'MR Hit':>10} {'CQC Hit':>10} {'Avg Lat':>10}\n")
        f.write("-" * 100 + "\n")
        
        # Table rows for with prefetch
        for r in results_with_prefetch:
            f.write(f"{r.num_qps:>8} {r.effective_throughput_gbps:>10.1f}Gb {r.qpc_hit_rate:>9.1%} "
                   f"{r.wqe_hit_rate:>9.1%} {r.mr_hit_rate:>9.1%} {r.cqc_hit_rate:>9.1%} "
                   f"{r.avg_total_latency:>8.1f}cy\n")
        
        f.write("\n\nWITHOUT PREFETCH:\n")
        f.write("-" * 100 + "\n")
        f.write(f"{'QPs':>8} {'Throughput':>12} {'QPC Hit':>10} {'WQE Hit':>10} {'MR Hit':>10} {'CQC Hit':>10} {'Avg Lat':>10}\n")
        f.write("-" * 100 + "\n")
        
        # Table rows for without prefetch
        for r in results_without_prefetch:
            f.write(f"{r.num_qps:>8} {r.effective_throughput_gbps:>10.1f}Gb {r.qpc_hit_rate:>9.1%} "
                   f"{r.wqe_hit_rate:>9.1%} {r.mr_hit_rate:>9.1%} {r.cqc_hit_rate:>9.1%} "
                   f"{r.avg_total_latency:>8.1f}cy\n")
        
        f.write("\n" + "=" * 100 + "\n")
        f.write("OBSERVATIONS:\n")
        f.write("  - WQE hit rate is 0% without prefetch because each WQE is unique (never reused)\n")
        f.write("  - QPC/MR/CQC maintain high hit rates until QPs exceed cache capacity (~2K entries)\n")
        f.write("  - At 4K+ QPs: working set >> cache size, causing cache thrashing\n")
        f.write("  - With prefetch: 100% hit rate maintained regardless of QP count\n")
        f.write("=" * 100 + "\n")
        
    print(f"Saved: {output_path}")
