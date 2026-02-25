"""
Extractive summarizer service for Kwaks AI Assistant.

Uses TF-IDF vectorization, cosine similarity, and LexRank (PageRank on the
sentence similarity graph) to select the most representative sentences from
a document before passing the extract to the LLM for stylistic refinement.

Pipeline
--------
1. Sentence tokenize with NLTK punkt.
2. Preprocess each sentence: lowercase, remove punctuation & stopwords.
3. Vectorize with TF-IDF (sklearn).
4. Build N×N cosine similarity matrix.
5. Construct a weighted sentence graph (NetworkX) with edges where
   cosine similarity > threshold (0.1).
6. Run PageRank to score each sentence by centrality (LexRank).
7. Select top ceil(N * ratio) sentences, restore original text, reorder by
   position, and join into a coherent extract.

Adaptive ratio
--------------
  ratio = max(MIN_RATIO, BASE_RATIO - n_sentences / RATIO_SLOPE)

  This means:
    - Short docs  (~50 sentences)  → ratio ≈ 0.29  (keep ~29 %)
    - Medium docs (~200 sentences) → ratio ≈ 0.28
    - Long docs   (1000 sentences) → ratio ≈ 0.20
    - Very long   (≥1500 sentences)→ ratio = 0.15  (floor)
"""

import math
import re
import string
from typing import Optional

from server.utils.logger import get_logger


logger = get_logger("kwaks.extractive")

# ---------------------------------------------------------------------------
# Module-level lazy imports — heavy packages only loaded on first use
# ---------------------------------------------------------------------------
_nltk_ready = False
_sklearn_ready = False


def _ensure_nltk() -> tuple:
    """Lazily import NLTK and download required corpora."""
    global _nltk_ready
    import nltk

    if not _nltk_ready:
        for resource in ("punkt_tab", "stopwords"):
            try:
                nltk.download(resource, quiet=True)
            except Exception as exc:
                logger.warning(f"NLTK download '{resource}' failed: {exc}")
        _nltk_ready = True

    from nltk.tokenize import sent_tokenize
    from nltk.corpus import stopwords

    return sent_tokenize, stopwords


