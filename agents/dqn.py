"""Pair-Scoring Deep Q-Network (DQN) for variable-size food rescue dispatch.

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import os
import random
from collections import deque
from typing import Deque, Dict, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

from env.food_rescue_env import FoodRescueEnv


class PairScoringDQN(nn.Module):
    """Scores k (order, driver_i) pairs + 1 global 'wait' action -> fixed k+1 Q-values."""

    def __init__(self, pair_feat_dim: int = 6, global_feat_dim: int = 6, hidden_dim: int = 64) -> None:
        super().__init__()
        self.pair_net = nn.Sequential(
            nn.Linear(pair_feat_dim + global_feat_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        )
        self.wait_net = nn.Sequential(
            nn.Linear(global_feat_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, pair_features: torch.Tensor, global_features: torch.Tensor) -> torch.Tensor:
        """
        Args:
            pair_features: (B, k, pair_feat_dim)
            global_features: (B, global_feat_dim)
        Returns:
            q_values: (B, k + 1)
        """
        bsz, k, _ = pair_features.shape
        glob_exp = global_features.unsqueeze(1).expand(bsz, k, -1)
        pair_input = torch.cat([pair_features, glob_exp], dim=-1)
        pair_q = self.pair_net(pair_input).squeeze(-1)  # (B, k)
        wait_q = self.wait_net(global_features)         # (B, 1)
        return torch.cat([pair_q, wait_q], dim=-1)      # (B, k + 1)


class DQNAgent:
    """Double-DQN agent with experience replay, target network, and action masking."""

    name = "dqn"

    def __init__(
        self,
        k: int = 5,
        pair_feat_dim: int = 6,
        global_feat_dim: int = 6,
        hidden_dim: int = 64,
        lr: float = 1.5e-3,
        gamma: float = 0.96,
        epsilon: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.98,
        buffer_size: int = 40000,
        batch_size: int = 64,
        tau: float = 0.02,
        seed: int = 42,
    ) -> None:
        self.k = k
        self.pair_feat_dim = pair_feat_dim
        self.global_feat_dim = global_feat_dim
        self.hidden_dim = hidden_dim
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.batch_size = batch_size
        self.tau = tau

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)

        self.device = torch.device("cpu")
        self.policy_net = PairScoringDQN(pair_feat_dim, global_feat_dim, hidden_dim).to(self.device)
        self.target_net = PairScoringDQN(pair_feat_dim, global_feat_dim, hidden_dim).to(self.device)
        self.target_net.load_state_dict(self.policy_net.state_dict())
        self.target_net.eval()

        self.optimizer = optim.Adam(self.policy_net.parameters(), lr=lr)
        self.loss_fn = nn.SmoothL1Loss()
        self.replay_buffer: Deque[Tuple[np.ndarray, np.ndarray, int, float, np.ndarray, np.ndarray, np.ndarray, bool]] = deque(
            maxlen=buffer_size
        )

    def select_action(
        self, obs: Dict[str, np.ndarray], env: FoodRescueEnv | None = None, explore: bool = False
    ) -> int:
        mask = obs["action_mask"]
        valid_actions = [a for a in range(self.k + 1) if mask[a] == 1]
        if not valid_actions:
            return self.k

        if explore and random.random() < self.epsilon:
            return int(random.choice(valid_actions))

        q_vals = self.q_values(obs["pair_features"], obs["global_features"])

        masked_q = np.full(self.k + 1, -1e9, dtype=np.float32)
        for a in valid_actions:
            masked_q[a] = q_vals[a]
        return int(np.argmax(masked_q))

    def q_values(self, pair_features: np.ndarray, global_features: np.ndarray) -> np.ndarray:
        known_pairs = np.asarray(pair_features)[:, : self.pair_feat_dim]
        known_globals = np.asarray(global_features)[: self.global_feat_dim]
        with torch.no_grad():
            pairs = torch.tensor(known_pairs, dtype=torch.float32, device=self.device).unsqueeze(0)
            globals_ = torch.tensor(known_globals, dtype=torch.float32, device=self.device).unsqueeze(0)
            return self.policy_net(pairs, globals_).squeeze(0).cpu().numpy()

    def store(
        self,
        obs: Dict[str, np.ndarray],
        action: int,
        reward: float,
        next_obs: Dict[str, np.ndarray],
        done: bool,
    ) -> None:
        self.replay_buffer.append(
            (
                obs["pair_features"],
                obs["global_features"],
                action,
                reward,
                next_obs["pair_features"],
                next_obs["global_features"],
                next_obs["action_mask"],
                done,
            )
        )

    def train_step(self) -> float | None:
        if len(self.replay_buffer) < self.batch_size:
            return None

        batch = random.sample(self.replay_buffer, self.batch_size)
        pf_b, gf_b, act_b, rew_b, npf_b, ngf_b, nmask_b, done_b = zip(*batch)

        pf_t = torch.tensor(np.array(pf_b), dtype=torch.float32, device=self.device)
        gf_t = torch.tensor(np.array(gf_b), dtype=torch.float32, device=self.device)
        act_t = torch.tensor(act_b, dtype=torch.int64, device=self.device).unsqueeze(1)
        rew_t = torch.tensor(rew_b, dtype=torch.float32, device=self.device)
        npf_t = torch.tensor(np.array(npf_b), dtype=torch.float32, device=self.device)
        ngf_t = torch.tensor(np.array(ngf_b), dtype=torch.float32, device=self.device)
        nmask_t = torch.tensor(np.array(nmask_b), dtype=torch.bool, device=self.device)
        done_t = torch.tensor(done_b, dtype=torch.float32, device=self.device)

        q_pred = self.policy_net(pf_t, gf_t).gather(1, act_t).squeeze(1)

        with torch.no_grad():
            # Double DQN: policy_net selects best valid action, target_net evaluates it
            next_q_policy = self.policy_net(npf_t, ngf_t)
            next_q_policy = next_q_policy.masked_fill(~nmask_t, -1e9)
            best_next_actions = next_q_policy.argmax(dim=1, keepdim=True)
            next_q_target = self.target_net(npf_t, ngf_t).gather(1, best_next_actions).squeeze(1)
            q_target = rew_t + self.gamma * next_q_target * (1.0 - done_t)

        loss = self.loss_fn(q_pred, q_target)
        self.optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.policy_net.parameters(), 5.0)
        self.optimizer.step()

        # Soft target update
        for p, tp in zip(self.policy_net.parameters(), self.target_net.parameters()):
            tp.data.copy_(self.tau * p.data + (1.0 - self.tau) * tp.data)

        return float(loss.item())

    def decay_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        torch.save(
            {
                "k": self.k,
                "pair_feat_dim": self.pair_feat_dim,
                "global_feat_dim": self.global_feat_dim,
                "hidden_dim": self.hidden_dim,
                "state_dict": self.policy_net.state_dict(),
            },
            path,
        )

    def load_weights_from(self, other_path: str) -> None:
        """Warm-start policy and target networks from an existing checkpoint."""
        ckpt = torch.load(other_path, map_location="cpu", weights_only=True)
        weights = self._widen_inputs(ckpt["state_dict"], ckpt["pair_feat_dim"], ckpt["global_feat_dim"])
        self.policy_net.load_state_dict(weights)
        self.target_net.load_state_dict(weights)

    def _widen_inputs(
        self, weights: Dict[str, torch.Tensor], pair_dim: int, global_dim: int
    ) -> Dict[str, torch.Tensor]:
        pair_input = weights["pair_net.0.weight"]
        wait_input = weights["wait_net.0.weight"]
        widened_pair = torch.zeros(self.hidden_dim, self.pair_feat_dim + self.global_feat_dim)
        widened_pair[:, :pair_dim] = pair_input[:, :pair_dim]
        widened_pair[:, self.pair_feat_dim : self.pair_feat_dim + global_dim] = pair_input[:, pair_dim:]
        widened_wait = torch.zeros(self.hidden_dim, self.global_feat_dim)
        widened_wait[:, :global_dim] = wait_input
        return {**weights, "pair_net.0.weight": widened_pair, "wait_net.0.weight": widened_wait}

    @classmethod
    def load(cls, path: str) -> "DQNAgent":
        ckpt = torch.load(path, map_location="cpu", weights_only=True)
        agent = cls(
            k=ckpt["k"],
            pair_feat_dim=ckpt["pair_feat_dim"],
            global_feat_dim=ckpt["global_feat_dim"],
            hidden_dim=ckpt["hidden_dim"],
            epsilon=0.0,
        )
        agent.policy_net.load_state_dict(ckpt["state_dict"])
        agent.target_net.load_state_dict(ckpt["state_dict"])
        agent.policy_net.eval()
        return agent
