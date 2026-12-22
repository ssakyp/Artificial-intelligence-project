# Learning to Dispatch Rescued Food

KBTU Artificial Intelligence final project by Sultan Sakyp, Nurkin Aidar and Zhashkeyev Aikhan.

We train a reinforcement learning agent to dispatch volunteer drivers for food rescue. Data comes from the FoodGo Test Dataset: 500 donation orders and 50 volunteer drivers in Pittsburgh (Rubinstein 2020, Zenodo `doi:10.5281/zenodo.3801643`).

The number of open orders and available drivers changes all the time, but a neural network needs a fixed-size output. So the environment, a Gymnasium-compatible MDP, offers $k+1$ actions per order: send one of the $k$ closest feasible drivers, or wait.

## What's where

| Path | What it is |
| --- | --- |
| `run_demo.py` | Command-line demo: one simulated day, policy against baseline |
| `requirements.txt` | Python packages the project needs |
| `env/` | The simulated world: loads the FoodGo data, runs the dispatch environment, computes the CP-SAT reference solution, and simulates delivery conditions such as weather and breakdowns |
| `baselines/` | Simple rules to compare against: random, first come first served, nearest driver |
| `agents/` | The learning agents: tabular Q-learning and the DQN |
| `experiments/` | Trains the agents, evaluates every policy and draws the charts |
| `frontend/` | The web dashboard and its server |
| `data/` | The FoodGo dataset: orders and volunteers as CSV, the original download and its Zenodo record |
| `checkpoints/` | Trained agents, loaded by the demo and the dashboard |
| `results/` | Evaluation tables, training curves and demo output, with charts in `results/charts/` |
| `tests/` | Checks for the delivery conditions, the server and the saved results |
| `scripts/` | Builds the report and slides in `submission/` |
| `submission/` | What we hand in: report, slide decks, 20-, 100- and 500-order results, source code archive and GitHub link |
| `docs/defense/` | Speaking script for the defense |
| `docs/proposal/` | The earlier proposal and concept presentation |
| `docs/course/` | Syllabus and assignment instructions from the course |

`submission/source_code.zip` and the CSV files in `submission/` are snapshots. They don't update when the project changes. The deck for the defense is `Learning to Dispatch Rescued Food-redesigned.pptx`; `FoodRescue_Defense_Slides.pptx` is the version built entirely by a script.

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

The page opens in the **Simple** view. It shows only fresh orders, drivers on shift and what is slowing drivers down right now. Thin lines show where each driver is going. Click a driver to highlight its route on both maps and see how many minutes each condition adds to the trip. Under *Setup* you choose the method for each map and the conditions. Press `V` or use the switch at the top for the **Detailed** view, which adds every order and route, the *Why AI* tab, Tour, Quiz and AI Lab. The rest of this section describes the Detailed view.

In the sidebar you choose the policy, how many orders and drivers to simulate, the demand pattern and the delivery conditions. Top-k, the chance that a driver declines, the penalty for spoiled fresh food and the random seed are under *Advanced settings*. When a run finishes, a table compares the policy's end-of-day numbers with the baseline. Below it, a feed lists what the policy decided for each order; select an entry to find that order on both maps.

| On the map | Meaning |
| --- | --- |
| Blue truck badge | Idle driver |
| Amber or dark green teardrop | Driver heading to a pickup or delivering; the point shows the direction |
| Square with a leaf | Fresh food; the ring around it shrinks as the food gets closer to spoiling |
| Square with a box | Shelf-stable food |
| Purple clock on an order | The policy is holding the order back for now |
| Green check | Delivered |
| Red cross | Spoiled |
| Dashed amber circle | Active construction zone |
| Dashed red circle | Downtown rush-hour traffic |
| Red *breakdown* label | Driver waiting for a repair |

The address bar always holds the settings of the run on screen, so a bookmark or a copied address reopens the same scenario. **Copy link** also adds the current time (for example `&at=12:40`), and opening that link pauses at that moment. Links point at your own server (`127.0.0.1`), so whoever opens one needs the project running on their machine.

