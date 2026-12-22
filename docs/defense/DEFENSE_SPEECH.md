# Final Defense Speaking Script (17 Slides · ~15–17 Minutes)

**Order of Speakers:**
1. **Nurkin Aidar** — Slides 1–5 (~4 min)
2. **Zhashkeyev Aikhan** — Slides 6–9 (~4 min)
3. **Sultan Sakyp** — Slides 10–17 + Live Interactive Demo (~7.5 min)

---

## Part 1: Nurkin Aidar (Slides 1–5)

### Slide 1 · Title
> "Good morning/afternoon, Professor. I'm **Aidar**, and together with **Aikhan** and **Sultan**, our project is **Learning to Dispatch Rescued Food**—an AI system that learns how to match food donations to volunteer drivers."

### Slide 2 · Team & Ownership
> "We divided the codebase into three independent modules integrated into one live command center:
> - **Sultan** built the FoodGo data pipeline, Gymnasium MDP simulator, and CP-SAT offline oracle.
> - **I** built the heuristic baselines—Random, FCFS, Nearest Driver—the 192-state discretization, Tabular Q-Learning for 20-order benchmarks, and the interactive XAI Command Center & AI Lab.
> - **Aikhan** built the Pair-Scoring DQN, 30-seed evaluation suite, ablations, and charts."

### Slide 3 · Broader Context
> "Roughly **40%** of edible food in the US goes to waste, while **412 Food Rescue** in Pittsburgh has saved over **30 million pounds** since 2015.
> Unlike Uber or DoorDash, volunteer drivers are unpaid, work short **4-hour shifts**, cannot be forced to reposition, and reject about **10%** of offers—so smarter dispatching directly saves more food without recruiting more drivers."

### Slide 4 · Claims & Problem Statement
> "Each donation arrives with coordinates, quantity (`1–3` units), a perishability flag, and a spoilage deadline.
> Simple rules like *Nearest Driver* fail during rush hours because they are myopic—sending a driver to a non-urgent order now can leave a fresh-food burst unserved 10 minutes later.
> Our claim is that a fixed-size **$k+1$ MDP** lets RL scale from 20 to 500 orders and learn when to defer non-urgent orders to rescue more fresh food."

### Slide 5 · Comparative Literature Review
> "We compare four streams of work:
> - **Classical heuristics** (FCFS, Nearest Driver) run in real time, $O(N)$, but fail during rush-hour spikes.
> - **Offline optimization** (Rubinstein 2020, CP-SAT) gives a strong offline reference, but needs full future knowledge—so it can't run live.
> - **Volunteer AI** (Shi et al. 2020; RescueLens 2025) highlights volunteer unreliability, motivating our 10% rejection model.
> - **RL Foundations** (Watkins & Dayan 1992; Mnih et al. 2015) give us Q-Learning and DQN, which we adapt with $k+1$ pair-scoring to handle changing fleet sizes. Now Aikhan will explain our method and main results."

---

## Part 2: Zhashkeyev Aikhan (Slides 6–9)

### Slide 6 · MDP Formulation `(S, A, R, P)`
> "Thanks, Aidar. We model dispatch as an MDP:
> - **State $S$:** A 6-dimensional global context—time of day, rush-hour flag, pending fresh-order flag, free-driver ratio, current freshness, and slack—plus pair features for the **$k=5$ closest feasible drivers**.
> - **Action $A$ ($k+1$):** Slots `0` to `4` assign a feasible driver under hard capacity, shift, and deadline checks; slot `5` performs a **non-blocking 10-minute deferral** so urgent fresh orders can go first.
> - **Reward $R$:** `+1` per unit on time (with `+2` fresh priority bonus), `-15` if fresh food spoils (`-2` non-fresh), and `-0.05` per km or deferral."

### Slide 7 · Pair-Scoring DQN Architecture
> "A standard DQN with 50 fixed driver outputs fails because free drivers change every minute.
> Our trick is a **shared Pair-Net** that scores each `(order, driver_i)` pair with global context, plus a **Wait-Net** for the deferral action—always outputting **$k+1$ Q-values** with invalid slots masked (`-1e9`).
> We train with Double-DQN, Huber loss, soft Polyak updates ($\tau = 0.02$), and validation checkpointing—scaling from Tabular Q-Learning (20 orders, 800 episodes) to DQN (100 orders) and warm-start transfer to 500 orders."

### Slide 8 · Experimental Design
> "We use the real **FoodGo Test Dataset** from Zenodo: **500 orders** (89 perishable) and **50 drivers** in Pittsburgh, with Haversine travel times at `40 km/h + 4 min` service.
> We test **Quiet**, **Busy** (rush-hour spikes), and **Mixed** regimes with `10%` driver rejections across **30 held-out seeds (1000–1029)**."

### Slide 9 · 30-Seed Benchmark (100 Orders)
> "Here are the 30-seed results across all 5 proposal metrics on 100 orders:
> - Offline **CP-SAT** is our reference with full future knowledge, at **96.16%** fresh on-time.
> - **Pair-Scoring DQN** reaches **87.19%** fresh on-time, beating **Nearest Driver** (**50.99%**) by **+36.2 percentage points**.
> - DQN also delivers faster (**61.5** vs. **64.1 minutes**) and drives fewer kilometers per unit (**9.87** vs. **10.44 km**). Now Sultan will break down regimes, ablations, learned behavior, critique, and the live demo."

---

## Part 3: Sultan Sakyp (Slides 10–17)

