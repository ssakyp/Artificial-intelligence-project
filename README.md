# Learning to Dispatch Rescued Food

KBTU Artificial Intelligence final project by Sultan Sakyp, Nurkin Aidar and Zhashkeyev Aikhan.

We train a reinforcement learning agent to dispatch volunteer drivers for food rescue. Data comes from the FoodGo Test Dataset: 500 donation orders and 50 volunteer drivers in Pittsburgh (Rubinstein 2020, Zenodo `doi:10.5281/zenodo.3801643`).

The number of open orders and available drivers changes all the time, but a neural network needs a fixed-size output. So the environment, a Gymnasium-compatible MDP, offers $k+1$ actions per order: send one of the $k$ closest feasible drivers, or wait.

## Who wrote what

| Member | Module | Files |
| --- | --- | --- |
| Sultan Sakyp | Environment, data pipeline and CP-SAT oracle | `env/data_loader.py`, `env/food_rescue_env.py`, `env/cpsat_oracle.py` |
| Nurkin Aidar | Baselines and tabular Q-learning | `baselines/heuristics.py`, `agents/q_learning.py` |
| Zhashkeyev Aikhan | Pair-scoring DQN, training and evaluation | `agents/dqn.py`, `experiments/train.py`, `experiments/evaluate.py`, `experiments/plots.py` |

## Setup

You need Python 3.10 or newer. A virtual environment keeps the packages separate:

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
source .venv/Scripts/activate    # Windows (Git Bash)
.venv\Scripts\activate           # Windows (PowerShell / cmd)

pip install -r requirements.txt
```

Run every command below from the repository root with the environment active. On some macOS and Linux systems the interpreter is called `python3`.

## Watch the policies on a map

```bash
python frontend/server.py
```

Open http://127.0.0.1:8080. To use another port, set the `PORT` environment variable.

The page plays one simulated day, 08:00 to 18:00, twice side by side: once with the policy you pick and once with the nearest-driver baseline, on the same orders and drivers.

In the sidebar you choose the policy, how many orders and drivers to simulate, and the demand pattern. Top-k, the chance that a driver declines, the penalty for spoiled fresh food and the random seed are under *Advanced settings*. When a run finishes, a table compares the policy's end-of-day numbers with the baseline. Below it, a feed lists what the policy decided for each order; select an entry to find that order on both maps.

| On the map | Meaning |
| --- | --- |
| Blue truck badge | Idle driver |
| Amber or dark green teardrop | Driver heading to a pickup or delivering; the point shows the direction |
| Square with a leaf | Fresh food; the ring around it shrinks as the food gets closer to spoiling |
| Square with a box | Shelf-stable food |
| Purple clock on an order | The policy is holding the order back for now |
| Green check | Delivered |
| Red cross | Spoiled |

Hover over or click a marker to see its details. The same driver or order lights up on both maps. Space plays and pauses, and the arrow keys jump 5 minutes (30 with Shift). Playback stops at 18:00.

The page needs internet access. Map tiles come from OpenStreetMap, the Barlow fonts from Google Fonts (the page falls back to the system font without them), and the server gets road routes from the public OSRM service, caching them in `.cache/road_routes.json`. If OSRM can't be reached, drivers move in straight lines.

### How the frontend is organized

There is no build step and no Node.js. `server.py` serves the files below as they are, and the browser loads the scripts as ES modules.

| Path | What it does |
| --- | --- |
| `frontend/server.py` | Serves the page, runs both simulations (`GET /api/simulate`) and returns road routes (`POST /api/routes`) |
| `frontend/road_routes.py` | Fetches road geometry from OSRM and caches it |
| `frontend/index.html` | Markup for the sidebar, playback bar, maps and map key |
| `frontend/styles.css` | Styles, including the single-column layout for narrow screens |
| `frontend/icons/*.svg` | Map markers, also shown in the map key and decision feed, plus the play, pause and restart button icons |
| `frontend/js/main.js` | Entry point: runs simulations and handles playback, shortcuts, hover and selection |
| `frontend/js/api.js` | Calls `/api/simulate` and checks the response |
| `frontend/js/state.js` | Shared state and the start and end of the simulated day |
| `frontend/js/render-panel.js` | Works out where every order and driver is at the current minute and draws one map |
| `frontend/js/markers.js` | Draws what surrounds the icons: driver teardrops, countdown rings, labels |
| `frontend/js/icons.js` | Loads the SVG icons and caches them at the screen's pixel ratio |
| `frontend/js/map-view.js` | Map projection and OpenStreetMap tiles |
| `frontend/js/road-paths.js`, `road-routes.js` | Route geometry, and loading routes from the server |
| `frontend/js/sidebar.js` | Results table and decision feed |
| `frontend/js/palette.js`, `format.js`, `dom.js` | Map colors, number and time formatting, a DOM helper |

## Run a policy from the command line

This runs one simulated day with a pre-trained policy and with the nearest-driver baseline, then compares the two. With 30 orders or fewer, or with `--with-cpsat`, the CP-SAT oracle is added for reference.

```bash
python run_demo.py --policy dqn --orders 100 --drivers 20 --k 5 --fresh-penalty -15.0 --reject-prob 0.1 --seed 42
```

To train from scratch instead of loading the checkpoint, add `--train-episodes`:

```bash
python run_demo.py --policy dqn --orders 100 --drivers 20 --train-episodes 30 --seed 42
```

## Reproduce the experiments

These train the agents, evaluate every policy over 30 seeds and draw the charts. Tables go to `results/` and charts to `results/charts/`.

```bash
python -m experiments.train
python -m experiments.evaluate
python -m experiments.plots
```

## Build a standalone executable

```bash
pyinstaller --onefile --noconfirm --add-data "data:data" --add-data "checkpoints:checkpoints" --name run_demo run_demo.py
```