The chart under the results counts fresh orders delivered through the day for both policies, so you can see when one pulls ahead. Hover over it to compare any minute, and click to jump playback there. Hover over or click a marker to see its details. The same driver or order lights up on both maps. Space plays and pauses, and the arrow keys jump 5 minutes (30 with Shift). Scroll over a map to zoom and drag to pan; both maps move together. The buttons in the corner, or `+`, `-` and `0`, zoom in, zoom out and fit the whole area again. Playback stops at 18:00.

The first run needs internet access; after that the page works offline. The browser only talks to `server.py`. The server fetches map tiles from OpenStreetMap and road routes from the public OSRM service, and keeps both under `.cache/` (`tiles/` and `road_routes.json`). The Barlow fonts ship with the repo in `frontend/fonts/`. The first time a scenario runs, its routes take a while to download (about half a minute for 100 orders), and a card over the maps shows the two steps of a run, simulating the day and then loading road routes with a progress bar, until every trip follows real roads. After that the scenario loads from the cache almost at once. If the routes can't be loaded, the loader says whether the server or the routing service is unreachable and offers **Try again**, which resumes where the download stopped, or **Play with straight lines**.

To prepare for an offline demo, open the page once on the machine you'll present from, with the window at the size you'll use, and run the scenarios you plan to show. Map tiles are cached per zoom level, and the zoom depends on how large the maps are on screen.

### Delivery conditions

**Ideal** is the original simulator: constant speed and no incidents. **Realistic** turns on eleven conditions. In the sidebar, the *Weather* menu sets rain, snow and heat, and each other condition has its own switch. The results then also show the day's weather and an incident count for both policies, and the decision feed lists each incident.

| Condition | Effect |
| --- | --- |
| Rain and snow | Trips 15% or 35% slower, higher breakdown risk |
| Hot weather | Never on the same day as snow. Fresh orders arriving in the heat have 25% less slack before they spoil |
| Rush-hour traffic | Between 10:45-12:15 and 14:00-15:30, the part of a trip within 5 km of downtown is 50% slower |
| Construction | Three zones with active hours: 8 extra minutes and higher breakdown risk |
| Driver experience | 2-10 years; experienced drivers lose less time in bad weather and have fewer breakdowns and police stops |
| Vehicle condition | Good, worn or poor: 1%, 4% or 10% base breakdown chance per trip |
| Breakdowns | The driver is out for 60 minutes and the order needs another driver |
| Police stops | 5% chance per trip of a 5-15 minute delay |
| Pickup delays | 15% chance that the food isn't ready, 5-15 minutes |
| Fuel | A driver who runs low spends 10 minutes refuelling |
| Parking | 2-8 minutes at each stop, longest downtown and at rush hour |

These numbers are our assumptions, because FoodGo has no data on them. They are constants at the top of `env/conditions.py`. The same seed gives every policy the same weather, zones, drivers and vehicles. Policies see current conditions and breakdown risk, but never future incidents.

In realistic mode, *Pair-Scoring DQN* is the model retrained on these conditions, and *DQN (trained on ideal)* is the original one. CP-SAT runs in ideal mode only.

### How the frontend is organized

There is no build step and no Node.js. `server.py` serves the files below as they are, and the browser loads the scripts as ES modules.

