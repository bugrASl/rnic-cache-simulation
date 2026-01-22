#!/usr/bin/env python3
"""
RNIC Cache Simulation - Main Experiment Runner
Author: bugrASl
----------------------------------------------------------------------------
This script runs all the experiments and generates figures.

EXPERIMENTS:
    1. Scalability Test (Figure 12 reproduction)
       - Throughput vs number of QPs
       - Compare WITH and WITHOUT prefetch
    
    2. Replacement Policy Comparison (Extension)
       - LRU vs FIFO vs RANDOM
       - Both WITH and WITHOUT prefetch
    
    3. Traffic Pattern Analysis (Extension)
       - Round-Robin, Random, Hotspot, Bursty, Zipf
       - Both WITH and WITHOUT prefetch

USAGE:
    python run_experiments.py          # Full experiments
    python run_experiments.py --quick  # Quick test (fewer QPs, fewer packets)
============================================================================
"""

import sys
import os
import time
from datetime import datetime

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from simulator import (
    run_scalability_experiment,
    run_replacement_policy_comparison,
    run_traffic_pattern_comparison,
    RNICSimulator,
    SimulationResult
)
from traffic import TrafficConfig, TrafficPattern
from cache import ReplacementPolicy
from plotting import (
    plot_scalability_comparison,
    plot_hit_rates,
    plot_latency_histogram,
    plot_replacement_policy_comparison,
    plot_replacement_policy_combined,
    plot_traffic_pattern_comparison,
    plot_traffic_pattern_combined,
    create_summary_table
)


