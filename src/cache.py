"""
RNIC Cache Simulation Module
Author: bugrASl
----------------------------------------------------------------------------
This file implements a set-associative cache.
Based on: "A High-Performance RDMA NIC With Ultrahighly Scalable Connections"
=============================================================================
"""

import random                      
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional, Dict, List, Tuple
from enum import Enum

class ReplacementPolicy(Enum):
    """
    Cache replacement policies:
        When the cache is full and we need to bring in new data, which existing
        entry do we kick out ?
    
    - LRU (Least Recently Used): Evict the one we haven't touched in longest time
    - FIFO (First In First Out): Evict the oldest entry, like a queue
    - RANDOM: Just pick one randomly.
    """
    LRU     = "lru"
    FIFO    = "fifo"
    RANDOM  = "random"

@dataclass
class CacheConfig:
    """
    Configuration for a single cache
    """

    name        : str                                       # Readable name like "QPC_L2"
    num_ways    : int                                       # Associativity: 1=direct-mapped, 2=2-way, 4=4-way, etc.
    num_sets    : int                                       # Number of sets(depth)
    hit_latency : int                                       # How many clock cycles when we find the data (cache hit)
    miss_latency: int                                       # How many clock cycles when data isn't there (cache miss)
    policy      : ReplacementPolicy = ReplacementPolicy.LRU # Default to LRU
    
@dataclass
class CacheStats:
    """
    Statistics we collect during simulation
    These metrics tell us how well the cache is performing.
    """

    hits                : int = 0       # Number of times we found data in cache)
    misses              : int = 0       # Number of times data wasn't there
    total_accesses      : int = 0       # Total lookups = hits + misses
    total_latency_cycles: int = 0       # Sum of all access latencies
    
    @property
    def hit_rate(self) -> float:
        """
        Hit rate = hits / total_accesses
        """

        if self.total_accesses == 0:
            return 0.0
        return self.hits / self.total_accesses
    
    @property
    def miss_rate(self) -> float:
        return 1.0 - self.hit_rate
    
    @property
    def avg_latency(self) -> float:
        """
        Average latency per access in clock cycles.
        This is what Figure 14 in the paper shows.
        """

        if self.total_accesses == 0:
            return 0.0
        return self.total_latency_cycles / self.total_accesses

class SetAssociativeCache:
    """
    Set-associative cache implementation
    This models the caches in the RNIC (QPC, CQC, WQE, MR caches).
    """
    
    def __init__(self, config: CacheConfig):
        self.config = config        # Store the configuration
        self.stats = CacheStats()   # Initialize statistics to zeros
        
        self.sets: List[OrderedDict] = [
            OrderedDict() for _ in range(config.num_sets)
        ]
        
        self.fifo_order: List[List] = [[] for _ in range(config.num_sets)]
    
    def _get_set_index(self, address: int) -> int:
        """
        Calculate which set this address maps to.
        """

        return address % self.config.num_sets
    
    
    def _get_tag(self, address: int) -> int:
        """
        Extract tag from address.
        """

        return address // self.config.num_sets
    
    
    def access(self, address: int, prefetch_hit: bool = False) -> Tuple[bool, int]:
        """
        Access the cache
        
        Parameters:
            address : int
                The QP number we're looking up (0 to 65535 in the paper)
        
            prefetch_hit : bool
                If True, the prefetch mechanism already loaded this data!
                Even if it's not in cache, we only pay hit latency because
                the prefetch chain brought it in just in time.
        
        Returns:
            Tuple[bool, int] : (was_it_a_hit, latency_in_cycles)
        """

        # Step 1: Figure out where to look
        set_idx = self._get_set_index(address)
        tag = self._get_tag(address)
        cache_set = self.sets[set_idx]
        self.stats.total_accesses += 1  # Update statistics
        
        # Step 2: Check if it's in the cache
        is_cache_hit = tag in cache_set
        
        # Step 3: Determine latency and update stats
        if is_cache_hit:
            self.stats.hits += 1
            latency = self.config.hit_latency
            
            # Update LRU: move this entry to "most recently used" position
            if self.config.policy == ReplacementPolicy.LRU:
                cache_set.move_to_end(tag)
            
        elif prefetch_hit:
            # PREFETCH HIT - Not in cache
            # The prefetch chain loaded it in the background.
            # Treat same as cache hit
            
            self.stats.hits += 1
            latency = self.config.hit_latency
            
            # Add to cache (prefetch loaded it)
            self._insert(set_idx, tag)
            
        else:
            # CACHE MISS - Not found
            # No prefetch either. We have to wait
            
            self.stats.misses += 1
            latency = self.config.miss_latency
            
            # Still add to cache for next time
            self._insert(set_idx, tag)
        
        # Update total latency for averaging
        self.stats.total_latency_cycles += latency
        
        # Return both the hit status and the latency
        return is_cache_hit or prefetch_hit, latency
    
    
    def _insert(self, set_idx: int, tag: int):
        """
        Insert a new entry into the cache.
        If the set is full, we need to evict an existing entry first.
        
        Parameters:
            set_idx : int
                Which set to insert into
            tag : int
                The tag of the new entry
        """
        cache_set = self.sets[set_idx]
        
        # Check if we need to evict
        if len(cache_set) >= self.config.num_ways:
            self._evict(set_idx)
        
        # Insert the new entry
        # We just store True as the value - we only care about the tag (key)
        cache_set[tag] = True
        
        # Track FIFO order if using FIFO policy
        if self.config.policy == ReplacementPolicy.FIFO:
            self.fifo_order[set_idx].append(tag)
    
    def _evict(self, set_idx: int):
        """
        Evict one entry from the cache based on replacement policy.
        """

        cache_set = self.sets[set_idx]
        
        if self.config.policy == ReplacementPolicy.LRU:
            cache_set.popitem(last=False)
            
        elif self.config.policy == ReplacementPolicy.FIFO:
            if self.fifo_order[set_idx]:
                oldest = self.fifo_order[set_idx].pop(0)  # pop(0) removes first element
                if oldest in cache_set:
                    del cache_set[oldest]
                    
        elif self.config.policy == ReplacementPolicy.RANDOM:
            victim = random.choice(list(cache_set.keys()))
            del cache_set[victim]
    
    
    def reset_stats(self):
        """
        Reset statistics without clearing cache contents.
        """

        self.stats = CacheStats()
    
    
    def clear(self):
        """
        Clear everything - cache contents and statistics.
        """

        self.sets = [OrderedDict() for _ in range(self.config.num_sets)]
        self.fifo_order = [[] for _ in range(self.config.num_sets)]
        self.stats = CacheStats()
    
    
    def get_occupancy(self) -> float:
        """
        Get current cache occupancy (0.0 to 1.0).
        """

        total_entries = sum(len(s) for s in self.sets)
        max_entries = self.config.num_sets * self.config.num_ways
        return total_entries / max_entries


