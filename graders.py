"""
Grader implementations for Emergency Mesh-Network Router environment.

Three domain-specific graders (one per task):
  1. PacketRoutingGrader      – Packet Routing Efficiency
  2. SelfHealingGrader        – Dynamic Self-Healing
  3. SOSPrioritizationGrader  – Latency-Sensitive SOS Prioritization
"""

from abc import ABC, abstractmethod
from typing import Callable, Dict, Any, List

from models import MeshObservation, MeshAction, TaskDifficulty, PacketType


class BaseGrader(ABC):
    """Base class for all graders"""

    @abstractmethod
    def grade(self, agent_fn: Callable, environment, n_episodes: int = 10) -> Dict[str, Any]:
        """
        Grade an agent on the environment

        Args:
            agent_fn: Function that takes observation and returns action
            environment: Environment to grade on
            n_episodes: Number of episodes to run

        Returns:
            Dictionary with grading results
        """
        pass


# ---------------------------------------------------------------------------
# Task 1 – Packet Routing Efficiency
# ---------------------------------------------------------------------------

class PacketRoutingGrader(BaseGrader):
    """
    Grades agents on routing efficiency.

    Compares the agent's actual hop count to the BFS-optimal path length.
    A perfect score means every episode used the shortest possible route.
    """

    def __init__(self, success_threshold: float = 0.6):
        self.success_threshold = success_threshold

    def grade(self, agent_fn: Callable, environment, n_episodes: int = 10) -> Dict[str, Any]:
        total_reward = 0.0
        successes = 0
        total_hops = 0
        total_optimal = 0
        efficiency_scores: List[float] = []

        for episode in range(n_episodes):
            obs = environment.reset(seed=episode)
            optimal_path = environment.compute_optimal_path()
            optimal_len = max(len(optimal_path) - 1, 1)  # hops = nodes - 1
            done = False

            while not done and environment.current_hop < environment.max_hops:
                action = agent_fn(obs)
                obs, reward, done, info = environment.step(action)

            total_reward += environment.episode_reward
            total_hops += environment.current_hop
            total_optimal += optimal_len

            if environment.success:
                successes += 1
                # Efficiency: optimal / actual (capped at 1.0)
                eff = min(1.0, optimal_len / max(environment.current_hop, 1))
                efficiency_scores.append(eff)
            else:
                efficiency_scores.append(0.0)

        success_rate = successes / n_episodes
        avg_hops = total_hops / n_episodes
        avg_optimal = total_optimal / n_episodes
        avg_efficiency = sum(efficiency_scores) / n_episodes if efficiency_scores else 0.0

        # Score = 50 % success rate + 50 % routing efficiency
        score = 0.5 * success_rate + 0.5 * avg_efficiency
        score = max(0.0, min(1.0, score))
        is_success = score >= self.success_threshold

        return {
            "score": score,
            "success": is_success,
            "success_rate": success_rate,
            "average_hops": avg_hops,
            "optimal_path_length": avg_optimal,
            "routing_efficiency": avg_efficiency,
            "average_reward": total_reward / n_episodes,
            "details": (
                f"Score: {score:.2f}, Efficiency: {avg_efficiency:.1%}, "
                f"Success: {successes}/{n_episodes}, "
                f"AvgHops: {avg_hops:.1f} vs Optimal: {avg_optimal:.1f}"
            ),
        }


# ---------------------------------------------------------------------------
# Task 2 – Dynamic Self-Healing
# ---------------------------------------------------------------------------