def print_header():
    print("=" * 60)
    print("RNIC Cache Scalability Simulation")
    print("Based on: 'A High-Performance RDMA NIC With Ultrahighly")
    print("          Scalable Connections' (IEEE TCAD 2025)")
    print("=" * 60)
    print(f"Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


def print_quick_results(results_with, results_without):
    print("\n" + "=" * 60)
    print("QUICK RESULTS SUMMARY")
    print("=" * 60)
    print()
    print(f"{'QPs':>8} {'With Prefetch':>15} {'No Prefetch':>15} {'Difference':>12}")
    print("-" * 55)
    
    total_improvement = 0
    for r_with, r_without in zip(results_with, results_without):
        diff = r_with.effective_throughput_gbps - r_without.effective_throughput_gbps
        total_improvement += diff
        print(f"{r_with.num_qps:>8} {r_with.effective_throughput_gbps:>13.1f} Gb "
              f"{r_without.effective_throughput_gbps:>13.1f} Gb {diff:>+10.1f} Gb")
    
    print("-" * 55)
    avg_improvement = total_improvement / len(results_with)
    print(f"Average throughput improvement with prefetch: {avg_improvement:+.1f} Gbps")
    
    # Calculate degradation at max QPs
    max_with = results_with[-1].effective_throughput_gbps
    max_without = results_without[-1].effective_throughput_gbps
    degradation = (max_with - max_without) / max_with * 100
    print(f"Throughput drop at max QPs: {degradation:.1f}% (paper claims ~50%)")


def run_all_experiments(quick_mode=False):
    """Run all experiments and generate figures."""
    
    # Configuration
    if quick_mode:
        print("\nRunning in QUICK MODE (fewer QPs, fewer packets)")
        qp_counts = [128, 512, 2048, 8192, 32768]
        num_packets = 50000
    else:
        print("\nRunning FULL experiments (this may take several minutes)")
        qp_counts = [128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]
        num_packets = 100000
    
    print(f"QP counts to test: {qp_counts}")
    print(f"Packets per simulation: {num_packets}")
    
    results_dir = os.path.join(os.path.dirname(__file__), 'results')
    os.makedirs(results_dir, exist_ok=True)
    
    # EXPERIMENT 1: Scalability Test (Figure 12 reproduction)
    print("\n" + "-" * 60)
    print("EXPERIMENT 1: Scalability Test (Figure 12 reproduction)")
    print("-" * 60)
    
    start_time = time.time()
    results_with_prefetch, results_without_prefetch = run_scalability_experiment(
        qp_counts=qp_counts,
        num_packets=num_packets,
        traffic_pattern=TrafficPattern.ROUND_ROBIN
    )
    elapsed = time.time() - start_time
    print(f"Completed in {elapsed:.1f} seconds")
    
    # Generate figures
    plot_scalability_comparison(
        results_with_prefetch, results_without_prefetch,
        output_path=os.path.join(results_dir, "fig12_scalability.png")
    )
    
    plot_hit_rates(
        results_with_prefetch, results_without_prefetch,
        output_path=os.path.join(results_dir, "hit_rates.png")
    )
    
    plot_latency_histogram(
        results_with_prefetch,
        output_path=os.path.join(results_dir, "fig14_latency.png")
    )
    
    create_summary_table(
        results_with_prefetch, results_without_prefetch,
        output_path=os.path.join(results_dir, "summary_table.txt")
    )
    
    # =================================================================
    # EXPERIMENT 2: Replacement Policy Comparison (Extension)
    # Both WITH and WITHOUT prefetch!
    # =================================================================
    print("\n" + "-" * 60)
    print("EXPERIMENT 2: Replacement Policy Comparison (Extension)")
    print("-" * 60)
    
    start_time = time.time()
    
    # With prefetch
    print("Testing WITH prefetch")
    policy_results_with = run_replacement_policy_comparison(
        qp_counts=qp_counts,
        num_packets=num_packets,
        traffic_pattern=TrafficPattern.ROUND_ROBIN,
        prefetch_enabled=True
    )
    
    # Without prefetch
    print("Testing WITHOUT prefetch")
    policy_results_without = run_replacement_policy_comparison(
        qp_counts=qp_counts,
        num_packets=num_packets,
        traffic_pattern=TrafficPattern.ROUND_ROBIN,
        prefetch_enabled=False
    )
    
    elapsed = time.time() - start_time
    print(f"Completed in {elapsed:.1f} seconds")
    
    # Generate separate plots
    plot_replacement_policy_comparison(
        policy_results_with,
        output_path=os.path.join(results_dir, "replacement_policy_with_prefetch.png"),
        prefetch_enabled=True
    )
    
    plot_replacement_policy_comparison(
        policy_results_without,
        output_path=os.path.join(results_dir, "replacement_policy_no_prefetch.png"),
        prefetch_enabled=False
    )
    
    # Generate combined plot
    plot_replacement_policy_combined(
        policy_results_with, policy_results_without,
        output_path=os.path.join(results_dir, "replacement_policy_combined.png")
    )
    
    # EXPERIMENT 3: Traffic Pattern Analysis (Extension)
    print("\n" + "-" * 60)
    print("EXPERIMENT 3: Traffic Pattern Analysis (Extension)")
    print("-" * 60)
    
    start_time = time.time()
    
    # With prefetch
    print("Testing WITH prefetch")
    traffic_results_with = run_traffic_pattern_comparison(
        qp_counts=qp_counts,
        num_packets=num_packets,
        prefetch_enabled=True
    )
    
    # Without prefetch
    print("Testing WITHOUT prefetch")
    traffic_results_without = run_traffic_pattern_comparison(
        qp_counts=qp_counts,
        num_packets=num_packets,
        prefetch_enabled=False
    )
    
    elapsed = time.time() - start_time
    print(f"Completed in {elapsed:.1f} seconds")
    
    # Generate separate plots
    plot_traffic_pattern_comparison(
        traffic_results_with,
        output_path=os.path.join(results_dir, "traffic_pattern_with_prefetch.png"),
        prefetch_enabled=True
    )
    
    plot_traffic_pattern_comparison(
        traffic_results_without,
        output_path=os.path.join(results_dir, "traffic_pattern_no_prefetch.png"),
        prefetch_enabled=False
    )
    
    # Generate combined plot
    plot_traffic_pattern_combined(
        traffic_results_with, traffic_results_without,
        output_path=os.path.join(results_dir, "traffic_pattern_combined.png")
    )
    
    # Final Summary
    print("\n" + "=" * 60)
    print("SIMULATION COMPLETE")
    print("=" * 60)
    print(f"End time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # List generated files
    print("\nGenerated files:")
    for f in sorted(os.listdir(results_dir)):
        fpath = os.path.join(results_dir, f)
        size_kb = os.path.getsize(fpath) / 1024
        print(f"  {f} ({size_kb:.1f} KB)")
    
    # Print quick results
    print_quick_results(results_with_prefetch, results_without_prefetch)
    
    return results_with_prefetch, results_without_prefetch


if __name__ == "__main__":
    print_header()
    
    # Check for --quick flag
    quick_mode = "--quick" in sys.argv
    
    # Run experiments
    run_all_experiments(quick_mode=quick_mode)
