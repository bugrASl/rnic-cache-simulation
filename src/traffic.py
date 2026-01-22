"""
Traffic Generator for RNIC Cache Simulation
Author: bugrASl
----------------------------------------------------------------------------
This file generates "traffic" - sequences of QP (Queue Pair) accesses that
simulate how a real RDMA workload would access different connections.
----------------------------------------------------------------------------
EXPECTATIONS
    - POISON/ ROUND-ROBIN (QP 0, 1, 2, ..., 999, 0, 1, ...):
        Cache miss mostly depends on QP number.
        Lowest hit-rates without prefetching

    - BURSTY (QP 0, 0, 0, 0, then QP 1, 1, 1, 1, ...):
        Cache hit mostly.
        High hit-rates without prefetching
        Cache size matter more than compared to ZIPF/HOTSPOT

    - ZIPF/HOTSPOT (10% of QPs get 80% of traffic):
        Cache hit for hotspot QPs. Good hit rate overall.
        High hit-rates without prefetching
        Even for smaller cache size we should get high hit-rates
=============================================================================
"""

import random
from typing import List, Generator, Tuple
from dataclasses import dataclass
from enum import Enum
import numpy as np  

class TrafficPattern(Enum):
    ROUND_ROBIN = "round_robin"     # Cycle through all QPs in order
    RANDOM      = "random"          # Pick any QP with equal probability
    HOTSPOT     = "hotspot"         # Some QPs are much "hotter" than others
    BURSTY      = "bursty"          # Process multiple packets per QP before switching
    ZIPF        = "zipf"            # Power-law distribution (realistic for many systems)

@dataclass
class TrafficConfig:
    num_qps             : int               # How many QP connections to simulate (e.g., 64K)
    num_packets         : int               # Total packets to simulate 
    pattern             : TrafficPattern    # Which access pattern to use
    burst_size          : int = 4           # For BURSTY: how many packets per QP before switching
    hotspot_fraction    : float = 0.1       # For HOTSPOT: what % of QPs are "hot" 
    hotspot_probability : float = 0.8       # For HOTSPOT: probability of accessing hot QPs
    zipf_alpha          : float = 0.5       # For ZIPF: higher = more skewed (fewer QPs dominate)