class SelfHealingGrader(BaseGrader):
    """
    Grades agents on their ability to reroute after a node failure.

    Mid-episode a random node is disabled.  The agent must still deliver
    the packet to the gateway despite the topology change.
    """

    def __init__(self, success_threshold: float = 0.5):
        self.success_threshold = success_threshold

    def grade(self, agent_fn: Callable, environment, n_episodes: int = 10) -> Dict[str, Any]:
        total_reward = 0.0
        successes = 0
        total_hops = 0
        reroute_successes = 0

        for episode in range(n_episodes):
            obs = environment.reset(seed=episode)
            done = False
            failure_injected = False

            while not done and environment.current_hop < environment.max_hops:
                # Inject failure after the 2nd hop (gives agent a couple of
                # moves before the topology breaks).
                if not failure_injected and environment.current_hop >= 2:
                    environment.inject_node_failure()
                    failure_injected = True
                    # Refresh observation after topology change
                    obs = environment.state()

                action = agent_fn(obs)
                obs, reward, done, info = environment.step(action)

            total_reward += environment.episode_reward
            total_hops += environment.current_hop

            if environment.success:
                successes += 1
                if failure_injected:
                    reroute_successes += 1

        success_rate = successes / n_episodes
        reroute_rate = reroute_successes / n_episodes

        # Score = 40 % overall success + 60 % reroute success (harder)
        score = 0.4 * success_rate + 0.6 * reroute_rate
        score = max(0.0, min(1.0, score))
        is_success = score >= self.success_threshold

        return {
            "score": score,
            "success": is_success,
            "success_rate": success_rate,
            "reroute_success_rate": reroute_rate,
            "average_hops": total_hops / n_episodes,
            "average_reward": total_reward / n_episodes,
            "details": (
                f"Score: {score:.2f}, Reroute: {reroute_successes}/{n_episodes}, "
                f"Success: {successes}/{n_episodes}"
            ),
        }


# ---------------------------------------------------------------------------
# Task 3 – Latency-Sensitive SOS Prioritization
# ---------------------------------------------------------------------------

class SOSPrioritizationGrader(BaseGrader):
    """
    Grades agents on delivering EMERGENCY packets within a latency target.

    Each episode uses PacketType.EMERGENCY.  The grader checks both
    delivery success *and* whether the simulated latency is ≤ target.
    """

    def __init__(self, target_latency: float = 45.0, success_threshold: float = 0.5):
        self.target_latency = target_latency
        self.success_threshold = success_threshold

    def grade(self, agent_fn: Callable, environment, n_episodes: int = 10) -> Dict[str, Any]:
        total_reward = 0.0
        successes = 0
        within_latency = 0
        total_latency = 0.0
        total_hops = 0

        for episode in range(n_episodes):
            obs = environment.reset(seed=episode, packet_type=PacketType.EMERGENCY)
            done = False

            while not done and environment.current_hop < environment.max_hops:
                action = agent_fn(obs)
                obs, reward, done, info = environment.step(action)

            total_reward += environment.episode_reward
            total_hops += environment.current_hop
            total_latency += environment.simulated_latency

            if environment.success:
                successes += 1
                if environment.simulated_latency <= self.target_latency:
                    within_latency += 1

        success_rate = successes / n_episodes
        latency_rate = within_latency / n_episodes
        avg_latency = total_latency / n_episodes

        # Score = 40 % delivery + 60 % on-time delivery
        score = 0.4 * success_rate + 0.6 * latency_rate
        score = max(0.0, min(1.0, score))
        is_success = score >= self.success_threshold

        return {
            "score": score,
            "success": is_success,
            "success_rate": success_rate,
            "latency_success_rate": latency_rate,
            "average_latency": avg_latency,
            "target_latency": self.target_latency,
            "average_hops": total_hops / n_episodes,
            "average_reward": total_reward / n_episodes,
            "details": (
                f"Score: {score:.2f}, OnTime: {within_latency}/{n_episodes} "
                f"(<={self.target_latency}s), AvgLatency: {avg_latency:.1f}s, "
                f"Success: {successes}/{n_episodes}"
            ),
        }


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

GRADER_REGISTRY = {
    "packet_routing_efficiency": PacketRoutingGrader,
    "dynamic_self_healing": SelfHealingGrader,
    "sos_prioritization": SOSPrioritizationGrader,
}


def get_grader(grader_type: str, **kwargs) -> BaseGrader:
    """
    Factory function to get a grader instance

    Args:
        grader_type: Task key ("packet_routing_efficiency", etc.)
        **kwargs: Arguments to pass to grader constructor

    Returns:
        Grader instance
    """
    if grader_type not in GRADER_REGISTRY:
        raise ValueError(
            f"Unknown grader type: {grader_type}. "
            f"Available: {list(GRADER_REGISTRY.keys())}"
        )

    grader_class = GRADER_REGISTRY[grader_type]
    return grader_class(**kwargs)
