"""
RNIC Simulation Engine
Author: bugrASl
----------------------------------------------------------------------------
This is the MAIN simulation engine that ties everything together:
    1. Creates the caches (from cache.py)
    2. Generates traffic (from traffic.py)
    3. Simulates packet processing with cache accesses
    4. Calculates throughput and other metrics
----------------------------------------------------------------------------
EXPECTATIONS:
The paper's RNIC processes packets like this:

    Packet arrives -> Look up QPC -> Look up WQE -> Look up MR -> Process -> Update CQC
                      [QPC Cache]    [WQE Cache]    [MR Cache]

The TX_Scheduler looks ahead and loads contexts BEFORE they're needed.
This hides the slow PCIe latency because by the time we need the data,
it's already in cache.

    Without prefetch: Request -> Wait 200 cycles -> Data arrives â†’ Process
    With prefetch:    Request -> Data already here -> Process immediately
----------------------------------------------------------------------------
SIMULATION METRICS:
    - How many packets per second can we process?
    - How does this change with different numbers of QP connections?
    - What happens when we turn off prefetch?
    - How do different replacement policies (LRU, FIFO, Random) affect performance?
============================================================================
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import copy

# Import our other modules
from cache import (
    SetAssociativeCache, CacheConfig, CacheStats,
    create_paper_caches, ReplacementPolicy, PAPER_CACHE_CONFIGS
)
from traffic import TrafficGenerator, TrafficConfig, TrafficPattern


@dataclass
class SimulationResult:
    """
    Results from one simulation run.
    """

    # Input parameters
    num_qps             : int               # Number of QP connections
    num_packets         : int               # Packets simulated
    traffic_pattern     : TrafficPattern    # Which traffic pattern
    prefetch_enabled    : bool              # Was prefetch on?
    replacement_policy  : ReplacementPolicy # Which cache replacement policy
    
    # Cache performance metrics
    qpc_hit_rate: float = 0.0   # QPC cache hit rate (0.0 to 1.0)
    cqc_hit_rate: float = 0.0   # CQC cache hit rate
    wqe_hit_rate: float = 0.0   # WQE cache hit rate
    mr_hit_rate : float = 0.0   # MR cache hit rate
    
    # Latency metrics
    avg_qpc_latency     : float = 0.0   # Average QPC access latency (cycles)
    avg_total_latency   : float = 0.0   # Average total packet processing latency
    
    # Throughput metrics
    total_cycles                : int = 0       # Total clock cycles consumed
    effective_throughput_gbps   : float = 0.0   # Throughput in Gbps
    message_rate_mrps           : float = 0.0   # Million messages per second
    
    # For reference
    cache_capacity: int = 0  # Total cache entries (sum of all caches)


class RNICSimulator:
    """
    Main simulation class.
    
    Mechanism:
        1. Create caches with the paper's configuration
        2. For each packet in the traffic stream:
            a. Look up QPC (always)
            b. Look up WQE (if needed)
            c. Look up MR (if needed)
            d. Look up CQC (if completion)
        3. Track latencies and compute throughput
    """
    
    # CONSTANTS FROM THE PAPER
    CLOCK_FREQ_MHZ      = 320   # 320 MHz clock (paper section V)
    PACKET_SIZE_BYTES   = 4096  # Assume 4KB packets for throughput calculation
    MAX_THROUGHPUT_GBPS = 100   # 100 Gbps line rate (QSFP28 interface)
    
    def __init__(self, 
                 prefetch_enabled: bool = True,
                 replacement_policy: ReplacementPolicy = ReplacementPolicy.LRU,
                 prefetch_depth: int = 16):
        """
        Initialize the simulator.
        
        Parameters:
            prefetch_enabled : bool
                Whether the prefetch chain is active. 
                True = paper's proposed design
                False = naive design without prefetch
        
            replacement_policy : ReplacementPolicy
                Which cache replacement policy to use.
                The paper uses LRU, but we can experiment with others too as well
            
            prefetch_depth : int
                How many packets ahead to prefetch.
                Controls how deep the prefetch pipeline is.
        """

        self.prefetch_enabled = prefetch_enabled
        self.replacement_policy = replacement_policy
        self.prefetch_depth = prefetch_depth
        
        # Create all the caches with paper's configuration
        self.caches = create_paper_caches(replacement_policy)
        
        # Track WQE indices - CRITICAL: Each operation uses a NEW WQE!
        # This is why WQE hit rate = 0% without prefetch
        self.wqe_indices: Dict[int, int] = {}
        
    def reset(self):
        """
        Reset the simulator for a new experiment.
        Clears all caches and WQE tracking state.
        """

        for cache in self.caches.values():
            cache.clear()
        self.wqe_indices = {}
    
    def _get_unique_wqe_address(self, qp: int) -> int:
        """
        Get a UNIQUE WQE address for this QP.
        
        Address format: qp * 100000 + wqe_index
        This ensures each QP has its own WQE address space.
        """
        if qp not in self.wqe_indices:
            self.wqe_indices[qp] = 0
        
        # Each access gets a UNIQUE address (incrementing index)
        addr = qp * 100000 + self.wqe_indices[qp]
        self.wqe_indices[qp] += 1
        return addr
    
    def _prefetch_for_packet(self, qp: int, wqe_addr: int, need_wqe: bool, 
                              need_mr: bool, need_cqc: bool):
        """
        Prefetch all contexts needed for a packet.
        
        This simulates the chain prefetch from the paper (Fig. 10):
            QPN â†’ QPC â†’ WQE â†’ MR
        
        Parameters:
            qp : int - Queue Pair number
            wqe_addr : int - The specific WQE address that will be needed
            need_wqe : bool - Does this packet need WQE?
            need_mr : bool - Does this packet need MR?
            need_cqc : bool - Does this packet need CQC?
        """
        # Load QPC into cache (always needed)
        self.caches['qpc_l2'].access(qp, prefetch_hit=True)
        self.caches['qpc_l1'].access(qp, prefetch_hit=True)
        
        # Load WQE - use the SPECIFIC address that will be needed!
        if need_wqe:
            self.caches['wqe'].access(wqe_addr, prefetch_hit=True)
        
        # Load MR (Memory Region for address translation)
        if need_mr:
            self.caches['mr'].access(qp, prefetch_hit=True)
        
        # Load CQC (Completion Queue Context)
        if need_cqc:
            self.caches['cqc'].access(qp, prefetch_hit=True)
    
    def run_simulation(self, traffic_config: TrafficConfig) -> SimulationResult:
        """
        Run a complete simulation experiment.
        
        The key insight is that the TX_Scheduler knows what packets are coming
        (from the pending bitmap) and prefetches their contexts AHEAD of time.
        
        We simulate this by:
            1. Pre-generating the ENTIRE traffic sequence (simulates the bitmap)
            2. Pre-computing all WQE addresses (they're unique per operation!)
            3. For each packet:
                - Prefetch the next few packets' contexts (lookahead)
                - Process the current packet (access caches)
        
        Parameters:
            traffic_config : TrafficConfig
                Configuration specifying num_qps, num_packets, pattern, etc.
        
        Returns:
            SimulationResult : All the metrics from this experiment
        """

        # Start fresh
        self.reset()
        
        # STEP 1: Pre-generate ALL traffic
        traffic_gen = TrafficGenerator(traffic_config)
        all_packets = list(traffic_gen.generate())
        
        # STEP 2: Pre-compute WQE addresses
        self.wqe_indices = {}  # Reset
        wqe_addresses = []
        for qp, need_wqe, need_mr, need_cqc in all_packets:
            if need_wqe:
                wqe_addresses.append(self._get_unique_wqe_address(qp))
            else:
                wqe_addresses.append(None)
        
        # Reset for actual simulation (caches should start empty)
        self.reset()
        
        # STEP 3: Run the simulation
        total_cycles = 0
        packet_count = len(all_packets)
        
        for i, (qp, need_wqe, need_mr, need_cqc) in enumerate(all_packets):
            wqe_addr = wqe_addresses[i]
            
            # PREFETCH: Load contexts for FUTURE packets into cache
            if self.prefetch_enabled:
                # Prefetch for the next 'prefetch_depth' packets
                for j in range(i, min(i + self.prefetch_depth, packet_count)):
                    future_qp, future_need_wqe, future_need_mr, future_need_cqc = all_packets[j]
                    future_wqe_addr = wqe_addresses[j]
                    self._prefetch_for_packet(
                        future_qp, 
                        future_wqe_addr if future_wqe_addr else future_qp * 100000,
                        future_need_wqe, 
                        future_need_mr, 
                        future_need_cqc
                    )
            
            # PROCESS: Access caches for current packet
            latency = 0
            
            # QPC L2 access (always needed - full connection context)
            _, lat = self.caches['qpc_l2'].access(qp, prefetch_hit=False)
            latency += lat
            
            # QPC L1 access (always needed - packet-level fields)
            _, lat = self.caches['qpc_l1'].access(qp, prefetch_hit=False)
            latency += lat
            
            # WQE access
            if need_wqe and wqe_addr is not None:
                _, lat = self.caches['wqe'].access(wqe_addr, prefetch_hit=False)
                latency += lat
            
            # MR access (Memory Region for registered memory)
            if need_mr:
                _, lat = self.caches['mr'].access(qp, prefetch_hit=False)
                latency += lat
            
            # CQC access (Completion Queue Context)
            if need_cqc:
                _, lat = self.caches['cqc'].access(qp, prefetch_hit=False)
                latency += lat
            
            total_cycles += latency
        
        # STEP 4: Calculate throughput

        # total_time_seconds = total_cycles / (clock_frequency_Hz)
        #                    = total_cycles / (320 MHz * 1e6)
        
        # throughput_bps = (total_bits_transmitted) / total_time_seconds
        #                = (packet_count * packet_size_bytes * 8) / total_time_seconds
        
        # throughput_Gbps = throughput_bps / 1e9
        
        total_time_sec = total_cycles / (self.CLOCK_FREQ_MHZ * 1e6)
        
        throughput_bps = (packet_count * self.PACKET_SIZE_BYTES * 8) / total_time_sec
        throughput_gbps = throughput_bps / 1e9
        throughput_gbps = min(throughput_gbps, self.MAX_THROUGHPUT_GBPS)  # Can't exceed line rate
        
        # Message rate: millions of messages per second
        message_rate = packet_count / total_time_sec / 1e6
        
        # Total cache capacity (for reference)
        cache_capacity = sum(
            c.config.num_sets * c.config.num_ways 
            for c in self.caches.values()
        )
        
        # Package results
        return SimulationResult(
            num_qps=traffic_config.num_qps,
            num_packets=traffic_config.num_packets,
            traffic_pattern=traffic_config.pattern,
            prefetch_enabled=self.prefetch_enabled,
            replacement_policy=self.replacement_policy,
            qpc_hit_rate=self.caches['qpc_l2'].stats.hit_rate,
            cqc_hit_rate=self.caches['cqc'].stats.hit_rate,
            wqe_hit_rate=self.caches['wqe'].stats.hit_rate,
            mr_hit_rate=self.caches['mr'].stats.hit_rate,
            avg_qpc_latency=self.caches['qpc_l2'].stats.avg_latency,
            avg_total_latency=total_cycles / packet_count if packet_count > 0 else 0,
            total_cycles=total_cycles,
            effective_throughput_gbps=throughput_gbps,
            message_rate_mrps=message_rate,
            cache_capacity=cache_capacity
        )


# EXPERIMENT FUNCTIONS
def run_scalability_experiment(
    qp_counts: List[int],
    num_packets: int = 100000,
    traffic_pattern: TrafficPattern = TrafficPattern.ROUND_ROBIN
) -> Tuple[List[SimulationResult], List[SimulationResult]]:
    """
    This reproduces Figure 12 from the paper.
    We run the same experiment with prefetch ON and OFF to see the difference.
    
    Parameters:
        qp_counts : List[int]
            List of QP counts to test, e.g., [128, 512, 2048, 8192, 32768, 65536]
        num_packets : int
            Packets per simulation
        traffic_pattern : TrafficPattern
            Which traffic pattern to use
    
    Returns:
        Tuple of (results_with_prefetch, results_without_prefetch)
    """
    results_with_prefetch = []
    results_without_prefetch = []
    
    for num_qps in qp_counts:
        print(f"Simulating {num_qps} QPs...")
        
        config = TrafficConfig(
            num_qps=num_qps,
            num_packets=num_packets,
            pattern=traffic_pattern
        )
        
        # Run with prefetch enabled (paper's proposed design)
        sim = RNICSimulator(prefetch_enabled=True)
        results_with_prefetch.append(sim.run_simulation(config))
        
        # Run without prefetch (baseline)
        sim = RNICSimulator(prefetch_enabled=False)
        results_without_prefetch.append(sim.run_simulation(config))
    
    return results_with_prefetch, results_without_prefetch


def run_replacement_policy_comparison(
    qp_counts: List[int],
    num_packets: int = 100000,
    traffic_pattern: TrafficPattern = TrafficPattern.ROUND_ROBIN,
    prefetch_enabled: bool = True
) -> Dict[ReplacementPolicy, List[SimulationResult]]:
    """
    Compare different replacement policies.
    
    The paper uses LRU but doesn't compare to other policies.
    
    Parameters:
        qp_counts : List[int]
            List of QP counts to test
        num_packets : int
            Packets per simulation
        traffic_pattern : TrafficPattern
            Which traffic pattern to use
        prefetch_enabled : bool
            Whether to enable prefetch (test both!)
    
    Returns:
        Dict mapping ReplacementPolicy -> List[SimulationResult]
    """

    results = {policy: [] for policy in ReplacementPolicy}
    
    for num_qps in qp_counts:
        print(f"Testing replacement policies with {num_qps} QPs (prefetch={'ON' if prefetch_enabled else 'OFF'})...")
        
        config = TrafficConfig(
            num_qps=num_qps,
            num_packets=num_packets,
            pattern=traffic_pattern
        )
        
        for policy in ReplacementPolicy:
            sim = RNICSimulator(prefetch_enabled=prefetch_enabled, replacement_policy=policy)
            results[policy].append(sim.run_simulation(config))
    
    return results


def run_traffic_pattern_comparison(
    qp_counts: List[int],
    num_packets: int = 100000,
    prefetch_enabled: bool = True
) -> Dict[TrafficPattern, List[SimulationResult]]:
    """
    Compare different traffic patterns.
    
    Parameters:
        qp_counts : List[int]
            List of QP counts to test
        num_packets : int
            Packets per simulation
        prefetch_enabled : bool
            Whether to enable prefetch (test both!)
    
    Returns:
        Dict mapping TrafficPattern -> List[SimulationResult]
    """
    results = {pattern: [] for pattern in TrafficPattern}
    
    for pattern in TrafficPattern:
        print(f"  Testing {pattern.value} pattern (prefetch={'ON' if prefetch_enabled else 'OFF'})...")
        
        for num_qps in qp_counts:
            config = TrafficConfig(
                num_qps=num_qps,
                num_packets=num_packets,
                pattern=pattern
            )
            
            sim = RNICSimulator(prefetch_enabled=prefetch_enabled)
            results[pattern].append(sim.run_simulation(config))
    
    return results


if __name__ == "__main__":
    print("Running quick simulation test")
    print("=" * 60)
    
    # Test with different patterns to verify correctness
    for pattern in [TrafficPattern.ROUND_ROBIN, TrafficPattern.RANDOM, TrafficPattern.ZIPF]:
        print(f"\n--- {pattern.value.upper()} ---")
        
        config = TrafficConfig(
            num_qps=8192,
            num_packets=20000,
            pattern=pattern
        )
        
        print("WITH Prefetch:")
        sim = RNICSimulator(prefetch_enabled=True)
        result = sim.run_simulation(config)
        print(f"  QPC: {result.qpc_hit_rate:.1%}, WQE: {result.wqe_hit_rate:.1%}, "
              f"MR: {result.mr_hit_rate:.1%}, CQC: {result.cqc_hit_rate:.1%}")
        print(f"  Throughput: {result.effective_throughput_gbps:.1f} Gbps")
        
        print("WITHOUT Prefetch:")
        sim = RNICSimulator(prefetch_enabled=False)
        result = sim.run_simulation(config)
        print(f"  QPC: {result.qpc_hit_rate:.1%}, WQE: {result.wqe_hit_rate:.1%}, "
              f"MR: {result.mr_hit_rate:.1%}, CQC: {result.cqc_hit_rate:.1%}")
        print(f"  Throughput: {result.effective_throughput_gbps:.1f} Gbps")
    
    print("\n" + "=" * 60)
    print("EXPECTED: WQE hit rate should be ~0% WITHOUT prefetch!")
    print("EXPECTED: All patterns should have ~100% hit rate WITH prefetch!")
