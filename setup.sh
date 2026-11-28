#!/bin/sh
# Installation silencieuse des dépendances (≈ 10 s). Sortie : une ligne.
python3 -c "import spacy" 2>/dev/null || pip install -q --break-system-packages spacy >/dev/null 2>&1
python3 -c "import fr_core_news_md" 2>/dev/null || python3 -c "import fr_core_news_lg" 2>/dev/null || \
  pip install -q --break-system-packages https://github.com/explosion/spacy-models/releases/download/fr_core_news_md-3.8.0/fr_core_news_md-3.8.0-py3-none-any.whl >/dev/null 2>&1
python3 -c "import cryptography, lxml" 2>/dev/null || pip install -q --break-system-packages cryptography lxml >/dev/null 2>&1
python3 -c "import spacy, lxml, cryptography; (__import__('fr_core_news_md') if __import__('importlib').util.find_spec('fr_core_news_md') else __import__('fr_core_news_lg')); print('setup OK')"