### Slide 10 · Quiet vs. Busy Hour Regimes
> "Thanks, Aikhan. Splitting the 100-order day by congestion shows *why* RL helps:
> - In **Quiet Hours**, Nearest Driver gets **75.21%**, while **DQN reaches 91.21%** (**+16 pp**), closing in on CP-SAT (**99.29%**).
> - In **Busy Hours**, Nearest Driver collapses to **39.66%**, whereas **DQN holds 82.78%** (**+43.1 pp**), cutting food waste (`47.43` vs. `51.13` units) and cutting the CP-SAT gap (`2.97%` vs. `5.09%`)."

### Slide 11 · Ablation & Scaling (`20 → 500` Orders)
> "On the left, our remove-one-part ablation proves the agent actually learned urgency: removing the freshness feature drops DQN from **87.19%** to **70.16%**, and removing the spoilage penalty drops it to **57.70%** (as its deferral rate falls from `66.5%` to `33.1%`).
> On the right, across scales: on 20 orders **Tabular Q-Learning** hits **85.81%** (marked in teal), and on 500 orders warm-started **DQN** keeps **65.39%** vs. Nearest Driver's **26.41%** (**+39 pp**) while reducing total waste."

### Slide 12 · What DQN Learned (Explainability & Rush-Hour Mechanics)
> "Opening the black box confirms *how* the policy achieves these gains:
> - On the left, during the lunch (`11:30`) and afternoon (`14:45`) arrival spikes, Nearest Driver's cumulative fresh spoilage shoots up to **~8.6 orders/day**, whereas DQN stays flat around **~2.3**.
> - On the right, without any hard-coded priority rules, DQN learned to **defer 76% of shelf-stable orders** during busy hours while dispatching **64% of fresh orders immediately**—effectively reserving fleet capacity for perishable food."

### Slide 13 · Ideal vs. Realistic Conditions
> "So far every trip ran in ideal conditions. We then added **11 real-world conditions**: rain and snow, heat, traffic, construction, driver experience, vehicle condition, breakdowns, police stops, pickup delays, fuel and parking.
> - Every policy gets worse. On 100 orders, Nearest Driver falls from **51.0%** to **22.0%** of fresh orders on time, and our original DQN from **87.2%** to **44.3%**. So the DQN still saves about twice as much fresh food, although it was trained only on ideal days.
> - We also retrained the DQN on realistic days. On 100 orders the gain is **+3.3 ± 5.4 points**, which is within chance, and it wastes more food in total, **97.0** vs. **88.0** units. On 500 orders the gain is clear: **+7.7 ± 2.4 points**.
> - We checked whether seeing the weather, traffic and driver data helps. We trained each version three times: with the conditions it averages **44.9%**, without them **47.8%**. So these inputs did not help, and we report that honestly."

### Slide 14 · Which Conditions Matter Most
> "We turned the conditions off one at a time.
> - **Parking** costs the most: without it the DQN saves **62.8%** instead of **47.5%**, because it adds minutes to every trip.
> - Fuel stops and bad weather come next, at **60.5%** and **58.7%** without them.
> - One result needs care: the DQN does worse with traffic turned off, probably because it was trained with traffic on. Rush traffic affects only downtown, not the whole city."

### Slide 15 · Critical Reflection (Flaws & Limitations)
> "To be transparent about limitations:
> 1. **Fresh vs. Non-Fresh Trade-Off:** Deferring non-fresh orders rescues `+36.2%` more fresh food on 100 orders, but slightly increases non-fresh waste (`32.03` vs. `30.90` units).
> 2. **Coarse Tabular State Space:** On 20 orders, 192-state Q-Learning rescues `85.81%` fresh food but wastes `8.57` vs. `5.50` total units.
> 3. **Multi-Stop Batching Gap:** Single-order dispatch still trails CP-SAT (`87.19%` vs. `96.16%`) because CP-SAT schedules across known future arrivals.
> 4. **Simulator Assumptions:** The delays and probabilities of our 11 conditions are our own estimates, not Pittsburgh data, and rejections are a uniform 10%."

### Slide 16 · Ethics & Safety (LO7)
> "For real-world deployment, distance penalties (`-0.05/km`) risk **starving distant shelters**, and learned policies can **burn out reliable volunteers**. We recommend neighborhood quotas, driver dispatch caps, and human-in-the-loop oversight.
> Better yet, we actually **implemented and verified** the driver dispatch cap live: capping drivers at **≤5 trips/day** cuts Gini workload inequality from **`0.30` to `0.25`** and reduces total waste (`59 → 52` units) with **zero drop in fresh food rescued (`82.3%`)**."

### Slide 17 · Live Code & Interactive Command Center Demo
> "Finally, here is our live demo—both the reproducible CLI (`run_demo.py`, running in under 2 seconds) and our **FoodRescue AI Command Center** (`http://127.0.0.1:8080`), where we can show five things right now. The page opens in the Simple view; we press **V** for the Detailed view before items 2 to 4:
> 1. **Split-Screen Pittsburgh Map** with real OSRM roads and live `82.3% vs 47.1%` scoreboard.
> 2. **Beat-the-AI Quiz (`C`)** — Professor, before we reveal the Q-values, would you dispatch or hold a rush-hour box?
> 3. **Counterfactual What-If XAI** — click an order and flip `Non-fresh → Fresh` live on PyTorch to watch DQN instantly reverse its decision on the map.
> 4. **AI Lab (`L`)** — benchmark all 7 models + CP-SAT on any parameters you choose in 2 seconds, or **Train Live** a brand-new DQN from scratch in 4 seconds and deploy it straight onto the Pittsburgh map!
> 5. **Realistic Conditions** — in Setup, pick *Realistic Day* or *Snowstorm*, choose the weather, or switch any other condition on or off. In the Simple view, click a driver to see how many minutes traffic, snow or parking add to the trip. Professor, which one should we change?"
