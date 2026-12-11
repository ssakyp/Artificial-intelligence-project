# Learning to Dispatch Rescued Food

**KBTU Artificial Intelligence — Final Project**  
**Team Members:** Sultan Sakyp · Nurkin Aidar · Zhashkeyev Aikhan

## Overview
This repository implements a Reinforcement Learning dispatcher for dynamic volunteer-based food rescue using the **FoodGo Test Dataset** (500 donation orders, 50 volunteer drivers; Rubinstein 2020, Zenodo `doi:10.5281/zenodo.3801643`).

To handle a variable number of active orders and available drivers with a fixed-size neural network, we formulate the problem as a Gymnasium-compatible MDP with a **$k+1$ pair-scoring action space** (top-$k$ closest feasible drivers + 1 `wait` action).

## Repository Structure & Team Ownership
| Member | Module | Files |
| --- | --- | --- |
| **Sultan Sakyp** | Environment, Data Pipeline & CP-SAT Oracle | `env/data_loader.py`, `env/food_rescue_env.py`, `env/cpsat_oracle.py` |
| **Nurkin Aidar** | Baselines & Tabular Q-Learning | `baselines/heuristics.py`, `agents/q_learning.py` |
| **Zhashkeyev Aikhan** | Pair-Scoring DQN, Training & Evaluation Suite | `agents/dqn.py`, `experiments/train.py`, `experiments/evaluate.py`, `experiments/plots.py` |

## Quick Start

### 0. Setup
Requires Python 3.10+. A virtual environment is recommended:

```bash
python -m venv .venv
# Activate it:
source .venv/bin/activate        # macOS / Linux
source .venv/Scripts/activate    # Windows (Git Bash)
.venv\Scripts\activate           # Windows (PowerShell / cmd)

pip install -r requirements.txt
```

All commands below assume the environment is active (or that the packages are installed in your system Python). Run them from the repository root. On some macOS/Linux systems the interpreter is `python3` instead of `python`.

### 1. Live Interactive Map Visualizer (Split-Screen Demo)
```bash
python frontend/server.py
```
Then open **`http://127.0.0.1:8080`** in your browser to watch **Pair-Scoring DQN vs. Nearest Driver** side-by-side on the Pittsburgh map.

### 2. Live Parameterized CLI Demo (Pre-trained Checkpoints)
```bash
python run_demo.py --policy dqn --orders 100 --drivers 20 --k 5 --fresh-penalty -15.0 --reject-prob 0.1 --seed 42
```

### 3. Live Training Mode (Optional)
```bash
python run_demo.py --policy dqn --orders 100 --drivers 20 --train-episodes 30 --seed 42
```

### 4. Reproducing All 30-Seed Experiments & Charts
```bash
python -m experiments.train
python -m experiments.evaluate
python -m experiments.plots
```

### 5. Building Standalone Executable
```bash
pyinstaller --onefile --noconfirm --add-data "data:data" --add-data "checkpoints:checkpoints" --name run_demo run_demo.py
```
