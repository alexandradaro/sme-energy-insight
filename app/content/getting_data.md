# Getting data

This page explains what to record, how to record it, and how much you need before each analysis step can run. You don't need everything at once: start with what you have and add more over time.

## 1. Data levels: what each level unlocks

| Level | What you record | What the app can do with it |
|---|---|---|
| **0** | Monthly bill or main meter only | Not enough for machine-level analysis. Start at Level 1. |
| **1** | Energy for each machine | Step 1: data check |
| **2** | Energy plus each machine's operating state (for example producing, idle, stopped) | All five analysis steps |
| **3** | Level 2 plus production counts (items made) and cycle time | A more accurate expected energy, so fewer false flags |
| **4** | Level 3 plus stop reasons and the product being made | Flags can be explained, not just found |

In the study, adding the operating state and production data cut the error of the expected-energy estimate by 67% to 77%. Without stop reasons or product records, 88% of one company's flagged events could not be checked.

## 2. Measuring energy at machine level

Many smaller firms have only a main meter (Knayer and Kryvinska 2023). You don't need new machines to measure energy per machine. Options, from simplest to most integrated:

- **Clamp-on current sensors with a data logger.** The sensors clip around a machine's supply cables without cutting them, and production doesn't stop (Atzeni et al. 2023; Seyedzadeh et al. 2025). Sensors that measure current only give an estimate of power. A power meter that also measures voltage gives true power.
- **Sub-meters on distribution boards,** for a group of machines or a line. Sensors can be fitted to an existing electrical panel to bring older machines into monitoring (Sorostinean, Neghina and Gellert 2026).
- **A smart meter read by a small low-cost computer** (Bonci et al. 2024).
- **The machine's own controller,** if it already reports power.

**Safety:** sensors inside a distribution board must be installed by a qualified electrician.

**Map each meter to its machines.** Electrical lines are not always labelled by what they supply, so record which meter or sensor measures which machine before you start (Verma et al. 2024).

## 3. Recording what each machine is doing

Energy alone cannot show whether use was justified, because a machine's energy depends on what it was doing (Theumer et al. 2021).

- **Operating state.** Use the states that make sense in your plant: for example producing, setting up, idle (on but not producing), stopped for an alarm, and off. Take them from the machine's controller or a signal light if possible. Otherwise, operators can log each change with the time on a simple sheet.
- **Do not work out the state from the energy reading.** If the state is derived from power, the analysis ends up predicting power from itself. The state must be recorded separately.
- **Production counts and cycle time,** from the machine counter or the production log.
- **Stop reasons:** for example loading, tool change, maintenance or waiting for material.
- **Product or job:** which product each machine was making.

## 4. How to record it

- **Interval:** every 1 to 15 minutes. Record the average power over each interval, not a single instant.
- **Timestamps:** use one clock for all machines, and note your time zone.
- **Gaps:** leave gaps empty. Never fill a gap with zero, because zero means "used no energy".
- **Machine register:** keep a list of machines, their meters, and what each machine does.
- **Calendar:** note planned shutdowns, public holidays and maintenance days.
- **Format:** download the upload template from this page. It has one row per machine per interval, with columns for timestamp, machine and energy or power, plus optional columns for state, items, cycle time, stop reason and product.

## 5. How long to record before analysing

| Data collected | What you can run |
|---|---|
| Under 2 months | Step 1 (data check) |
| 2 to 4 months | Steps 1, 2, 3 and 5 |
| 4 to 6 months | All five steps and the forecast, with a reliability warning |
| 6 months or more | All five steps and the forecast |

This table assumes you record energy and operating states (Level 2 or above). With energy only, the app runs step 1 whatever the length; with production counts but no states, it runs steps 1, 2 and 5.

Six months or more is better, because it is more likely to include holidays, shutdowns and seasonal changes.

## 6. Keeping data safe

Keep your records on your own systems, and use machine codes rather than names if you prefer. Files uploaded to this app are processed during your session only and are not stored. Processing runs on Streamlit Community Cloud's servers.

## Sources

Atzeni et al. (2023); Bonci et al. (2024); Knayer and Kryvinska (2023); Seyedzadeh et al. (2025); Sorostinean, Neghina and Gellert (2026); Theumer et al. (2021); Verma et al. (2024). Full references are on the About page.