class TrafficGenerator:
    """
    Each "packet" represents one RDMA operation that needs:
    - QPC lookup    (always needed - identifies the connection)
    - WQE lookup    (for send operations - the work request)
    - MR lookup     (for memory access - address translation)
    - CQC lookup    (for completions - reporting that work is done)
    """
    
    def __init__(self, config: TrafficConfig):
        self.config = config
        self._setup_distribution()  # Set up probability distributions
    
    
    def _setup_distribution(self):
        if self.config.pattern == TrafficPattern.HOTSPOT:
            # Precomputed: random.sample picks k unique items from a list
            num_hot = max(1, int(self.config.num_qps * self.config.hotspot_fraction))
            self.hot_qps = set(random.sample(range(self.config.num_qps), num_hot))
            self.cold_qps = [qp for qp in range(self.config.num_qps) if qp not in self.hot_qps]
            
        elif self.config.pattern == TrafficPattern.ZIPF:
            # With alpha=0.5:
            #   QP 0 (rank 1): probability ~ 1/1^0.5 = 1.0
            #   QP 1 (rank 2): probability ~ 1/2^0.5 = 0.71
            #   QP 2 (rank 3): probability ~ 1/3^0.5 = 0.58
            #   ...and so on, getting smaller and smaller
            
            ranks = np.arange(1, self.config.num_qps + 1)               # [1, 2, 3, ..., num_qps]
            weights = 1.0 / np.power(ranks, self.config.zipf_alpha)     # 1/rank^alpha
            self.zipf_probs = weights / weights.sum()                   # Normalize so they sum to 1
    
    
    def generate(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        """
        Generate the packet access sequence.
        It produces packets one at a time without storing them all in memory.
        
        Yields:
        Tuple of (qp_number, need_wqe, need_mr, need_cqc)
        
        - qp_number:    Which QP (0 to num_qps-1) is being accessed
        - need_wqe:     Does this packet need WQE (Work Queue Element) lookup?
        - need_mr:      Does this packet need MR (Memory Region) lookup?
        - need_cqc:     Does this packet generate a completion?
        """

        # Dispatch to the appropriate pattern generator
        if self.config.pattern == TrafficPattern.ROUND_ROBIN:
            yield from self._round_robin()
        elif self.config.pattern == TrafficPattern.RANDOM:
            yield from self._random()
        elif self.config.pattern == TrafficPattern.HOTSPOT:
            yield from self._hotspot()
        elif self.config.pattern == TrafficPattern.BURSTY:
            yield from self._bursty()
        elif self.config.pattern == TrafficPattern.ZIPF:
            yield from self._zipf()
    
    
    def _round_robin(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        
        for i in range(self.config.num_packets):
            qp = i % self.config.num_qps  # Modulo wraps around
            yield self._make_access(qp)
    
    
    def _random(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        """
        Random: Pick any QP with uniform probability.
        Each QP has equal chance of being selected: 1/num_qps.
        """
        for _ in range(self.config.num_packets):
            qp = random.randint(0, self.config.num_qps - 1)
            yield self._make_access(qp)
    
    
    def _hotspot(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        """
        Hotspot: Some QPs are accessed much more frequently.
        
        With default settings (10% hot, 80% probability):
        - 10% of QPs get ~80% of the traffic
        - 90% of QPs share the remaining ~20%
        """
        
        hot_list = list(self.hot_qps)  # Convert set to list for random.choice
        
        for _ in range(self.config.num_packets):
            if random.random() < self.config.hotspot_probability and hot_list:
                qp = random.choice(hot_list)
            else:
                qp = random.choice(self.cold_qps) if self.cold_qps else random.choice(hot_list)
            yield self._make_access(qp)
    
    
    def _bursty(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        """
        Bursty: Process multiple packets for one QP before switching.
        """
        packets_generated = 0
        
        while packets_generated < self.config.num_packets:
            # Pick a random QP for this burst
            qp = random.randint(0, self.config.num_qps - 1)
            
            # How many packets in this burst?
            burst = min(self.config.burst_size, 
                       self.config.num_packets - packets_generated)
            
            # Generate all packets for this burst
            for _ in range(burst):
                yield self._make_access(qp)
                packets_generated += 1
    
    
    def _zipf(self) -> Generator[Tuple[int, bool, bool, bool], None, None]:
        """
        Zipf distribution: Power-law distribution.
        
        With Zipf:
        - The most popular QP (rank 1) is accessed MUCH more than others
        - The top few QPs dominate the traffic
        - There's a long tail of rarely-accessed QPs
        """
        
        qps = np.arange(self.config.num_qps)  # Array [0, 1, 2, ..., num_qps-1]
        
        for _ in range(self.config.num_packets):
            # numpy.random.choice picks from array using given probabilities
            qp = np.random.choice(qps, p=self.zipf_probs)
            yield self._make_access(int(qp))  
    
    
    def _make_access(self, qp: int) -> Tuple[int, bool, bool, bool]:
        """
        Create an access tuple with realistic context needs.
        
        Not every packet needs every cache lookup:
        - QPC: Always needed (identifies the connection)
        - WQE: Needed for send operations
        - MR: Needed when accessing registered memory 
        - CQC: Updated on completion 
        """

        need_wqe = random.random() < 0.7   # 70% chance
        need_mr = random.random() < 0.9    # 90% chance
        need_cqc = random.random() < 0.5   # 50% chance
        
        return (qp, need_wqe, need_mr, need_cqc)


def create_test_configs(num_qps: int, num_packets: int = 100000) -> List[TrafficConfig]:
    """
    Utility function: Create configs for all traffic patterns.
    """
   
    return [
        TrafficConfig(num_qps=num_qps, num_packets=num_packets, pattern=p)
        for p in TrafficPattern
    ]

if __name__ == "__main__":
    print("Testing Traffic Generation")
    
    config = TrafficConfig(
        num_qps=64000,
        num_packets=10000,
        pattern=TrafficPattern.ZIPF
    )
    
    gen = TrafficGenerator(config)
    
    # Count how often each QP is accessed
    qp_counts = {}
    for qp, _, _, _ in gen.generate():
        qp_counts[qp] = qp_counts.get(qp, 0) + 1
    
    # Show top 10 most accessed QPs
    top_10 = sorted(qp_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    print("Top 10 QPs by access count (Zipf distribution):")
    for qp, count in top_10:
        print(f"  QP {qp}: {count} accesses ({count/1000*100:.1f}%)")
    
    print("Traffic generation OK!")
