
# Amharic Ethiopian Tourism Chatbot

A hybrid NLP conversational agent developed for the Natural Language Processing course (ArIn7017) at Addis Ababa Science and Technology University.

The chatbot answers questions about Ethiopian tourist destinations, accommodation, transportation, historical sites, cultural events, entrance fees and other tourism-related topics in Amharic, with English response support.

## System Architecture

- Amharic text preprocessing and character normalization.
- Word-level and character-level TF-IDF feature extraction.
- Balanced Linear SVM for intent classification.
- Rule-assisted intent identification.
- Dictionary-based entity extraction with fuzzy matching.
- Dialogue management and contextual clarification.
- Retrieval-based bilingual knowledge base.
- Interactive Streamlit application.

The system retrieves stored answers rather than generating new factual responses.

## Data Sources

### Self-Collected Survey

The primary dataset was collected through a voluntary Google Forms survey conducted from December 10–13, 2026.

- Consenting respondent records: 23
- Collected question responses: 637
- Retained scenario-labeled questions: 556
- Training samples: 389
- Validation samples: 84
- Test samples: 83

The dataset was separated by respondent to minimize information leakage between splits. Scenario-derived labels were used as weak supervision.

The survey collection, preprocessing and annotation procedures are documented in `scripts/create_survey.gs`, `scripts/prepare_survey.py` and `scripts/review_test_annotations.py`.

### External Datasets

AmQA and Tourism AVQA were explored during initial development but excluded from the final classifier dataset due to limited relevance and differences in task structure.

The final classifier uses 100% self-collected survey data.

### Tourism Knowledge Base

Public tourism websites, government information, UNESCO heritage references and other tourism-related sources were used to construct and expand the knowledge base.

The final knowledge base contains:

- 188 bilingual records
- 114 factual records
- 12 supported tourism destinations
- 89 registered sources

Source URLs, access dates, license information and usage notes are documented in `data/kb_final/sources.csv`. Knowledge base summaries received AI-assisted writing and editing; independent human language and factual verification remain incomplete.

## Installation and Setup

Python 3.12 is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The original environment's dependency versions are recorded in `requirements-frozen.txt`.

The full application requires the locally retained trained model and metadata:

- `models/intent_classifier.joblib`
- `models/model_metadata.json`

Private survey data, processed splits, evaluation artifacts and model files are intentionally excluded from the public repository. Authorized academic reviewers require access to these local artifacts for full reproduction.

## Running the Application

```powershell
python -m streamlit run app.py
```

The application supports automatic conversation, guided knowledge base lookup and developer mode for inspecting intent predictions, extracted entities and retrieved entries.

## Evaluation Results

### Intent Classification

Human review was completed for 83 held-out questions. Of these, 72 were verified and 11 were classified as ambiguous and excluded from the human-reviewed evaluation.

| Metric | Result |
|---|---:|
| Accuracy | 90.28% |
| Macro Precision | 74.44% |
| Macro Recall | 71.75% |
| Macro F1-score | 71.17% |
| Weighted F1-score | 89.47% |

### Chatbot Evaluation

| Targeted diagnostic check | Result |
|---|---:|
| Previous V3 knowledge base | 22/44 (50.00%) |
| Final knowledge base | 41/44 (93.18%) |
| Final direct retrieval | 44/44 (100%) |

The final knowledge base expansion improved targeted retrieval and conversation checks without retraining the classifier. These development checks are not independent measures of classification accuracy, factual correctness or Amharic language quality.

## Project Notebooks

Run the notebooks in the following order using the project environment and authorized local data artifacts:

1. `01_data_exploration.ipynb` — Knowledge base exploration.
2. `02_survey_data_preprocessing.ipynb` — Data cleaning and preprocessing.
3. `03_intent_classification.ipynb` — Model training and evaluation.
4. `04_chatbot_integration.ipynb` — Chatbot integration.
5. `05_final_evaluation.ipynb` — Final evaluation and analysis.

## Reproducing Evaluation

```powershell
python scripts/evaluate_human_test.py
python scripts/evaluate_v3.py
python scripts/evaluate_final_kb.py
```

The original, V2 and V3 knowledge bases are retained for experimental comparisons. The application uses `data/kb_final/knowledge_base.json`.

## Ethics and Limitations

- The survey represents a small convenience sample with limited regional and linguistic diversity.
- Scenario-derived training labels may introduce labeling bias.
- Participant consent, personal information screening and private data storage were incorporated into data preparation.
- Dictionary-based entity recognition may fail on unfamiliar spelling variations or unsupported destinations.
- Tourism prices, schedules and accessibility information are not updated in real time.
- The chatbot uses fallback and clarification responses when information is unavailable.

This project is an academic prototype, not a live travel booking or advisory service.

## Author

Rediet Seleshi Tsega  
MSc in Artificial Intelligence  
Addis Ababa Science and Technology University