# DEFAULT CONFIGURATIONS FROM THE PAPER
# These are the exact parameters from Table IV and Section V of the paper
PAPER_CACHE_CONFIGS = {
    'qpc_l2': CacheConfig(
        name='QPC_L2',
        num_ways=4,
        num_sets=512,
        hit_latency=13,
        miss_latency=200
    ),
    'qpc_l1': CacheConfig(
        name='QPC_L1',
        num_ways=2,
        num_sets=256,
        hit_latency=5,
        miss_latency=13
    ),
    'cqc': CacheConfig(
        name='CQC',
        num_ways=4,
        num_sets=512,
        hit_latency=5,
        miss_latency=200
    ),
    'wqe': CacheConfig(
        name='WQE',
        num_ways=4,
        num_sets=512,
        hit_latency=13,
        miss_latency=200
    ),
    'mr': CacheConfig(
        name='MR',
        num_ways=4,
        num_sets=512,
        hit_latency=13,
        miss_latency=200
    )
}


def create_paper_caches(policy: ReplacementPolicy = ReplacementPolicy.LRU) -> Dict[str, SetAssociativeCache]:
    """
    Create all 5 caches with the paper's configuration.
    
    Parameters:
        policy : ReplacementPolicy
    
    Returns:
        Dict[str, SetAssociativeCache]
    """

    caches = {}
    
    for name, config in PAPER_CACHE_CONFIGS.items():
        config_copy = CacheConfig(
            name=config.name,
            num_ways=config.num_ways,
            num_sets=config.num_sets,
            hit_latency=config.hit_latency,
            miss_latency=config.miss_latency,
            policy=policy
        )
        caches[name] = SetAssociativeCache(config_copy)
    
    return caches

if __name__ == "__main__":
    # Quick test to make sure the cache works
    print("Testing Cache Implementation")
    
    config = CacheConfig(
        name="TestCache",
        num_ways=4,
        num_sets=64,
        hit_latency=10,
        miss_latency=100
    )
    
    cache = SetAssociativeCache(config)
    
    # Access some addresses
    for i in range(100):
        cache.access(i % 50)  # Access addresses 0-49 twice
    
    print(f"Hit rate: {cache.stats.hit_rate:.1%}")
    print(f"Average latency: {cache.stats.avg_latency:.1f} cycles")
    print("Cache implementation OK!")
