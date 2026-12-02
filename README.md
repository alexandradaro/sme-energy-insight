# SME Energy Insight

A prototype web application that helps small and medium-sized manufacturers use their own machine data to find energy that may be avoidable. It was developed for a Master's study in Mechanical Engineering at the Durban University of Technology: *A Predictive Analytics-Based Approach for Energy Efficiency Optimisation in SMEs within Smart Manufacturing Systems*.

The app puts into practice a six-stage framework (readiness and energy assessment, minimum viable data, data integration, predictive analytics, decision support, and implementation and continuous improvement). Inside it, five analysis steps work on uploaded data:

1. a data check;
2. idle energy against the best demonstrated level;
3. a state rule;
4. context-aware detection with an expected-energy model;
5. priorities.

There is also a next-hour forecast. Companies A and B from the study are built in as worked examples.

## Run it

```
pip install -r app/requirements.txt
cd app
streamlit run streamlit_app.py
```

Python 3.13 was used. On Streamlit Community Cloud, the main file is `app/streamlit_app.py`.

## Check it

```
cd app
python -m pytest tests
```

The tests include a reproduction test: for Companies A and B, the app's results must equal the study's saved results (`results/`). Every rule the app uses that is not in the study's analysis is listed, with its reason and test, in [`app/DESIGN_DECISIONS.md`](app/DESIGN_DECISIONS.md).

## What is in this repository

| Folder | Contents |
|---|---|
| `app/` | The app: analysis package (`sme_energy/`), pages (`views/`), guide text (`content/`), example upload files (`examples/`), tests, tools and reports |
| `prepared/` | Hourly machine data for Companies A and B, as prepared in the study (data preparation notebook) |
| `results/` | The study's saved results that the app shows or is tested against (forecasting, detection and decision-support notebooks) |

The study's notebooks and the raw dataset are not included. `app/tools/make_examples.py` and `app/tools/upload_path_check.py` need the raw dataset files (`company_A.csv`, `company_A_labelled_subset.csv`, `company_B.csv`) in the repository's top folder; download them from the dataset's GitHub page (below).

## Licence and data terms

- **Code:** the MIT licence in [`LICENSE`](LICENSE) covers the code only.
- **Data:** the files in `prepared/`, `results/` and `app/examples/` are derived from the SME Manufacturing Dataset by Atzeni et al. (2023). They are shared for research and educational purposes only and remain under the dataset authors' terms.
  - Dataset: https://github.com/HumanCenteredTechnology/SME-Manufacturing-Dataset
  - Citation: Atzeni, D., Ramjattan, R., Figliè, R., Baldi, G. and Mazzei, D. 2023. Data-driven insights through industrial retrofitting: an anonymized dataset with machine learning use cases. *Sensors*, 23(13): 6078. https://doi.org/10.3390/s23136078

If you use the data, cite Atzeni et al. (2023).