def _ensure_sklearn():
    """Lazily import sklearn utilities."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    return TfidfVectorizer, cosine_similarity


# ---------------------------------------------------------------------------
# Adaptive ratio constants
# ---------------------------------------------------------------------------
BASE_RATIO: float = 0.30
MIN_RATIO: float = 0.15
RATIO_SLOPE: float = 1_000.0  # sentences per unit of ratio decrease

# Minimum character length and sentence count for extraction to be worthwhile
MIN_CHARS = 8_000
MIN_SENTENCES = 6

# Edge threshold for the sentence graph
SIMILARITY_THRESHOLD = 0.10


class ExtractiveSummarizerError(Exception):
    """Raised when extraction cannot be performed."""
    pass


class ExtractiveSummarizer:
    """
    Stateless extractive summarizer.  Instantiate once and call ``extract()``
    for every document.
    """

    def __init__(self):
        """Pre-warm NLTK and sklearn imports."""
        try:
            _ensure_nltk()
            _ensure_sklearn()
            logger.info("ExtractiveSummarizer initialized (NLTK + sklearn ready).")
        except Exception as exc:
            logger.warning(
                f"ExtractiveSummarizer warm-up failed ({exc}); "
                "will retry on first call."
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract(self, text: str, source_type: str = "document") -> str:
        """
        Return an extractive summary of *text*.

        Short-circuits for texts that are too short to benefit from extraction
        (< MIN_CHARS characters or < MIN_SENTENCES sentences) and returns the
        original text unchanged.

        Parameters
        ----------
        text:        Raw document text.
        source_type: Used only for logging ("article", "PDF document", etc.).

        Returns
        -------
        str: Extracted sentences joined into a single string, or the original
             text if the input is too short for extraction to be meaningful.
        """
        if len(text) < MIN_CHARS:
            logger.debug(
                f"Extractive skip: text is {len(text)} chars "
                f"(threshold {MIN_CHARS}). Passing through."
            )
            return text

        try:
            return self._run_lexrank(text, source_type)
        except ExtractiveSummarizerError as exc:
            logger.warning(f"Extractive failed ({exc}); returning original text.")
            return text
        except Exception as exc:
            logger.warning(
                f"Unexpected extractive error ({exc}); returning original text."
            )
            return text

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    def _run_lexrank(self, text: str, source_type: str) -> str:
        sent_tokenize, stopwords_corpus = _ensure_nltk()
        TfidfVectorizer, cosine_similarity = _ensure_sklearn()
        import networkx as nx
        import numpy as np

        # 1. Sentence tokenize
        sentences = sent_tokenize(text)
        n = len(sentences)

        if n < MIN_SENTENCES:
            raise ExtractiveSummarizerError(
                f"Only {n} sentences found (need ≥ {MIN_SENTENCES})."
            )

        # 2. Preprocess sentences for vectorisation
        stop_words = set(stopwords_corpus.words("english"))
        cleaned = [self._clean(s, stop_words) for s in sentences]

        # Drop sentences that become empty after cleaning (keep index mapping)
        valid_indices = [i for i, c in enumerate(cleaned) if c.strip()]
        if len(valid_indices) < MIN_SENTENCES:
            raise ExtractiveSummarizerError("Too many empty sentences after cleaning.")

        cleaned_valid = [cleaned[i] for i in valid_indices]
        sentences_valid = [sentences[i] for i in valid_indices]
        n_valid = len(valid_indices)

        # 3. TF-IDF vectorisation
        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            tfidf_matrix = vectorizer.fit_transform(cleaned_valid)
        except ValueError as exc:
            raise ExtractiveSummarizerError(f"TF-IDF failed: {exc}")

        # 4. Cosine similarity matrix
        sim_matrix = cosine_similarity(tfidf_matrix)  # shape (n_valid, n_valid)

        # 5. Build weighted sentence graph
        graph = nx.Graph()
        graph.add_nodes_from(range(n_valid))
        for i in range(n_valid):
            for j in range(i + 1, n_valid):
                weight = float(sim_matrix[i, j])
                if weight > SIMILARITY_THRESHOLD:
                    graph.add_edge(i, j, weight=weight)

        # If the graph has no edges (very dissimilar sentences), fall back to
        # ranking by raw mean similarity score.
        if graph.number_of_edges() == 0:
            logger.debug("No edges above threshold — falling back to mean similarity.")
            scores = {i: float(np.mean(sim_matrix[i])) for i in range(n_valid)}
        else:
            # 6. LexRank: PageRank on the sentence graph
            scores = nx.pagerank(graph, weight="weight", max_iter=200)

        # 7. Adaptive ratio
        ratio = max(MIN_RATIO, BASE_RATIO - n_valid / RATIO_SLOPE)
        top_k = max(1, math.ceil(n_valid * ratio))

        # Select top-k by score, sorted descending
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        selected_indices = sorted([idx for idx, _ in ranked[:top_k]])

        # Restore original (un-cleaned) sentences in document order
        extract_sentences = [sentences_valid[i] for i in selected_indices]
        extract = " ".join(extract_sentences)

        original_tokens = math.ceil(len(text) / 4)
        extract_tokens = math.ceil(len(extract) / 4)
        saved = original_tokens - extract_tokens
        logger.info(
            f"Extractive ({source_type}): "
            f"{n_valid} → {top_k} sentences | "
            f"~{original_tokens:,} → ~{extract_tokens:,} tokens "
            f"(saved ~{saved:,}, ratio={ratio:.0%})"
        )

        return extract

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean(sentence: str, stop_words: set) -> str:
        """Lowercase, remove punctuation and stopwords."""
        sentence = sentence.lower()
        sentence = sentence.translate(str.maketrans("", "", string.punctuation))
        tokens = [w for w in sentence.split() if w not in stop_words and len(w) > 1]
        return " ".join(tokens)