| Path | What it does |
| --- | --- |
| `frontend/server.py` | Serves the page, runs both simulations (`GET /api/simulate`), returns road routes (`POST /api/routes`) and map tiles (`GET /tiles/...`) |
| `frontend/road_routes.py` | Fetches road geometry from OSRM and caches it |
| `frontend/map_tiles.py` | Fetches OpenStreetMap tiles and caches them on disk |
| `frontend/index.html` | Markup for the sidebar, playback bar, maps and map key |
| `frontend/styles.css` | Styles, including the single-column layout for narrow screens |
| `frontend/fonts/` | Barlow and Barlow Condensed, with their license (`OFL.txt`) |
| `frontend/favicon.svg` | Browser tab icon |
| `frontend/icons/*.svg` | Map markers, also shown in the map key and decision feed, plus the play, pause and restart button icons |
| `frontend/js/main.js` | Entry point: runs simulations and handles playback, shortcuts, hover and selection |
| `frontend/js/api.js` | Calls `/api/simulate` and checks the response |
| `frontend/js/state.js` | Shared state and the start and end of the simulated day |
| `frontend/js/render-panel.js` | Works out where every order and driver is at the current minute and draws one map |
| `frontend/js/simple-view.js` | Simple view: the line of current conditions and the driver and order cards |
| `frontend/js/simple-panel.js` | Draws one map in the Simple view |
| `frontend/js/markers.js` | Draws what surrounds the icons: driver teardrops, countdown rings, labels |
| `frontend/js/icons.js` | Loads the SVG icons and caches them at the screen's pixel ratio |
| `frontend/js/map-camera.js`, `map-gestures.js` | The shared zoom and pan, and the scroll, drag, double-click and button handling |
| `frontend/js/map-view.js` | Map projection, and drawing the muted map tiles |
| `frontend/js/road-paths.js`, `road-routes.js` | Route geometry, and loading routes from the server |
| `frontend/js/sidebar.js` | Results tiles and decision feed |
| `frontend/js/delivery-chart.js` | Line chart of fresh orders delivered over the day |
| `frontend/js/run-progress.js` | Loading card shown while a run prepares, and the choices when routes fail |
| `frontend/js/challenge.js` | Challenge mode: a short quiz on what you would do with an order, compared with what the policy did |
| `frontend/js/lab-modal.js` | AI Lab window: compares all policies, trains an agent live and shows the experiment results |
| `frontend/js/whatif.js` | What-if controls: change the conditions of a decision and see whether the policy changes its mind |
| `frontend/js/conditions.js` | Delivery condition settings, weather, construction zones and incident texts |
| `frontend/js/scenario-link.js` | Reads scenario settings from the page address and builds shareable links |
| `frontend/js/palette.js`, `format.js`, `dom.js` | Map colors, number and time formatting, a DOM helper |

## Run a policy from the command line

This runs one simulated day with a pre-trained policy and with the nearest-driver baseline, then compares the two. With 30 orders or fewer, or with `--with-cpsat`, the CP-SAT oracle is added for reference.

```bash
python run_demo.py --policy dqn --orders 100 --drivers 20 --k 5 --fresh-penalty -15.0 --reject-prob 0.1 --seed 42
```

For realistic conditions add `--mode realistic`. `--weather snow` fixes the weather for the day, `--without parking fuel` turns conditions off, and `--only weather breakdown` keeps just the ones you name:

```bash
python run_demo.py --policy dqn --mode realistic --weather snow --seed 42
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

The experiments under realistic conditions run separately and leave the results above untouched:

```bash
python -m experiments.realistic train
python -m experiments.realistic evaluate
python -m experiments.realistic effects
python -m experiments.realistic_plots
```

`train` trains six models on 100 orders: three that see the conditions and three that don't, each from a different seed. They are saved in `checkpoints/realistic_runs/`. The model that sees the conditions and scores best on the validation days becomes `checkpoints/dqn_realistic.pt`, which the demo and the dashboard use for every size.

`evaluate` compares Nearest Driver, the original DQN and the retrained DQN in both modes. `effects` turns off one condition at a time and also tests all six training runs.

CP-SAT is an offline reference, not a strict upper bound: it measures every pickup from the driver's starting point instead of the previous drop-off.

## Run the tests

```bash
pip install pytest
python -m pytest tests
```

## Rebuild the report and slides

These overwrite the files in `submission/` using the current `results/`.

| Command | Updates |
| --- | --- |
| `python -m scripts.generate_report` | `SakypP1.pdf` |
| `python -m scripts.generate_slides` | `FoodRescue_Defense_Slides.pptx` |
| `python -m scripts.fix_redesigned_slides` | `Learning to Dispatch Rescued Food-redesigned.pptx`, edited in place. Expects the 15-slide version, so don't run it after the next command |
| `python -m scripts.add_realistic_slides` | Adds or refreshes the two slides on realistic conditions in the same deck |

## Build a standalone executable

```bash
pyinstaller --onefile --noconfirm --add-data "data:data" --add-data "checkpoints:checkpoints" --name run_demo run_demo.py
```
